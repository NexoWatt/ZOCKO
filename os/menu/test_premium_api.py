"""Exercise the actual staged HTTP server. Never mount hardware or contact a merchant."""
import http.client
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from unittest.mock import patch

import install


def check(path):
    source = Path(__file__).resolve().parents[2]
    for folder in ("linux", "web"):
        shutil.copytree(source / folder, path / folder)
    install.install(path)
    sys.path.insert(0, str(path / "linux"))
    import launcher
    import premium_monitor
    import premium_lan
    import premium_link
    import premium_core
    import premium_online
    import premium_remote_pro
    import premium_backup
    import premium_service
    import zocko_os
    for module in (premium_service, premium_backup, premium_monitor, premium_remote_pro, premium_lan, premium_link, premium_online, premium_core):
        assert Path(module.__file__).parent == path / "linux"
    assert "premium:home" in (path / "web/index.html").read_text()
    assert "premium:home" not in (source / "web/index.html").read_text()

    with launcher.Server(port=0, config=path/"test.json") as server, \
            patch.object(zocko_os, "request", return_value={"ok": True}) as privileged, \
            patch.multiple(premium_service, USER=os.getuid(), CONFIG=path/"unconfigured"), \
            patch.object(premium_service, "_post") as net, \
            patch.object(premium_backup, "handle", return_value={"ok": True}) as files:
        def post(data, route="premium-backup", session=server.session, origin=server.origin):
            conn = http.client.HTTPConnection(server.host, timeout=5)
            try:
                conn.request("POST", session+"api/"+route, json.dumps(data),
                             {"Content-Type": "application/json", "Origin": origin})
                reply = conn.getresponse()
                return reply.status, json.load(reply)
            finally:
                conn.close()

        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status = dict(action="premium-status")
            targets = dict(action="backup-targets")
            attach = dict(action="backup-usb-open", confirm="yes")
            eject = dict(action="backup-usb-eject")
            assert post(status, "premium") == (200, dict(ok=True, enabled=False, active=False, pending=False))
            assert not post(dict(action="premium-checkout"), "premium")[1]["ok"]
            for data in (targets, attach, eject):
                assert post(data, session="/")[0] == 403
                assert post(data, origin="https://external.invalid")[0] == 403
                assert post(data, "os")[0] == 403
            assert post(targets)[0] == post(attach)[0] == 403
            for route in ("premium-core", "premium-online"):
                assert post({},route,origin="https://outside.invalid")[0]==403
                assert post({},route,session="/")[0]==403
            assert post(dict(action="open",confirm="yes",id="rom:"+"b"*32),"premium-core")[0]==403
            assert not post(dict(action="frame",session="pretend",steps=1,pads=[0]*4),"premium-core")[1]["ok"]
            assert not post(dict(action="stop",session="pretend"),"premium-core")[1]["ok"]
            with patch.object(premium_online, "handle", return_value={"ok":True}) as online:
                assert post(dict(action="answer",answer="0"*25000),"premium-online")[0]==400
                guest = dict(action="answer",answer="0"*16000)
                assert post(guest,"premium-online")== (200,{"ok":True})
                online.assert_called_once_with(guest,False)
            assert not net.called and not privileged.called and not files.called
            for route, module, action in (("premium-remote-pro", premium_remote_pro, "check"),
                                          ("premium-lan", premium_lan, "host"),
                                          ("premium-link", premium_link, "host"),
                                          ("premium-monitor", premium_monitor, "monitor-sample")):
                req = dict(action=action)
                with patch.object(module, "handle", return_value={"ok": True}) as handler:
                    assert post(req, route, session="/")[0] == 403
                    assert post(req, route, origin="https://external.invalid")[0] == 403
                    assert post(req, route)[0] == 403
                    handler.assert_not_called()
                    if route in ("premium-link", "premium-lan"):
                        assert post(dict(action="start"),route)[0] == 403
                        guest = dict(action="join",code="00000000")
                        assert post(guest,route)==(200,{"ok":True})
                        handler.assert_called_once_with(guest,active=False)
                        handler.reset_mock()
                    with patch.object(premium_service, "handle", return_value={"ok": True, "active": True}):
                        if route == "premium-link":
                            assert post(dict(action=action, offer="x"*25000), route)[0] == 400
                            req["offer"] = "x"*16384
                        else:
                            assert post(dict(action=action, extra="x"*520), route)[0] == 400
                        assert post(req, route) == (200, {"ok": True})
                        if route in ("premium-link", "premium-lan"):
                            handler.assert_called_once_with(req,active=True)
                        else:
                            handler.assert_called_once_with(req)
                        assert not privileged.called and not net.called
            with patch.object(premium_service, "_qr", return_value="sample-image") as qr:
                code = {"code": "LINA-1000000000"}
                assert post(code, "premium-pass")[0] == 403
                with patch.object(premium_service, "handle", return_value={"active": True}):
                    assert post(code, "premium-pass", session="/")[0] == 403
                    assert post(code, "premium-pass", origin="https://external.invalid")[0] == 403
                    for bad in ({"code": "https://example.invalid"}, {"code": 123}, {**code, "token": "no"}):
                        assert not post(bad, "premium-pass")[1]["ok"]
                    qr.assert_not_called()
                    assert post(code, "premium-pass") == (200, {"ok": True, "qr": "sample-image"})
                    qr.assert_called_once_with(code["code"])
                    assert not net.called and not privileged.called
            assert post(eject)[0] == 200
            privileged.assert_called_once_with(eject)
            privileged.reset_mock()
            with patch.object(premium_service, "handle", return_value={"ok": True, "active": True}):
                payload = dict(action="backup-write", file="A"*8192)
                assert post(payload, "os")[0] == 400
                assert post(payload)[0] == 200
                files.assert_called_once_with(payload)
                assert post(attach)[0] == 200
                privileged.assert_called_once_with(attach)
                assert not net.called
        finally:
            server.shutdown()
            thread.join()
    print("OK · OS-only store, session, receipt, separate backup API and safe USB eject")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        check(Path(work))
