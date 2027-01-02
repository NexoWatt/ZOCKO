"""Session-local PulseAudio outputs. Never expose hardware addresses to the UI."""
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile
import threading
import time
import wave

PI = Path("/etc/pi5")
DRM = Path("/sys/class/drm")
SOUND = Path("/sys/class/sound")
DEV_SOUND = Path("/dev/snd")
ALSA = Path("/proc/asound")
# HDA-Intel.conf maps hdmi:CARD,DEV to these playback PCMs on Apollo Lake.
# The ordinal of an eld# file or a DRM connector is not that mapping.
_HDA_PCM = (3, 7, 8)
_HDA_NAME = "alsa_output.zocko_hdmi_apl_"
CUE = "/usr/share/zocko/intro/start.wav"
PREFERENCE = Path.home() / ".config/zocko/audio-output"
_LOCK = threading.Lock()
_FAILURES = (OSError, sp.SubprocessError, ValueError, TypeError, KeyError, AttributeError)


class _HDMIError(ValueError):
    """Local instructions only, never raw command output or device identifiers."""


_IN_USE = "HDMI ist belegt. Beende die Wiedergabe oder das Spiel und wähle den Ausgang erneut."


def _run(*argv, timeout=1.5, pcm=None):
    source = {"stdin": sp.DEVNULL} if pcm is None else {"input": pcm}
    return sp.check_output(argv, **source, stderr=sp.DEVNULL,
                           env=dict(os.environ, LC_ALL="C"), timeout=timeout).decode().strip()


def _pactl(*args):
    return _run("/usr/bin/pactl", *args)


def _list(kind):
    rows = json.loads(_pactl("-f", "json", "list", kind))
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid PulseAudio response")
    return rows


def _connector(properties):
    """vc4-hdmi-0 is DRM HDMI-A-1. Pulse's ALSA card index is NOT a port number."""
    for key in ("alsa.card_name", "alsa.long_card_name", "alsa.id"):
        match = re.search(r"vc4[-_]?hdmi[-_]?([01])\b", str(properties.get(key, "")), re.I)
        if match:
            return int(match[1])


def _vc4_ports():
    """Only real VC4 ALSA playback cards, independent of USB enumeration order."""
    numbers = set()
    for card in ALSA.glob("card[0-9]*"):
        try:
            match = re.fullmatch(r"vc4hdmi([01])", (card / "id").read_text().strip())
            if match and (card / "pcm0p").is_dir():
                numbers.add(int(match[1]))
        except OSError:
            continue
    return numbers


def _cable(number):
    if number is not None:
        for path in DRM.glob(f"card*-HDMI-A-{number + 1}/status"):
            try:
                return path.read_text().strip()
            except OSError:
                continue
    return "unknown"


def _stereo_eld(text):
    """Read the ELD control of one PCM. Require LPCM stereo at 48 kHz/16 bit."""
    data = re.search(r"^\s*: values=(0x[\da-fA-F]{2}(?:,0x[\da-fA-F]{2}){22,255})\s*$", text, re.M)
    if not data:
        return False
    eld = bytes(int(v, 16) for v in data[1].split(","))
    # Linux DRM ELD header, monitor name and three-byte CEA audio descriptors.
    name_len, count = eld[4] & 31, eld[5] >> 4
    start = 20 + name_len
    end = start + 3 * count
    if (eld[0] >> 3 != 2 or name_len > 16 or (eld[5] & 12) not in (0, 4)
            or not end <= 4 + 4 * eld[2] <= len(eld)):
        return False
    return any(9 <= eld[i] <= 15 and eld[i+1] & 4 and eld[i+2] & 1
               for i in range(start, end, 3))


def _hda_card(card):
    """Only Intel Apollo Lake HDA, never USB audio or an unrelated sound card."""
    if PI.is_file() or not re.fullmatch(r"[0-9]{1,3}", card):
        return False
    pci = SOUND / ("card" + card) / "device"
    try:
        return ((pci / "vendor").read_text().strip() == "0x8086"
                and (pci / "device").read_text().strip() == "0x5a98"
                and (pci / "driver").readlink().name == "snd_hda_intel")
    except (OSError, UnicodeError):
        return False


def _hda_cards():
    if PI.is_file():
        return []
    return [p.name[4:] for p in SOUND.glob("card[0-9]*") if _hda_card(p.name[4:])]


def _hda_ready(card, index):
    pcm = _HDA_PCM[index]
    if not (ALSA / ("card" + card) / f"pcm{pcm}p").is_dir():
        return False
    try:
        return _stereo_eld(_run("/usr/bin/amixer", "-c", card, "cget",
                                f"iface=PCM,name=ELD,device={pcm}", timeout=.25))
    except _FAILURES:
        return False


def _output(row):
    name = row["name"]
    # Only current, concrete playback devices. Never select auto_null,
    # sink monitors, combined outputs, or arbitrary command-line arguments.
    if not re.fullmatch(r"(?:alsa_output|bluez_sink|bluez_output)\.[a-zA-Z0-9._:-]+", name):
        return
    if "null-sink" in row.get("driver", ""):
        return
    active = row.get("active_port")
    available = False
    for port in row.get("ports", []):
        if port["name"] == active:
            if port.get("availability") in ("no", "not available", "unavailable"):
                return
            available = port.get("availability") in ("available", "yes")
    props = row.get("properties", {})
    if name.startswith(_HDA_NAME):
        card = str(props.get("alsa.card", ""))
        suffix = name[len(_HDA_NAME):]
        if (suffix not in ("0", "1", "2") or not _hda_card(card)
                or str(props.get("alsa.device")) != str(_HDA_PCM[int(suffix)])
                or not _hda_ready(card, int(suffix))):
            return
        available = True
    number = _connector(props) if PI.is_file() else None
    if re.fullmatch(r"alsa_output\.zocko_hdmi[01]", name):
        number = int(name[-1])
    cable = _cable(number)
    if cable == "disconnected":
        return
    hdmi = number is not None or "hdmi" in (name + str(active)).lower()
    label = row.get("description") or props.get("device.description") or "Audioausgang"
    label = re.sub(r"(?:[a-fA-F0-9]{2}[:_-]){5}[a-fA-F0-9]{2}", "Bluetooth", label)
    label = "".join(c for c in label if c.isprintable()).strip()[:90]
    if number is not None:
        label = f"HDMI {number} · {label}"
    elif name.startswith(_HDA_NAME):
        label = f"HDMI {int(suffix) + 1} · Intel Stereo (48 kHz)"
    volume = max((channel["value"] for channel in row["volume"].values()), default=0)
    return dict(id=_token(name), name=label, hdmi=hdmi, available=available,
                owner=str(row.get("owner_module", "")), port=active, running=row.get("state") == "RUNNING",
                pcm=(str(props.get("alsa.card", "")), str(props.get("alsa.device", ""))),
                peer=props.get("zocko.hda_peer") if (name.startswith(_HDA_NAME)
                     and row.get("driver") == "module-alsa-sink.c") else None,
                priority=(cable != "connected", number if number is not None else 2),
                device=name, volume=max(0, min(100, round(100 * volume / 65536))),
                muted=bool(row["mute"]))


def _token(name):
    return hashlib.sha256(name.encode()).hexdigest()[:24]


def _snapshot():
    outputs = [out for row in _list("sinks") if (out := _output(row))]
    default = _pactl("get-default-sink") if outputs else ""
    return outputs, next((out for out in outputs if out["device"] == default), None)


def _pc_eld(card, ports):
    """Confirm one ambiguous HDMI jack using the same ALSA card's ELD.

    An HDA codec may have several pins. Neither a DRM connector number nor an
    ELD file suffix identifies a PulseAudio port. Never guess between them.
    """
    number = str((card.get("properties") or {}).get("alsa.card", ""))
    if not re.fullmatch(r"[0-9]{1,3}", number):
        return False
    possible = [port for key, port in ports.items() if re.fullmatch(r"hdmi-output-[0-9]{1,2}", key)
                and isinstance(port, dict) and port.get("availability") not in
                ("no", "not available", "unavailable")]
    if len(possible) != 1 or possible[0].get("availability") not in ("unknown", "availability unknown"):
        return False
    connected = 0
    for path in (ALSA / ("card" + number)).glob("eld#*"):
        try:
            with path.open(encoding="ascii", errors="replace") as stream:
                parts = (line.strip().split(None, 1) for line in stream.read(8192).splitlines())
                fields = dict(pair for pair in parts if len(pair) == 2)
        except OSError:
            return False
        if fields.get("monitor_present") == "0":
            continue
        if (fields.get("monitor_present") != "1" or fields.get("eld_valid") != "1"
                or fields.get("connection_type") != "HDMI"):
            return False
        if not any(re.fullmatch(r"sad[0-9]+_coding_type", key) and value.endswith(" LPCM")
                   and re.fullmatch(r"[2-8]", fields.get(key.replace("_coding_type", "_channels"), ""))
                   for key, value in fields.items()):
            return False
        connected += 1
    return connected == 1


def _pc_profiles(outputs):
    """Offer connected PCI HDMI ports even when ALSA currently exposes only analog.

    PulseAudio 17 exposes card ports as a mapping, sink ports as a list.
    A profile change must preserve the existing microphone path.
    """
    if PI.is_file():
        return []
    try:
        cards = _list("cards")
    except _FAILURES:
        return []
    choices = {}
    for card in cards:
        name, owner = card.get("name", ""), str(card.get("owner_module", ""))
        active = card.get("active_profile") or ""
        profiles, ports = card.get("profiles", {}), card.get("ports", {})
        if (not re.fullmatch(r"alsa_card\.pci-[a-zA-Z0-9._:-]+", name)
                or not owner.isdecimal() or not isinstance(ports, dict) or not isinstance(profiles, dict)
                or not re.fullmatch(r"(?:off|output:[\w.-]+(?:\+input:[\w.-]+)?|input:[\w.-]+)", active)):
            continue
        capture = active[active.index("input:"):] if "input:" in active else ""
        old_ports = [p for key, p in ports.items() if re.fullmatch(r"hdmi-output-[0-9]{1,2}", key)
                     and isinstance(p, dict) and active in (p.get("profiles") or ())]
        disconnected = (active.startswith("output:hdmi-stereo") and len(old_ports) == 1
                        and old_ports[0].get("availability") in ("no", "not available", "unavailable"))
        confirmed = _pc_eld(card, ports)
        for port, details in ports.items():
            hdmi = bool(re.fullmatch(r"hdmi-output-[0-9]{1,2}", port))
            analog = port in ("analog-output-speaker", "analog-output-lineout",
                              "analog-output-headphones", "analog-output")
            if not (hdmi or analog) or not isinstance(details, dict):
                continue
            state = details.get("availability")
            if state not in ("available", "yes", "availability unknown", "unknown"):
                continue
            for profile in details.get("profiles") or ():
                if not isinstance(profile, str):
                    continue
                playback, _, source = profile.partition("+")
                expected = r"output:hdmi-stereo(?:-extra[0-9]{1,2})?" if hdmi else "output:analog-stereo"
                if (not re.fullmatch(expected, playback)
                        or source != capture or profile == active
                        or (profiles.get(profile) or {}).get("available") is not True):
                    continue
                device = name.replace("alsa_card.", "alsa_output.", 1) + "." + playback[7:]
                if any(o["device"] == device for o in outputs):
                    continue
                label = ("HDMI " + str(int(port.split("-")[-1]) + 1) + " · Digital Stereo"
                         if hdmi else "Analog · Lautsprecher oder Kopfhörer")
                # Analog speakers and headphones can share one profile.
                # Leave the port choice inside that profile to PulseAudio.
                choices[device] = dict(id=_token(device), name=label, hdmi=hdmi,
                                       available=state in ("available", "yes") or (hdmi and confirmed),
                                       device=device, owner=owner,
                                       card=name, old=active, disconnected=disconnected,
                                       profile=profile, port=port if hdmi else None)
    return list(choices.values())


def _native_hdmi(outputs):
    return any(o["hdmi"] and o["available"] and not o["device"].startswith(_HDA_NAME) for o in outputs)


def _pc_choices(outputs, *, manual=False):
    """The manual stereo route is also useful when a native profile stays silent."""
    choices = _pc_profiles(outputs)
    if PI.is_file() or (not manual and _native_hdmi((*outputs, *choices))):
        return choices
    cards = _hda_cards()
    if len(cards) != 1:
        return choices
    card, = cards
    for index in range(len(_HDA_PCM)):
        device = _HDA_NAME + str(index)
        if not any(o["device"] == device for o in outputs) and _hda_ready(card, index):
            choices.append(dict(id=_token(device), name=f"HDMI {index+1} · Intel Stereo (48 kHz)",
                                device=device, hdmi=True, available=True, hda=card, index=index))
    return choices


def _pcm_closed(card, index):
    # Each Apollo Lake HDMI PCM has one playback substream. Check the kernel
    # after suspending the idle Pulse sink. Never try to steal a busy PCM.
    path = ALSA / ("card" + card) / f"pcm{_HDA_PCM[index]}p/sub0/status"
    try:
        return path.read_text().strip() == "closed"
    except (OSError, UnicodeError):
        return False


def _resume_native(backup, target, current):
    """Release our temporary stereo sink before re-opening its original PCM."""
    if backup["running"] or not re.fullmatch(r"[0-9]{1,10}", backup["owner"]):
        raise _HDMIError(_IN_USE)
    _pactl("suspend-sink", backup["device"], "1")
    try:
        _pactl("suspend-sink", target["device"], "0")
        _pactl("set-default-sink", target["device"])
        outputs, check = _snapshot()
        if (check and check["id"] == target["id"] and check["pcm"] == backup["pcm"]
                and backup in outputs):
            _pactl("unload-module", backup["owner"])
            return True
    except _FAILURES:
        pass
    with contextlib.suppress(*_FAILURES):
        _pactl("suspend-sink", target["device"], "1")
    with contextlib.suppress(*_FAILURES):
        _pactl("suspend-sink", backup["device"], "0")
    if current:
        with contextlib.suppress(*_FAILURES):
            _pactl("set-default-sink", current["device"])
    return False


def _activate_hda(choice, current, *, manual=False):
    """Add one Pulse sink, preserving the existing card profile and microphone."""
    card, index = choice["hda"], choice["index"]
    if not _hda_card(card) or not _hda_ready(card, index):
        return None
    # The TV handshake can take longer than a game launch or a USB hotplug.
    # Do not replace a default that changed while the PCM was being checked.
    outputs, before = _snapshot()
    if before != current or (not manual and _native_hdmi(outputs)):
        return None
    pcm = _HDA_PCM[index]
    if not os.access(DEV_SOUND / f"pcmC{card}D{pcm}p", os.R_OK | os.W_OK):
        raise _HDMIError("Kein Zugriff auf die HDMI-Wiedergabe. Starte die Konsole mit eingeschaltetem TV neu.")
    matches = [o for o in outputs if o["pcm"] == (card, str(pcm))]
    peer = matches[0] if len(matches) == 1 else None
    if matches and (not manual or not peer or not peer["device"].startswith("alsa_output.pci-")
                    or not peer["hdmi"] or peer["running"]):
        raise _HDMIError(_IN_USE)
    args = []
    if peer:
        _pactl("suspend-sink", peer["device"], "1")
        args.append("sink_properties=zocko.hda_peer=" + peer["id"])
    owner = None
    success = False
    try:
        if not _pcm_closed(card, index):
            raise _HDMIError(_IN_USE)
        owner = _pactl("load-module", "module-alsa-sink", f"device=hdmi:{card},{index}",
                       "sink_name=" + choice["device"], "namereg_fail=true", "rate=48000",
                       "alternate_rate=48000", "channels=2", "format=s16le", "tsched=false", "mmap=false", *args)
        if not re.fullmatch(r"[0-9]{1,10}", owner):
            return None
        outputs, default = _snapshot()
        target = next((o for o in outputs if o["owner"] == owner and o["device"] == choice["device"]
                       and o["pcm"] == (card, str(pcm)) and (not peer or o["peer"] == peer["id"])), None)
        if target and default in (current, target):
            # Keep mute and avoid a surprise jump to 100% on the same socket.
            if peer and peer["muted"] and not target["muted"]:
                _pactl("set-sink-mute", target["device"], "1")
            if peer and target["volume"] > peer["volume"]:
                _pactl("set-sink-volume", target["device"], f"{peer['volume']}%")
            if target != default:
                _pactl("set-default-sink", target["device"])
            if target != default or peer:
                _, default = _snapshot()
            if default and default["id"] == target["id"] and default["owner"] == owner:
                success = True
                return default
    except _HDMIError:
        raise
    except _FAILURES:
        pass
    finally:
        if not success:
            if owner and re.fullmatch(r"[0-9]{1,10}", owner):
                with contextlib.suppress(*_FAILURES):
                    _pactl("unload-module", owner)
            if peer:
                with contextlib.suppress(*_FAILURES):
                    _pactl("suspend-sink", peer["device"], "0")
    if current:
        outputs, default = _snapshot()
        if not default and current in outputs:
            _pactl("set-default-sink", current["device"])
    return None


def _activate(choice, current, *, manual=False):
    """Revalidate before switching. Restore the original profile on failure."""
    if "hda" in choice:
        return _activate_hda(choice, current, manual=manual)
    card, old, new = choice["card"], choice["old"], choice["profile"]
    def unchanged(profile):
        return any(c.get("name") == card and str(c.get("owner_module")) == choice["owner"]
                   and c.get("active_profile") == profile for c in _list("cards"))
    # Also check that this exact jack is still available. A late HDMI hotplug
    # can change the port list without changing the owner or the old profile.
    if choice not in _pc_profiles(()):
        return None
    try:
        _pactl("set-card-profile", card, new)
        for attempt in range(5):
            if attempt:
                time.sleep(.08)
            outputs, default = _snapshot()
            target = next((o for o in outputs if o["owner"] == choice["owner"]
                           and (not choice["port"] or o["port"] == choice["port"])
                           and o["device"] == choice["device"]), None)
            if target:
                if target != default:
                    _pactl("set-default-sink", target["device"])
                    _, default = _snapshot()
                if default and default["id"] == target["id"]:
                    return target
                break
    except _FAILURES:
        pass
    if unchanged(new):
        _pactl("set-card-profile", card, old)
        if current and any(o["id"] == current["id"] for o in _snapshot()[0]):
            _pactl("set-default-sink", current["device"])
    return None


def _pc_target(outputs, current, preferred, tried):
    """Restore a chosen port. With no preference only take a single confirmed TV."""
    saved_hda = bool(preferred) and any(preferred == _token(_HDA_NAME + str(i)) for i in range(len(_HDA_PCM)))
    protected = current and (
        current["muted"] or not current["volume"] or current["running"]
        or not current["device"].startswith("alsa_output.pci-")
        or (not current["hdmi"] and current["port"] not in (
            "analog-output-speaker", "analog-output-lineout", "analog-output", "[Out] Speaker", "[Out] Line", None)))
    if preferred:
        # A saved stereo choice may replace its old idle HDMI profile on boot.
        # It never takes over a different, muted or already playing destination.
        if saved_hda and (any(o["running"] for o in outputs) or (protected and current["id"] != preferred)):
            return None
        active = next((o for o in outputs if o["id"] == preferred), None)
        if active:
            return active
        candidates = [p for p in _pc_choices(outputs, manual=saved_hda) if p["id"] == preferred]
    else:
        if protected or (current and current["hdmi"]):
            return current
        candidates = [o for o in outputs + _pc_choices(outputs) if o["hdmi"] and o["available"]]
        if len(candidates) == 1 and "old" in candidates[0]:
            candidate = candidates[0]
            if any(o is not current and o["owner"] == candidate["owner"] for o in outputs):
                return current
            if not candidate["old"].startswith("output:analog-stereo") and (
                    (outputs and current is None) or not (candidate["old"] == "off" or candidate["disconnected"])):
                return current
    if len(candidates) != 1:
        return None
    choice = candidates[0]
    if "hda" in choice and not preferred and any(o["running"] for o in outputs):
        return None
    if "profile" in choice or "hda" in choice:
        key = choice.get("card", choice["device"])
        if key in tried:
            return None
        tried.add(key)
        return _activate(choice, current, manual=saved_hda)
    return choice


def _pc_hint(outputs):
    for path in DRM.glob("card*-HDMI-A-*/status"):
        try:
            if path.read_text().strip() != "connected":
                continue
        except OSError:
            continue
        if not any(o["hdmi"] and o["available"] for o in outputs) and _hda_cards():
            return ("HDMI verbunden. Für Intel liegt noch keine Bestätigung für Stereo-Ton vor. "
                    "Fernseher einschalten, HDMI-Eingang wählen und „Neu suchen“ drücken.")
        if any(o["hdmi"] for o in outputs):
            return "Für TV-Ton den passenden HDMI-Ausgang wählen und mit „Testton“ prüfen."
        return "HDMI verbunden, aber kein HDMI-Tonausgang bereit. TV-Eingang prüfen und „Neu suchen“ wählen."
    return ""


def _reply(outputs=(), current=None, *, error="", message=""):
    if not error or outputs:
        outputs = list(outputs) + _pc_choices(outputs, manual=True)
    current = current or {}
    if not current and not error:
        message = ("Wähle einen Audioausgang." if outputs else
                   "Kein Audioausgang erkannt. Prüfe HDMI oder verbinde ein Audiogerät.")
        if not outputs and PI.is_file():
            ports = _vc4_ports()
            if not ports:
                message = "Der Pi erkennt kein HDMI-Audiogerät. Schließe den Fernseher vor dem Start an HDMI 0 an oder nutze USB-Audio."
            elif any(_cable(n) == "connected" for n in ports):
                message = "HDMI ist verbunden, aber kein Tonausgang bereit. Schalte den Fernseher ein und wähle „Neu suchen“."
            else:
                message = "Kein HDMI-Kabel erkannt. Verbinde den Fernseher und wähle „Neu suchen“."
    if not error and not current.get("hdmi") and not PI.is_file() and (not current or not message):
        message = _pc_hint(outputs) or message
    return dict(ok=not error, error=error, message=error or message,
                outputs=[dict(id=o["id"], name=o["name"], hdmi=o["hdmi"]) for o in outputs],
                selected=current.get("id", ""), volume=current.get("volume", 0),
                muted=current.get("muted", False))


def _remember(token):
    # Store only an opaque identifier. Pulse restores volume and mute itself.
    PREFERENCE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = tempfile.NamedTemporaryFile(dir=PREFERENCE.parent, mode="w", delete=False)
    try:
        with file:
            file.write(token)
        os.replace(file.name, PREFERENCE)
    finally:
        Path(file.name).unlink(missing_ok=True)


def _preferred():
    try:
        if not PREFERENCE.is_symlink() and PREFERENCE.is_file():
            with PREFERENCE.open("rb") as file:
                return file.read(25).decode("ascii")
    except (OSError, UnicodeError):
        pass
    return ""


def _enable_pi_hdmi():
    # Recover a disabled VC4 stereo profile only on a connected Pi output.
    # Do not change PC cards, other active profiles or any capture settings.
    unclaimed = _vc4_ports()
    for card in _list("cards"):
        n = _connector(card.get("properties", {}))
        if _cable(n) != "connected":
            continue
        if card.get("active_profile") != "off":
            unclaimed.discard(n)
            continue
        profiles = card.get("profiles", {})
        stereo = "output:hdmi-stereo"
        if stereo in profiles and profiles[stereo].get("available") not in ("no", False):
            try:
                _pactl("set-card-profile", str(int(card["index"])), stereo)
                return True
            except sp.CalledProcessError:
                pass
    # The udev profile may be missing even though the kernel's HDMI PCM
    # exists. Use ALSA's VC4 IEC958 conversion (hdmi:), not raw hw:0. No
    # paths, module names or arguments from the API are accepted here.
    for n in sorted(unclaimed):
        if _cable(n) == "connected":
            try:
                _pactl("load-module", "module-alsa-sink", f"device=hdmi:vc4hdmi{n}",
                       f"sink_name=alsa_output.zocko_hdmi{n}", "namereg_fail=true",
                       "rate=48000", "channels=2", "format=s16le", "tsched=false", "mmap=false")
                return True
            except sp.CalledProcessError:
                continue
    return False


def _pi_target(outputs, preferred):
    if preferred:
        return next((o for o in outputs if o["id"] == preferred), None)
    return min((o for o in outputs if o["hdmi"]),
               key=lambda o: o["priority"], default=None)


def startup():
    """Select the saved output or a connected display before the menu opens."""
    if os.getuid() != 1000 or os.geteuid() != 1000:
        return False
    preferred = _preferred()
    pi = PI.is_file()
    tried = set()
    for attempt in range(3):
        try:
            outputs, current = _snapshot()
            target = (_pi_target(outputs, preferred) if pi
                      else _pc_target(outputs, current, preferred, tried))
            if not target and pi:
                if attempt == 1 and not any(o["hdmi"] for o in outputs) and _enable_pi_hdmi():
                    time.sleep(.25)
                    continue
                if attempt == 2:
                    target = _pi_target(outputs, "")
            # Even without a saved preference, HDMI can appear just after
            # the analogue output. Recheck before accepting the fallback,
            # including static or silent boots that skip the sound helper.
            if target or (outputs and attempt == 2):
                target = target or current or outputs[0]
                if not pi and target not in outputs:
                    return True  # _activate verified the new default.
                if current != target:
                    _pactl("set-default-sink", target["device"])
                return True
        except _FAILURES:
            pass
        if attempt < 2:
            time.sleep(.25)
    return False


def _late_pc_audio():
    """Recheck the TV after modesetting without delaying the launcher."""
    tried = set()
    for delay in (.5, 1, 2, 4, 8):
        time.sleep(delay)
        if not _LOCK.acquire(blocking=False):
            continue
        try:
            outputs, current = _snapshot()
            preferred = _preferred()  # a menu selection during the delay wins
            if current and (current["running"] or current["muted"] or not current["volume"]):
                return
            target = _pc_target(outputs, current, preferred, tried)
            if target:
                if target != current and target in outputs:
                    _pactl("set-default-sink", target["device"])
                return  # _activate already verified a changed card profile
        except _FAILURES:
            pass
        finally:
            _LOCK.release()


def after_display_change():
    # The PC launcher may change the HDMI mode after the intro sound. Some
    # TVs report audio capability only after this second handshake.
    if os.getuid() != 1000 or os.geteuid() != 1000 or os.uname().machine != "x86_64" or PI.is_file():
        return
    with contextlib.suppress(RuntimeError):
        threading.Thread(target=_late_pc_audio, name="zocko-hdmi", daemon=True).start()


def intro(start_at):
    """Run separately from GTK. Open one stream early to wake a sleeping HDMI receiver."""
    if (os.getuid() != 1000 or os.geteuid() != 1000
            or not -.65 <= start_at - time.monotonic() <= 2.5):
        return False
    pi = PI.is_file()
    preferred = _preferred()
    try:
        with wave.open(CUE, "rb") as wav:
            rate = wav.getframerate()
            if (wav.getnchannels() != 2 or wav.getsampwidth() != 2 or
                    not 8000 <= rate <= 48000 or wav.getnframes() != 3 * rate):
                return False
            cue = wav.readframes(wav.getnframes())
            if len(cue) != 12 * rate:
                return False
        # Open HDMI during the existing animation lead, before the first note.
        time.sleep(max(0, start_at - time.monotonic() - 1.65))
        tried = set()
        for attempt in range(15):
            try:
                outputs, current = _snapshot()
            except _FAILURES:
                outputs, current = [], None
            target = (_pi_target(outputs, preferred) if pi
                      else _pc_target(outputs, current, preferred, tried))
            if (pi and not preferred and not target and attempt == 1
                    and start_at - time.monotonic() > .35):
                # The VC4 codec can appear after --startup. Do not retry
                # the module load or disturb a saved non-HDMI output.
                with contextlib.suppress(*_FAILURES):
                    _enable_pi_hdmi()
            if not target and not preferred and (attempt >= 5 or start_at - time.monotonic() < .18):
                target = current
            remaining = start_at - time.monotonic()
            if remaining < -.65:
                return False
            if target:
                if target != current and target in outputs:
                    _pactl("set-default-sink", target["device"])
                if target["muted"] or not target["volume"]:
                    return False
                # Play the existing PCM cue intact. Leading silence and sound share
                # one sink input, so HDMI cannot suspend between the two.
                lead = max(0, start_at - time.monotonic() - .05)
                args = ["/usr/bin/paplay", "--device=" + target["device"],
                        "--stream-name=ZOCKO", "--raw", "--format=s16le",
                        "--channels=2", f"--rate={rate}", "--latency-msec=50"]
                sp.run(args, input=bytes(round(rate * lead) * 4) + cue,
                       stdout=sp.DEVNULL, stderr=sp.DEVNULL, check=True, timeout=8)
                return True
            if attempt < 14:
                time.sleep(.14)
    except (*_FAILURES, wave.Error, EOFError):
        pass
    return False


def _hdmi_test_pcm():
    """One continuous 48 kHz stream. Repeat the check after a slow TV wakes."""
    # 600 Hz at about -18 dBFS with 10 ms fades. Do not change any mixer gain.
    rate = 48000
    tone = bytearray()
    for i in range(rate):
        envelope = min(i, rate - 1 - i, 480) / 480
        sample = round(4096 * envelope * math.sin(2 * math.pi * 600 * i / rate))
        tone.extend(struct.pack("<h", sample))
    gap = bytes(rate // 5 * 4)
    left = bytearray(rate * 4)
    left[0::4], left[1::4] = tone[0::2], tone[1::2]
    right = bytes(2) + left[:-2]
    both = bytearray(left)
    both[2::4], both[3::4] = tone[0::2], tone[1::2]
    return gap.join((both, left, right, both))


def _hdmi_test(current):
    try:
        _run("/usr/bin/paplay", "--device=" + current["device"], "--stream-name=ZOCKO-HDMI",
             "--property=module-stream-restore.id=zocko-hdmi-test-v1",
             "--raw", "--format=s16le", "--rate=48000", "--channels=2",
             "--channel-map=front-left,front-right", timeout=8, pcm=_hdmi_test_pcm())
    except _FAILURES:
        return _reply(error="HDMI-Test unterbrochen. Wähle „Neu suchen“ und prüfe den Ausgang.")
    outputs, active = _snapshot()
    if not active or active["id"] != current["id"] or active["owner"] != current["owner"]:
        return _reply(outputs, active, error="Der HDMI-Ausgang hat während des Tests gewechselt. Bitte erneut testen.")
    if active["muted"] or not active["volume"]:
        return _reply(outputs, active, error="Der HDMI-Ausgang ist jetzt stumm. Prüfe die Lautstärke.")
    # paplay confirms delivery to the audio service only, never audible sound.
    result = _reply(outputs, active)
    hint = "HDMI-Test gesendet. "
    alternatives = {_token(_HDA_NAME + str(i)) for i in range(len(_HDA_PCM))}
    if any(o["id"] in alternatives and o["id"] != active["id"] for o in result["outputs"]):
        hint += "Kein Ton? Wähle „Intel Stereo (48 kHz)“ und teste erneut."
    else:
        hint += "Kein Ton? Prüfe die TV-Lautstärke und wähle „Neu suchen“."
    result["message"] = hint
    return result


def _valid(data):
    if type(data) is not dict:
        return False
    action = data.get("action")
    if action in ("audio-status", "audio-test"):
        return set(data) == {"action"}
    if action == "audio-select":
        return (set(data) == {"action", "id"} and type(data["id"]) is str
                and re.fullmatch(r"[a-f0-9]{24}", data["id"]) is not None)
    if action == "audio-volume":
        return (set(data) == {"action", "volume"} and type(data["volume"]) is int
                and 0 <= data["volume"] <= 100)
    return action == "audio-mute" and set(data) == {"action", "muted"} and type(data["muted"]) is bool


def request(data):
    """Run only as the kiosk user. Select by re-enumerated device ID, never by URL/path."""
    if os.getuid() != 1000 or os.geteuid() != 1000 or not _valid(data):
        return _reply(error="Ungültige Audioeinstellung.")
    if not _LOCK.acquire(blocking=False):
        return _reply(error="Audio ist gerade beschäftigt. Versuche es gleich noch einmal.")
    try:
        outputs, current = _snapshot()
        action = data["action"]
        if action == "audio-status":
            # Also retry on "Neu suchen" if the TV woke up late. A working
            # USB or Bluetooth default must not change when opening settings.
            if PI.is_file() and not any(o["hdmi"] for o in outputs) and _enable_pi_hdmi():
                outputs, current = _snapshot()
            return _reply(outputs, current)
        if action == "audio-select":
            target = next((out for out in outputs if out["id"] == data["id"]), None)
            if not target:
                choices = [p for p in _pc_choices(outputs, manual=True) if p["id"] == data["id"]]
                if len(choices) == 1:
                    target = _activate(choices[0], current, manual=True)
                    if not target:
                        return _reply(error="HDMI ist noch nicht bereit. Prüfe den Fernseher und wähle „Neu suchen“.")
                    outputs, current = _snapshot()
            if not target:
                return _reply(outputs, current, error="Dieser Audioausgang ist nicht mehr verfügbar.")
            pair = next((o for o in outputs if o["peer"] == target["id"] and o["pcm"] == target["pcm"]), None)
            if pair:
                if not _resume_native(pair, target, current):
                    return _reply(error="HDMI konnte nicht zurückgeschaltet werden. Wähle „Neu suchen“.")
            elif current != target:
                _pactl("set-default-sink", target["device"])
            outputs, current = _snapshot()
            if not current or current["id"] != target["id"]:
                return _reply(outputs, current, error="Der Wechsel des Audioausgangs ist fehlgeschlagen.")
            try:
                _remember(current["id"])
            except OSError:
                return _reply(outputs, current, message="Ausgang aktiv. Die Auswahl konnte nicht gespeichert werden.")
            return _reply(outputs, current, message="Audioausgang gewählt.")
        if not current:
            return _reply(outputs, current, error="Wähle zuerst einen verfügbaren Audioausgang.")
        if action == "audio-test":
            if current["muted"] or current["volume"] == 0:
                return _reply(outputs, current, error="Schalte den Ton ein und erhöhe die Lautstärke.")
            if current["hdmi"] and not PI.is_file():
                return _hdmi_test(current)
            _run("/usr/bin/paplay", "--device=" + current["device"], "--stream-name=ZOCKO",
                 CUE, timeout=6)
            return _reply(outputs, current, message="Testton abgespielt.")
        if action == "audio-mute":
            _pactl("set-sink-mute", current["device"], "1" if data["muted"] else "0")
        elif action == "audio-volume":
            _pactl("set-sink-volume", current["device"], f"{data['volume']}%")
        return _reply(*_snapshot())
    except _HDMIError as exc:
        return _reply(error=str(exc))
    except _FAILURES:
        return _reply(error="Der Audiodienst antwortet nicht oder der Ausgang ist nicht verfügbar.")
    finally:
        _LOCK.release()


if __name__ == "__main__" and sys.argv[1:] == ["--startup"]:
    sys.exit(0 if startup() else 1)
if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--intro":
    try:
        if intro(float(sys.argv[2])):
            sys.exit(0)
    except ValueError:
        pass
    print("GALAXIO OS - Startton stumm oder Audioausgang noch nicht bereit", file=sys.stderr)
    sys.exit(1)
