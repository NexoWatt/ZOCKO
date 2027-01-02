"""Simulated PulseAudio 17 playback devices and Pi DRM status attributes."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

import audio_output as audio


def sink(name, description, card="", available="available"):
    return dict(name=name, description=description, driver="module-alsa-card.c",
                properties={"alsa.card_name": card}, mute=False, active_port="out",
                ports=[dict(name="out", availability=available)],
                volume={"front-left": {"value": 32768}, "front-right": {"value": 32768}})


class AudioPipeTest(unittest.TestCase):
    def test_pactl_gets_eof_and_only_the_tone_gets_pcm(self):
        cmd = (sys.executable, "-c", "import sys; print(sys.stdin.buffer.read().hex() or 'empty')")
        self.assertEqual(audio._run(*cmd), "empty")
        self.assertEqual(audio._run(*cmd, pcm=bytes([0, 255, 17, 0])), "00ff1100")


class AudioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.enterContext(patch.object(audio, "PI", root / "pi5"))
        self.enterContext(patch.object(audio, "DRM", root / "drm"))
        self.enterContext(patch.object(audio, "SOUND", root / "sound"))
        self.enterContext(patch.object(audio, "DEV_SOUND", root / "dev/snd"))
        self.enterContext(patch.object(audio, "ALSA", root / "asound"))
        self.enterContext(patch.object(audio, "PREFERENCE", root / "config/audio-output"))
        self.enterContext(patch.object(audio.os, "getuid", return_value=1000))
        self.enterContext(patch.object(audio.os, "geteuid", return_value=1000))
        self.enterContext(patch.object(audio.time, "sleep"))
        self.run = self.enterContext(patch.object(audio, "_run", return_value=""))
        self.pactl = self.enterContext(patch.object(audio, "_pactl", side_effect=self.pulse))
        self.usb = sink("alsa_output.usb-sony.analog-stereo", "Controller")
        self.tv = sink("alsa_output.platform-107c701400.hdmi.hdmi-stereo", "TV", "vc4-hdmi-0")
        self.sinks = [self.usb, self.tv]
        self.cards = []
        self.default = self.usb["name"]
        self.enterContext(patch.object(audio, "CUE", str(Path(__file__).resolve().parents[1]/"intro/start.wav")))

    def pulse(self, *args):
        if args == ("-f", "json", "list", "sinks"):
            return json.dumps(self.sinks)
        if args == ("-f", "json", "list", "cards"):
            return json.dumps(self.cards)
        if args == ("get-default-sink",):
            return self.default
        if args[0] == "set-default-sink":
            self.assertIn(args[1], [s["name"] for s in self.sinks])
            self.default = args[1]
        elif args[0] == "set-sink-mute":
            self.assertEqual(args[1], self.default)
            self.usb["mute"] = args[2] == "1"
        elif args[0] == "set-sink-volume":
            self.assertEqual(args[1], self.default)
            for channel in self.usb["volume"].values():
                channel["value"] = round(int(args[2].rstrip("%")) * 65536 / 100)
        elif args == ("set-card-profile", "2", "output:hdmi-stereo"):
            self.sinks.append(self.tv)
        elif args[:2] == ("load-module", "module-alsa-sink"):
            self.assertEqual(args[2], "device=hdmi:vc4hdmi1")
            self.assertIn("sink_name=alsa_output.zocko_hdmi1", args)
            self.assertIn("namereg_fail=true", args)
            self.assertIn("rate=48000", args)
            self.sinks.append(sink("alsa_output.zocko_hdmi1", "TV"))
            return "30"
        else:
            self.fail(f"Unexpected PulseAudio operation {args}")
        return ""

    def status(self):
        return audio.request({"action": "audio-status"})

    def connector(self, number, state):
        audio.PI.touch()
        path = audio.DRM / f"card1-HDMI-A-{number + 1}"
        path.mkdir(parents=True, exist_ok=True)
        (path / "status").write_text(state + "\n")

    def alsa(self, index, card_id, playback=True):
        card = audio.ALSA / f"card{index}"
        card.mkdir(parents=True)
        (card / "id").write_text(card_id + "\n")
        if playback:
            (card / "pcm0p").mkdir()

    def test_select_and_remember_without_exposing_hardware_identifiers(self):
        self.connector(0, "connected")
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.tv["name"])
        state = self.status()
        self.assertNotIn("alsa_output", str(state))
        usb, tv = state["outputs"]
        self.assertTrue(tv["hdmi"])
        self.assertIn("HDMI 0", tv["name"])
        self.assertEqual(state["selected"], tv["id"])
        change = audio.request(dict(action="audio-select", id=usb["id"]))
        self.assertTrue(change["ok"])
        self.assertEqual(change["selected"], usb["id"])
        self.assertEqual(audio.PREFERENCE.read_text(), usb["id"])
        self.default = self.tv["name"]
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.usb["name"])

    def test_pc_keeps_active_device_and_muted_state(self):
        self.usb["mute"] = True
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.usb["name"])
        self.assertTrue(self.status()["muted"])
        self.assertFalse(any(c.args[0].startswith("set-") for c in self.pactl.call_args_list))

    def pc_card(self, *, status="available", fail=False):
        prefix = "pci-0000_00_0e.0"
        capture = "+input:analog-stereo"
        analog = "output:analog-stereo" + capture
        hdmi = "output:hdmi-stereo-extra1" + capture
        speaker, tv = "analog-output-speaker", "hdmi-output-1"
        card = dict(name="alsa_card." + prefix, active_profile=analog, owner_module="17",
                    profiles={p:dict(available=True) for p in (analog,hdmi,"output:hdmi-stereo-extra1")},
                    ports={speaker:dict(availability="availability unknown", profiles=[analog]),
                           tv:dict(availability=status, profiles=["output:hdmi-stereo-extra1",hdmi])})
        self.cards = [card]
        def output(profile, port):
            device = "alsa_output." + prefix + "." + profile[7:].split("+")[0]
            row = sink(device, "Interner Ton")
            row.update(owner_module=17, active_port=port,
                       ports=[dict(name=port, availability=card["ports"][port]["availability"])])
            return row
        self.speakers, self.monitor = output(analog,speaker), output(hdmi,tv)
        self.sinks = [self.speakers]
        self.default = self.speakers["name"]
        def pulse(*args):
            if args[0] == "set-card-profile":
                self.assertEqual(args[1], card["name"])
                self.assertIn(args[2], (analog,hdmi))
                card["active_profile"] = args[2]
                self.sinks = [s for s in self.sinks if s.get("owner_module")!=17]
                if args[2] == analog:
                    self.sinks.append(self.speakers)
                elif not fail:
                    self.sinks.append(self.monitor)
                return ""
            return self.pulse(*args)
        self.pactl.side_effect = pulse
        return card

    def test_pc_available_hdmi_activates_from_analog_and_preserves_input(self):
        card = self.pc_card()
        self.assertTrue(audio.startup())
        self.assertEqual(card["active_profile"], "output:hdmi-stereo-extra1+input:analog-stereo")
        self.assertEqual(self.default, self.monitor["name"])
        self.assertFalse(audio.PREFERENCE.exists())
        self.assertTrue(audio.request({"action":"audio-test"})["ok"])
        self.assertIn("--device="+self.monitor["name"], self.run.call_args.args)
        back = next(o for o in self.status()["outputs"] if not o["hdmi"])
        self.assertTrue(audio.request(dict(action="audio-select", id=back["id"]))["ok"])
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.speakers["name"])

    @staticmethod
    def eld(sad=(9, 7, 7)):
        # ELD v2, one stereo PCM descriptor, including a private display name.
        raw = bytes([16, 0, 7, 0, 7, 16]) + bytes(14) + b"Private" + bytes(sad) + bytes(2)
        return "  ; type=BYTES,access=r--v----,values=32\n  : values=" + ",".join(f"0x{v:02x}" for v in raw)

    def ak1(self, pcms=(7,), *, wrong=False):
        card = self.pc_card(status="not available")
        pci = audio.SOUND / "card2/device"
        pci.mkdir(parents=True)
        (pci / "vendor").write_text("0x8086\n")
        (pci / "device").write_text("0x5a98\n")
        (pci / "driver").symlink_to("/drivers/snd_hda_intel")
        self.alsa(2, "PCH")
        audio.DEV_SOUND.mkdir(parents=True)
        for pcm in (3, 7, 8):
            (audio.DEV_SOUND / f"pcmC2D{pcm}p").touch()
            sub = audio.ALSA / f"card2/pcm{pcm}p/sub0"
            sub.mkdir(parents=True)
            (sub / "status").write_text("closed\n")
        self.elds = {pcm: self.eld() for pcm in pcms}
        def commands(*args, timeout, pcm=None):
            if args[0] == "/usr/bin/paplay":
                return ""
            self.assertEqual(args[:4], ("/usr/bin/amixer", "-c", "2", "cget"))
            self.assertLessEqual(timeout, .3)
            self.assertIn(args[4], [f"iface=PCM,name=ELD,device={n}" for n in (3, 7, 8)])
            return self.elds.get(int(args[4][-1]), "")
        self.run.side_effect = commands
        self.loaded = []
        self.suspended = set()
        def pulse(*args):
            if args[0] == "suspend-sink":
                row = next(s for s in self.sinks if s["name"] == args[1])
                pcm = row["properties"]["alsa.device"]
                status = audio.ALSA / f"card2/pcm{pcm}p/sub0/status"
                if args[2] == "1":
                    self.suspended.add(args[1])
                    status.write_text("closed\n")
                else:
                    self.suspended.discard(args[1])
                    status.write_text("state: PREPARED\n")
                return ""
            if args[:2] == ("load-module", "module-alsa-sink"):
                self.assertIn(args[2], [f"device=hdmi:2,{n}" for n in range(3)])
                index = int(args[2][-1])
                self.assertEqual(args[3], f"sink_name=alsa_output.zocko_hdmi_apl_{index}")
                for arg in ("rate=48000", "channels=2", "format=s16le", "namereg_fail=true"):
                    self.assertIn(arg, args)
                self.loaded.append(index)
                tv = sink(args[3].partition("=")[2], "Private")
                tv.update(owner_module=27, driver="module-alsa-sink.c", active_port=None, ports=[],
                          properties={"alsa.card": "2", "alsa.device": str(99 if wrong else (3, 7, 8)[index])})
                for arg in args:
                    if arg.startswith("sink_properties=zocko.hda_peer="):
                        tv["properties"]["zocko.hda_peer"] = arg.split("=")[-1]
                self.sinks.append(tv)
                return "27"
            if args == ("unload-module", "27"):
                self.suspended.difference_update(s["name"] for s in self.sinks if s.get("owner_module") == 27)
                self.sinks = [s for s in self.sinks if s.get("owner_module") != 27]
                return ""
            return self.pulse(*args)
        self.pactl.side_effect = pulse
        return card

    def native_ak1(self, *, pcm="7", wrong=False):
        card = self.ak1(wrong=wrong)
        card["active_profile"] = "output:hdmi-surround-extra1+input:analog-stereo"
        card["ports"]["hdmi-output-1"]["availability"] = "available"
        self.monitor["ports"][0]["availability"] = "available"
        self.monitor["name"] = self.monitor["name"].replace("hdmi-stereo", "hdmi-surround")
        self.monitor["properties"].update({"alsa.card":"2", "alsa.device":pcm})
        self.sinks, self.default = [self.monitor], self.monitor["name"]
        (audio.ALSA / f"card2/pcm{pcm}p/sub0/status").write_text("state: PREPARED\n")
        return card

    def test_visible_hdmi_test_offers_confirmed_stereo_without_forcing_a_switch(self):
        self.native_ak1()
        before = self.default
        result = audio.request(dict(action="audio-test"))
        self.assertTrue(result["ok"])
        self.assertIn("Intel Stereo (48 kHz)", result["message"])
        self.assertEqual(self.default, before)
        self.assertFalse(self.loaded)
        self.assertFalse(self.suspended)
        stereo, = [o for o in result["outputs"] if "Intel Stereo" in o["name"]]
        self.assertTrue(audio.request(dict(action="audio-select", id=stereo["id"]))["ok"])
        again = audio.request(dict(action="audio-test"))
        self.assertTrue(again["ok"])
        self.assertEqual(again["selected"], stereo["id"])
        self.assertNotIn("Wähle „Intel Stereo", again["message"])
        played = [c.args for c in self.run.call_args_list if c.args[0] == "/usr/bin/paplay"]
        self.assertEqual([cmd[1] for cmd in played], ["--device=" + before, "--device=" + self.default])

    def test_ak1_manual_stereo_beside_native_hdmi_releases_same_pcm_and_can_switch_back(self):
        card = self.native_ak1()
        old = card["active_profile"]
        self.assertTrue(audio.startup())
        audio._late_pc_audio()
        before = self.status()
        self.assertFalse(self.loaded)
        self.assertFalse(self.suspended)
        stereo, = [o for o in before["outputs"] if "Intel Stereo" in o["name"]]
        selected = audio.request(dict(action="audio-select", id=stereo["id"]))
        self.assertTrue(selected["ok"], selected)
        self.assertEqual(selected["selected"], stereo["id"])
        self.assertEqual(self.loaded, [1])
        self.assertEqual(self.suspended, {self.monitor["name"]})
        self.assertEqual(card["active_profile"], old)
        self.assertNotIn("alsa.card", str(selected))
        restored = audio.request(dict(action="audio-select", id=before["selected"]))
        self.assertTrue(restored["ok"], restored)
        self.assertEqual(restored["selected"], before["selected"])
        self.assertFalse(self.suspended)
        self.assertEqual(self.sinks, [self.monitor])
        self.assertEqual(card["active_profile"], old)

    def test_ak1_manual_stereo_never_disturbs_a_different_pcm(self):
        self.native_ak1(pcm="3")
        stereo, = [o for o in self.status()["outputs"] if "Intel Stereo" in o["name"]]
        self.assertTrue(audio.request(dict(action="audio-select", id=stereo["id"]))["ok"])
        self.assertEqual(self.loaded, [1])
        self.assertFalse(any(c.args[0]=="suspend-sink" for c in self.pactl.call_args_list))

    def test_ak1_manual_stereo_survives_reboot_with_native_hdmi_without_stealing_audio(self):
        self.native_ak1()
        stereo, = [o for o in self.status()["outputs"] if "Intel Stereo" in o["name"]]
        self.assertTrue(audio.request(dict(action="audio-select", id=stereo["id"]))["ok"])
        self.assertEqual(audio.PREFERENCE.read_text(), stereo["id"])
        # A new Pulse session has no temporary module, only the native sink.
        self.loaded.clear()
        self.suspended.clear()
        for output in (self.usb, dict(self.usb, name="bluez_output.wireless"),
                       dict(self.monitor, mute=True), dict(self.monitor, volume={}),
                       dict(self.monitor, state="RUNNING"),
                       dict(self.speakers, active_port="analog-output-headphones")):
            self.sinks, self.default = [output], output["name"]
            self.pactl.reset_mock()
            self.assertTrue(audio.startup())
            audio._late_pc_audio()
            self.assertEqual(self.default, output["name"])
            self.assertFalse(self.loaded)
            self.assertFalse(any(c.args[0] in ("suspend-sink", "set-default-sink", "set-card-profile")
                                 for c in self.pactl.call_args_list))
        self.sinks, self.default = [self.monitor], self.monitor["name"]
        self.assertTrue(audio.startup())
        self.assertEqual(self.loaded, [1])
        self.assertEqual(self.status()["selected"], stereo["id"])
        self.assertEqual(self.suspended, {self.monitor["name"]})

    def test_ak1_busy_or_inaccessible_same_pcm_does_not_load_module(self):
        self.native_ak1()
        stereo, = [o for o in self.status()["outputs"] if "Intel Stereo" in o["name"]]
        self.monitor["state"] = "RUNNING"
        select = dict(action="audio-select", id=stereo["id"])
        self.assertIn("belegt", audio.request(select)["error"])
        self.assertFalse(self.suspended)
        self.monitor["state"] = "IDLE"
        with patch.object(audio, "_pcm_closed", return_value=False):
            self.assertIn("belegt", audio.request(select)["error"])
        self.assertFalse(self.suspended)
        (audio.DEV_SOUND / "pcmC2D7p").unlink()
        self.assertIn("Zugriff", audio.request(select)["error"])
        self.assertFalse(self.loaded)
        self.assertFalse(self.suspended)
        self.assertFalse(audio.PREFERENCE.exists())

    def test_ak1_failed_manual_stereo_restores_idle_native_output(self):
        self.native_ak1(wrong=True)
        stereo, = [o for o in self.status()["outputs"] if "Intel Stereo" in o["name"]]
        self.assertFalse(audio.request(dict(action="audio-select", id=stereo["id"]))["ok"])
        self.assertEqual(self.default, self.monitor["name"])
        self.assertEqual(self.sinks, [self.monitor])
        self.assertFalse(self.suspended)
        self.assertFalse(audio.PREFERENCE.exists())

    def test_ak1_hdmi_uses_confirmed_pcm_not_card_or_eld_order(self):
        card = self.ak1()
        old = card["active_profile"]
        self.assertTrue(audio.startup())
        self.assertTrue(audio.startup())
        self.assertEqual(self.loaded, [1])
        self.assertEqual(card["active_profile"], old)
        self.assertEqual(self.default, "alsa_output.zocko_hdmi_apl_1")
        status = self.status()
        self.assertNotIn("Private", str(status))
        self.assertNotIn("alsa_output.", str(status))
        self.assertTrue(audio.request({"action":"audio-test"})["ok"])
        played, = [c.args for c in self.run.call_args_list if c.args[0] == "/usr/bin/paplay"]
        self.assertIn("--device=" + self.default, played)
        self.elds.clear()
        self.assertFalse(any(o["hdmi"] for o in self.status()["outputs"]))

    def test_ak1_early_and_late_display_without_pulse_profile(self):
        self.ak1(())
        self.sinks, self.cards, self.default = [sink("auto_null", "Dummy")], [], "auto_null"
        connector = audio.DRM / "card1-HDMI-A-1"
        connector.mkdir(parents=True)
        (connector / "status").write_text("connected\n")
        self.assertFalse(audio.startup())
        before = self.status()
        self.assertIn("Stereo-Ton", before["message"])
        self.assertIn("Neu suchen", before["message"])
        self.elds[3] = self.eld()
        self.assertEqual(len(self.status()["outputs"]), 1)
        self.assertEqual(self.loaded, [])
        audio._late_pc_audio()
        self.assertEqual(self.loaded, [0])
        self.assertEqual(self.default, "alsa_output.zocko_hdmi_apl_0")

    def test_ak1_two_confirmed_displays_require_selection_and_revalidate_eld(self):
        self.ak1((3, 8))
        self.assertTrue(audio.startup())
        self.assertFalse(self.loaded)
        _, first, second = self.status()["outputs"]
        del self.elds[3]
        self.assertFalse(audio.request(dict(action="audio-select", id=first["id"]))["ok"])
        self.assertFalse(self.loaded)
        self.assertTrue(audio.request(dict(action="audio-select", id=second["id"]))["ok"])
        self.assertEqual(self.loaded, [2])
        self.assertEqual(audio.PREFERENCE.read_text(), second["id"])
        self.sinks = [self.speakers]
        self.default = self.speakers["name"]
        self.assertTrue(audio.startup())
        self.assertEqual(self.loaded, [2, 2])
        self.elds[3] = self.eld()
        self.assertEqual({o["id"] for o in self.status()["outputs"] if o["hdmi"]}, {first["id"], second["id"]})
        self.assertTrue(audio.request(dict(action="audio-select", id=first["id"]))["ok"])
        self.assertEqual(self.loaded, [2, 2, 0])

    def test_ak1_skips_untrusted_controls_ports_and_unsupported_pcm(self):
        self.ak1()
        for value in (self.eld((17, 7, 7)), self.eld((8, 7, 7)), self.eld((9, 3, 7)),
                      self.eld((9, 7, 6)), self.eld()[:-5], self.eld().replace("0x10", "0x00", 1),
                      self.eld().replace("0x07", "0xff", 1), self.eld() + " bad", "no data"):
            self.elds[7] = value
            self.assertTrue(audio.startup())
            self.assertFalse(self.loaded)
        self.run.side_effect = subprocess.TimeoutExpired("private", .25)
        self.assertTrue(audio.startup())
        self.assertNotIn("private", str(self.status()))
        self.run.reset_mock()
        (audio.SOUND / "card2/device/vendor").write_text("0x1002")
        self.assertTrue(audio.startup())
        self.run.assert_not_called()
        self.assertFalse(self.loaded)

    def test_ak1_no_auto_switch_for_saved_busy_private_or_muted_outputs(self):
        self.ak1()
        for update in (dict(mute=True), dict(volume={}), dict(state="RUNNING"),
                       dict(active_port="analog-output-headphones"), dict(name=self.usb["name"]),
                       dict(name="bluez_output.wireless")):
            self.sinks = [dict(self.speakers, **update)]
            self.default = self.sinks[0]["name"]
            self.assertTrue(audio.startup())
            audio._late_pc_audio()
            self.assertFalse(self.loaded)
        self.sinks, self.default = [self.speakers], self.speakers["name"]
        audio._remember(audio._token(self.default))
        self.assertTrue(audio.startup())
        self.run.assert_not_called()
        self.assertFalse(self.loaded)

    def test_ak1_failed_or_wrong_pcm_rolls_back_without_overwriting_preference(self):
        self.ak1(wrong=True)
        before = self.default
        _, hda = self.status()["outputs"]
        self.assertFalse(audio.request(dict(action="audio-select", id=hda["id"]))["ok"])
        self.assertEqual(self.default, before)
        self.assertEqual(self.sinks, [self.speakers])
        self.assertFalse(audio.PREFERENCE.exists())

    def test_ak1_stops_when_playback_starts_or_usb_takes_over_during_probe(self):
        self.ak1()
        outputs, current = audio._snapshot()
        choice, = audio._pc_choices(outputs)
        self.speakers["state"] = "RUNNING"
        self.assertIsNone(audio._activate(choice, current))
        self.assertFalse(self.loaded)
        del self.speakers["state"]
        pulse = self.pactl.side_effect
        def takeover(*args):
            result = pulse(*args)
            if args[0] == "load-module":
                self.sinks.append(self.usb)
                self.default = self.usb["name"]
            return result
        self.pactl.side_effect = takeover
        self.assertIsNone(audio._activate(choice, current))
        self.assertEqual(self.sinks, [self.speakers, self.usb])
        self.assertEqual(self.default, self.usb["name"])
        self.assertFalse(any(c.args[0].startswith("set-") for c in self.pactl.call_args_list))

    def test_pi_and_confirmed_pulse_profile_do_not_use_pc_fallback(self):
        self.ak1()
        self.pc_card()
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.monitor["name"])
        self.connector(0, "connected")
        self.sinks, self.default = [self.tv], self.tv["name"]
        self.assertTrue(audio.startup())
        self.assertTrue(self.status()["ok"])
        self.run.assert_not_called()

    def test_pc_hdmi_cable_without_sound_has_actionable_hint(self):
        connector = audio.DRM / "card1-HDMI-A-1"
        connector.mkdir(parents=True)
        (connector / "status").write_text("connected\n")
        card = self.pc_card(status="not available")
        self.assertIn("Neu suchen", self.status()["message"])
        card["ports"]["hdmi-output-1"]["availability"] = "available"
        self.monitor["ports"][0]["availability"] = "available"
        self.assertIn("Testton", self.status()["message"])
        self.assertEqual(self.default, self.speakers["name"])
        self.assertTrue(audio.startup())
        self.assertEqual(self.status()["message"], "")

    def test_pc_hot_unplug_between_scan_and_switch_does_not_change_profile(self):
        card = self.pc_card()
        outputs, current = audio._snapshot()
        choice, = audio._pc_profiles(outputs)
        card["ports"]["hdmi-output-1"]["availability"] = "not available"
        self.assertIsNone(audio._activate(choice, current))
        self.assertFalse(any(c.args[0].startswith("set-") for c in self.pactl.call_args_list))

    def test_pc_unknown_jack_requires_one_valid_stereo_eld_on_the_same_card(self):
        self.alsa(3, "PCH")
        filename = audio.ALSA / "card3/eld#2.0"
        eld = ("monitor_present\t\t1\neld_valid\t\t1\nmonitor_name\t\tPrivate\n"
               "connection_type\t\tHDMI\nsad0_coding_type\t[0x1] LPCM\nsad0_channels\t\t2\n")
        for reason in ("different card", "bad card", "invalid", "not present", "compressed", "mono",
                       "second display", "uncertain port", "disconnected", "valid"):
            with self.subTest(reason=reason):
                card = self.pc_card(status="not available" if reason == "disconnected" else "availability unknown")
                card["properties"] = {"alsa.card": {"different card": "4", "bad card": "3/."}.get(reason, "3")}
                invalid = {"invalid": ("eld_valid\t\t1", "eld_valid\t\t0"),
                           "not present": ("monitor_present\t\t1", "monitor_present\t\t0"),
                           "compressed": ("LPCM", "AC-3"), "mono": ("channels\t\t2", "channels\t\t1")}
                filename.write_text(eld.replace(*invalid[reason]) if reason in invalid else eld)
                other = filename.with_name("eld#2.1")
                other.write_text(eld if reason == "second display" else "monitor_present\t\t0\neld_valid\t\t0\n")
                if reason == "uncertain port":
                    card["ports"]["hdmi-output-0"] = dict(availability="unknown")
                self.assertTrue(audio.startup())
                self.assertEqual(self.default, (self.monitor if reason == "valid" else self.speakers)["name"])
                self.assertNotIn("Private", str(self.status()))

    def test_pc_rechecks_after_display_change_without_blocking_start(self):
        card = self.pc_card(status="not available")
        with patch.object(audio.threading, "Thread") as thread, patch.object(audio.os, "uname") as uname:
            uname.return_value.machine = "aarch64"
            audio.after_display_change()
            uname.return_value.machine = "x86_64"
            with patch.object(audio.os, "geteuid", return_value=0):
                audio.after_display_change()
            thread.assert_not_called()
            audio.after_display_change()
            thread.return_value.start.assert_called_once()
            self.assertTrue(thread.call_args.kwargs["daemon"])
            worker = thread.call_args.kwargs["target"]
            self.pactl.assert_not_called()
        def display_ready(delay):
            if delay == 4:
                card["ports"]["hdmi-output-1"]["availability"] = "available"
                self.monitor["ports"][0]["availability"] = "available"
        with patch.object(audio.time, "sleep", side_effect=display_ready) as wait:
            worker()
        self.assertEqual(wait.call_count, 4)
        self.assertEqual(self.default, self.monitor["name"])
        self.assertFalse(audio.PREFERENCE.exists())

    def test_late_hdmi_stops_on_manual_choice_or_active_playback(self):
        for reason in ("selected", "busy", "playing", "muted", "usb", "timeout"):
            with self.subTest(reason=reason):
                self.pc_card()
                audio.PREFERENCE.unlink(missing_ok=True)
                self.pactl.reset_mock()
                if reason == "usb":
                    self.sinks.append(self.usb)
                    self.default = self.usb["name"]
                if reason == "playing":
                    self.speakers["state"] = "RUNNING"
                if reason == "muted":
                    self.speakers["mute"] = True
                if reason == "timeout":
                    self.pactl.side_effect = subprocess.TimeoutExpired("private", 1)
                def during(delay):
                    if reason == "selected":
                        audio._remember(audio._token(self.default))
                with patch.object(audio.time, "sleep", side_effect=during) as wait:
                    if reason == "busy":
                        with audio._LOCK:
                            audio._late_pc_audio()
                        self.pactl.assert_not_called()
                    else:
                        audio._late_pc_audio()
                self.assertFalse(audio._LOCK.locked())
                self.assertLessEqual(wait.call_count, 5)
                self.assertFalse(any(c.args[0].startswith("set-") for c in self.pactl.call_args_list))

    def test_pc_separate_hdmi_card_can_wake_beside_idle_analog(self):
        card = self.pc_card()
        card["active_profile"] = "off"
        self.speakers.update(owner_module=99, name="alsa_output.pci-0000_00_1f.3.analog-stereo")
        self.default = self.speakers["name"]
        def pulse(*args):
            if args[0] == "set-card-profile":
                self.assertEqual(args[1:], (card["name"], "output:hdmi-stereo-extra1"))
                card["active_profile"] = args[2]
                self.sinks.append(self.monitor)
                return ""
            return self.pulse(*args)
        self.pactl.side_effect = pulse
        audio._late_pc_audio()
        self.assertEqual(self.default, self.monitor["name"])

    def test_pc_ucm_idle_speaker_can_yield_to_live_hdmi_but_not_headphones(self):
        for port in ("[Out] Speaker", "[Out] Headphones"):
            self.pc_card()
            self.speakers.update(active_port=port, ports=[dict(name=port, availability="available")])
            self.sinks.append(self.monitor)
            audio._late_pc_audio()
            self.assertEqual(self.default, (self.monitor if port == "[Out] Speaker" else self.speakers)["name"])

    def test_pc_inactive_hdmi_stays_selectable_after_test_tone(self):
        self.pc_card()
        before = self.status()["outputs"]
        self.assertTrue(any(out["hdmi"] for out in before))
        after = audio.request(dict(action="audio-test"))
        self.assertEqual(before, after["outputs"])
        self.assertEqual(self.default, self.speakers["name"])
        self.speakers["mute"] = True
        self.assertEqual(before, audio.request(dict(action="audio-test"))["outputs"])

    def test_pc_second_hdmi_only_if_first_is_clearly_disconnected(self):
        for state in ("availability unknown", "available", "not available"):
            with self.subTest(state=state):
                card = self.pc_card()
                old = "output:hdmi-stereo+input:analog-stereo"
                card["active_profile"] = old
                card["profiles"][old] = dict(available=state != "not available")
                card["ports"]["hdmi-output-0"] = dict(availability=state, profiles=[old])
                self.default = self.monitor["name"].replace("-extra1", "")
                self.sinks = [dict(self.monitor, name=self.default, active_port="hdmi-output-0",
                                   ports=[dict(name="hdmi-output-0", availability=state)])]
                self.assertTrue(audio.startup())
                if state == "not available":
                    self.assertEqual(self.default, self.monitor["name"])
                    self.assertEqual(card["active_profile"], "output:hdmi-stereo-extra1+input:analog-stereo")
                else:
                    self.assertEqual(card["active_profile"], old)

    def test_pc_explicit_selection_restores_an_inactive_hdmi_after_reboot(self):
        for attempt in range(2):
            card = self.pc_card(status="availability unknown")
            self.sinks.append(self.usb)
            self.default = self.usb["name"]
            state = self.status()
            self.assertNotIn("pci-",str(state))
            self.assertEqual(self.default,self.usb["name"])
            self.assertTrue(card["active_profile"].startswith("output:analog-"))
            tv, = [o for o in state["outputs"] if o["hdmi"]]
            if not attempt:
                self.assertTrue(audio.request(dict(action="audio-select",id=tv["id"]))["ok"])
                self.assertEqual(audio.PREFERENCE.read_text(),tv["id"])
            else:
                self.assertTrue(audio.startup())
            self.assertEqual(self.default, self.monitor["name"])

    def test_pc_leaves_unavailable_ambiguous_and_in_use_profiles_alone(self):
        for reason in ("not available", "availability unknown", "mute", "usb", "saved",
                       "running", "headphones", "multiple", "microphone", "invalid", "stale"):
            with self.subTest(reason=reason):
                card = self.pc_card()
                audio.PREFERENCE.unlink(missing_ok=True)
                self.pactl.reset_mock()
                port = card["ports"]["hdmi-output-1"]
                if reason in ("not available","availability unknown"):
                    port["availability"]=reason
                elif reason=="mute":
                    self.speakers["mute"]=True
                elif reason=="usb":
                    self.sinks.append(self.usb)
                    self.default=self.usb["name"]
                elif reason=="saved":
                    audio._remember(audio._token(self.default))
                elif reason=="running":
                    self.speakers["state"]="RUNNING"
                elif reason=="headphones":
                    self.speakers["active_port"]="analog-output-headphones"
                elif reason=="multiple":
                    profile = "output:hdmi-stereo+input:analog-stereo"
                    card["profiles"][profile] = dict(available=True)
                    card["ports"]["hdmi-output-0"]=dict(availability="available",profiles=[profile])
                elif reason=="microphone":
                    port["profiles"]=port["profiles"][:1]
                elif reason=="invalid":
                    card["name"] += " --device"
                elif reason=="stale":
                    tv, = [o for o in self.status()["outputs"] if o["hdmi"]]
                    port["availability"]="not available"
                    self.assertFalse(audio.request(dict(action="audio-select", id=tv["id"]))["ok"])
                self.assertTrue(audio.startup())
                self.assertFalse(any(c.args[0].startswith("set-") for c in self.pactl.call_args_list))

    def test_pc_failed_or_mismatched_transition_restores_analog(self):
        for broken in ("absent", "wrong port", "replacement"):
            card = self.pc_card(fail=broken=="absent")
            if broken == "wrong port":
                self.monitor["active_port"]="hdmi-output-0"
            if broken == "replacement":
                self.monitor["owner_module"]=19
            tv, = [o for o in self.status()["outputs"] if o["hdmi"]]
            self.assertFalse(audio.request(dict(action="audio-select",id=tv["id"]))["ok"])
            self.assertTrue(card["active_profile"].startswith("output:analog-"))
            self.assertEqual(self.default, self.speakers["name"])
            self.assertFalse(audio.PREFERENCE.exists())

    def test_pc_late_profile_is_rechecked_before_start_sound(self):
        card = self.pc_card(status="not available")
        self.assertTrue(audio.startup())
        self.assertEqual(self.default,self.speakers["name"])
        card["ports"]["hdmi-output-1"]["availability"]="available"
        self.monitor["ports"][0]["availability"]="available"
        with patch.object(audio.time,"monotonic",return_value=100), patch.object(audio.sp,"run") as play:
            self.assertTrue(audio.intro(101.6))
        play.assert_called_once()
        self.assertIn("--device="+self.monitor["name"], play.call_args.args[0])
        self.assertEqual(self.default, self.monitor["name"])

    def test_pc_silent_start_waits_for_confirmed_hdmi_without_preference(self):
        card = self.pc_card(status="not available")
        def display_ready(_delay):
            card["ports"]["hdmi-output-1"]["availability"] = "available"
            self.monitor["ports"][0]["availability"] = "available"
        with patch.object(audio.time,"sleep",side_effect=display_ready):
            self.assertTrue(audio.startup())
        self.assertEqual(self.default,self.monitor["name"])
        self.assertFalse(audio.PREFERENCE.exists())

    def test_pi_delayed_hdmi_uses_one_prewarmed_stream_and_honours_saved_device(self):
        self.connector(0, "connected")
        self.sinks = [self.usb]
        self.cards = [dict(index=2, active_profile="off", properties={"alsa.card_name":"vc4-hdmi-0"},
                           profiles={"output:hdmi-stereo":{"available":True}})]
        with patch.object(audio.time,"monotonic",return_value=100), patch.object(audio.sp,"run") as play:
            self.assertTrue(audio.intro(101.6))
            play.assert_called_once()
            self.assertIn("--device="+self.tv["name"],play.call_args.args[0])
            with wave.open(audio.CUE,"rb") as wav:
                pcm = wav.readframes(wav.getnframes())
            data = play.call_args.kwargs["input"]
            self.assertGreater(len(data),len(pcm))
            self.assertTrue(data.endswith(pcm))
            self.assertFalse(any(data[:-len(pcm)]))
            audio._remember(audio._token(self.usb["name"]))
            self.usb["mute"] = True
            self.assertFalse(audio.intro(101.6))
            self.assertEqual(self.default,self.usb["name"])
            play.assert_called_once()

    def test_pc_delayed_hdmi_gets_one_continuous_stream_with_silent_lead(self):
        audio._remember(self.status()["outputs"][1]["id"])
        self.sinks.pop()
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.usb["name"])
        def delayed(*args):
            if args[0] == "get-default-sink" and self.sinks == [self.usb]:
                self.sinks.append(self.tv)
            return self.pulse(*args)
        self.pactl.side_effect = delayed
        with patch.object(audio.time, "monotonic", return_value=100), patch.object(audio.sp, "run") as play:
            self.assertTrue(audio.intro(100.6))
        play.assert_called_once()
        self.assertEqual(self.default, self.tv["name"])
        self.assertIn("--device="+self.default, play.call_args.args[0])
        with wave.open(audio.CUE, "rb") as wav:
            pcm = wav.readframes(wav.getnframes())
            self.assertIn("--rate="+str(wav.getframerate()), play.call_args.args[0])
        data = play.call_args.kwargs["input"]
        self.assertTrue(data.endswith(pcm))
        self.assertGreater(len(data), len(pcm))
        self.assertFalse(any(data[:-len(pcm)]))

    def test_intro_respects_default_mute_volume_and_missing_preference(self):
        with patch.object(audio.time, "monotonic", return_value=100), patch.object(audio.sp, "run") as play:
            self.assertTrue(audio.intro(100.1))
            self.assertIn("--device="+self.usb["name"], play.call_args.args[0])
            self.usb["mute"] = True
            self.assertFalse(audio.intro(100.1))
            self.usb["mute"] = False
            self.usb["volume"] = {}
            self.assertFalse(audio.intro(100.1))
            audio._remember("0"*24)
            self.assertFalse(audio.intro(100.1))
            self.assertFalse(audio.intro(float("nan")))
            self.assertFalse(audio.intro(99))
            self.assertFalse(audio.intro(200))
            play.assert_called_once()

    def test_failed_playback_not_replayed_or_redirected(self):
        with patch.object(audio.sp, "run", side_effect=subprocess.TimeoutExpired("paplay", 5)) as play:
            self.assertFalse(audio.intro(audio.time.monotonic()))
            play.assert_called_once()
            self.assertEqual(self.default, self.usb["name"])
            self.assertFalse(any(c.args[0].startswith("set-") for c in self.pactl.call_args_list))

    def test_pi_prioritizes_connected_socket_then_hdmi_zero_not_alsa_order(self):
        self.connector(1, "connected")
        second = sink("alsa_output.platform-second.hdmi-stereo", "TV 2", "vc4-hdmi-1")
        self.sinks.insert(0, second)
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, second["name"])
        self.connector(0, "connected")
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.tv["name"])

    def test_idle_vc4_on_hdmi_one_uses_pulse_17_shape_and_drm_number(self):
        # Match pactl's stereo channel/port objects in the x86_64 ZOCKO VM.
        # Substitute two VC4 cards, with reversed ALSA indices and only the
        # Pi's second socket connected. SUSPENDED means idle, not unavailable.
        self.connector(0, "disconnected")
        self.connector(1, "connected")
        self.sinks = [self.usb]
        for n in (0, 1):
            self.sinks.append(dict(
                name=f"alsa_output.platform-hdmi{n}.hdmi-stereo", index=2 - n,
                state="SUSPENDED", description="Built-in Audio Digital Stereo (HDMI)",
                driver="module-alsa-card.c", mute=False, active_port="hdmi-output-0",
                ports=[dict(name="hdmi-output-0", description="HDMI", type="HDMI",
                            priority=9000, availability="availability unknown")],
                properties={"device.api": "alsa", "alsa.card": str(1 - n),
                            "alsa.card_name": f"vc4-hdmi-{n}", "device.profile.name": "hdmi-stereo"},
                volume={ch: {"value": 30419, "value_percent": "46%", "db": "-20.00 dB"}
                        for ch in ("front-left", "front-right")}))
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.sinks[2]["name"])
        state = self.status()
        self.assertEqual(state["volume"], 46)
        self.assertEqual(len(state["outputs"]), 2)
        self.assertTrue(state["outputs"][1]["name"].startswith("HDMI 1"))
        self.assertTrue(audio.request({"action": "audio-test"})["ok"])
        self.assertIn("--device=" + self.default, self.run.call_args.args)

    def test_disconnected_second_hdmi_and_dummy_sinks_are_not_offered(self):
        self.connector(0, "connected")
        self.connector(1, "disconnected")
        self.sinks.extend([sink("alsa_output.other", "Second TV", "vc4-hdmi-1"),
                           sink("auto_null", "Dummy"), sink("alsa_output.bad", "Unplugged", available="not available"),
                           sink("alsa_output.foo --help", "Bad"), sink("combined", "Combined"),
                           dict(self.usb, driver="module-null-sink.c")])
        self.assertEqual(len(self.status()["outputs"]), 2)
        self.sinks = [sink("auto_null", "Dummy")]
        self.assertFalse(audio.startup())
        self.assertEqual(self.status()["outputs"], [])
        self.assertFalse(audio.request(dict(action="audio-test"))["ok"])
        self.run.assert_not_called()

    def test_pi_can_enable_connected_vc4_stereo_when_profile_off(self):
        self.connector(0, "connected")
        self.sinks = [self.usb]
        self.cards = [dict(properties=self.tv["properties"], active_profile="off", index=2,
                           profiles={"output:hdmi-stereo": {"available": True}})]
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.tv["name"])
        self.assertEqual(self.pactl.call_args_list[-1].args, ("set-default-sink", self.tv["name"]))

    def test_never_change_disconnected_or_active_card_profile(self):
        self.alsa(0, "vc4hdmi0")
        self.connector(0, "disconnected")
        self.sinks = [self.usb]
        self.cards = [dict(properties=self.tv["properties"], active_profile="off", index=2,
                           profiles={"output:hdmi-stereo": {"available": True}})]
        self.assertTrue(audio.startup())
        self.connector(0, "connected")
        self.cards[0]["active_profile"] = "output:custom"
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, self.usb["name"])

    def test_vc4_alsa_fallback_when_udev_has_no_card_is_idempotent(self):
        self.connector(0, "disconnected")
        self.connector(1, "connected")
        self.alsa(0, "USB-audio")
        self.alsa(1, "vc4hdmi0")
        self.alsa(7, "vc4hdmi1")
        self.sinks = [sink("auto_null", "Dummy")]
        self.default = "auto_null"
        self.assertTrue(audio.startup())
        self.assertEqual(self.default, "alsa_output.zocko_hdmi1")
        self.assertTrue(self.status()["outputs"][0]["name"].startswith("HDMI 1"))
        self.assertTrue(audio.startup())
        self.assertEqual(sum(call.args[0] == "load-module" for call in self.pactl.call_args_list), 1)

    def test_rescan_after_tv_wakes_keeps_working_usb_default(self):
        self.connector(1, "disconnected")
        self.alsa(3, "vc4hdmi1")
        self.sinks = [self.usb]
        self.assertEqual(len(self.status()["outputs"]), 1)
        self.connector(1, "connected")
        result = self.status()
        self.assertEqual(len(result["outputs"]), 2)
        self.assertEqual(result["selected"], result["outputs"][0]["id"])

    def test_no_fallback_without_verified_capture_free_vc4_playback(self):
        self.connector(1, "connected")
        self.alsa(0, "vc4hdmi1", playback=False)
        self.alsa(1, "vc4hdmi1 device=hw:2")
        self.alsa(2, "HDMI")
        self.sinks = []
        self.assertFalse(audio.startup())
        self.assertIn("kein HDMI-Audiogerät", self.status()["message"])
        self.assertFalse(any(c.args[0] == "load-module" for c in self.pactl.call_args_list))

    def test_stale_id_cannot_reroute_another_device(self):
        old = self.status()["outputs"][1]["id"]
        self.sinks.pop()
        response = audio.request(dict(action="audio-select", id=old))
        self.assertFalse(response["ok"])
        self.assertEqual(self.default, self.usb["name"])
        self.assertFalse(audio.PREFERENCE.exists())

    def test_hdmi_check_keeps_both_channels_audible_after_tv_wakes(self):
        self.pc_card()
        self.assertTrue(audio.startup())
        result = audio.request(dict(action="audio-test"))
        self.assertTrue(result["ok"])
        self.assertIn("HDMI-Test gesendet", result["message"])
        self.assertNotIn("abgespielt", result["message"])
        played, = [c for c in self.run.call_args_list if c.args[0] == "/usr/bin/paplay"]
        self.assertIn("--device=" + self.default, played.args)
        for arg in ("--raw", "--rate=48000", "--format=s16le", "--channels=2",
                    "--property=module-stream-restore.id=zocko-hdmi-test-v1",
                    "--channel-map=front-left,front-right"):
            self.assertIn(arg, played.args)
        self.assertNotIn(audio.CUE, played.args)
        raw = played.kwargs["pcm"]
        self.assertEqual(len(raw), 4 * (48000 * 4 + 9600 * 3))
        for i, peaks in enumerate(((4096, 4096), (4096, 0), (0, 4096), (4096, 4096))):
            start = i * 57600 * 4
            part = raw[start:start + 48000 * 4]
            self.assertEqual(part[:4], bytes(4))
            self.assertEqual(part[-4:], bytes(4))
            self.assertEqual(tuple(map(max, zip(*struct.iter_unpack("<hh", part)))), peaks)
            if i < 3:
                self.assertEqual(raw[start + 48000 * 4:start + 57600 * 4], bytes(9600 * 4))

    def test_hdmi_check_reports_failed_playback_or_changed_output(self):
        self.pc_card()
        self.assertTrue(audio.startup())
        self.run.side_effect = subprocess.TimeoutExpired("private", 8)
        result = audio.request(dict(action="audio-test"))
        self.assertFalse(result["ok"])
        self.assertNotIn("private", str(result))
        def unplug(*args, **kwargs):
            self.sinks = [self.usb]
            self.default = self.usb["name"]
        self.run.side_effect = unplug
        self.assertFalse(audio.request(dict(action="audio-test"))["ok"])
        self.assertFalse(audio.PREFERENCE.exists())

    def test_user_volume_mute_and_test_cue(self):
        self.assertEqual(self.status()["volume"], 50)
        self.assertEqual(audio.request(dict(action="audio-volume", volume=75))["volume"], 75)
        self.assertTrue(audio.request(dict(action="audio-mute", muted=True))["muted"])
        self.assertFalse(audio.request(dict(action="audio-test"))["ok"])
        self.run.assert_not_called()
        self.assertFalse(audio.request(dict(action="audio-mute", muted=False))["muted"])
        self.assertTrue(audio.request(dict(action="audio-test"))["ok"])
        self.run.assert_called_once_with("/usr/bin/paplay", "--device=" + self.default,
                                         "--stream-name=ZOCKO", audio.CUE, timeout=6)

    def test_reject_arbitrary_sink_arguments_volume_boost_and_untrusted_keys(self):
        for data in (dict(action="audio-test", file="/tmp/no.wav"), dict(action="audio-select", id=self.default),
                     dict(action="audio-mute", muted=1), dict(action="audio-volume", volume=True),
                     dict(action="audio-volume", volume=101), dict(action="audio-volume", volume=-1),
                     dict(action="audio-status", device="--help"), None, dict(action=["audio-test"])):
            self.assertFalse(audio.request(data)["ok"])
        with patch.object(audio.os, "geteuid", return_value=0):
            self.assertFalse(self.status()["ok"])
            self.assertFalse(audio.startup())
        self.pactl.assert_not_called()
        self.run.assert_not_called()

    def test_bounded_retries_and_no_raw_process_errors(self):
        self.pactl.side_effect = subprocess.TimeoutExpired("sensitive command", 1)
        self.assertFalse(audio.startup())
        self.assertEqual(self.pactl.call_count, 3)
        response = self.status()
        self.assertFalse(response["ok"])
        self.assertNotIn("sensitive", str(response))
        self.pactl.side_effect = self.pulse
        self.assertTrue(self.status()["ok"])


if __name__ == "__main__":
    unittest.main()
