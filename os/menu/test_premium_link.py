"""One-host, one-guest signaling over a real local UDP socket. No external I/O."""
from contextlib import ExitStack
from ipaddress import IPv4Interface, IPv4Network
import os
import socket
import unittest
from unittest.mock import patch

import premium_link as link


def loopback(stack):
    """Test-only substitution shared with the two-browser WebRTC exercise."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        stack.enter_context(patch.object(link, "PORT", probe.getsockname()[1]))
    stack.enter_context(patch.object(link, "USER", os.getuid()))
    stack.enter_context(patch.object(link, "LAN", (IPv4Network("127.0.0.0/8"),)))
    index = socket.if_nametoindex("lo")
    stack.enter_context(patch.object(link.lan, "_adapter", return_value=(index, IPv4Interface("127.0.0.1/8"))))
    stack.enter_context(patch.object(link.adapters, "_link", return_value=(index, IPv4Interface("127.0.0.2/8"))))
    host, guest = link.Link(), link.Link()
    stack.callback(host.close)
    stack.callback(guest.close)
    return host, guest

MDNS = "5ac4ff31-2cf3-4f4a-a346-d00e08ea07af.local"
CANDIDATE = f"a=candidate:5401398 1 udp 2122260223 {MDNS} 44567 typ host generation 0 network-id 2 network-cost 50"


def sample(offer, padding=8):
    common = ["a=ice-ufrag:test", "a=ice-pwd:ABCDEFGHIJKLMNOPQRSTUVWXYZ",
              "a=fingerprint:sha-256 " + ":".join(["AB"]*32),
              "a=setup:actpass" if offer else "a=setup:active"]
    lines = ["v=0", "o=- 12345 2 IN IP4 127.0.0.1", "s=-", "t=0 0", "a=group:BUNDLE 0 1",
             "m=video 9 UDP/TLS/RTP/SAVPF 96", "c=IN IP4 0.0.0.0", "a=rtcp:9 IN IP4 0.0.0.0",
             CANDIDATE, *common, "a=mid:0", "a=sendonly" if offer else "a=recvonly",
             "a=rtcp-mux", "a=rtpmap:96 VP8/90000",
             *["a=fmtp:96 test=" + "a"*400 for _ in range(padding)],
             "m=application 9 UDP/DTLS/SCTP webrtc-datachannel", "c=IN IP4 0.0.0.0",
             *common, "a=mid:1", "a=sctp-port:5000", "a=max-message-size:262144"]
    return "\r\n".join(lines)+"\r\n"


OFFER = sample(True)
ANSWER = sample(False)
OPEN = dict(action="host", confirm="yes", offer=OFFER)


class PeerLink(unittest.TestCase):
    def pair(self):
        stack = self.enterContext(ExitStack())
        self.h, self.g = loopback(stack)
        room = self.h.handle(OPEN)
        self.assertTrue(room["ok"], room.get("error"))
        self.assertRegex(room["code"], "^[0-9]{8}$")
        self.poll = dict(action="poll", session=room["session"])
        self.assertEqual(self.h.handle(self.poll), dict(ok=True, answer=None))
        self.join = dict(action="join", confirm="yes", code=room["code"], host=room["host"])

    def test_fragmented_offer_and_answer(self):
        self.pair()
        initial = self.g.handle(self.join)
        self.assertTrue(initial["ok"], initial.get("error"))
        self.assertEqual(initial["offer"], OFFER)
        self.assertNotEqual(initial["session"], self.poll["session"])
        answer = dict(action="answer", session=initial["session"], answer=ANSWER)
        self.assertFalse(self.h.handle(answer)["ok"])
        self.assertFalse(self.g.handle(self.poll)["ok"])
        self.assertFalse(self.g.handle(dict(answer, extra="none"))["ok"])
        self.assertEqual(self.g.handle(answer), dict(ok=True))
        self.assertFalse(self.g.handle(answer)["ok"])
        self.assertEqual(self.h.handle(self.poll), dict(ok=True, answer=ANSWER))
        self.assertEqual(self.g.handle(dict(action="leave",session=initial["session"])), dict(ok=True))
        sock = self.h.room.sock
        self.assertEqual(self.h.handle(dict(self.poll,action="leave")), dict(ok=True))
        self.assertEqual(sock.fileno(), -1)
        self.assertFalse(self.h.handle(self.poll)["ok"])

    def test_wrong_code_and_second_guest(self):
        self.pair()
        wrong = f"{(int(self.join['code'])+1)%100000000:08d}"
        self.assertFalse(self.g.handle(dict(self.join, code=wrong))["ok"])
        self.assertIsNone(self.h.room.peer)
        self.assertEqual(self.g.handle(self.join)["error"], link.WAIT)
        self.g.next_open = 0
        self.assertTrue(self.g.handle(self.join)["ok"])
        self.assertFalse(link.Link().handle(self.join)["ok"])
        self.assertIsNone(self.h.handle(self.poll)["answer"])

    def test_cancel_before_answer_and_retry(self):
        self.pair()
        guest = self.g.handle(self.join)
        self.assertTrue(self.g.handle(dict(action="leave", session=guest["session"]))["ok"])
        self.g.next_open = 0
        self.assertTrue(self.g.handle(self.join)["ok"])

    def test_segment_retry(self):
        self.pair()
        sent = []
        send = link.lan._send

        def drop_first(sock, interface, data, target):
            sent.append(data)
            if len(sent) != 2:
                send(sock, interface, data, target)

        with patch.object(link.lan, "_send", side_effect=drop_first):
            self.assertEqual(self.g.handle(self.join)["offer"], OFFER)
        self.assertEqual(sent[0], sent[2])
        self.assertTrue(all(len(packet) <= 1100 for packet in sent))

    def test_expiry(self):
        self.pair()
        self.h.room.pulse = 0
        self.assertTrue(self.h.room.stop.wait(1))
        self.assertEqual(self.h.room.sock.fileno(), -1)
        self.assertEqual(self.h.handle(self.poll)["error"], link.EXPIRED)

    def test_sdp_boundary(self):
        for addr in [MDNS, "10.0.0.1", "192.168.10.2", "172.20.14.42"]:
            original = OFFER.replace(MDNS,addr)
            self.assertEqual(link._sdp(original,True), original)
        for val in [OFFER.replace(MDNS,s) for s in ("localhost","127.0.0.1","0.0.0.0","203.0.113.1",
                    "8.8.8.8","169.254.1.1","192.0.2.1","example.org","host.local","ff02::1")]+[
                ANSWER, OFFER.replace(" udp "," tcp "), OFFER.replace("44567","80"), OFFER.replace("44567","65536"),
                OFFER.replace("typ host","typ relay"), OFFER.replace("typ host","typ srflx raddr 10.1.1.1 rport 443"),
                OFFER.replace("c=IN IP4 0.0.0.0","c=IN IP4 8.8.8.8"),
                OFFER.replace("a=rtcp:9 IN IP4 0.0.0.0","a=rtcp:9 IN IP4 8.8.8.8"),
                OFFER.replace("a=setup:actpass","a=setup:passive"), OFFER.replace("a=sendonly","a=sendrecv"),
                OFFER.replace(CANDIDATE+"\r\n",""), OFFER.replace(CANDIDATE,(CANDIDATE+"\r\n")*16+CANDIDATE),
                OFFER.replace("webrtc-datachannel","anything"), OFFER.replace("a=fingerprint:","a=ignore:"),
                OFFER+"a=remote-candidates:1 1.1.1.1 5555\r\n", OFFER+"a=cmd:launch\r\n",
                OFFER+"a=msid:x\x00\r\n", OFFER+"a=msid:ä\r\n", sample(True,46), "", None]:
            with self.assertRaises(ValueError):
                link._sdp(val,True)

    def test_api_input_before_socket(self):
        guest = dict(action="join", confirm="yes", host="192.168.1.2", code="12345678")
        with patch("os.getuid",return_value=1000),patch("os.geteuid",return_value=1000),patch("socket.socket") as sock:
            channel = link.Link()
            for data in [None, [], {}, dict(OPEN,confirm="no"), dict(guest,confirm="no"), dict(OPEN,offer=ANSWER),
                         dict(OPEN,offer=bytes(1)), dict(OPEN,port="9999"), dict(guest,host="8.8.8.8"),
                         dict(guest,host="127.0.0.1"), dict(guest,host="localhost"), dict(guest,code="1234"),
                         dict(guest,code="8765432a"), dict(guest,action="connect"), dict(guest,extra="param")]:
                self.assertFalse(channel.handle(data)["ok"])
            with patch("os.geteuid",return_value=0):
                self.assertFalse(channel.handle(OPEN)["ok"])
            sock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
