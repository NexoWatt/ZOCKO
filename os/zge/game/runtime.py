"""Stage the pinned Godot 4.8 release template once per immutable system slot."""
from dataclasses import dataclass
import hashlib
import http.client
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
INSTALL = Path("usr/lib/zocko/zge1")
STORE = Path("/home/zocko/.local/share/zocko-native")
TITLES = {"ASCHORBIT": "zg-aschorbit-free", "KARDYRON": "zg-kardyron"}
ARCHIVE = ("https://github.com/godotengine/godot-builds/releases/download/"
           "4.8-stable/Godot_v4.8-stable_export_templates.tpz")
ARCHIVE_SIZE = 1351038273
ARCHIVE_SHA = "b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78"
LICENSE = "62c147d2f28f813b7876f94abea0b26701348a7e826b7b0c640fe065798952ee"
LOADER = b"/opt/zocko-retro/ld-app\0"


@dataclass(frozen=True)
class Template:
    suffix: str
    machine: int
    interpreter: bytes
    size: int
    original: str
    runner: str

    @property
    def member(self):
        return "templates/linux_release." + self.suffix

    @property
    def cache_name(self):
        return "godot-4.8-" + self.suffix


TARGETS = {
    "aarch64": Template("arm64", 183, b"/lib/ld-linux-aarch64.so.1\0", 68216816,
                        "db7d7d06119746bfc039cf647f54cf751326271d172c1a9c668e74eaac99d15b",
                        "2f3b1e66480bdf89f96de6ae404b0d74becf577e111d4e46f521ead2830d9d81"),
    "x86_64": Template("x86_64", 62, b"/lib64/ld-linux-x86-64.so.2\0", 75827976,
                       "b82e14a8372e07ac58abf333459175bbe2c156e2c66258390dcc7adb4900a535",
                       "77e938a3972b53b277f6a0a8cab425cdb005b2331aa8081b81016ac218c7cee2"),
}


def check(ok, item):
    if not ok:
        raise ValueError(f"ZOCKO Game Engine 1.1: ungültige Spieldatei {item}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(data, arch):
    target = TARGETS[arch]
    check(len(data) == target.size, arch)
    digest = sha(data)
    if digest == target.runner:
        return data
    check(digest == target.original, target.member)
    # Locate PT_INTERP via the ELF64 program headers. The two official
    # templates have different loader lengths and need different NUL padding.
    check(data[:6] == b"\x7fELF\x02\x01" and
          struct.unpack_from("<H", data, 18)[0] == target.machine, arch)
    start, = struct.unpack_from("<Q", data, 32)
    width, count = struct.unpack_from("<HH", data, 54)
    check(width == 56 and 64 <= start and start + count * width <= len(data), arch)
    headers = [struct.unpack_from("<IIQQQQQQ", data, start + i * width) for i in range(count)]
    positions = [(header[2], header[5]) for header in headers if header[0] == 3]
    check(len(positions) == 1, "PT_INTERP")
    offset, size = positions[0]
    check(size == len(target.interpreter) and size >= len(LOADER)
          and data[offset:offset+size] == target.interpreter, "PT_INTERP")
    result = data[:offset] + LOADER.ljust(size, b"\0") + data[offset+size:]
    check(sha(result) == target.runner, arch + " / ZOCKO")
    return result


def acquire():
    """Never execute the template on the builder. Verify before opening the ZIP."""
    for attempt in range(3):
        try:
            with tempfile.TemporaryFile() as temp:
                digest = hashlib.sha256()
                with urllib.request.urlopen(ARCHIVE, timeout=120) as response:
                    check(response.status == 200 and response.geturl().startswith("https://"), "HTTP")
                    while block := response.read(1024 * 1024):
                        check(temp.tell() + len(block) <= ARCHIVE_SIZE, "TPZ-Größe")
                        temp.write(block)
                        digest.update(block)
                if temp.tell() != ARCHIVE_SIZE:
                    raise OSError("Unvollständige Godot-Vorlage")
                check(digest.hexdigest() == ARCHIVE_SHA, "TPZ-SHA256")
                temp.seek(0)
                with zipfile.ZipFile(temp) as archive:
                    for target in TARGETS.values():
                        check(archive.getinfo(target.member).file_size == target.size, target.member)
                    return {arch: prepare(archive.read(target.member), arch)
                            for arch, target in TARGETS.items()}
        except (OSError, http.client.HTTPException):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def cached(cache, arch):
    cache.mkdir(parents=True, exist_ok=True)
    check(cache.resolve(strict=True) == cache.absolute(), cache)
    target = TARGETS[arch]
    file = cache / target.cache_name
    if os.path.lexists(file):
        info = file.lstat()
        check(stat.S_ISREG(info.st_mode) and info.st_size == target.size, file)
        return prepare(file.read_bytes(), arch)
    # The release job builds PC and Pi sequentially in the same workspace.
    # Cache both pinned runners in one pass so it only needs one TPZ download.
    data = acquire()
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        for key, blob in data.items():
            dest = cache / TARGETS[key].cache_name
            if not os.path.lexists(dest):
                source = Path(tmp) / dest.name
                source.write_bytes(blob)
                os.link(source, dest)
    return data[arch]


def verify_tree(directory, arch):
    target = TARGETS[arch]
    check(directory.resolve(strict=True) == directory.absolute(), directory)
    expected = {"Godot.txt", "core.gd", *TITLES, *(t + ".pck" for t in TITLES)}
    check({f.name for f in directory.iterdir()} == expected, directory)
    for name in ("Godot.txt", "core.gd", *TITLES):
        path = directory / name
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode), path)
        if name in TITLES:
            check(info.st_nlink == len(TITLES) and stat.S_IMODE(info.st_mode) == 0o755, path)
            check(path.samefile(directory / "ASCHORBIT") and info.st_size == target.size, path)
            pack = path.with_suffix(".pck")
            check(pack.is_symlink() and os.readlink(pack) == str(STORE / arch / TITLES[name] / pack.name), pack)
        else:
            check(stat.S_IMODE(info.st_mode) == 0o644 and info.st_nlink == 1, path)
            check(path.read_bytes() == (HERE / name).read_bytes(), path)
    check(sha((directory / "Godot.txt").read_bytes()) == LICENSE, "Godot.txt")
    check(sha((directory / "ASCHORBIT").read_bytes()) == target.runner, arch + " / ZOCKO")


def stage(root):
    check(root.name in TARGETS, root.name)
    directory = root / INSTALL
    check(directory.parent.resolve(strict=True) == directory.parent.absolute(), directory.parent)
    check(not os.path.lexists(directory), directory)
    data = cached(root.parent / "zge1-cache", root.name)
    directory.mkdir()
    directory.chmod(0o755)
    for name in ("Godot.txt", "core.gd"):
        (directory / name).write_bytes((HERE / name).read_bytes())
        (directory / name).chmod(0o644)
    runner = directory / "ASCHORBIT"
    runner.write_bytes(data)
    runner.chmod(0o755)
    # Release templates discover a pack beside their executable. The two
    # immutable names share one inode. No game data gets copied into the OS.
    os.link(runner, directory / "KARDYRON")
    for title, slug in TITLES.items():
        name = title + ".pck"
        (directory / name).symlink_to(STORE / root.name / slug / name)
    verify_tree(directory, root.name)


def verify(root, image):
    check(root.name in TARGETS, root.name)
    verify_tree(root / INSTALL, root.name)
    with tempfile.TemporaryDirectory() as tmp:
        destination = Path(tmp) / "readback"
        subprocess.run(["unsquashfs", "-processors", "1", "-no-wildcards", "-no-progress",
                        "-dest", destination, image, INSTALL], check=True)
        verify_tree(destination / INSTALL, root.name)
    print(f"ZOCKO Game Engine 1.1 / {root.name}, 1 ELF, 2 Spiele, SHA-256 OK", TARGETS[root.name].runner)
