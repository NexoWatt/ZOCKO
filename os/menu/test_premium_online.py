"""Private party API via a fake HTTPS origin. No DNS, TURN or TLS access."""
import base64
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import premium_online as party
from test_premium_link import sample, CANDIDATE


RELAY = "93.184.216.34"
CFG = dict(origin="https://party.example.org", token="a"*64, turnHost="turn.example.org", turnIPv4=RELAY)
URL = "turns:turn.example.org:5349?transport=tcp"
CREDENTIAL = base64.b64encode(b"01234567890123456789").decode("ascii")
ICE = dict(urls=URL, username=f"{int(time.time())+7200}:"+"e"*24, credential=CREDENTIAL)
HOST = dict(action="prepare",role="host",confirm="yes")
GUEST = dict(action="prepare",role="guest",confirm="yes",code="012345678901")
CAND = f"a=candidate:2147483648 1 udp 1234 {RELAY} 53000 typ relay raddr 0.0.0.0 rport 0 generation 0"
OFFER = sample(True).replace(CANDIDATE,CAND)
ANSWER = sample(False).replace(CANDIDATE,CAND)
ROOM = dict(ok=True,session="b"*64,iceServers=[ICE],code=GUEST["code"])
SEAT = dict(ok=True,session="c"*64,iceServers=[ICE],offer=OFFER)


class OnlineTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "party.json"
        self.enterContext(patch.multiple(party, CONFIG=self.path, CONFIG_OWNER=os.getuid(), USER=os.getuid()))
        self.https = self.enterContext(patch("http.client.HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.getheader.side_effect = lambda name: {"Content-Type":"application/json"}.get(name)
        self.send = party.Online().handle
        self.config()
        self.reply(ROOM)

    def config(self, settings=CFG, mode=0o640):
        self.path.write_text(json.dumps(settings))
        self.path.chmod(mode)

    def reply(self, body, status=200):
        self.response.status = status
        self.response.read.return_value = json.dumps(body).encode("ascii")

    def test_device_policy_status_without_network(self):
        status = dict(action="status")
        self.assertEqual(self.send(status,False), dict(ok=True,enabled=True))
        for bad in [dict(CFG, origin="http://party.example.org"),dict(CFG, origin=CFG["origin"]+"/path"),
                    dict(CFG,origin="https://guest:pw@party.example.org"),dict(CFG, token="test"),
                    dict(CFG,turnHost="turn:8080"), dict(CFG,turnIPv4="127.0.0.1"),
                    dict(CFG,turnIPv4="10.0.0.1"),dict(CFG,turnIPv4="2001:db8::1")]:
            self.config(bad)
            self.assertFalse(self.send(status,True)["enabled"])
        for mode in (0o644, 0o660, 0o666):
            self.config(CFG,mode)
            self.assertFalse(self.send(status,True)["enabled"])
        self.config()
        with patch.object(party,"CONFIG_OWNER",os.getuid()+1):
            self.assertFalse(self.send(status,True)["enabled"])
        actual = self.path.with_suffix(".original")
        self.path.rename(actual)
        self.assertFalse(self.send(status,True)["enabled"])
        self.path.symlink_to(actual)
        self.assertFalse(self.send(status,True)["enabled"])
        self.https.assert_not_called()

    def test_no_client_config_and_no_free_host(self):
        for req in (None, {}, dict(HOST, confirm="no"),dict(GUEST,code="1234"),
                    dict(GUEST,code=123), dict(GUEST,url="https://other.invalid"),dict(GUEST,access=CFG["token"]),
                    dict(HOST,role="admin"), dict(HOST,code="000000000000"), dict(action="answer",session="any")):
            self.assertFalse(self.send(req,True)["ok"])
        self.assertEqual(self.send(HOST,False)["error"],party.PREMIUM)
        with patch("os.geteuid",return_value=os.getuid()+1):
            self.assertFalse(self.send(HOST,True)["ok"])
        self.https.assert_not_called()

    def test_host_authenticated_origin_and_guest_free(self):
        self.assertEqual(self.send(HOST,True),ROOM)
        self.https.assert_called_once_with("party.example.org",timeout=6)
        method,path,body,headers = self.conn.request.call_args.args
        self.assertEqual((method,path,json.loads(body)),("POST","/v1/party",HOST))
        self.assertEqual(headers["Authorization"],"Bearer "+CFG["token"])
        self.assertNotIn(CFG["token"],body.decode())
        self.conn.close.assert_called_once()
        sender = ROOM["session"]
        self.reply(dict(ok=True))
        offer = dict(action="offer",session=sender,offer=OFFER)
        self.assertFalse(self.send(offer,False)["ok"])
        self.assertTrue(self.send(offer,True)["ok"])
        self.reply(SEAT)
        self.assertEqual(self.send(GUEST,False), SEAT)
        receiver = SEAT["session"]
        self.reply(dict(ok=True))
        self.assertTrue(self.send(dict(action="answer",session=receiver,answer=ANSWER),False)["ok"])
        self.assertFalse(self.send(dict(action="offer",session=receiver,offer=OFFER),True)["ok"])
        self.assertFalse(self.send(dict(action="poll",session=receiver),True)["ok"])
        for value in (None,ANSWER):
            self.reply(dict(ok=True,answer=value))
            self.assertEqual(self.send(dict(action="poll",session=sender),True),dict(ok=True,answer=value))
        self.reply(dict(ok=True))
        for session in (sender,receiver):
            leave = dict(action="leave",session=session)
            self.assertTrue(self.send(leave,False)["ok"])
            self.assertFalse(self.send(leave,False)["ok"])

    def test_quota_session_expiry_and_token_rotation(self):
        with patch("time.monotonic",return_value=100):
            for i in range(4):
                self.reply(dict(ROOM,session=str(i)*64))
                self.assertTrue(self.send(HOST,True)["ok"])
            self.assertEqual(self.send(HOST,True)["error"],party.LIMIT)
        with patch("time.monotonic",return_value=281):
            self.assertFalse(self.send(dict(action="poll",session="1"*64),True)["ok"])
            self.assertTrue(self.send(HOST,True)["ok"])
            self.config(dict(CFG, token="d"*64))
            self.assertFalse(self.send(dict(action="poll",session="3"*64),True)["ok"])

    def test_no_redirect_or_remote_error_details(self):
        for status in (301,302,307,403,410,429,500):
            self.reply({"error":"private text"},status)
            result = self.send(HOST,True)
            self.assertFalse(result["ok"])
            self.assertNotIn("private text",result["error"])
        self.assertEqual(self.conn.request.call_count,7)
        self.reply(dict(ROOM, debug=CFG["token"]))
        self.assertFalse(self.send(HOST,True)["ok"])
        self.response.read.return_value = b'{"ok":true,"ok":true}'
        self.assertFalse(self.send(HOST,True)["ok"])
        self.response.read.return_value = b"x"*24577
        self.assertFalse(self.send(HOST,True)["ok"])

    def test_only_one_bound_tls_turn_server(self):
        for entry in [[],[ICE,ICE],[dict(ICE,urls="stun:example.org")],
                      [dict(ICE,urls=URL.replace("turn.","other."))],[dict(ICE,urls=URL.replace("tcp","udp"))],
                      [dict(ICE,username="1650000000:"+"e"*24)],[dict(ICE,username="9999999999:"+"e"*24)],
                      [dict(ICE,credential="invalid")],[dict(ICE,secret="forbidden")]]:
            self.reply(dict(ROOM,iceServers=entry))
            self.assertFalse(self.send(HOST,True)["ok"])

    def test_no_other_addresses_or_direct_media(self):
        self.assertTrue(self.send(HOST,True)["ok"])
        for bad in [OFFER.replace(RELAY,"10.0.0.1"), OFFER.replace(RELAY,"8.8.8.8"),
                    OFFER.replace("53000","8888"), OFFER.replace("typ relay","typ host"),
                    OFFER.replace("raddr 0.0.0.0","raddr 10.1.1.1"),OFFER.replace(CAND,CANDIDATE),
                    OFFER.replace("c=IN IP4 0.0.0.0","c=IN IP4 10.0.0.1"), OFFER+"a=cmd:launch\r\n",
                    OFFER.replace("sendonly","sendrecv"),ANSWER, OFFER+"x"*17000]:
            before = self.conn.request.call_count
            self.assertFalse(self.send(dict(action="offer",session=ROOM["session"],offer=bad),True)["ok"])
            self.assertEqual(before,self.conn.request.call_count)
            self.reply(dict(SEAT,offer=bad))
            self.assertFalse(self.send(GUEST,False)["ok"])
        self.reply(dict(ok=True,answer=ANSWER.replace(RELAY,"8.8.8.8")))
        self.assertFalse(self.send(dict(action="poll",session=ROOM["session"]),True)["ok"])


if __name__ == "__main__":
    unittest.main()
