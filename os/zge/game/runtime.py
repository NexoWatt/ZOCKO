"""Stage the pinned Godot 4.8 ARM64 release template once per immutable Pi slot."""
import hashlib
import http.client
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
INSTALL = Path("usr/lib/zocko/zge1")
STORE = Path("/home/zocko/.local/share/zocko-native/aarch64")
TITLES = {"ASCHORBIT": "zg-aschorbit-free", "KARDYRON": "zg-kardyron"}
ARCHIVE = ("https://github.com/godotengine/godot-builds/releases/download/"
           "4.8-stable/Godot_v4.8-stable_export_templates.tpz")
ARCHIVE_SIZE = 1351038273
ARCHIVE_SHA = "b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78"
MEMBER = "templates/linux_release.arm64"
SIZE = 68216816
ORIGINAL = "db7d7d06119746bfc039cf647f54cf751326271d172c1a9c668e74eaac99d15b"
RUNNER = "2f3b1e66480bdf89f96de6ae404b0d74becf577e111d4e46f521ead2830d9d81"
LICENSE = "62c147d2f28f813b7876f94abea0b26701348a7e826b7b0c640fe065798952ee"


def check(ok, item):
    if not ok:
        raise ValueError(f"ZOCKO Game Engine 1.0: ungültige Spieldatei {item}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(data):
    check(len(data) == SIZE, "ARM64")
    digest = sha(data)
    if digest == RUNNER:
        return data
    check(digest == ORIGINAL, MEMBER)
    # This exact ELF has PT_INTERP at byte 716. No other bytes may change.
    original = b"/lib/ld-linux-aarch64.so.1\0"
    patched = b"/opt/zocko-retro/ld-app".ljust(len(original), b"\0")
    check(data[716:716+len(original)] == original, "PT_INTERP")
    result = data[:716] + patched + data[716+len(original):]
    check(sha(result) == RUNNER, "ARM64 / ZOCKO")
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
                    check(archive.getinfo(MEMBER).file_size == SIZE, MEMBER)
                    return prepare(archive.read(MEMBER))
        except (OSError, http.client.HTTPException):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def cached(cache):
    cache.mkdir(parents=True, exist_ok=True)
    file = cache / "godot-4.8-arm64"
    if os.path.lexists(file):
        check(stat.S_ISREG(file.lstat().st_mode) and file.stat().st_size == SIZE, file)
        return prepare(file.read_bytes())
    data = acquire()
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        target = Path(tmp) / "runner"
        target.write_bytes(data)
        target.replace(file)
    return data


def verify_tree(directory):
    check(directory.resolve(strict=True) == directory.absolute(), directory)
    expected = {"Godot.txt", "core.gd", *TITLES, *(t + ".pck" for t in TITLES)}
    check({f.name for f in directory.iterdir()} == expected, directory)
    for name in ("Godot.txt", "core.gd", *TITLES):
        path = directory / name
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode), path)
        if name in TITLES:
            check(info.st_nlink == len(TITLES) and stat.S_IMODE(info.st_mode) == 0o755, path)
            check(path.samefile(directory / "ASCHORBIT") and info.st_size == SIZE, path)
            pack = path.with_suffix(".pck")
            check(pack.is_symlink() and os.readlink(pack) == str(STORE / TITLES[name] / pack.name), pack)
        else:
            check(stat.S_IMODE(info.st_mode) == 0o644 and info.st_nlink == 1, path)
            check(path.read_bytes() == (HERE / name).read_bytes(), path)
    check(sha((directory / "Godot.txt").read_bytes()) == LICENSE, "Godot.txt")
    check(sha((directory / "ASCHORBIT").read_bytes()) == RUNNER, "ARM64 / ZOCKO")


def stage(root):
    check(root.name == "aarch64", root.name)
    directory = root / INSTALL
    check(directory.parent.resolve(strict=True) == directory.parent.absolute(), directory.parent)
    check(not os.path.lexists(directory), directory)
    data = cached(root.parent / "zge1-cache")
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
        (directory / name).symlink_to(STORE / slug / name)
    verify_tree(directory)


def verify(root, image):
    if root.name == "x86_64":
        check(not os.path.lexists(root / INSTALL), INSTALL)
        return
    check(root.name == "aarch64", root.name)
    verify_tree(root / INSTALL)
    with tempfile.TemporaryDirectory() as tmp:
        destination = Path(tmp) / "readback"
        subprocess.run(["unsquashfs", "-processors", "1", "-no-wildcards", "-no-progress",
                        "-dest", destination, image, INSTALL], check=True)
        verify_tree(destination / INSTALL)
    print("ZOCKO Game Engine 1.0 / ARM64, 1 ELF, 2 Spiele, SHA-256 OK", RUNNER)
