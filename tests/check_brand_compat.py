"""Exercise legacy ROM indexes and ZOCKO v1 saves in a disposable home."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "linux"), str(ROOT / "os/menu")]


class UpgradeCompatibility(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home),
                                     XDG_CONFIG_HOME=str(self.home / ".config")))

    def test_existing_games_keep_their_ids_and_browser_storage(self):
        # The desktop and OS import the same launcher. Resolve defaults only
        # after setting HOME so this check cannot inspect the user's library.
        import launcher
        self.assertEqual(launcher.ROM_HOME, self.home / "ZOCKO/ROMs")
        self.assertEqual(launcher.PROFILE, self.home / ".local/share/zocko-profile")
        self.assertEqual(launcher.PORT, 38764)
        self.assertEqual(launcher.SD_CONFIG, self.home / ".config/zocko/sd.json")
        card = self.home / "old-card/ZOCKO/ROMs"
        launcher.SD_CONFIG.parent.mkdir(parents=True)
        launcher.SD_CONFIG.write_text(json.dumps({"folder": str(card)}))
        self.assertEqual(launcher.load_folder(launcher.SD_CONFIG), card)
        for folder in (None, card):
            entry = Path("nes/Meine Spiele/Früher.nes")
            game = (folder or launcher.ROM_HOME) / entry
            game.parent.mkdir(parents=True)
            game.write_bytes(b"fixture")
            prefix = b"" if folder is None else b"sd\x00" + os.fsencode(card) + b"\x00"
            old_id = "rom:" + hashlib.sha256(prefix + os.fsencode(entry)).hexdigest()[:32]
            rows, truncated = launcher.scan_games(folder)
            self.assertFalse(truncated)
            self.assertEqual(rows[old_id], entry)
            self.assertEqual(game.read_bytes(), b"fixture")

    def test_existing_backup_read_without_renaming_or_rewriting(self):
        import premium_backup as backup
        self.enterContext(patch.multiple(backup, HOME=self.home, USER=os.getuid()))
        # Build the old archive directly, independently of the current writer.
        def encode(data):
            return base64.b64encode(data).decode("ascii")

        def compact(value):
            return json.dumps(value, separators=(",", ":")).encode()

        digest = hashlib.sha256(b"test cart").digest()
        title = "cart:" + digest.hex()
        state = dict(format="sms-totalsms-8b51c351", data=encode(bytes.fromhex("6a5e0200") + bytes(94608)))
        record = dict(format="ZOCKO", version=1, system="sms", rom=encode(digest), state=state)
        raw = compact(dict(**record, checksum=encode(hashlib.sha256(compact(record)).digest())))
        game = hashlib.sha256(("sms:" + title).encode()).hexdigest()
        date = "1767225600000"
        token = date + "-" + hashlib.sha256(f"{game}:{date}:".encode() + raw).hexdigest()
        file = self.home / ".local/share/zocko/Backups/ZOCKO-Saves-v1" / game / (token + ".zsave")
        file.parent.mkdir(parents=True)
        for directory in file.parents:
            if directory == self.home:
                break
            directory.chmod(0o700)
        file.write_bytes(raw)
        before = file.stat()
        request = dict(target="local", system="sms", id=title)
        items = backup.handle(dict(request, action="backup-list"))
        self.assertTrue(items["ok"], items)
        self.assertEqual([item["token"] for item in items["items"]], [token])
        restored = backup.handle(dict(request, action="backup-read", token=token))
        self.assertTrue(restored["ok"], restored.get("error"))
        self.assertEqual(restored["file"], encode(raw))
        self.assertEqual(file.read_bytes(), raw)
        self.assertEqual(file.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(file.stat().st_ino, before.st_ino)

    def test_android_preserves_app_identity_and_per_game_storage(self):
        android = ROOT / "android"
        manifest = ElementTree.parse(android / "AndroidManifest.xml").getroot()
        self.assertEqual(manifest.get("package"), "org.zocko.launcher")
        strings = ElementTree.parse(android / "res/values/strings.xml")
        self.assertEqual(strings.find("string[@name='app_name']").text, "GALAXIO OS")
        player = (android / "src/org/zocko/launcher/NativePlayerActivity.java").read_text()
        self.assertIn('"retro/games/" + id', player)
        self.assertIn('"retro/saves/" + id', player)
        self.assertIn('"retro/system"', player)


if __name__ == "__main__":
    unittest.main()
