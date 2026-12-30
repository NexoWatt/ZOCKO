"""Cross-build a separate glibc RetroArch, never install packages into Alpine."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import lzma
import re
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
MIRROR = "https://deb.debian.org/debian/"
BACKUP = "https://ftp.debian.org/debian/"
DIST = "dists/trixie/"
KEYRING = "/usr/share/keyrings/debian-archive-keyring.gpg"
PLATFORMS = {
    "x86_64": ("amd64", "x86_64-linux-gnu", "ld-linux-x86-64.so.2"),
    "aarch64": ("arm64", "aarch64-linux-gnu", "ld-linux-aarch64.so.1"),
}
XBOX_LIBS = {"liblz4.so.1", "libfontconfig.so.1", "libepoxy.so.0",
             "libusb-1.0.so.0", "libsamplerate.so.0"}
# The Steam client checks both ends of a local connection with lsof. Ship
# the tool as part of the read-only OS so existing user runtimes also get it.
STEAM_IPC = {"lsof", "liblsof0", "libtirpc3t64", "libselinux1", "libpcre2-8-0",
             "libgssapi-krb5-2", "libk5crypto3", "libkrb5-3", "libkrb5support0",
             "libkeyutils1", "libcom-err2"}


def valid(file, sha, size):
    if not file.is_file() or file.stat().st_size != int(size):
        return False
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == sha


def fetch(file, path, sha=None, size=None):
    if sha and valid(file, sha, size):
        return file
    if not path.startswith((DIST, "pool/main/")) or ".." in path:
        raise ValueError(path)
    part = file.with_suffix(file.suffix + ".part")
    for mirror in (MIRROR, BACKUP):
        result = sp.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                         "--retry", "3", "--retry-all-errors", "--connect-timeout", "15",
                         "--max-time", "240", "--speed-limit", "1024", "--speed-time", "30",
                         "-o", part, mirror + path])
        if result.returncode == 0 and (not sha or valid(part, sha, size)):
            part.replace(file)
            return file
        part.unlink(missing_ok=True)
    raise ValueError(f"Failed to retrieve verified file: {path}")


def signed_indices(cache, arch, work):
    signed = cache / "InRelease"
    if not signed.is_file():
        fetch(signed, DIST + "InRelease")
    release = work / "Release"
    sp.run(["sqv", "--cleartext", "--keyring", KEYRING, "--output", release, signed],
           check=True)
    text = "\n" + release.read_text()
    if "\nCodename: trixie\n" not in text or "\nOrigin: Debian\n" not in text:
        raise ValueError("Unexpected archive")
    rows = {path: (sha, size) for sha, size, path in
            re.findall(r"^ ([0-9a-f]{64})\s+([0-9]+) (\S+)$", text, re.M)}

    def index(path, name):
        sha, size = rows[path]
        try:
            return fetch(cache / name, DIST + path, sha, size)
        except ValueError:
            return fetch(cache / name, DIST + path.rsplit("/", 1)[0] + "/by-hash/SHA256/" + sha,
                         sha, size)
    return (index(f"main/binary-{arch}/Packages.xz", f"Packages-{arch}.xz"),
            index("main/source/Sources.xz", "Sources.xz"))


def entries(index, names):
    # Read only requested stanzas (full source index is over 100 MiB).
    with lzma.open(index, "rt") as stream:
        lines = []
        for line in stream:
            if line.startswith("Package: "):
                lines = [line] if line[9:].strip() in names else []
            elif lines:
                if line == "\n":
                    fields = dict(s.strip().split(": ", 1) for s in lines
                                  if not s.startswith(" ") and ": " in s.strip())
                    yield fields, "".join(lines)
                    lines = []
                else:
                    lines.append(line)


def inputs(cache, work, arch):
    binary_index, source_index = signed_indices(cache, arch, work)
    wanted = {pkg for line in (HERE / "packages.txt").read_text().splitlines()
              for pkg in line.partition("#")[0].split()}
    if arch == "amd64":
        wanted.update(("libdrm-intel1", "libpciaccess0"))
    if arch == "arm64":
        wanted.update(STEAM_IPC)
        wanted.update(("libvulkan1", "libvulkan-dev", "mesa-vulkan-drivers",
                       "liblz4-1", "libxxhash0", "libfontconfig1", "libfreetype6",
                       "libbrotli1", "libpng16-16t64", "libepoxy0",
                       "libusb-1.0-0", "libsamplerate0"))
    binary = {d["Package"]: d for d, _ in entries(binary_index, wanted)}
    if wanted != set(binary):
        raise ValueError(f"Missing packages: {wanted - set(binary)}")
    versions = {"retroarch": "1.20.0+dfsg-2"}
    for name, d in binary.items():
        src, _, rev = d.get("Source", name).partition(" (")
        version = rev.rstrip(")") or re.sub(r"\+b\d+$", "", d["Version"])
        if versions.setdefault(src, version) != version:
            raise ValueError(f"Inconsistent source revision: {src}")
    sources = {}
    for d, stanza in entries(source_index, versions):
        name = d["Package"]
        if d["Version"] != versions[name]:
            continue
        files = re.findall(r"^ ([0-9a-f]{64}) ([0-9]+) (\S+)$", stanza, re.M)
        if not files:
            raise ValueError(f"Missing source checksums: {name}")
        sources[name] = [(name, d["Version"], sha, size, d["Directory"] + "/" + filename)
                         for sha, size, filename in files]
    if set(versions) != set(sources):
        raise ValueError(f"No matching signed sources: {set(versions) - set(sources)}")
    return binary, sources


def prepare(cache, work, arch, binary, sources):
    sysroot = work / "sys"
    sysroot.mkdir()
    (sysroot / "lib").symlink_to("usr/lib")
    (sysroot / "lib64").symlink_to("usr/lib64")
    packages = cache / arch
    packages.mkdir(exist_ok=True)

    def download(name):
        d = binary[name]
        return fetch(packages / (name + ".deb"), d["Filename"], d["SHA256"], d["Size"])

    # Never run dpkg maintainer scripts. Only extract the verified archives.
    with ThreadPoolExecutor(6) as pool:
        for path in pool.map(download, sorted(binary)):
            sp.run(["dpkg-deb", "-x", path, sysroot], check=True)
    src = work / "src"
    src.mkdir()
    for _, _, sha, size, path in sources["retroarch"]:
        file = fetch(cache / Path(path).name, path, sha, size)
        if path.endswith(".orig.tar.xz"):
            sp.run(["tar", "-xf", file, "-C", src, "--strip-components=1"], check=True)
        elif path.endswith(".debian.tar.xz"):
            sp.run(["tar", "-xf", file, "-C", src], check=True)
    return sysroot, src


def dependencies(path):
    out = sp.check_output(["readelf", "-d", path], text=True)
    return set(re.findall(r"\(NEEDED\).*\[(.*?)\]", out))


def check_elf(file, host):
    with file.open("rb") as stream:
        header = stream.read(20)
    if (header[:6] != b"\x7fELF\x02\x01" or
            int.from_bytes(header[18:20], "little") != (183 if host.startswith("aarch64") else 62)):
        raise ValueError(f"Wrong ELF target: {file}")


def steam_ipc(sysroot, dest):
    """Keep lsof and its ELF dependencies out of both clients' library paths."""
    host = "aarch64-linux-gnu"
    lib = dest / "lib"
    lib.mkdir(parents=True)
    binary = sysroot / "usr/bin/lsof"
    binary.resolve(strict=True).relative_to(sysroot)
    check_elf(binary, host)
    shutil.copyfile(binary, lib / "lsof")
    (lib / "lsof").chmod(0o755)
    todo = dependencies(binary) | {"ld-linux-aarch64.so.1", "liblsof.so.0"}
    while todo:
        name = todo.pop()
        if not re.fullmatch(r"[a-zA-Z0-9._+-]+[.]so[.0-9]*", name):
            raise ValueError(f"Unexpected lsof dependency: {name}")
        if (lib / name).is_file():
            continue
        path = sysroot / "usr/lib" / host / name
        path.resolve(strict=True).relative_to(sysroot)
        check_elf(path, host)
        shutil.copyfile(path, lib / name)
        todo.update(dependencies(path))
    (lib / "ld-linux-aarch64.so.1").chmod(0o755)
    wrapper = dest / "bin/lsof"
    wrapper.parent.mkdir()
    wrapper.write_text('#!/bin/sh\nunset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT\n'
                       'lib=/opt/zocko-steam-ipc/lib\n'
                       'exec "$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib" "$lib/lsof" "$@"\n')
    wrapper.chmod(0o755)


def play_vulkan(sysroot, dest):
    """Keep glibc's driver and loader separate from Alpine's Vulkan stack."""
    manifest = sysroot / "usr/share/vulkan/icd.d/broadcom_icd.json"
    data = json.loads(manifest.read_text())
    driver = "libvulkan_broadcom.so"
    if data["ICD"]["library_path"] != driver:
        raise ValueError("Unexpected Broadcom Vulkan ICD")
    data["ICD"]["library_path"] = "/opt/zocko-retro/lib/" + driver
    (dest / manifest.name).write_text(json.dumps(data, indent=2) + "\n")
    return {"libvulkan.so.1", driver}


def runtime(sysroot, src, dest, host, loader, gles_src=None):
    base = sysroot / "usr/lib" / host
    lib = dest / "lib"
    lib.mkdir(parents=True)
    exe = src / "retroarch"
    check_elf(exe, host)
    check_elf(base / "dri/libdril_dri.so", host)
    # Also include dependencies of separately loaded cores and GLVND drivers.
    todo = dependencies(exe) | dependencies(base / "dri/libdril_dri.so")
    if host.startswith("aarch64"):
        todo.update(play_vulkan(sysroot, dest))
        shutil.copyfile(HERE / "xbox-vulkan.cfg", dest / "xbox-vulkan.cfg")
        # Direct dependencies of Xenia Edge and xemu. The traversal below also
        # resolves and validates their transitive libraries in this sysroot.
        todo.update(XBOX_LIBS)
    if gles_src is not None:
        gles = gles_src / "retroarch"
        check_elf(gles, host)
        libs = dependencies(gles)
        if not {"libEGL.so.1", "libGLESv2.so.2"} <= libs or "libGL.so.1" in libs:
            raise ValueError("The Pi N64 frontend must use EGL and OpenGL ES")
        todo.update(libs)
        shutil.copyfile(gles, dest / "retroarch-gles3")
        (dest / "retroarch-gles3").chmod(0o755)
    todo.update("""
        libXcursor.so.1 libXi.so.6 libXfixes.so.3 libxkbcommon.so.0 libfontconfig.so.1
        libX11.so.6 libXrender.so.1 libXext.so.6 libXrandr.so.2 libXinerama.so.1 libpulse.so.0
        libGL.so.1 libGLX.so.0 libOpenGL.so.0 libGLX_mesa.so.0 libEGL_mesa.so.0
        libEGL.so.1 libGLESv2.so.2 libstdc++.so.6 libm.so.6 libmvec.so.1 libgcc_s.so.1
        libz.so.1 libbz2.so.1.0 libgomp.so.1 libdl.so.2 librt.so.1 libpthread.so.0 libudev.so.1
    """.split())
    while todo:
        name = todo.pop()
        if (lib / name).is_file():
            continue
        file = base / name
        if not file.is_file():
            file = base / "pulseaudio" / name
        file.resolve(strict=True).relative_to(sysroot)
        check_elf(file, host)
        shutil.copyfile(file, lib / name)
        todo.update(dependencies(file))
    (lib / loader).chmod(0o755)
    # Private game executables use this short PT_INTERP path. Invoking a
    # loader by hand would cause Godot to look for data next to ld-linux.
    (dest / "ld-app").symlink_to("lib/" + loader)
    shutil.copytree(base / "dri", lib / "dri", symlinks=True)
    for driver in ("v3d", "vc4", "zink") if host.startswith("aarch64") else ("iris", "radeonsi"):
        (lib / "dri" / (driver + "_dri.so")).resolve(strict=True).relative_to(lib)
    shutil.copyfile(sysroot / "usr/share/glvnd/egl_vendor.d/50_mesa.json", dest / "50_mesa.json")
    shutil.copyfile(HERE / "play.cfg", dest / "play.cfg")
    shutil.copyfile(exe, dest / "retroarch")
    (dest / "retroarch").chmod(0o755)
    (dest / "cores").mkdir(exist_ok=True)


def notices(cache, out, sysroot, src, binary, sources):
    out.mkdir(parents=True, exist_ok=True)
    for f in ("download-sources.py", "packages.txt", "compile.sh", "build.py", "zocko-retro",
              "play.cfg", "xbox-vulkan.cfg", "README.md"):
        shutil.copyfile(HERE / f, out / f)
    shutil.copyfile(cache / "InRelease", out / "InRelease")
    shutil.copytree("/usr/share/common-licenses", out / "common-licenses", dirs_exist_ok=True)
    copyright = out / "copyright"
    copyright.mkdir(exist_ok=True)
    shutil.copyfile(src / "debian/copyright", copyright / "retroarch")
    with (out / "Packages.tsv").open("w") as stream:
        for name, d in sorted(binary.items()):
            notice = sysroot / "usr/share/doc" / name / "copyright"
            notice.resolve(strict=True).relative_to(sysroot)
            shutil.copyfile(notice, copyright / name)
            print(name, d["Version"], d["SHA256"], d["Size"], MIRROR + d["Filename"],
                  sep="\t", file=stream)
    with (out / "Sources.tsv").open("w") as stream:
        for name in sorted(sources):
            for _, version, sha, size, path in sources[name]:
                print(name, version, sha, size, MIRROR + path, sep="\t", file=stream)


def build(root, cache):
    arch, host, loader = PLATFORMS[root.name]
    cache.mkdir(parents=True, exist_ok=True)
    dest = root / "opt/zocko-retro"
    out = cache / "notices" / root.name
    with TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp)
        binary, sources = inputs(cache, work, arch)
        sysroot, src = prepare(cache, work, arch, binary, sources)
        # Never reuse desktop GL objects for GLES3. Share only the same
        # verified source inputs, cross-compiler, and installed runtime libs.
        gles_src = None
        if arch == "arm64":
            steam_ipc(sysroot, root / "opt/zocko-steam-ipc")
            gles_src = shutil.copytree(src, work / "src-gles3", symlinks=True)
            sp.run(["sh", HERE / "compile.sh", host, sysroot, "gles3"], cwd=gles_src, check=True)
        sp.run(["sh", HERE / "compile.sh", host, sysroot], cwd=src, check=True)
        runtime(sysroot, src, dest, host, loader, gles_src)
        notices(cache, out, sysroot, src, binary, sources)
        shutil.copytree(out, dest / "licenses")
        # Also provide RetroArch's matching upstream tree and Debian patches in the source bundle.
        for *_, path in sources["retroarch"]:
            shutil.copyfile(cache / Path(path).name, out / Path(path).name)
        # Extra cores use exactly the same headers and libraries. Never ship this sysroot.
        saved = cache / ("sysroot-" + root.name)
        if saved.exists():
            shutil.rmtree(saved)
        sysroot.rename(saved)
    wrapper = root / "usr/local/bin/zocko-retro"
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    wrapper.write_text((HERE / "zocko-retro").read_text().replace("@LOADER@", loader))
    wrapper.chmod(0o755)
    print("ZOCKO RetroArch", host, len(binary), "verified packages", flush=True)


if __name__ == "__main__":
    build(*[Path(p).resolve() for p in sys.argv[1:]])
