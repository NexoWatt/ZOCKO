"""Only ordinary files. Test the signed 17 GiB payload, both boot paths and data growth."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "live/ZOCKO"))
import install as app


def check_disk(tmp, data):
    length = 32_000_000_000
    with (tmp / "system.raw").open("x+b", buffering=0) as disk:
        disk.truncate(length)
        fd = disk.fileno()
        zero = bytes(app.CHUNK)

        def write(block):
            if block == zero:
                os.lseek(fd, len(block), os.SEEK_CUR)
            else:
                app.write_all(fd, block)

        wanted = app.stream(data, "ISO", write)
        assert disk.tell() == app.RAW
        app.readback(fd, wanted)

        def start(part):
            return app.PARTS[part-1][0] * app.MIB

        assert os.pread(fd, 4, start(2)) == b"hsqs"
        assert os.pread(fd, 4096, start(3)) == bytes(4096)
        assert os.pread(fd, 9, start(4) + 1024 + 120) == b"ZOCKODATA"
        before = os.pread(fd, app.MIB, 0)
        size = app.extend_table(fd, length) * 512
        after = os.pread(fd, app.MIB, 0)
        assert before[:506] == after[:506] and before[510:] == after[510:]
        assert size == length // app.MIB * app.MIB - start(4)
        with (tmp / "data.ext4").open("x+b", buffering=0) as fs:
            fs.truncate(size)
            blank = bytes(app.MIB)
            for i in range(app.PARTS[3][1]):
                buf = os.pread(fd, app.MIB, start(4) + i * app.MIB)
                assert len(buf) == app.MIB
                if buf != blank:
                    assert os.pwrite(fs.fileno(), buf, i * app.MIB) == app.MIB
            assert app.fs_size(fs.fileno()) == app.PARTS[3][1] * app.MIB
            app.resize_fs(fs.fileno(), size)
            assert app.fs_size(fs.fileno()) == size
            print("PC image, A/B and expanded data partition OK", size)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(iso, image, live):
    if not __debug__ or not iso.is_file() or iso.stat().st_size >= 2**31:
        raise ValueError("Check interpreter options, ISO and size")
    info = sp.check_output(["xorriso", "-indev", iso, "-report_el_torito", "plain",
                            "-report_system_area", "plain"], stderr=sp.STDOUT).decode()
    for marker in ("BIOS  y", "UEFI  y", "MBR isohybrid", "/EFI/archiso/efiboot.img"):
        assert marker in info, marker
    expected = {p.relative_to(HERE / "live").as_posix(): p for p in (HERE / "live").rglob("*") if p.is_file()}
    expected["ZOCKO/update-public.pem"] = HERE.parents[1] / "linux/update-public.pem"
    expected["ZOCKO/" + app.IMAGE] = image
    expected["ZOCKO/" + app.IMAGE + ".sig"] = Path(str(image) + ".sig")
    for item in ("airootfs.sfs", "airootfs.sha512"):
        expected["sysresccd/x86_64/" + item] = live / item
    with tempfile.TemporaryDirectory(dir=".") as name:
        tmp = Path(name).resolve()
        for rel, src in expected.items():
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            sp.run(["xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/" + rel, dest],
                   check=True, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
            assert not dest.is_symlink() and digest(src) == digest(dest), rel
        with app.authenticated(tmp / "ZOCKO") as data:
            check_disk(tmp, data)


if __name__ == "__main__":
    verify(*(Path(x).resolve(strict=True) for x in sys.argv[1:]))
