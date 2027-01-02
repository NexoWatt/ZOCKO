"""Native Chromium framing over pipes and private local Unix socket exchanges."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import select
import socket
import stat
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stream_bridge as bridge


LUNA = "https://luna.amazon.de/game/forest-race/B0ABCDEFGH"
XBOX = "https://play.xbox.com/de-de/games/star-race/9ABCDEF12345"
HEALTH = [17, 8, 3, 1920, 1080, 60]


def frame(data):
    payload = json.dumps(data).encode()
    return struct.pack("=I", len(payload)) + payload


def native_stdin(stream):
    # The native host reads file descriptor 0 directly. Redirect this module
    # only so the test process and the other worker threads keep their stdin.
    proxy = Mock(wraps=os)
    proxy.read.side_effect = lambda fd, size: os.read(stream.fileno() if fd == 0 else fd, size)
    return patch.object(bridge, "os", proxy)


class LocalPairs:
    """Sandbox fallback when socket(AF_UNIX) is forbidden but socketpair() works.

    Adapt naming and accept only. select, both client/server transports, framing,
    shutdown and EOF still use real file descriptors.
    """
    AF_UNIX, SHUT_WR = socket.AF_UNIX, socket.SHUT_WR

    def __init__(self):
        self.sender, self.receiver = socket.socketpair()
        self.pending = []
        self.path = None

    def socket(self, family):
        if self.path is None:
            return closing(self)
        local, peer = socket.socketpair()
        client = Mock(wraps=local)
        def connect(path):
            if path != self.path:
                peer.close()
                raise FileNotFoundError
            self.pending.append(peer)
            self.sender.sendall(b"+")
        client.connect.side_effect = connect
        return closing(client)

    def bind(self, path):
        self.path = path
        Path(path).touch()

    def listen(self, backlog):
        pass

    def fileno(self):
        return self.receiver.fileno()

    def accept(self):
        self.receiver.recv(1)
        return self.pending.pop(0), None

    def close(self):
        self.sender.close()
        self.receiver.close()
        for conn in self.pending:
            conn.close()


class Native(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(bridge, "RUNTIME", self.root))
        self.enterContext(patch.object(bridge, "PRESSURE", self.root / "pressure"))
        self.enterContext(patch.object(bridge, "DEVFREQ", self.root / "devfreq"))
        # CI may run as a different uid. Exercise the real guards separately.
        if os.getuid() != 1000 or os.geteuid() != 1000:
            self.enterContext(patch.object(bridge, "endpoint", side_effect=lambda p: str(self.root / (p + ".sock"))))
        try:
            socket.socket(socket.AF_UNIX).close()
        except PermissionError:
            self.enterContext(patch.object(bridge, "socket", LocalPairs()))
        read, self.write = os.pipe()
        reply, output = os.pipe()
        self.input = self.enterContext(os.fdopen(read, "rb", buffering=0))
        self.enterContext(native_stdin(self.input))
        self.output = self.enterContext(os.fdopen(output, "wb", buffering=0))
        self.reply = self.enterContext(os.fdopen(reply, "rb"))
        native = SimpleNamespace(stdin=self.input, stdout=SimpleNamespace(buffer=self.output))
        self.enterContext(patch.object(bridge, "sys", native))
        self.errors = []
        self.handoffs = []
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.thread.start()
        self.addCleanup(self.finish)

    def worker(self):
        try:
            def handoff(provider, *, remote_setup=False):
                self.handoffs.append((provider, "setup") if remote_setup else provider)
            bridge.serve(handoff)
        except EOFError:
            pass
        except Exception as exc:
            self.errors.append(exc)

    def finish(self):
        if self.write is not None:
            os.close(self.write)
            self.write = None
        self.thread.join(2)
        self.assertFalse(self.thread.is_alive())
        self.assertFalse(self.errors)
        self.assertFalse(list(self.root.iterdir()))

    def start(self, provider, *messages):
        self.provider = provider
        raw = frame({"provider":provider}) + b"".join(frame(msg) for msg in messages)
        os.write(self.write, raw[:2])
        os.write(self.write, raw[2:])
        path = Path(bridge.endpoint(provider))
        deadline = time.monotonic() + 2
        while self.thread.is_alive() and time.monotonic() < deadline:
            if path.exists() and self.listing().get("ok"):
                break
            time.sleep(.005)
        else:
            self.fail(f"Native host did not become ready: {self.errors!r}")
        self.assertTrue(path.exists())
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def listing(self):
        return bridge.contact(self.provider, {"action":"list"})

    def message(self):
        self.assertTrue(select.select([self.reply], [], [], 1)[0])
        size, = struct.unpack("=I", self.reply.read(4))
        self.assertTrue(0 < size <= bridge.MAX)
        return json.loads(self.reply.read(size))

    def test_pad_handoff_requires_live_game_and_never_relocks_during_play(self):
        self.start("luna", {"game":LUNA})
        live = {"video":[60,0], "playing":LUNA, "padReady":True}
        def exchange(**msg):
            os.write(self.write, frame(msg))
            self.assertNotIn("padReady", self.listing())
        for wrong in ({"playing":XBOX}, {"video":[0,0]}, {"playing":""}, {"padReady":1},
                      {"padReady":False}):
            exchange(**{**live, **wrong})
        self.assertEqual(self.handoffs, [])
        exchange(**live)
        self.assertEqual(self.handoffs, ["luna"])
        exchange(video=[0,0])
        exchange(**live)
        exchange(game=LUNA)
        exchange(**live)
        self.assertEqual(self.handoffs, ["luna"])
        other = LUNA.replace("forest","another")
        exchange(game=other)
        exchange(**live)
        self.assertEqual(self.handoffs, ["luna"])
        exchange(**{**live, "playing":other})
        self.assertEqual(self.handoffs, ["luna","luna"])

    def test_direct_xbox_player_after_login_never_creates_a_history_item(self):
        self.start("xbox")
        for changes in ({"video":[0,0]}, {"directReady":1}, {"url":"private"}, {}, {}):
            msg = {"video":[60,0], "directReady":True, **changes}
            os.write(self.write, frame(msg))
            self.assertEqual(self.listing()["games"], [])
            self.assertEqual(self.handoffs, [] if changes else ["xbox"])

    def test_remote_play_changes_mode_only_and_does_not_relock(self):
        self.start("xbox", {"game":XBOX})
        original=self.listing()
        def exchange(**msg):
            os.write(self.write, frame(msg))
            self.assertEqual(self.listing(), original)
        for msg in ({"remote":"setup","url":"private"}, {"remote":True},
                    {"remote":"playing","id":9}, {"remote":"play"}):
            exchange(**msg)
        self.assertEqual(self.handoffs, [])
        exchange(remote="setup")
        self.assertEqual(self.handoffs, [("xbox","setup")])
        for _ in range(3):
            exchange(remote="playing")
        self.assertEqual(self.handoffs, [("xbox","setup"), "xbox"])
        exchange(remote="setup")
        exchange(remote="playing")
        self.assertEqual(self.handoffs, [("xbox","setup"), "xbox"] * 2)

    def test_remote_play_ignores_luna(self):
        self.start("luna")
        for mode in ("setup", "playing"):
            os.write(self.write, frame({"remote":mode}))
            self.assertEqual(self.listing(), {"ok":True, "games":[]})
        self.assertEqual(self.handoffs, [])

    def test_roundtrip_confirmation_and_isolation(self):
        self.start("luna", {"game":LUNA}, {"game":XBOX})
        self.assertEqual(self.listing()["games"], [bridge.title("luna", LUNA)])
        self.assertFalse(bridge.contact("xbox", {"action":"list"}))
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(bridge.contact, "luna", {"open":LUNA})
            self.assertEqual(self.message(), {"seq":1, "url":LUNA})
            self.assertFalse(bridge.contact("luna", {"open":""}))
            os.write(self.write, frame({"seq":42, "ok":False}) + frame({"seq":True,"ok":False})
                     + frame({"seq":1, "ok":True}))
            self.assertEqual(result.result(timeout=2), {"ok":True})
            result = pool.submit(bridge.contact, "luna", {"open":""})
            self.assertEqual(self.message(), {"seq":2, "url":""})
            os.write(self.write, frame({"seq":2, "ok":False}))
            self.assertEqual(result.result(timeout=2), {"ok":False})

    def test_private_recents_bounded_deduplicated_and_cleared(self):
        self.start("xbox", {"game":XBOX + "?access_token=secret"}, {"game":LUNA})
        addresses = [XBOX.replace("star-race", f"game-{n}") for n in range(26)]
        for address in addresses + [addresses[4]]:
            os.write(self.write, frame({"game":address}))
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            games = self.listing()["games"]
            if len(games)==24 and games[0]["url"] == addresses[4]:
                break
        self.assertEqual(len(games), 24)
        self.assertEqual(len({game["id"] for game in games}), 24)
        self.assertEqual([game["url"] for game in games[:2]], [addresses[4], addresses[-1]])
        public = bridge.request({"action":"stream-library"})
        self.assertEqual(len(public["games"]), 24)
        self.assertTrue(all(set(item) == {"id","name","provider"} for item in public["games"]))
        self.assertNotIn("https:", json.dumps(public))
        self.assertNotIn("secret", json.dumps(public))
        self.assertFalse(bridge.request({"action":"stream-clear", "provider":"xbox"})["ok"])
        self.assertTrue(bridge.request({"action":"stream-clear"})["ok"])
        self.assertFalse(self.listing()["games"])
        os.write(self.write, frame({"game":XBOX}))
        self.assertEqual(self.listing()["games"], [bridge.title("xbox", XBOX)])
        os.write(self.write, frame({"clear":True}))
        self.assertFalse(self.listing()["games"])

    def test_video_only_accepts_bounded_integers_and_clears(self):
        self.start("luna", {"video":[60,2]})
        self.assertEqual(self.listing()["video"], [60,2])
        for value in (None, {}, [], [0], [60,0,1], [True,False], [59.9,1], [-1,0],
                      [241,1], [60,-1], [60,101], ["fps","percent"]):
            os.write(self.write, frame({"video":value}))
            self.assertEqual(self.listing()["video"], [60,2])
        for pair in ([240,100], [0,0]):
            os.write(self.write, frame({"video":pair}))
            self.assertEqual(bridge.request({"action":"stream-library"})["video"], {"luna":pair})
        self.assertTrue(bridge.request({"action":"stream-clear"})["ok"])
        self.assertNotIn("video", self.listing())

    def test_confirmed_start_is_host_timed_and_survives_pause_and_previews(self):
        self.start("luna", {"game":LUNA, "played":123})
        for msg in ({"video":[60,0]}, {"playing":LUNA}, {"playing":XBOX,"video":[60,0]},
                    {"playing":LUNA,"video":[0,0]}, {"playing":LUNA+"?token=private","video":[60,0]}):
            os.write(self.write, frame(msg))
            self.assertNotIn("played", bridge.inventory()[0])
        first = time.time_ns()//1_000_000
        os.write(self.write, frame({"playing":LUNA,"video":[60,0],"played":1}))
        stamp = bridge.inventory()[0]["played"]
        self.assertLessEqual(first, stamp)
        self.assertLessEqual(stamp, time.time_ns()//1_000_000)
        for msg in ({"video":[0,0]}, {"playing":LUNA,"video":[58,2]}):
            os.write(self.write, frame(msg))
            self.assertEqual(bridge.inventory()[0]["played"], stamp)
        web = "https://luna.amazon.de/game/second"
        os.write(self.write, frame({"game":web}))
        rows = bridge.inventory()
        self.assertEqual([r["url"] for r in rows], [LUNA,web])
        self.assertNotIn("played", rows[1])
        os.write(self.write, frame({"playing":web,"video":[30,1]}))
        self.assertEqual(bridge.inventory()[0]["url"], web)
        self.assertNotIn("url",bridge.request({"action":"stream-library"})["games"][0])
        items = self.listing()["games"]
        for n in range(30):
            items = bridge.visit(items,bridge.title("luna",web+str(n)))
        self.assertEqual(len(items),24)
        self.assertIn(web,[g["url"] for g in items])

    def test_playing_requires_fresh_video_for_the_current_page(self):
        self.start("luna", {"game":LUNA})
        ident = bridge.title("luna", LUNA)["id"]
        other = "https://luna.amazon.de/game/second"
        def snapshot(msg=None):
            if msg is not None:
                os.write(self.write, frame(msg))
            result = bridge.request({"action":"stream-library"})
            self.assertNotIn("https:", json.dumps(result))
            return result["playing"]

        live = {"video":[59,1],"playing":LUNA}
        self.assertEqual(snapshot(), {})
        for stop in ({"video":[60,0]}, {"playing":LUNA,"video":[0,0]}, {"playing":LUNA},
                     {"playing":XBOX,"video":[60,1]}, {"playing":other,"video":[60,1]},
                     {"playing":LUNA+"?token=private","video":[60,1]}, {"video":[True,0]}):
            self.assertEqual(snapshot(live), {"luna":ident})
            self.assertEqual(snapshot(stop), {})
        self.assertEqual(snapshot(live), {"luna":ident})
        self.assertEqual(snapshot({"lunaHint":True}), {"luna":ident})
        self.assertEqual(snapshot({"game":other}), {})
        self.assertEqual(snapshot(live), {})
        self.assertEqual(snapshot({"playing":other,"video":[60,0]}),
                         {"luna":bridge.title("luna",other)["id"]})
        self.assertEqual(snapshot({"clear":True}), {})

    def test_playing_expires_when_telemetry_stops_and_never_uses_history(self):
        self.start("xbox", {"game":XBOX})
        live = frame({"video":[60,0],"playing":XBOX})
        now = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        with patch.object(bridge,"time",now):
            os.write(self.write,live)
            first = self.listing()
            self.assertEqual(first["playing"],bridge.title("xbox",XBOX)["id"])
            now.monotonic.return_value += bridge.LIVE_SECONDS-1
            os.write(self.write,live)
            self.assertEqual(self.listing()["playing"],first["playing"])
            now.monotonic.return_value += 2
            self.assertEqual(self.listing()["playing"],first["playing"])
            now.monotonic.return_value += bridge.LIVE_SECONDS
            self.assertNotIn("playing",self.listing())
            self.assertEqual(self.listing()["games"], first["games"])
            os.write(self.write,live)
            self.assertEqual(self.listing()["playing"],first["playing"])
            self.assertTrue(bridge.request({"action":"stream-clear"})["ok"])
            self.assertNotIn("playing",self.listing())

    def test_health_requires_playback_and_expires_independently_on_home(self):
        self.start("luna", {"game":LUNA})
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        def snapshot(**data):
            if data:
                os.write(self.write, frame(data))
            return bridge.request({"action":"stream-library"})

        with patch.object(bridge,"time",clock):
            for fields in ({}, {"video":[60,1]}, {"playing":LUNA},
                           {"playing":XBOX,"video":[60,1]}, {"playing":LUNA,"video":[0,0]}):
                self.assertNotIn("networkHealth",snapshot(**fields, networkHealth=HEALTH))
            live = dict(playing=LUNA, video=[60,1])
            for bad in (None, {}, [1,2], [True,*HEALTH[1:]], [1.1,*HEALTH[1:]], [*HEALTH,"private"]):
                self.assertNotIn("networkHealth",snapshot(**live, networkHealth=bad))
            result = snapshot(**live, networkHealth=HEALTH, at=10**14, origin="private")
            self.assertEqual(result["networkHealth"], {"luna":HEALTH})
            self.assertEqual(result["video"], {"luna":[60,1]})
            self.assertNotIn("private",json.dumps(result))
            clock.monotonic.return_value = 159.99
            result = snapshot()
            self.assertEqual(result["playing"], {})
            self.assertEqual(result["networkHealth"], {"luna":HEALTH})
            clock.monotonic.return_value = 160
            self.assertNotIn("networkHealth",snapshot(**live))  # New video alone cannot renew it.
            self.assertNotIn("networkHealth",self.listing())
            self.assertIn("networkHealth",snapshot(**live, networkHealth=HEALTH))
            self.assertNotIn("networkHealth",snapshot(game=LUNA.replace("forest","another")))
            self.assertNotIn("networkHealth",snapshot(**live, networkHealth=HEALTH))
            snapshot(game=LUNA)
            self.assertIn("networkHealth",snapshot(**live, networkHealth=HEALTH))
            self.assertNotIn("networkHealth",snapshot(clear=True))

    def test_decoder_is_optional_and_bound_to_the_same_live_health_sample(self):
        self.start("xbox", {"game":XBOX})
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        def snapshot(**data):
            if data:
                os.write(self.write, frame(data))
            return bridge.request({"action":"stream-library"}).get("decoder")

        with patch.object(bridge,"time",clock):
            live = dict(playing=XBOX, video=[60,1], networkHealth=HEALTH)
            self.assertIsNone(snapshot(video=[60,1],networkHealth=HEALTH,decoder=[1,2]))
            self.assertIsNone(snapshot(playing=XBOX,video=[60,1],decoder=[1,2]))
            for value in ([1,2],[0,1],[2,1],[10,0],[9,2]):
                self.assertEqual(snapshot(**live,decoder=value),{"xbox":value})
            self.assertIsNone(snapshot(**live))  # No stale hint after a decoder change.
            for bad in (None, {}, [1], [1,2,3], [0,0], [1,-1], [11,1], [2,3], [-1,0],
                        [True,1], [0,False], ["private",1], [1,1.0], [0,{}]):
                self.assertIsNone(snapshot(**live,decoder=bad))
            self.assertEqual(snapshot(**live,decoder=[1,2]),{"xbox":[1,2]})
            clock.monotonic.return_value = 159.9
            self.assertEqual(snapshot(),{"xbox":[1,2]})
            clock.monotonic.return_value = 160
            self.assertIsNone(snapshot())
            self.assertEqual(snapshot(**live,decoder=[1,2]),{"xbox":[1,2]})
            self.assertIsNone(snapshot(clear=True))

    def test_intel_video_requires_live_kernel_delta_never_page_input(self):
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        with patch.object(bridge,"time",clock), patch("boost.pi5",return_value=False), \
                patch.object(bridge.os,"uname",return_value=SimpleNamespace(machine="x86_64")), \
                patch("hardware.intel_render",return_value=Path("/dev/dri/renderD128")), \
                patch.object(bridge.IntelVideo,"counters",side_effect=[{7:n} for n in (10,20,20,30,40)]) as read:
            self.start("luna", {"game":LUNA})
            def sample(live=True):
                msg = dict(playing=LUNA if live else "", video=[60,0], intelVideo=True)
                os.write(self.write, frame(msg))
                result = bridge.request({"action":"stream-library"})
                clock.monotonic.return_value += 4
                return result.get("intelVideo")
            self.assertIsNone(sample(False))
            read.assert_not_called()
            self.assertIsNone(sample())
            self.assertEqual(sample(), {"luna":True})
            self.assertIsNone(sample())  # Stable counter, despite a page claim.
            self.assertIsNone(sample(False))
            self.assertIsNone(sample())  # New baseline after trailer.
            self.assertEqual(sample(), {"luna":True})
            clock.monotonic.return_value += 60
            self.assertNotIn("intelVideo",self.listing())

    def test_playback_is_limited_to_the_current_game_and_expires(self):
        self.start("luna", {"game":LUNA})
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        def snapshot(**data):
            if data:
                os.write(self.write, frame(data))
            return bridge.request({"action":"stream-library"}).get("playback")

        with patch.object(bridge,"time",clock):
            self.assertIsNone(snapshot(video=[59,2],playback=[60,0]))
            self.assertIsNone(snapshot(playing=XBOX,video=[59,2]))
            self.assertEqual(snapshot(playing=LUNA,video=[53,11],playback=[60,0]),{"luna":[53,11]})
            clock.monotonic.return_value = 150
            self.assertEqual(snapshot(video=[30,0]),{"luna":[53,11]})  # A trailer cannot replace it.
            clock.monotonic.return_value = 160
            self.assertIsNone(snapshot())
            self.assertEqual(snapshot(playing=LUNA,video=[60,0]),{"luna":[60,0]})
            self.assertIsNone(snapshot(game=LUNA.replace("forest","another")))

    def test_estimated_display_delay_is_separate_from_rtt_and_expires(self):
        self.start("luna", {"game":LUNA})
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        def snapshot(**data):
            if data:
                os.write(self.write, frame(data))
            return bridge.request({"action":"stream-library"})

        with patch.object(bridge,"time",clock):
            live = dict(playing=LUNA, video=[60,1])
            for bad in (None, {}, [1], True, -1, 4001, 1.5, "12"):
                self.assertNotIn("displayDelay",snapshot(**live,displayDelay=bad))
            self.assertNotIn("displayDelay",snapshot(video=[60,0],displayDelay=17))
            self.assertNotIn("displayDelay",snapshot(playing=XBOX,video=[60,0],displayDelay=17))
            self.assertEqual(snapshot(**live,displayDelay=0)["displayDelay"],{"luna":0})
            self.assertEqual(snapshot(**live,displayDelay=4000)["displayDelay"],{"luna":4000})
            clock.monotonic.return_value = 150
            self.assertEqual(snapshot(**live,networkHealth=HEALTH)["displayDelay"],{"luna":4000})
            clock.monotonic.return_value = 160
            self.assertNotIn("displayDelay",snapshot())
            self.assertIn("networkHealth",snapshot())
            snapshot(**live,displayDelay=12)
            clock.monotonic.return_value = 210
            self.assertNotIn("networkHealth",snapshot())
            self.assertEqual(snapshot()["displayDelay"],{"luna":12})
            self.assertNotIn("displayDelay",snapshot(game=LUNA.replace("forest","another")))
            snapshot(game=LUNA)
            self.assertIn("displayDelay",snapshot(**live,displayDelay=9))
            self.assertNotIn("displayDelay",snapshot(clear=True))

    def test_xbox_health_cleared_with_history(self):
        self.start("xbox", {"game":XBOX})
        for value in (HEALTH, [*HEALTH, 0], [*HEALTH, 37], [*HEALTH, 4000],
                      [*HEALTH, -1, 1], [*HEALTH, 37, 5], [*HEALTH, -1, 0, 79],
                      [*HEALTH, 12, 4, 110], HEALTH):
            os.write(self.write,frame(dict(playing=XBOX, video=[60,0], networkHealth=value)))
            self.assertEqual(bridge.request({"action":"stream-library"})["networkHealth"], {"xbox":value})
        self.assertTrue(bridge.request({"action":"stream-clear"})["ok"])
        self.assertNotIn("networkHealth",self.listing())

    def test_display_peak_is_bound_to_the_same_live_median(self):
        self.start("luna", {"game":LUNA})
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        def snapshot(**data):
            os.write(self.write, frame({"playing":LUNA,"video":[60,0],**data}))
            return bridge.request({"action":"stream-library"})

        with patch.object(bridge,"time",clock):
            for delay in (None, True, 2.5, "12", -1, 4001):
                self.assertNotIn("displayPeak",snapshot(displayDelay=delay,displayPeak=40))
            for peak in (0,4000):
                self.assertEqual(snapshot(displayDelay=peak,displayPeak=peak)["displayPeak"],{"luna":peak})
            for peak in (None, True, 12.5, "12", 11, 4001):
                snapshot(displayDelay=12,displayPeak=34)
                result=snapshot(displayDelay=12,displayPeak=peak)
                self.assertEqual(result["displayDelay"],{"luna":12})
                self.assertNotIn("displayPeak",result)
            snapshot(displayDelay=20,displayPeak=77)
            self.assertNotIn("displayPeak",snapshot(displayDelay=19))
            snapshot(displayDelay=20,displayPeak=77)
            clock.monotonic.return_value=159
            self.assertEqual(snapshot(displayPeak=25)["displayPeak"],{"luna":77})
            clock.monotonic.return_value=160
            result=snapshot(displayPeak=25)
            self.assertNotIn("displayDelay",result)
            self.assertNotIn("displayPeak",result)
            snapshot(displayDelay=20,displayPeak=77)
            os.write(self.write,frame({"game":LUNA.replace("forest","another")}))
            self.assertNotIn("displayPeak",self.listing())

    def test_core_load_is_local_and_needs_two_fresh_live_samples_on_pi(self):
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        first = [(10, 20)] * 4
        second = [(10, 420), (110, 320), (210, 220), (410, 20)]
        live = dict(video=[60,0], playing=LUNA, coreLoad=[11,11,11,11])
        def snapshot(at, msg=None):
            clock.monotonic.return_value = at
            if msg:
                os.write(self.write, frame(msg))
            return bridge.request({"action":"stream-library"}).get("coreLoad")

        with patch("boost.pi5",return_value=True), patch.object(bridge,"time",clock), \
                patch.object(bridge,"core_ticks",side_effect=[first,second,first,second,first,second,None]) as ticks:
            self.start("luna", {"game":LUNA})
            self.assertIsNone(snapshot(90,dict(video=[60,0])))  # Trailer
            self.assertIsNone(snapshot(95,{**live,"playing":XBOX}))
            self.assertIsNone(snapshot(100,live))
            self.assertIsNone(snapshot(101,live))
            self.assertEqual(ticks.call_count,1)
            self.assertEqual(snapshot(104,live), {"luna":[0,25,50,100]})
            self.assertEqual(snapshot(163), {"luna":[0,25,50,100]})
            self.assertIsNone(snapshot(164))
            self.assertIsNone(snapshot(170,live))
            self.assertEqual(snapshot(174,live), {"luna":[0,25,50,100]})
            other = LUNA.replace("forest","another")
            self.assertIsNone(snapshot(175,dict(game=other)))
            self.assertIsNone(snapshot(178,{**live,"playing":other}))
            snapshot(179,dict(video=[30,1]))
            self.assertIsNone(snapshot(182,{**live,"playing":other}))
            self.assertIsNone(snapshot(186,{**live,"playing":other}))
            self.assertEqual(ticks.call_count,7)

    def test_local_resources_need_fresh_play_but_not_proc_stat(self):
        clock = SimpleNamespace(monotonic=Mock(return_value=100), time_ns=time.time_ns)
        live = dict(video=[60,0], playing=XBOX, resourceLoad=[1,2,3,4,5])
        def sample(at, msg=None):
            clock.monotonic.return_value = at
            if msg:
                os.write(self.write, frame(msg))
            result = bridge.request({"action":"stream-library"})
            self.assertNotIn("coreLoad",result)
            return result.get("resourceLoad")

        with patch("boost.pi5",return_value=True), patch.object(bridge,"time",clock), \
                patch.object(bridge,"core_ticks",return_value=None), \
                patch.object(bridge,"pressure_us",return_value=None) as pressure, \
                patch.object(bridge,"v3d_clocks",return_value=[-1,-1]) as clocks:
            self.start("xbox", {"game":XBOX})
            self.assertIsNone(sample(90,dict(video=[60,0])))
            pressure.assert_not_called()
            counts = dict(cpu=100,memory=0,io=700)
            pressure.side_effect = counts.get
            self.assertIsNone(sample(100,live))
            self.assertIsNone(sample(101,live))
            self.assertEqual(pressure.call_count,3)
            clocks.assert_not_called()
            counts.update(cpu=1_000_100,io=4_000_700)
            expected = {"xbox":[25,0,100,-1,-1]}
            self.assertEqual(sample(104,live),expected)
            self.assertEqual(sample(163),expected)
            self.assertIsNone(sample(164))
            self.assertIsNone(sample(165,live))
            counts.clear()
            clocks.return_value = [850,1000]
            self.assertEqual(sample(169,live),{"xbox":[-1,-1,-1,850,1000]})
            clocks.return_value = [-1,-1]
            self.assertIsNone(sample(173,live))  # Nothing known, including previous clock.
            counts.update(cpu=0)
            self.assertIsNone(sample(177,live))
            self.assertEqual(sample(181,live),{"xbox":[0,-1,-1,-1,-1]})
            other=XBOX.replace("star","other")
            self.assertIsNone(sample(182,dict(game=other)))
            self.assertIsNone(sample(185,{**live,"playing":other}))

    def test_no_cpu_sampling_or_browser_cpu_metrics_on_pc(self):
        with patch("boost.pi5",return_value=False), patch.object(bridge,"core_ticks") as ticks, \
                patch.object(bridge,"pressure_us") as pressure:
            self.start("xbox", {"game":XBOX})
            os.write(self.write,frame(dict(video=[60,0],playing=XBOX,coreLoad=[1,2,3,4],resourceLoad=[1]*5)))
            result=self.listing()
            self.assertNotIn("coreLoad",result)
            self.assertNotIn("resourceLoad",result)
            ticks.assert_not_called()
            pressure.assert_not_called()

    def test_invalid_messages_never_reach_provider(self):
        self.start("luna")
        for value in (None, 0, False, [], {"x":"y"}, XBOX, LUNA+"?", LUNA+"#account", LUNA+"/..",
                      "https://example.invalid/game/demo", "https://luna.amazon.de/remoteplay",
                      "https://luna.amazon.de@other.invalid/game/demo", "http://luna.amazon.de/game/demo"):
            self.assertFalse(bridge.contact("luna", {"open":value}))
        self.assertFalse(bridge.contact("luna", {"open":LUNA,"admin":True}))
        self.assertFalse(select.select([self.reply], [], [], 0)[0])
        self.assertEqual(self.listing()["games"], [])

    def test_native_disconnect_cancels_pending_and_removes_endpoint(self):
        self.start("xbox")
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(bridge.contact, "xbox", {"open":XBOX})
            self.assertEqual(self.message(), {"seq":1, "url":XBOX})
            self.finish()
            self.assertEqual(result.result(timeout=2), {})


class IntelVideoTests(unittest.TestCase):
    def setUp(self):
        import cloud_boost
        import stream_session
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.proc = root
        self.node = Path("/dev/dri/renderD128")
        self.enterContext(patch.multiple(cloud_boost, PROC=root, PROFILES=root, USER=os.getuid()))
        self.enterContext(patch.multiple(stream_session, PROC=root, PROFILES=root))
        self.enterContext(patch.object(os,"getppid",return_value=71))
        self.sid = self.enterContext(patch.object(os,"getsid",return_value=71))
        self.enterContext(patch.object(os,"getpgid",return_value=71))
        def chrome(pid, children, *flags):
            folder = root / str(pid)
            thread = folder / "task" / str(pid)
            thread.mkdir(parents=True)
            (thread / "children").write_text(children)
            (folder / "exe").symlink_to(cloud_boost.BROWSER)
            args = [cloud_boost.BROWSER, "--user-data-dir=" + str(root / "zocko-luna"), *flags]
            (folder / "cmdline").write_bytes(("\0".join(args)+"\0").encode())
            return folder
        self.owner = chrome(71, "72 73 ", "--class=ZockoStream", "--ozone-platform=x11", "--", "https://luna.amazon.de/")
        chrome(72, "74 ", "--type=zygote")
        chrome(73, "", "--type=renderer")
        self.gpu = chrome(74, "", "--type=gpu-process")
        (self.gpu / "fd").mkdir()
        (self.gpu / "fdinfo").mkdir()
        self.meter = bridge.IntelVideo("luna", self.node)

    def counter(self, value, fd=7, client=1, driver="i915", key="video", unit="ns", node=None):
        file = self.gpu / "fd" / str(fd)
        file.unlink(missing_ok=True)
        file.symlink_to(node or self.node)
        (self.gpu / "fdinfo" / str(fd)).write_text(
            f"drm-driver:\t{driver}\ndrm-client-id: {client}\ndrm-engine-{key}:\t{value} {unit}\n")

    def test_bound_browser_session_and_gpu_only(self):
        self.counter(50)
        self.assertEqual(self.meter.counters(),{b"1":50})
        with patch.object(bridge,"_chrome_children",side_effect=AssertionError("use cached GPU")):
            self.assertEqual(self.meter.counters(),{b"1":50})
        self.assertFalse(bridge.IntelVideo("xbox",self.node).counters())
        self.sid.side_effect = lambda pid: 72 if pid==74 else 71
        self.assertFalse(self.meter.counters())
        self.sid.side_effect = None
        for folder,a,b in ((self.owner,b"ZockoStream",b"ZockoConsole"), (self.gpu,b"gpu-process",b"renderer"),
                           (self.gpu,b"zocko-luna",b"zocko-xbox")):
            cmd = folder / "cmdline"
            correct = cmd.read_bytes()
            cmd.write_bytes(correct.replace(a,b))
            self.assertFalse(self.meter.counters())
            cmd.write_bytes(correct)
        (self.gpu / "exe").unlink()
        (self.gpu / "exe").symlink_to("/usr/bin/unrelated")
        self.assertFalse(self.meter.counters())

    def test_only_matching_render_node_and_fresh_video_counters(self):
        self.counter(10)
        self.counter(5,8)  # Duplicated descriptor.
        self.counter(500,9,driver="amdgpu")
        self.counter(500,10,key="video-enhance")
        self.counter(500,11,key="render")
        self.counter(500,12,unit="ms")
        self.counter(500,13,node="/dev/dri/renderD129")
        self.assertEqual(self.meter.counters(),{b"1":10})
        self.assertFalse(self.meter.active(100,"game"))
        self.counter(20)
        self.assertFalse(self.meter.active(101,"game"))
        self.assertTrue(self.meter.active(104,"game"))
        self.counter(40,client=2)
        self.assertFalse(self.meter.active(108,"game"))
        self.counter(50,client=2)
        self.assertFalse(self.meter.active(112,"other"))
        self.counter(60,client=2)
        self.assertFalse(self.meter.active(130,"other"))
        self.counter(58,client=2)
        self.assertFalse(self.meter.active(134,"other"))
        self.counter(60,client=2)
        self.assertFalse(self.meter.active(138,"other"))
        with patch.object(bridge,"_i915_clients",side_effect=PermissionError) as read:
            self.assertFalse(self.meter.active(142,"other"))
            self.assertFalse(self.meter.active(146,"other"))
            read.assert_called_once()


class Validation(unittest.TestCase):
    def test_pressure_uses_only_some_totals_in_microseconds(self):
        with tempfile.TemporaryDirectory() as root, patch.object(bridge,"PRESSURE",Path(root)), \
                patch.object(bridge,"DEVFREQ",Path(root)/"absent"):
            self.assertIsNone(bridge.pressure_us("cpu"))
            field=Path(root)/"cpu"
            field.write_text("some avg10=9.00 avg60=2.00 avg300=0.10 total=42\nfull total=500\n")
            self.assertEqual(bridge.pressure_us("cpu"),42)
            for invalid in ("", "full total=0", "some total=-10", "some total=1.5",
                            "some total=1 total=2", f"some total={1<<64}"):
                field.write_text(invalid)
                self.assertIsNone(bridge.pressure_us("cpu"))
            self.assertEqual(bridge.resource_load([1,100,0],[0,2_000_100,3_000_001],3),[-1,67,-1,-1,-1])

    def test_v3d_only_unambiguous_driver_in_hz(self):
        with tempfile.TemporaryDirectory() as root, patch.object(bridge,"DEVFREQ",Path(root)):
            node=Path(root)/"1002000000.gpu"
            (node/"device").mkdir(parents=True)
            (node/"cur_freq").write_text("799999999\n")
            self.assertEqual(bridge.v3d_clocks(),[-1,-1])
            (node/"device/driver").symlink_to("/sys/bus/platform/drivers/v3d")
            self.assertEqual(bridge.v3d_clocks(),[800,-1])
            (node/"max_freq").write_text("960000000\n")
            for bad in ("0", "850", "10000000001", "-800000000", "unknown"):
                (node/"cur_freq").write_text(bad)
                self.assertEqual(bridge.v3d_clocks(),[-1,960])
            other=Path(root)/"fec00000.v3d"
            other.mkdir()
            (other/"cur_freq").write_text("500000000")
            self.assertEqual(bridge.v3d_clocks(),[-1,-1])
            (node/"device/driver").unlink()
            self.assertEqual(bridge.v3d_clocks(),[500,-1])

    def test_resource_values_revalidated_on_socket(self):
        current=bridge.title("luna",LUNA)
        reading=dict(at=99, game=current["id"], values=[-1,0,100,1,10000])
        live=dict(ok=True, video=[60,0], games=[current], resourceLoad=reading)
        with patch.object(bridge,"contact",side_effect=lambda p,q: live if p=="luna" else {}), \
             patch.object(bridge.time,"monotonic",return_value=100):
            self.assertEqual(bridge.request({"action":"stream-library"})["resourceLoad"],{"luna":reading["values"]})
            for bad in (None, [-1]*5, [1]*6, [1]*4, [101,0,0,1,1], [-2,0,0,1,1], [1,2,3,0,900],
                        [1,2,3,900,10001], [True,2,3,4,5], [1,2,3,4.0,5]):
                with patch.dict(reading,{"values":bad}):
                    self.assertNotIn("resourceLoad",bridge.request({"action":"stream-library"}))

    def test_core_counters_use_four_ordered_cores_without_double_counting(self):
        with tempfile.TemporaryDirectory() as root, patch.object(bridge, "CPU_STAT", Path(root)/"stat"):
            self.assertIsNone(bridge.core_ticks())
            rows = "cpu 0 0 0 0 0 0 0 0\n" + "".join(
                f"cpu{i} {i} 1 2 3 4 5 6 7 11 12\n" for i in range(4))
            bridge.CPU_STAT.write_text(rows)
            self.assertEqual(bridge.core_ticks(), [(i+21,7) for i in range(4)])
            for bad in ("", "cpu2 1", "cpu3 -1", "cpu3 NaN"):
                bridge.CPU_STAT.write_text(rows.split("cpu3")[0]+bad+" 1 2 3 4 5 6 7\n")
                self.assertIsNone(bridge.core_ticks())
        for invalid in [(0,2), (2,0), (1,1)]:
            self.assertIsNone(bridge.core_load([(1,1)]*4,[invalid]*4))

    def test_core_load_is_revalidated_from_socket(self):
        current=bridge.title("xbox",XBOX)
        reading=dict(at=99, game=current["id"], values=[0,10,26,100])
        live=dict(ok=True, video=[60,0], games=[current], coreLoad=reading)
        with patch.object(bridge,"contact",side_effect=lambda p,q: live if p=="xbox" else {}), \
             patch.object(bridge.time,"monotonic",return_value=100):
            self.assertEqual(bridge.request({"action":"stream-library"})["coreLoad"], {"xbox":reading["values"]})
            for change in ({"game":"other"}, {"at":40}, {"at":101}, {"values":[1,2,3]},
                           {"values":[True,2,3,4]}, {"values":[1.1,2,3,4]}, {"values":[101,0,0,0]}):
                with patch.dict(reading,change):
                    self.assertNotIn("coreLoad",bridge.request({"action":"stream-library"}))

    def test_health_ranges_reject_floats_booleans_and_invalid_dimensions(self):
        lower = [0,0,0,1,1,0,-1,0,0]
        upper = [4000,1000,2000,8192,8192,240,4000,5,10000]
        self.assertTrue(bridge.valid_health(lower))
        self.assertTrue(bridge.valid_health(upper))
        self.assertTrue(bridge.valid_health(upper[:-1]))
        self.assertTrue(bridge.valid_health(upper[:-2]))
        self.assertTrue(bridge.valid_health(upper[:-3]))
        self.assertFalse(bridge.valid_health(lower[:-1]))
        self.assertFalse(bridge.valid_health(lower[:-2]))
        self.assertFalse(bridge.valid_health(upper+[0]))
        for codec in range(1,6):
            self.assertTrue(bridge.valid_health([*HEALTH,-1,codec]))
            self.assertTrue(bridge.valid_health([*HEALTH,0,codec]))
        for i in range(9):
            for bad in (lower[i]-1, upper[i]+1, True, 1.0, "0", None):
                value = [*HEALTH, 37, 2, 99]
                value[i] = bad
                self.assertFalse(bridge.valid_health(value))

    def test_socket_requires_matching_display_measurements(self):
        current=bridge.title("xbox",XBOX)
        delay=dict(at=99.5,game=current["id"],values=12)
        peak=dict(delay,values=20)
        state=dict(ok=True,video=[60,0],games=[current],displayDelay=delay,displayPeak=peak)
        with patch.object(bridge,"contact",side_effect=lambda p,q: state if p=="xbox" else {}), \
             patch.object(bridge.time,"monotonic",return_value=100):
            def read():
                return bridge.request({"action":"stream-library"}).get("displayPeak")
            self.assertEqual(read(),{"xbox":20})
            for row in (delay,peak):
                for bad in ({"at":99.6},{"at":40},{"at":101},{"at":True},{"game":"other"},
                            {"values":True},{"values":4001},{"values":None}):
                    with patch.dict(row,bad):
                        self.assertIsNone(read())
            with patch.dict(delay,{"values":21}):
                self.assertIsNone(read())
            del state["displayDelay"]
            self.assertIsNone(read())

    def test_revalidate_health_time_game_and_video_on_local_socket(self):
        current=bridge.title("luna",LUNA)
        health=dict(at=99.5, game=current["id"], values=HEALTH, secret="private")
        live=dict(ok=True, video=[60,0], games=[current], networkHealth=health)
        with patch.object(bridge,"contact",side_effect=lambda p,q: live if p=="luna" else {}), \
             patch.object(bridge.time,"monotonic",return_value=100):
            result=bridge.request({"action":"stream-library"})
            self.assertEqual(result["networkHealth"], {"luna":HEALTH})
            self.assertNotIn("private",json.dumps(result))
            decoder=dict(health,values=[1,2])
            live["decoder"]=decoder
            self.assertEqual(bridge.request({"action":"stream-library"})["decoder"],{"luna":[1,2]})
            for change in ({"at":99.6},{"game":"other"},{"values":[1,3]},{"values":["private",1]}):
                with patch.dict(decoder,change):
                    self.assertNotIn("decoder",bridge.request({"action":"stream-library"}))
            invalid=({"video":None}, {"video":[0,0]}, {"video":[True,0]}, {"ok":False},
                     {"networkHealth":[]}, {"playing":"other"}, {"games":[]}, {"games":[{"url":XBOX}]})
            for change in invalid:
                with patch.dict(live,change):
                    snapshot=bridge.request({"action":"stream-library"})
                    self.assertNotIn("networkHealth",snapshot)
                    self.assertNotIn("decoder",snapshot)
            for change in ({"game":"other"}, {"at":40}, {"at":101}, {"at":True},
                           {"at":10**450}, {"at":float("nan")}, {"values":["private"]},
                           {"values":[*HEALTH,4001]}, {"values":[*HEALTH,-1,6]},
                           {"values":[*HEALTH,-1,0,10001]}):
                with patch.dict(health,change):
                    self.assertNotIn("networkHealth",bridge.request({"action":"stream-library"}))

    def test_endpoint_requires_private_owned_directory(self):
        runtime = Mock()
        runtime.__truediv__ = lambda _, name: Path("/private") / name
        with (patch.object(bridge, "RUNTIME", runtime),
              patch.multiple(os, getuid=lambda:1000, geteuid=lambda:1000)):
            for mode, uid in ((0o40755,1000), (0o40700,0), (0o120700,1000)):
                runtime.lstat.return_value = SimpleNamespace(st_mode=mode, st_uid=uid)
                self.assertRaises(ValueError, bridge.endpoint, "xbox")
            runtime.lstat.return_value = SimpleNamespace(st_mode=0o40700, st_uid=1000)
            self.assertNotEqual(bridge.endpoint("luna"), bridge.endpoint("xbox"))
            self.assertRaises(ValueError, bridge.endpoint, "../escape")
            with patch.object(os, "geteuid", return_value=0):
                self.assertRaises(ValueError, bridge.endpoint, "luna")

    def test_reject_oversized_invalid_and_truncated_frames(self):
        for raw, error in ((struct.pack("=I",0),ValueError), (struct.pack("=I",bridge.MAX+1),ValueError),
                           (frame([]),ValueError), (frame({"provider":"luna"})[:-1],EOFError)):
            read, write = os.pipe()
            with os.fdopen(read,"rb") as stream, native_stdin(stream):
                os.write(write,raw)
                os.close(write)
                self.assertRaises(error, bridge.receive)

    def test_title_scope_without_private_url_data(self):
        for provider, address in (("xbox",XBOX), ("luna",LUNA)):
            item = bridge.title(provider,address)
            self.assertRegex(item["id"], "^[a-f0-9]{24}$")
            self.assertEqual(item["provider"], provider)
            for value in (None, {}, [], 0, False, address+"?token=abc", address+"#token",
                          address+"\n", address.replace("https:", "http:")):
                self.assertIsNone(bridge.title(provider,value))
        self.assertIsNone(bridge.title("xbox",LUNA))
        self.assertIsNone(bridge.title("luna",XBOX))
        for url in (XBOX.replace("/de-de/", "/"), "https://www.xbox.com/products/9ABCDEF12345/star-race"):
            self.assertEqual(bridge.title("xbox",url)["name"], "Star Race")

    def test_revalidate_backend_data_and_report_failed_clear(self):
        def contact(provider, request):
            if provider != "luna" or request == {"action":"clear"}:
                return {}
            return {"ok":True, "games":[{"url":LUNA, "name":"private", "id":"override"},
                                       {"url":XBOX}, {"url":LUNA + "?key=private"}], "video":[50,-1]}
        with patch.object(bridge, "contact", side_effect=contact):
            self.assertEqual(bridge.inventory(), [bridge.title("luna",LUNA)])
            self.assertEqual(bridge.request({"action":"stream-library"})["video"], {})
            self.assertFalse(bridge.request({"action":"stream-clear"})["ok"])

    def test_playing_never_exposes_untrusted_bridge_values_or_other_games(self):
        other = LUNA.replace("forest-race","other")
        live = {"ok":True,"video":[60,0],"games":[{"url":LUNA},{"url":other}]}
        ident = bridge.title("luna", LUNA)["id"]
        with patch.object(bridge,"contact",side_effect=lambda p,q: live if p=="luna" else {}):
            for value in (LUNA, XBOX, None, {}, ident+"x", bridge.title("luna",other)["id"]):
                live["playing"]=value
                result=bridge.request({"action":"stream-library"})
                self.assertEqual(result["playing"],{})
                self.assertNotIn("https:",json.dumps(result))
            live["playing"]=ident
            for invalid in ({"video":[60,-1]}, {"video":None}, {"video":[0,0]},
                            {"games":[{"url":XBOX,"id":ident}]}, {"ok":False}):
                with patch.dict(live,invalid):
                    self.assertEqual(bridge.request({"action":"stream-library"})["playing"],{})

    def test_bad_future_or_non_integer_start_does_not_influence_order(self):
        stamp = time.time_ns()//1_000_000
        def contact(provider, request):
            if provider!="luna":
                return {"games":[{"url":XBOX,"played":stamp}]}
            values = [True, -1, 123, stamp+100000, "now", stamp-1, stamp-1, stamp]
            return {"games":[{"url":LUNA.replace("forest-race",str(n)),"played":value}
                             for n,value in enumerate(values)]}
        with patch.object(bridge,"contact",side_effect=contact):
            rows = bridge.inventory()
        self.assertEqual([r["name"] for r in rows[:3]], ["7","5","6"])
        self.assertFalse(any("played" in r for r in rows[3:-1]))
        self.assertEqual(rows[-1]["provider"],"xbox")


if __name__ == "__main__":
    unittest.main()
