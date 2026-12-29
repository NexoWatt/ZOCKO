"""Private temporary storage only. Mock mounts, no removable or network access."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import premium_backup as backup


def encode(data):
    return base64.b64encode(data).decode()


def compact(data):
    return json.dumps(data, separators=(",", ":")).encode()


DIGEST = hashlib.sha256(b"test cart").digest()
GAME = "cart:" + DIGEST.hex()


def snapshot(index=0, system="sms", digest=DIGEST, state=None):
    if state is None and system == "gb":
        arrays = [encode(bytes(n)) for n in (12, 65536, 92160, 0)]
        state = dict(version=1, cycles=index, parts=[[1.25, 2, False]] * 12, arrays=arrays)
    if state is None:
        engine, size, header = backup.BINARY[system]
        state = dict(format=system + "-" + engine, data=encode(bytes.fromhex(header) + bytes([index]) * (size - 4)))
    record = dict(format="ZOCKO", version=1, system=system, rom=encode(digest), state=state)
    return encode(compact(dict(**record, checksum=encode(hashlib.sha256(compact(record)).digest()))))


class History(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(backup, HOME=self.home, USER=os.getuid(),
                         USB=self.home / "usb", AUTOMOUNT=self.home / "auto", NAS=self.home / "nas",
                         MOUNTS=self.home / "mounts", BOOT=self.home / "boot", BLOCK=self.home / "sys"))
        backup.MOUNTS.write_text("")
        backup.BOOT.write_text("sda\n")
        self.base = self.home / ".local/share/zocko/Backups" / backup.STORE
        self.game = hashlib.sha256(("sms:" + GAME).encode()).hexdigest()
        self.title = self.base / self.game
        self.content = snapshot()

    def call(self, cmd, target="local", system="sms", title=GAME, **fields):
        return backup.handle(dict(action="backup-" + cmd, target=target, id=title, system=system, **fields))

    def targets(self):
        return {r["id"]: r for r in backup.handle({"action": "backup-targets"})["targets"]}

    def write(self, **kw):
        return self.call("write", file=self.content, **kw)

    def simulate(self, root, kind="nfs4", subdir="/", flags="rw,nosuid,nodev,noexec", mounted=True):
        root.mkdir(exist_ok=True)
        device = root.stat().st_dev
        number = f"{os.major(device)}:{os.minor(device)}"
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            mid = backup.safe._mount(fd)
        finally:
            os.close(fd)
        self.number = number
        row = f"{mid if mounted else mid+1} 1 {number} {subdir} {root} {flags} - {kind} target rw\n"
        backup.MOUNTS.write_text(row)
        return row

    def test_personal_backups_do_not_mix_or_replace_shared_history(self):
        shared = self.write()
        first = self.write(player="1")
        self.assertNotEqual(first["token"], shared["token"])
        self.assertEqual(self.call("list", player="2")["items"], [])
        self.assertFalse(self.call("read", token=shared["token"], player="1")["ok"])
        self.assertFalse(self.call("read", token=first["token"])["ok"])
        for bad in ("", "0", "5", "../../", 1, None):
            self.assertFalse(self.write(player=bad)["ok"])
        self.assertEqual(self.call("list")["items"][0]["token"], shared["token"])

    def test_roundtrip_all_cores_and_demo(self):
        for system in ("gb", *backup.BINARY):
            with self.subTest(system=system):
                content = snapshot(1, system)
                result = self.call("write", system=system, file=content)
                self.assertTrue(result["ok"], result)
                self.assertEqual(self.call("read", system=system, token=result["token"])["file"], content)
        gb = snapshot(0, "gb", bytes.fromhex(backup.LIGHT))
        result = self.call("write", title="demo:lichtspur", system="gb", file=gb)
        self.assertTrue(result["ok"])
        self.assertEqual(self.call("read", title="demo:lichtspur", system="gb", token=result["token"])["file"], gb)

    def test_five_versions_coalesce_and_clock_rollback(self):
        self.assertEqual(self.call("list")["items"], [])
        self.assertFalse(self.base.exists())
        with patch.object(backup.time, "time_ns", return_value=1798550803000000000):
            first = self.write()
            self.assertTrue(self.write()["unchanged"])
            for index in range(1, 7):
                self.assertTrue(self.call("write", file=snapshot(index))["ok"])
        history = self.call("list")["items"]
        self.assertEqual([r["date"] for r in history], list(range(1798550803006, 1798550803001, -1)))
        self.assertEqual(len(list(self.title.glob("*.zsave"))), 5)
        self.assertFalse(self.call("read", token=first["token"])["ok"])
        self.assertEqual(self.call("read", token=history[-1]["token"])["file"], snapshot(2))
        self.assertEqual((self.title.stat().st_mode & 0o077), 0)

    def test_corruption_wrong_title_and_wrong_system(self):
        first = self.write()
        path = self.title / (first["token"] + ".zsave")
        path.write_bytes(b"corrupt")
        self.assertEqual(self.call("list")["items"], [])
        self.assertFalse(self.call("read", token=first["token"])["ok"])
        self.assertFalse(self.call("write", file=snapshot(digest=bytes(32)))["ok"])
        self.assertFalse(self.write(system="gb")["ok"])
        self.assertFalse(self.write(system="nes")["ok"])
        self.assertFalse(self.call("write", file=snapshot(state=dict(format="sms-totalsms-8b51c351", data="AA==")))["ok"])
        modified = json.loads(base64.b64decode(self.content))
        modified["checksum"] = encode(bytes(32))
        self.assertFalse(self.call("write", file=encode(compact(modified)))["ok"])
        self.assertEqual(path.read_bytes(), b"corrupt")

    def test_strict_payload_no_paths_or_arbitrary_files(self):
        for target in ("../../", "https://host", "/tmp", "local/", "unknown"):
            self.assertFalse(self.write(target=target)["ok"])
        for title in ("../../", "cart:abc", "demo:mondkurier", [], "rom:" + "0" * 32):
            self.assertFalse(self.write(title=title)["ok"])
        for value in (None, {}, "data", "X" * (3 << 20), encode(b"raw bytes")):
            self.assertFalse(self.call("write", file=value)["ok"])
        self.assertFalse(self.call("read", token="../../file")["ok"])
        self.assertFalse(self.write(path="history")["ok"])
        self.assertFalse(backup.handle({"action": "backup-targets", "more": 1})["ok"])
        with patch.object(backup, "USER", -1):
            self.assertFalse(self.write()["ok"])
        self.assertFalse(self.base.exists())

    def test_links_and_foreign_files_survive(self):
        other = self.home / "unrelated"
        other.mkdir()
        (self.home / ".local").symlink_to(other)
        self.assertFalse(self.write()["ok"])
        self.assertFalse(any(other.iterdir()))
        (self.home / ".local").unlink()
        first = self.write()
        name = self.title / (first["token"] + ".zsave")
        out = name.rename(other / "out")
        name.symlink_to(out)
        self.assertFalse(self.call("read", token=first["token"])["ok"])
        name.unlink()
        os.link(out, name)
        self.assertFalse(self.call("read", token=first["token"])["ok"])
        untouched = self.title / "family.zsave"
        untouched.write_bytes(b"private")
        for i in range(1, 7):
            self.call("write", file=snapshot(i))
        self.assertEqual(untouched.read_bytes(), b"private")
        self.assertEqual(out.read_bytes(), base64.b64decode(self.content))
        self.assertTrue(os.path.samestat(name.stat(), out.stat()))

    def test_low_space_and_interrupted_writes_preserve_history(self):
        first = self.write()
        with patch.object(backup.downloads, "space", return_value=(backup.downloads.RESERVE, 1 << 30)):
            self.assertFalse(self.call("write", file=snapshot(1))["ok"])
        with patch.object(backup.os, "fsync", side_effect=OSError("test")):
            self.assertFalse(self.call("write", file=snapshot(1))["ok"])
        self.assertEqual(self.call("list")["items"], first["items"])
        self.assertEqual(self.call("read", token=first["token"])["file"], self.content)
        with backup.LOCKS["local"]:
            self.assertFalse(self.write()["ok"])

    def test_interrupted_rotation_recovers_only_after_verified_publication(self):
        for i in range(5):
            self.assertTrue(self.call("write", file=snapshot(i))["ok"])
        with patch.object(backup.safe, "remove_file", side_effect=OSError("test")):
            self.assertFalse(self.call("write", file=snapshot(5))["ok"])
        self.assertEqual(len(list(self.title.glob("*.zsave"))), 6)
        self.assertTrue(self.call("write", file=snapshot(5))["unchanged"])
        self.assertEqual(len(list(self.title.glob("*.zsave"))), 5)

    def test_local_sync_needs_an_explicit_marker(self):
        root = self.home / "ZOCKO/Cloud"
        root.mkdir(parents=True)
        self.assertFalse(self.targets()["cloud"]["available"])
        marker = root / ".zocko-sync"
        marker.symlink_to(backup.BOOT)
        self.assertFalse(self.write(target="cloud")["ok"])
        marker.unlink()
        marker.write_text("ZOCKO-SYNC-1\n")
        self.assertTrue(self.targets()["cloud"]["available"])
        self.assertTrue(self.write(target="cloud")["ok"])
        self.assertFalse(self.base.exists())

    def test_nas_mount_id_flags_and_detach(self):
        root = backup.NAS
        root.mkdir()
        self.assertFalse(self.write(target="nas")["ok"])
        self.simulate(root, mounted=False)
        self.assertFalse(self.write(target="nas")["ok"])
        self.simulate(root, flags="ro,nodev,nosuid,noexec")
        self.assertFalse(self.write(target="nas")["ok"])
        self.assertFalse(any(root.iterdir()))
        self.simulate(root, "cifs")
        self.assertTrue(self.write(target="nas")["ok"])
        backup.MOUNTS.write_text("")
        self.assertFalse(self.call("list", target="nas")["ok"])

    def test_usb_physical_identity_and_never_write_to_rom_volume(self):
        root = backup.USB
        row = self.simulate(root, "exfat", "/ZOCKO-BACKUP")
        disk = self.home / "usb1/block/sdb"
        node = disk / "sdb1"
        node.mkdir(parents=True)
        (node / "partition").touch()
        backup.BLOCK.mkdir()
        (backup.BLOCK / self.number).symlink_to(node)
        self.assertTrue(self.targets()["usb"]["managed"])
        backup.BOOT.write_text("sdb")
        self.assertFalse(self.write(target="usb")["ok"])
        backup.BOOT.write_text("sda")
        backup.MOUNTS.write_text(row + row.replace(str(root), "/run/zocko-games/ROMs"))
        self.assertFalse(self.write(target="usb")["ok"])
        self.assertFalse(any(root.iterdir()))
        backup.MOUNTS.write_text(row)
        self.assertTrue(self.write(target="usb")["ok"])
        self.assertTrue(self.targets()["usb"]["available"])


if __name__ == "__main__":
    unittest.main()
