"""CI readback of the expanded Pi image. Never access a physical disk."""
import lzma
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slots


def verify(image, raw, boot):
    table = slots.card_parts(40960, "aarch64")
    mib = slots.MIB
    zero = bytes(mib)
    with tempfile.TemporaryDirectory(dir=image.parent) as tmp, lzma.open(image) as expanded, raw.open("rb") as original:
        header = expanded.read(mib)
        expected = bytearray(original.read(mib))
        for i, (start, size, kind) in enumerate(table):
            struct.pack_into("<II", expected, 454 + 16 * i, 2048 * start, 2048 * size)
        assert header == expected, "Only partition offsets and the FAT size may change in the MBR"
        fat = Path(tmp) / "roms.fat"
        with fat.open("xb") as file:
            for index in range(table[0][1]):
                data = expanded.read(mib)
                assert len(data) == mib
                if data == zero:
                    file.seek(mib, 1)
                else:
                    file.write(data)
            file.truncate()
        original.seek(slots.PARTS[1][0] * mib)
        for _ in range(sum(part[1] for part in table[1:])):
            chunk = expanded.read(mib)
            assert len(chunk) == mib and chunk == original.read(mib), "A/B or data changed"
        assert not expanded.read(1) and not original.read(1)
        sp.run(["fsck.fat", "-n", str(fat)], check=True)
        for name in ("ROMs", "BIOS", "A", "B", "Retro"):
            sp.run(["mdir", "-i", str(fat), "::/" + name], check=True, stdout=sp.DEVNULL)
        count = 0
        for path in boot.rglob("*"):
            if path.is_file():
                dest = Path(tmp) / "readback"
                sp.run(["mcopy", "-i", str(fat), "::/" + path.relative_to(boot).as_posix(), str(dest)], check=True)
                assert dest.read_bytes() == path.read_bytes(), path
                dest.unlink()
                count += 1
        print("Verified expanded Windows ROMs FAT32, %d files, A/B systems and data unchanged" % count)


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
