"""Anonymous console diagnostics. No identifiers, journal text, file names or input history."""
from collections import deque
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import threading
import time

SYS = Path("/sys")
EVENTS = deque(maxlen=32)
GUARD = threading.Lock()
_last_pair_error = None
FAMILIES = {"01": "Speicher", "02": "Netzwerk", "03": "Grafik", "0401": "Audio",
            "0403": "Audio", "0c03": "USB", "0d": "Funk"}


def _text(path):
    try:
        with path.open(encoding="ascii") as f:
            return f.read(80).strip()
    except (OSError, UnicodeError):
        return ""


def _seconds(path):
    try:
        value = float(_text(path).split()[0])
        if 0 <= value <= time.monotonic() + 1 and math.isfinite(value):
            return round(value, 2)
    except (IndexError, ValueError):
        pass


def _devices(root):
    # Count unbound functions, not kernel modules. A built-in driver does
    # not appear in /proc/modules. Absence of a binding is a hint only.
    groups = {}
    for dev in (root / "bus/pci/devices").glob("*"):
        code = _text(dev / "class").removeprefix("0x").lower()
        kind = FAMILIES.get(code[:4]) or FAMILIES.get(code[:2])
        if kind:
            counts = groups.setdefault(kind, [0, 0])
            counts[0] += 1
            counts[1] += int((dev / "driver").is_dir())
    for dev in (root / "bus/usb/devices").glob("*:*"):
        cls = _text(dev / "bInterfaceClass").lower()
        kind = {"01":"USB-Audio","03":"USB-Eingabe","e0":"USB-Funk"}.get(cls)
        if kind:
            counts = groups.setdefault(kind, [0, 0])
            counts[0] += 1
            counts[1] += int((dev / "driver").is_dir())
    return groups


def _record(event):
    with GUARD:
        if EVENTS and EVENTS[-1]["ereignis"] == event and time.monotonic()-EVENTS[-1]["sekunde"] < 15:
            return
        EVENTS.append(dict(sekunde=int(time.monotonic()), ereignis=event))


def observe(action, reply):
    # Never use request fields, exception text or diagnostic payloads as log messages.
    global _last_pair_error
    if not isinstance(action, str) or not isinstance(reply, dict):
        return
    if action in ("bt-status", "bt-pair", "bt-accept", "bt-reject", "bt-scan", "bt-stop", "bt-close"):
        reason = reply.get("pairError")
        if type(reason) is str and reply.get("ok") is True:
            # The same failure remains visible across polls until the controller
            # clears it. Only known internal categories may enter the USB report.
            with GUARD:
                if not reason:
                    _last_pair_error = None
                elif reason != _last_pair_error:
                    from zocko_bluetooth import PAIR_ERRORS
                    if reason in PAIR_ERRORS:
                        _last_pair_error = reason
                        summary = PAIR_ERRORS[reason].partition(".")[0]
                        EVENTS.append(dict(sekunde=int(time.monotonic()), ereignis=f"Bluetooth · {summary} ({reason})"))
            return
    labels = {"native-play":"Spielstart", "native-install":"Installation", "native-update-next":"Spielupdate",
              "bt-connect":"Bluetooth", "bt-pair":"Bluetooth-Kopplung",
              "audio-test":"Tontest", "audio-select":"Audioauswahl",
              "ota-install":"Systemupdate", "rom-usb-open":"USB-Spielespeicher",
              "session-resume":"Fortsetzen", "net-result":"Netztest", "connect":"Netzwerk"}
    if action in labels and reply.get("ok") is False:
        _record(labels[action] + " fehlgeschlagen")


def collect(base):
    import audio_output
    import hardware
    import pc_fan
    issues = []
    devices = _devices(SYS)
    for kind, (total, bound) in sorted(devices.items()):
        if bound < total:
            issues.append(f"{kind} · {total-bound} von {total} Gerätefunktionen ohne Treiberbindung")
    hw = hardware.request({"action":"hardware", "display":"current"})
    # Export only fixed device families and package names from the system
    # mapping. Never copy raw device labels, renderer strings or full inventory.
    manager = hw.get("hardwareManager") or {}
    missing = set()
    groups = {}
    for row in manager.get("devices", []):
        kind = row.get("kind")
        if kind not in ("Grafik", "Audio", "Netzwerk", "Bluetooth/Funk", "Bildausgabe", "Eingabe"):
            continue
        count = row.get("count", 1)
        if type(count) is not int or not 1 <= count <= 65535:
            continue
        entry = groups.setdefault(kind, [0, 0])
        entry[0] += count
        entry[1] += count if row.get("driver") else 0
        missing.update(row.get("missing", ()))
    if missing:
        import hardware_manager
        missing.intersection_update(hardware_manager.KNOWN_PACKAGES)
        if missing:
            issues.append("Treiberpakete fehlen · " + ", ".join(sorted(missing)))
    if manager.get("packageInventory") is False:
        issues.append("Paketliste des aktiven Systems nicht lesbar")
    for kind, (total, bound) in sorted(groups.items()):
        pci_total, pci_bound = devices.get(kind, (0, 0))
        if bound < total and pci_total == pci_bound:
            issues.append(f"{kind} · {total-bound} Funktionen ohne Treiber im Hardware Manager")
    if hw.get("accelerated") is False:
        issues.append("Software-Rendering statt GPU erkannt")
    try:
        audio = audio_output.request({"action":"audio-status"})
    except (OSError, RuntimeError, ValueError):
        audio = {}
    hdmi = [c for c in (SYS/"class/drm").glob("card*-HDMI-*/status") if _text(c)=="connected"]
    outputs = audio.get("outputs") or []
    chosen = next((o for o in outputs if o.get("id")==audio.get("selected")), None)
    if not audio.get("ok") or not outputs:
        issues.append("Kein erreichbarer Audioausgang")
    elif hdmi and not any(o.get("hdmi") for o in outputs):
        issues.append("HDMI-Bild erkannt, HDMI-Audio fehlt")
    elif audio.get("muted") or audio.get("volume")==0:
        issues.append("Audio stumm oder Lautstärke null")
    elif hdmi and not (chosen or {}).get("hdmi"):
        issues.append("HDMI verbunden, anderer Tonausgang aktiv")
    radios = sum(1 for _ in (SYS/"class/bluetooth").glob("hci[0-9]*"))
    if not radios:
        issues.append("Kein Bluetooth-Adapter gemeldet")
    if base.get("oom"):
        issues.append("Prozess wegen Speichermangel beendet")
    if base.get("emulator",{}).get("code") not in (0,None):
        issues.append("Letzter Emulator mit Fehler beendet")
    if base.get("dock") is False:
        issues.append("Controller-Leiste antwortet nicht")
    for item in issues:
        _record(item)
    with GUARD:
        events=list(EVENTS)
    def number(x):
        return x if type(x) in (float,int) and math.isfinite(x) else None
    def thermal():
        try:
            return number(pc_fan.cpu_rpm())
        except (ValueError, OSError):
            return None
    display=hw.get("display") or {}
    arch=os.uname().machine
    return dict(schema=1, utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                arch=arch if arch in ("aarch64","x86_64") else "other",
                treiber=devices, hinweise=issues, ereignisse=events,
                hardwareManager=dict(gruppen=groups, fehlendePakete=sorted(missing),
                                     paketliste=manager.get("packageInventory") is True),
                messwerte={key:number(base.get(key)) for key in
                            ("ram","cpu","pads","controllers","oom","cpuWait","ioWait","memoryWait")},
                bild={key:number(display.get(key)) for key in ("width","height","hz")},
                gpu=hw["accelerated"] if type(hw.get("accelerated")) is bool else None,
                hdmi=len(hdmi), hdmiTon=bool(chosen and chosen.get("hdmi")),
                tonAktiv=bool(audio.get("ok") and chosen and not audio.get("muted") and audio.get("volume")),
                bluetooth=radios, luefter=thermal(),
                start=dict(anzeige_s=_seconds(Path("/run/zocko-display-ready")),
                           logoAngefordert_s=_seconds(Path("/run/user/1000/zocko-logo-requested"))))


def export(report, system):
    """Reuse the verified, session-scoped USB measurement folder. Never write into ROMs."""
    import measurement_watch as usb
    import measurement_copy as files
    status=system(usb.STATUS)
    if not status.get("ok") or not status.get("active"):
        return dict(ok=False,error="Verbinde zuerst den USB-Spielespeicher mit dem Ordner ROMs.")
    temporary=not status.get("measurements")
    name="ZOCKO-Diagnose-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+os.urandom(4).hex()+".json"
    raw=(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
    if temporary:
        state=system(usb.START)
        if not (state.get("ok") and state.get("active") and state.get("measurements")):
            return dict(ok=False,error="Messordner nicht verfügbar. Spiele beenden und Schreibschutz prüfen.")
    restored=True
    try:
        with usb.LOCK,usb._target() as (fd,token):
            if files._copy(fd,token[0],name,raw)!="copied":
                raise OSError("Unpublished")
    finally:
        if temporary:
            restored=system(usb.STOP).get("ok") is True
    return dict(ok=True,file=name,restored=restored)


def request(data, diagnostics, system):
    if (os.getuid()!=1000 or os.geteuid()!=1000 or type(data) is not dict or
        data not in ({"action":"console-report"}, {"action":"console-export","confirm":"yes"})):
        return {"ok":False}
    try:
        report = collect(diagnostics())
        try:
            import slots
            report["version"]=slots.VERSION
        except (ImportError,AttributeError):
            pass
        if data["action"]=="console-report":
            return dict(ok=True,report=report)
        return export(report,system)
    except (OSError,ValueError,RuntimeError,ImportError):
        return dict(ok=False,error="Diagnose nicht abgeschlossen. Prüfe USB-Spielespeicher und Schreibschutz.")
