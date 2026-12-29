"""Local Premium protocol tests. No network, Stripe account or payment required."""
import base64
import contextlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import premium_service as service


SESSION = "cs_test_AbC123456789xyz"
URL = f"https://checkout.stripe.com/c/pay/{SESSION}#fragment%2F123"
CHECKOUT = dict(session=SESSION, url=URL)
PACK = {"version": 1, "themes": [
    dict(name=f"Test-{i}", accent="#00ffFF", glow="#AB01EF", base="#112233", pattern=pattern)
    for i, pattern in enumerate(("orbit", "grid", "wave"))]}
PNG = b"\x89PNG\r\n\x1a\n" + b"test"


def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class Premium(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.cfg = self.home / "zocko-store.json"
        self.state = self.home / ".config/zocko/premium.json"
        self.backup = self.home / "ZOCKO/Downloads/ZOCKO-Premium.json"
        stack.enter_context(patch.multiple(service, USER=os.geteuid(), CONFIG_OWNER=os.geteuid(),
                                           HOME=self.home, CONFIG=self.cfg))
        self.transport = stack.enter_context(patch.object(service.http.client, "HTTPSConnection"))
        self.response = self.transport.return_value.getresponse.return_value
        self.answer(CHECKOUT)
        self.key = self.home / "key"
        subprocess.run([service.OPENSSL, "genpkey", "-algorithm", "ED25519", "-out", self.key], check=True)
        public = subprocess.check_output([service.OPENSSL, "pkey", "-in", self.key, "-pubout"])
        self.config = dict(origin="https://test.shop.example", publicKey=public.decode())
        self.cfg.write_text(json.dumps(self.config))
        self.cfg.chmod(0o644)
        self.qr_calls = []
        run = subprocess.run

        def fake_png(cmd, **kwargs):
            if cmd[0] == service.QR:
                self.assertNotIn(URL, cmd)
                self.qr_calls.append(kwargs["input"])
                return subprocess.CompletedProcess(cmd, 0, stdout=PNG)
            return run(cmd, **kwargs)

        stack.enter_context(patch.object(subprocess, "run", side_effect=fake_png))

    def answer(self, data, status=200):
        self.response.status = status
        self.response.read.return_value = data if type(data) is bytes else json.dumps(data).encode()

    def signed(self, device="a"*64, **changes):
        obj = dict(sku="zocko-premium-v1", amount=1999, currency="eur", device=device,
                   mode="test", pack=PACK)
        obj.update(changes)
        raw = json.dumps(obj, separators=(",", ":")).encode()
        source = self.home / "message"
        source.write_bytes(raw)
        signature = subprocess.check_output([service.OPENSSL, "pkeyutl", "-sign", "-rawin",
                                             "-inkey", self.key, "-in", source])
        return dict(payload=b64(raw), signature=b64(signature))

    def request(self, action, ok=True):
        result = service.handle({"action": "premium-" + action})
        self.assertIs(result["ok"], ok, result)
        if not ok:
            self.assertEqual(set(result), {"ok", "error"})
        for secret in (SESSION, "https:", "device", "signature", "payload"):
            self.assertNotIn(secret, json.dumps(result))
        return result

    def test_missing_configuration_disables_checkout_and_network(self):
        self.cfg.unlink()
        self.assertEqual(self.request("status"), dict(ok=True, enabled=False, active=False, pending=False))
        for action in ("checkout", "claim", "restore", "export"):
            self.request(action, False)
        self.transport.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_local_developer_session_is_volatile_and_separate(self):
        code = "012345678901234567890123"
        digest = service.hashlib.sha256(("zocko-sandbox-v1/"+code).encode()).hexdigest()
        with patch.multiple(service, DEV_CHECK=digest, _developer=False):
            query = dict(action="premium-developer", code=code)
            self.assertFalse(service.handle(query)["ok"])
            self.cfg.unlink()
            for wrong in [None, 42, code+"0", "0"*24, []]:
                self.assertFalse(service.handle(dict(query,code=wrong))["ok"])
            self.assertFalse(service.handle(dict(query, admin=True))["ok"])
            test = service.handle(query)
            self.assertTrue(test["developer"] and test["active"])
            self.assertNotIn(code, str(test))
            self.assertTrue(self.request("status")["active"])
            self.request("export",False)
            self.assertFalse(self.request("stop-test")["active"])
            self.assertFalse(self.state.exists())
            self.transport.assert_not_called()

    def test_only_exact_commands_from_unprivileged_launcher(self):
        for arg in (None, [], {}, {"action": []}, {"action": "premium-pay"},
                    {"action": "premium-checkout", "amount": 1999},
                    {"action": "premium-restore", "path": str(self.home)}):
            self.assertFalse(service.handle(arg)["ok"])
        with patch.object(service, "USER", -1):
            self.request("checkout", False)
        self.transport.assert_not_called()

    def test_trust_root_rejects_unsafe_origins_permissions_and_keys(self):
        for origin in ("http://test.example", "https://a@b.example", "https://test.example/evil",
                       "https://a.example?b", "https://test.example:99999", "https://a.example\n"):
            self.cfg.write_text(json.dumps(dict(self.config, origin=origin)))
            self.request("checkout", False)
        for bad in (dict(self.config, mode="live"), dict(self.config, publicKey="anything")):
            self.cfg.write_text(json.dumps(bad))
            self.request("checkout", False)
        self.cfg.write_text(json.dumps(self.config))
        self.cfg.chmod(0o666)
        self.request("checkout", False)
        self.cfg.chmod(0o644)
        with patch.object(service, "CONFIG_OWNER", -1):
            self.request("checkout", False)
        self.transport.assert_not_called()

    def test_full_claim_offline_status_export_and_fresh_restore(self):
        self.assertEqual(self.request("status"), dict(ok=True, enabled=True, active=False, pending=False))
        self.transport.assert_not_called()
        pending = self.request("checkout")
        self.assertTrue(pending["pending"])
        self.assertEqual(base64.b64decode(pending["qr"]), PNG)
        self.assertEqual(self.qr_calls, [URL.encode()])
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        device = json.loads(self.state.read_bytes())["device"]
        self.assertRegex(device, "^[a-f0-9]{64}$")
        self.assertEqual(self.request("status"), pending)
        self.assertEqual(self.request("checkout"), pending)
        self.transport.assert_called_once_with("test.shop.example", timeout=8)
        sent = self.transport.return_value.request
        self.assertEqual(sent.call_args.args[:2], ("POST", "/v1/checkout"))
        self.assertEqual(json.loads(sent.call_args.args[2]), dict(device=device))
        self.answer(dict(pending=True))
        self.assertEqual(self.request("claim"), pending)
        self.assertEqual(sent.call_args.args[:2], ("POST", "/v1/claim"))
        self.assertEqual(json.loads(sent.call_args.args[2]), dict(device=device, session=SESSION))
        receipt = self.signed(device)
        self.answer(receipt)
        active = dict(ok=True, enabled=True, active=True, pending=False, pack=PACK)
        self.assertEqual(self.request("claim"), active)
        self.assertNotIn(SESSION, self.state.read_text())
        self.transport.reset_mock()
        for action in ("status", "cancel", "checkout", "claim", "export", "export"):
            self.assertEqual(self.request(action), active)
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.backup.read_bytes()), receipt)
        self.state.unlink()
        self.assertFalse(self.request("status")["active"])
        self.assertEqual(self.request("restore"), active)
        self.assertEqual(self.request("status"), active)
        self.assertEqual(json.loads(self.state.read_bytes())["device"], device)
        self.transport.assert_not_called()

    def test_cancel_and_expiry_only_remove_pending(self):
        self.request("checkout")
        device = json.loads(self.state.read_bytes())["device"]
        self.assertFalse(self.request("cancel")["pending"])
        self.assertFalse(self.request("claim")["active"])
        self.assertEqual(self.transport.call_count, 1)
        self.request("checkout")
        self.answer(dict(error="unexpected"), 410)
        self.request("claim", False)
        self.assertTrue(self.request("status")["pending"])
        self.answer(dict(error="expired"), 410)
        self.assertTrue(self.request("claim")["expired"])
        self.assertEqual(json.loads(self.state.read_bytes()), dict(device=device))
        self.answer(CHECKOUT)
        self.assertTrue(self.request("checkout")["pending"])

    def test_invalid_urls_and_redirects_never_reach_qr(self):
        for url in (URL.replace("https:", "http:"), URL.replace(".com", ".com.evil.example"),
                    URL.replace(SESSION, SESSION + "z"), URL + "\n", URL + "\\test", URL + "x"*2048):
            self.answer(dict(CHECKOUT, url=url))
            self.request("checkout", False)
        self.answer(dict(session=SESSION.replace("test", "live"), url=URL.replace("test", "live")))
        self.request("checkout", False)
        self.answer(CHECKOUT, 302)
        self.request("checkout", False)
        self.answer(b"x" * (service.LIMIT + 1))
        self.request("checkout", False)
        self.answer(b'{"x":1,"x":2}')
        self.request("checkout", False)
        self.assertFalse(self.qr_calls)
        self.assertFalse(self.request("status")["pending"])
        self.answer(dict(CHECKOUT, url=URL.replace("#", "?lang=de#")))
        self.assertTrue(self.request("checkout")["pending"])

    def test_signed_receipt_and_typed_pack_required(self):
        self.request("checkout")
        state = self.state.read_bytes()
        device = json.loads(state)["device"]
        receipt = self.signed(device)
        unsafe = dict(PACK, themes=[dict(PACK["themes"][0], accent="url(https://bad)")] * 3)
        for invalid in (self.signed(), self.signed(device, mode="live"), self.signed(device, amount=1999.0),
                        self.signed(device, currency="usd"), self.signed(device, sku="other"),
                        self.signed(device, extra="field"), self.signed(device, pack=unsafe),
                        self.signed(device, pack=dict(PACK, version=True)), self.signed(device, pack={}),
                        dict(receipt, payload=receipt["payload"] + "="), dict(receipt, signature=b64(bytes(64))),
                        dict(receipt, extra=True), {"pending": 1}):
            self.answer(invalid)
            self.request("claim", False)
            self.assertEqual(self.state.read_bytes(), state)
        self.answer(receipt)
        self.assertTrue(self.request("claim")["active"])
        changed = json.loads(self.state.read_bytes())
        changed["receipt"]["signature"] = b64(bytes(64))
        self.state.write_text(json.dumps(changed))
        self.request("status", False)
        self.request("export", False)
        self.assertFalse(self.backup.exists())

    def test_restore_cannot_follow_links_or_read_special_files(self):
        self.backup.parent.mkdir(parents=True)
        source = self.home / "other"
        source.write_text(json.dumps(self.signed()))
        self.backup.symlink_to(source)
        self.request("restore", False)
        self.backup.unlink()
        os.mkfifo(self.backup)
        self.request("restore", False)
        self.backup.unlink()
        self.backup.parent.rmdir()
        self.backup.parent.symlink_to(self.home, target_is_directory=True)
        source.rename(self.home / service.BACKUP)
        self.request("restore", False)
        self.assertFalse(self.state.exists())
        self.transport.assert_not_called()

    def test_export_cannot_overwrite_and_failed_save_is_atomic(self):
        self.backup.parent.mkdir(parents=True)
        self.backup.write_text(json.dumps(self.signed()))
        self.assertTrue(self.request("restore")["active"])
        self.backup.write_text("{}")
        self.request("export", False)
        self.assertEqual(self.backup.read_text(), "{}")
        self.state.unlink()
        self.request("checkout")
        previous = self.state.read_bytes()
        with patch.object(os, "replace", side_effect=OSError):
            self.request("cancel", False)
        self.assertEqual(self.state.read_bytes(), previous)
        self.assertEqual(list(self.state.parent.iterdir()), [self.state])


if __name__ == "__main__":
    unittest.main()
