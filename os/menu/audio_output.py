"""Session-local PulseAudio outputs. Never expose hardware addresses to the UI."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import threading
import time
import wave

PI = Path("/etc/pi5")
DRM = Path("/sys/class/drm")
ALSA = Path("/proc/asound")
CUE = "/usr/share/zocko/intro/start.wav"
PREFERENCE = Path.home() / ".config/zocko/audio-output"
_LOCK = threading.Lock()
_FAILURES = (OSError, sp.SubprocessError, ValueError, TypeError, KeyError, AttributeError)


def _run(*argv, timeout=1.5):
    return sp.check_output(argv, stdin=sp.DEVNULL, stderr=sp.DEVNULL,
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


def _output(row):
    name = row["name"]
    # Only current, concrete playback devices. Never select auto_null,
    # sink monitors, combined outputs, or arbitrary command-line arguments.
    if not re.fullmatch(r"(?:alsa_output|bluez_sink|bluez_output)\.[a-zA-Z0-9._:-]+", name):
        return
    if "null-sink" in row.get("driver", ""):
        return
    active = row.get("active_port")
    for port in row.get("ports", []):
        if port["name"] == active and port.get("availability") in ("no", "not available", "unavailable"):
            return
    props = row.get("properties", {})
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
    volume = max((channel["value"] for channel in row["volume"].values()), default=0)
    return dict(id=hashlib.sha256(name.encode()).hexdigest()[:24], name=label, hdmi=hdmi,
                priority=(cable != "connected", number if number is not None else 2),
                device=name, volume=max(0, min(100, round(100 * volume / 65536))),
                muted=bool(row["mute"]))


def _snapshot():
    outputs = [out for row in _list("sinks") if (out := _output(row))]
    default = _pactl("get-default-sink") if outputs else ""
    return outputs, next((out for out in outputs if out["device"] == default), None)


def _reply(outputs=(), current=None, *, error="", message=""):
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


def startup():
    """Choose a connected HDMI output on Pi, respecting the user's preference."""
    if os.getuid() != 1000 or os.geteuid() != 1000:
        return False
    preferred = _preferred()
    pi = PI.is_file()
    for attempt in range(3):
        try:
            outputs, current = _snapshot()
            target = next((out for out in outputs if out["id"] == preferred), None)
            if preferred and not pi and target is None and attempt < 2:
                # The analogue port may appear before the TV reports its capabilities.
                time.sleep(.25)
                continue
            if not target and pi:
                target = min((o for o in outputs if o["hdmi"]),
                             key=lambda o: o["priority"], default=None)
                if not target and attempt == 1 and _enable_pi_hdmi():
                    time.sleep(.25)
                    continue
            if target or (outputs and not pi) or (outputs and attempt == 2):
                target = target or current or outputs[0]
                if current != target:
                    _pactl("set-default-sink", target["device"])
                return True
        except _FAILURES:
            pass
        if attempt < 2:
            time.sleep(.25)
    return False


def intro(start_at):
    """Run separately from GTK. Open one stream early to wake a sleeping HDMI receiver."""
    if (os.getuid() != 1000 or os.geteuid() != 1000 or PI.is_file()
            or not -.65 <= start_at - time.monotonic() <= 2.5):
        return False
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
        time.sleep(max(0, start_at - time.monotonic() - .68))
        for attempt in range(10):
            try:
                outputs, current = _snapshot()
            except _FAILURES:
                outputs, current = [], None
            target = (next((o for o in outputs if o["id"] == preferred), None)
                      if preferred else current)
            remaining = start_at - time.monotonic()
            if remaining < -.65:
                return False
            if target:
                if target != current:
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
                       stdout=sp.DEVNULL, stderr=sp.DEVNULL, check=True, timeout=7)
                return True
            if attempt < 9:
                time.sleep(.14)
    except (*_FAILURES, wave.Error, EOFError):
        pass
    return False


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
                return _reply(outputs, current, error="Dieser Audioausgang ist nicht mehr verfügbar.")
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
            _run("/usr/bin/paplay", "--device=" + current["device"], "--stream-name=ZOCKO",
                 CUE, timeout=6)
            return _reply(outputs, current, message="Testton abgespielt.")
        if action == "audio-mute":
            _pactl("set-sink-mute", current["device"], "1" if data["muted"] else "0")
        elif action == "audio-volume":
            _pactl("set-sink-volume", current["device"], f"{data['volume']}%")
        return _reply(*_snapshot())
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
    print("ZOCKO OS - Startton stumm oder Audioausgang noch nicht bereit", file=sys.stderr)
    sys.exit(1)
