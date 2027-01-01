"""Boot markers on fake volumes and a shutdown shell with stubbed commands."""
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pi_start as pi


class Startup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.proc = root / "proc"
        self.enterContext(patch.object(pi, "DATA", root / "data"))
        self.enterContext(patch.object(pi, "RUN", root / "run"))
        pi.DATA.mkdir()
        pi.RUN.mkdir()
        self.record = pi.DATA / pi.RECORD
        self.previous = pi.RUN / pi.RECORD
        self.reboot("A")
        # Simulate the root-owned ext4 mount without requiring a root test job.
        lstat = Path.lstat
        self.owner = SimpleNamespace(st_mode=pi.DATA.stat().st_mode, st_uid=0)
        self.enterContext(patch.object(Path, "lstat", lambda p: self.owner if p == pi.DATA else lstat(p)))
        self.mount = self.enterContext(patch.object(Path, "is_mount", return_value=True))

    def reboot(self, slot):
        for path in pi.RUN.iterdir():
            path.unlink()
        (pi.RUN / "slot").write_text(slot + "\n")

    def test_no_claim_about_a_button_press_before_setup(self):
        pi.record("start")
        self.assertEqual(pi.report(self.proc)["previous"], "Kein Eintrag verfügbar")
        (pi.RUN / "healthy").touch()
        pi.record("stop")
        self.reboot("B")  # An attempted wake never reached setup.
        self.assertEqual(pi.report(self.proc)["previous"], "Kein Eintrag verfügbar")
        self.assertEqual(self.record.read_bytes(), b"A stop")
        pi.record("start")  # A later cold boot finally reached the data volume.
        self.assertEqual(pi.report(self.proc), {
            "current": "Slot B", "previous": "Slot A · Abschaltroutine erreicht"})
        pi.record("start")  # No duplicate setup or reads can rotate the record.
        self.assertEqual(self.previous.read_bytes(), b"A stop")
        self.assertEqual(self.record.read_bytes(), b"B start")

    def test_no_shutdown_and_early_or_busy_shutdown(self):
        pi.record("start")
        self.reboot("B")
        pi.record("start")
        self.assertIn("kein Abschalteintrag", pi.report(self.proc)["previous"])
        pi.record("stop")
        self.assertEqual(self.record.read_bytes(), b"B early")
        self.reboot("A")
        pi.record("start")
        pi.record("busy")
        self.assertEqual(self.record.read_bytes(), b"A busy")

    def test_missing_untrusted_and_full_storage(self):
        self.record.write_bytes(b"A stop")
        self.mount.return_value = False
        pi.record("start")
        self.mount.return_value = True
        self.owner.st_uid = 1000
        pi.record("start")
        self.owner.st_uid = 0
        with patch.object(pi.os, "fsync", side_effect=OSError("full")):
            pi.record("start")
        pi.record("stop")
        self.assertFalse(self.previous.exists())
        self.assertEqual(self.record.read_bytes(), b"A stop")
        self.assertEqual(list(pi.DATA.iterdir()), [self.record])
        pi.record("start")
        self.assertEqual(self.record.read_bytes(), b"A start")

    def test_invalid_firmware_and_record_fields_are_not_echoed(self):
        power = self.proc / "device-tree/chosen/power"
        power.mkdir(parents=True)
        (power / "reset_event").write_bytes(b"\x00")
        (power / "max_current").write_bytes(b"\xff" * 4)
        (power / "usb_over_current_detected").write_bytes(b"\x00\x00\x00\x02")
        self.record.write_bytes(b"A stop\x00")
        pi.record("start")
        self.assertEqual(pi.report(self.proc), {
            "current": "Slot A", "previous": "Kein Eintrag verfügbar"})

    def test_old_links_are_never_followed(self):
        other = pi.DATA / "other"
        other.write_bytes(b"B stop")
        self.record.symlink_to(other)
        (pi.DATA / (pi.RECORD + ".tmp")).symlink_to(other)
        pi.record("start")
        self.assertEqual(other.read_bytes(), b"B stop")
        self.assertEqual(pi.report(self.proc)["previous"], "Kein Eintrag verfügbar")


class Shutdown(unittest.TestCase):
    def test_game_stick_closes_both_views_on_pi_and_pc(self):
        script = (Path(__file__).parent / "bin/shutdown").read_text()
        snippet = script[script.index("killall5 -KILL"):script.index("if [ -f /etc/pi5 ]")]
        stubs = """
PATH=/dev/null
killall5() { :; }
sync() { echo sync; }
grep() { [ "$2" != " /run/zocko-games/.private/volume " ]; }
umount() { echo "umount $1"; }
"""
        output = subprocess.run(["/bin/sh"], input=stubs + snippet, text=True, capture_output=True,
                                check=True).stdout.splitlines()
        self.assertEqual(output, ["sync", "umount /run/zocko-games/Messungen", "umount /run/zocko-games/ROMs"])

    def test_retry_and_cleanup_precede_tryboot_even_if_logging_fails(self):
        # Run only shell builtins. No real process, device or mount operations.
        script = (Path(__file__).parent / "bin/shutdown").read_text()
        script = script[script.index("killall5 -TERM"):].replace("/usr/bin/python3", "mock_python")
        script = script.replace("[ -f /etc/pi5 ]", "true").replace("[ -f /run/tryboot ]", "true")
        stubs = """
PATH=/dev/null
killall5() { echo "$1"; }
sleep() { :; }
sync() { echo sync; }
grep() { [ "$2" = " /home/zocko " ]; }
umount() { echo "umount $1"; return 1; }
mount() { echo "mount $*"; }
mock_python() {
  if [ "$3" = "-c" ]; then echo tryboot; else echo "$4"; return 1; fi
}
"""
        output = subprocess.run(["/bin/sh"], input=stubs + script, text=True, capture_output=True,
                                check=True).stdout.splitlines()
        self.assertEqual(output, [
            "-TERM", "-KILL", "sync", "umount /var/lib/bluetooth", "umount /var/lib/NetworkManager",
            "umount /etc/NetworkManager/system-connections", "umount /home/zocko", "sync",
            "umount /home/zocko", "busy", "umount /data", "mount -o remount,ro /data", "sync", "tryboot"])


if __name__ == "__main__":
    unittest.main()
