"""Compile public cores, stage Play! and bundle the Pi-only Xbox cores."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

import opensource
import zocko_cores as z


def check_binary(binary, arch, dest):
    with binary.open("rb") as stream:
        header = stream.read(20)
    if (header[:6] != b"\x7fELF\x02\x01" or header[16:18] != b"\x03\x00"
            or int.from_bytes(header[18:20], "little") != {"aarch64": 183, "x86_64": 62}[arch]):
        raise ValueError(f"{binary.name}: falsche Zielarchitektur")
    symbols = subprocess.check_output(["readelf", "-Ws", binary], text=True)
    if not {"retro_run", "retro_init", "retro_api_version", "retro_get_system_info"}.issubset(
            re.findall(r"\b(retro_\w+)\b", symbols)):
        raise ValueError(f"{binary.name}: unvollständiges libretro-API")
    dynamic = subprocess.check_output(["readelf", "-d", binary], text=True)
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic)
    for lib in needed:
        if not (dest.parent / "lib" / lib).is_file():
            raise ValueError(f"{binary.name}: fehlende Laufzeitbibliothek {lib}")
    return tuple(needed)


def install(binary, arch, dest, *, expected_libs=None):
    needed = check_binary(binary, arch, dest)
    if expected_libs is not None and needed != expected_libs:
        raise ValueError(f"{binary.name}: Liste der Abhängigkeiten prüfen")
    path = dest / binary.name
    if binary != path:
        shutil.copyfile(binary, path)
    path.chmod(0o644)
    with path.open("rb") as stream:
        return {"so_sha256": hashlib.file_digest(stream, "sha256").hexdigest(), "size": path.stat().st_size}


def pinned_binary(name, arch, cache):
    # Libretro updates ZIP timestamps between identical builds. Pin the
    # uncompressed ELF, including architecture and size, before inspecting it.
    spec = z.spec_for(name, arch)
    binary = z.target(name, arch, cache)
    if not z.verified(binary, spec):
        cancel = threading.Event()
        for attempt in range(3):
            try:
                with tempfile.TemporaryFile() as archive:
                    z.download(name, arch, archive, cancel)
                    z.extract(archive, name, arch, binary.parent, cancel)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
    if not z.verified(binary, spec):
        raise ValueError(f"{name}: ungültige Prüfsumme")
    return binary


def install_play(arch, dest, cache):
    binary = pinned_binary("play", arch, cache)
    spec = z.PINS["play"][arch]
    if not (z.BASE / "licenses/Play.txt").is_file():
        raise ValueError("Play! Lizenzhinweise fehlen")
    result = install(binary, arch, dest)
    if result["so_sha256"] != spec["so_sha256"] or result["size"] != spec["size"]:
        raise ValueError("Play! wurde beim Kopieren verändert")
    print(f"Play! {arch} · {result['so_sha256']}", flush=True)
    return result


# Public, signed release containing the pinned cores. The buildbot does
# not preserve dated versions of individual Linux ARM64 libraries.
PI_OTA = "https://github.com/NexoWatt/ZOCKO/releases/download/v0.12.17/ZOCKO-OS-0.12.17-RPi5-arm64.ota.zip"
PI_SIZE = 686350640
PI_SHA256 = "e4c7ec74ba3bf557caa32ef46512bc7e7e99897bbce5f2e41aae2e70eddc667d"


def restore_xbox(cache):
    """Build only. Check the entire reference before opening any archive."""
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        archive, root = Path(tmp) / "pi.zip", Path(tmp) / "rootfs"
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                        "--max-time", "420", "--max-filesize", str(PI_SIZE),
                        "--output", archive, PI_OTA], check=True)
        with archive.open("rb") as stream:
            if archive.stat().st_size != PI_SIZE or hashlib.file_digest(stream, "sha256").hexdigest() != PI_SHA256:
                raise ValueError("Prüfsumme der Pi-Referenz stimmt nicht")
        with zipfile.ZipFile(archive) as package, package.open("rootfs") as src, root.open("wb") as out:
            shutil.copyfileobj(src, out, length=1024 * 1024)
        verified = []
        for name, spec in z.XBOX_PINS.items():
            path = Path(tmp) / z.filename(name)
            with path.open("wb") as out:
                subprocess.run(["unsquashfs", "-processors", "1", "-cat", root,
                                "opt/zocko-retro/cores/" + path.name], stdout=out, check=True)
            if not z.verified(path, spec):
                raise ValueError(f"{name}: ungültige Prüfsumme in der Pi-Referenz")
            verified.append((path, z.target(name, "aarch64", cache / name)))
        for path, target in verified:
            target.parent.mkdir(parents=True, exist_ok=True)
            path.replace(target)


def install_xbox(arch, dest, cache, *, audit=False):
    """Fetch only at image build time. An audit never writes to the image."""
    manifest = {}
    for name, spec in z.XBOX_PINS.items():
        if not (z.BASE / "licenses" / spec["license"]).is_file():
            raise ValueError(f"{name}: Lizenzhinweise fehlen")
        if arch != "aarch64":
            if (dest / z.filename(name)).exists():
                raise ValueError(f"{name}: unerwartete Systemkopie")
            continue
        for lib in spec["needed"]:
            if not (dest.parent / "lib" / lib).is_file():
                raise ValueError(f"{name}: fehlende Laufzeitbibliothek {lib}")
        try:
            binary = pinned_binary(name, arch, cache / name)
        except (ValueError, OSError, zipfile.BadZipFile):
            if audit:
                raise  # The upstream audit must still report a changed build.
            print(f"{name}: Verwende geprüfte Pi-Referenz aus ZOCKO 0.12.17", flush=True)
            restore_xbox(cache)
            binary = pinned_binary(name, arch, cache / name)
        if audit:
            if check_binary(binary, arch, dest) != spec["needed"]:
                raise ValueError(f"{name}: Liste der Abhängigkeiten prüfen")
        else:
            result = install(binary, arch, dest, expected_libs=spec["needed"])
            if result != {key:spec[key] for key in ("size", "so_sha256")}:
                raise ValueError(f"{name}: Kopie stimmt nicht mit der freigegebenen Version überein")
            manifest[name] = result
        print(f"{spec['name']} {arch} · {spec['so_sha256']}", flush=True)
    return manifest


def stage(root, cache):
    arch = root.name
    assert arch in ("x86_64", "aarch64")
    assert set(opensource.CORES) == z.PUBLIC - {"mupen64plus_next", "play"}
    native_n64 = root / "usr/lib/libretro" / z.filename("mupen64plus_next")
    assert native_n64.is_file() == (arch == "x86_64")
    assert (root / "usr/local/bin/zocko-retro").is_file()
    cache.mkdir(parents=True, exist_ok=True)
    sysroot = cache.parent / "retro-runtime" / ("sysroot-" + arch)
    if not sysroot.is_dir():
        raise ValueError(f"Fehlendes Debian-Bausystem {sysroot}")
    sources = opensource.build(cache / "Quellen.zip", cache / "src")
    dest = root / "opt/zocko-retro/cores"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp)
        with zipfile.ZipFile(sources) as archive:
            for name in [opensource.filename(n) for n in opensource.CORES] + ["SHA256SUMS", "build-linux.sh"]:
                (work / name).write_bytes(archive.read(name))
        subprocess.run(["sh", "build-linux.sh", arch, sysroot.resolve()], cwd=work, check=True)
        manifest = {n: install(work / "built" / z.filename(n), arch, dest) for n in opensource.CORES}
    manifest["play"] = install_play(arch, dest, cache / "play")
    if arch == "aarch64":
        name = "mupen64plus_next"
        manifest[name] = install(dest / z.filename(name), arch, dest)
    manifest.update(install_xbox(arch, dest, cache / "xbox"))
    (dest / "bundled.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for file in ("NOTICE.md", "provenance.json"):
        shutil.copyfile(z.BASE / file, dest.parent / file)
    shutil.copytree(z.BASE / "licenses", dest.parent / "licenses", dirs_exist_ok=True)
    print("ZOCKO Retro", arch, sorted(manifest), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--audit-xbox":
        with tempfile.TemporaryDirectory() as tmp:
            install_xbox("aarch64", Path(sys.argv[2]).resolve() / "cores", Path(tmp), audit=True)
    else:
        stage(*(Path(p).resolve() for p in sys.argv[1:]))
