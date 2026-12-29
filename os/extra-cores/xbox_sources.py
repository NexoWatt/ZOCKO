"""Source inputs for the ARM64 cores actually installed in the OS staging tree."""
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import io
from pathlib import Path, PurePosixPath
import posixpath
import re
import tarfile

import zocko_cores as cores


HERE = Path(__file__).resolve().parent
SNAPSHOTS = HERE.parents[1] / "packaging-tools/xemu-sources"
LOCAL = {"xemu/deps/libffi-83d0cfd.tar.bz2", "xemu/deps/libslirp-v4.7.0.tar.gz"}
SOURCES = {
    "xemu": "075262b6280c3dd71cc9d917618f5f5505e61f99435d43d1486b35ffbb1b1edd",
    "xenia_edge": "389ec915863e30c4dd93fee3c7a0a3c57ea57e78ebb80741f22d2412bacc0c88",
}
# The MIT dashboard release v20260516-0955 matches xemu's input byte-for-byte.
DASHBOARD = "00d7df7a2bc235f8801764f00b7f40e194d1e392f7a9619d6b2396c89770f6dd"
FILTER = {"xemu/deps/xemu-dashboard-v20260516-0955.tar.gz",
          "xemu/subprojects/VulkanMemoryAllocator.tar.gz",
          "xenia_edge/third_party/VulkanMemoryAllocator.tar.gz",
          "xenia_edge/third_party/imgui.tar.gz", "xenia_edge/third_party/miniaudio.tar.gz"}


def dependencies():
    with (HERE / "xbox-sources.tsv").open(encoding="utf-8") as data:
        for row in csv.DictReader(data, delimiter="\t"):
            path, sha, url = row["Path"], row["SHA256"], row["URL"]
            if (not re.fullmatch(r"(xemu|xenia_edge)/[A-Za-z0-9._+~/\-]+", path)
                    or ".." in path or PurePosixPath(path).as_posix() != path
                    or not re.fullmatch("[0-9a-f]{64}", sha) or not url.startswith("https://")):
                raise ValueError(f"Invalid source record {path}")
            yield path, sha, url


def _include(path):
    # Omit unrelated machine firmware, prebuilt Windows tools and sample media.
    if path.parent == PurePosixPath("pc-bios"):
        return path.name in {"README", "meson.build", "edk2-licenses.txt", "qemu_logo.svg"}
    return (path.suffix.lower() not in {".exe", ".lib", ".jar", ".ogg", ".opus", ".flac", ".wav"}
            and (path.suffix != ".qcow2" or path.as_posix() == "data/xbox_hdd.qcow2"))


def filtered(archive, commit=None, *, xemu=False):
    """Repack only selected archives, without extracting anything onto the host."""
    data = io.BytesIO()
    seen = set()
    with tarfile.open(archive, "r|gz") as source, gzip.GzipFile(fileobj=data, mode="wb", mtime=0, compresslevel=5) as compressed, \
            tarfile.open(fileobj=compressed, mode="w|") as target:
        if commit and source.pax_headers.get("comment") != commit:
            raise ValueError(f"Wrong source commit for {archive.name}")
        root = None
        for item in source:
            path = PurePosixPath(item.name)
            if not path.parts or path.is_absolute() or ".." in path.parts or "\\" in item.name:
                raise ValueError(item.name)
            root = root or path.parts[0]
            if path.parts[0] != root or not (item.isdir() or item.isfile() or item.issym()):
                raise ValueError(item.name)
            if item.issym():
                link = posixpath.normpath(posixpath.join(str(path.parent), item.linkname))
                if not link.startswith(root + "/"):
                    raise ValueError(item.linkname)
            local = path.relative_to(root)
            if not _include(local):
                continue
            payload = source.extractfile(item) if item.isfile() else None
            if xemu and local.as_posix() in ("data/xbox_hdd.qcow2", "data/xbox_hdd-LICENSE.txt"):
                raw = payload.read()
                if local.suffix == ".qcow2":
                    if hashlib.sha256(raw).hexdigest() != DASHBOARD:
                        raise ValueError("Unexpected dashboard image")
                else:
                    notice = "\n".join(line.rstrip() for line in raw.decode().splitlines()) + "\n"
                    if notice != (HERE / "licenses/xemu-dashboard.txt").read_text(encoding="utf-8"):
                        raise ValueError("Dashboard notice differs from source")
                payload = io.BytesIO(raw)
                seen.add(local.name)
            target.addfile(item, payload)
        if xemu and seen != {"xbox_hdd.qcow2", "xbox_hdd-LICENSE.txt"}:
            raise ValueError("Missing dashboard or license")
    return data.getvalue()


def source_file(path, digest, url, cache, obtain):
    # GitLab can regenerate an archive for an identical commit. Reuse the
    # original bytes, still pinned by xbox-sources.tsv. Never unpack or run.
    if path in LOCAL:
        archive = SNAPSHOTS / PurePosixPath(path).name
        if (archive.is_symlink() or not archive.is_file() or archive.stat().st_size > 1 << 20
                or hashlib.sha256(archive.read_bytes()).hexdigest() != digest):
            raise ValueError(f"Invalid source snapshot: {path}")
        return archive
    return obtain(cache / digest, url, digest, limit=48 << 20)


def source_entries(staged, cache, obtain):
    if set(cores.XBOX_PINS) != set(SOURCES):
        raise ValueError("Missing source archive pin")
    records = {}
    commits = {}
    for name, spec in sorted(cores.XBOX_PINS.items()):
        filename = cores.filename(name)
        if (not cores.verified(staged / filename, spec)
                or not re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+", spec["source"])
                or not re.fullmatch("[a-f0-9]{40}", spec["commit"])
                or spec["url"] != f"https://buildbot.libretro.com/nightly/linux/aarch64/latest/{filename}.zip"):
            raise ValueError(f"Staged ARM64 core or provenance mismatch: {name}")
        path = f"{name}/{name}-{spec['commit']}.tar.gz"
        repo = spec["source"].removeprefix("https://github.com/")
        records[path] = SOURCES[name], f"https://codeload.github.com/{repo}/tar.gz/{spec['commit']}"
        commits[path] = spec["commit"]
    for path, digest, url in dependencies():
        if path in records:
            raise ValueError(f"Duplicate source {path}")
        records[path] = digest, url

    def fetch(path):
        digest, url = records[path]
        return source_file(path, digest, url, cache, obtain)

    entries = {}
    index = io.StringIO()
    writer = csv.writer(index, delimiter="\t", lineterminator="\n")
    writer.writerow(("Pfad", "SHA256-Original", "SHA256-im-Paket", "URL", "SHA256-ARM64-Kern"))
    with ThreadPoolExecutor(4) as pool:
        for path, archive in zip(records, pool.map(fetch, records)):
            digest, url = records[path]
            if path in commits or path in FILTER:
                data = filtered(archive, commits.get(path), xemu=path in commits and path.startswith("xemu/"))
            else:
                data = archive.read_bytes()
            binary = cores.XBOX_PINS[path.split("/")[0]]["so_sha256"]
            writer.writerow((path, digest, hashlib.sha256(data).hexdigest(), url, binary))
            entries[path] = data
    entries["Herkunft.tsv"] = index.getvalue().encode()
    if sum(map(len, entries.values())) > 192 << 20:
        raise ValueError("Xbox source budget exceeded")
    return {"RetroArch/Xbox-aarch64/" + path: data for path, data in entries.items()}
