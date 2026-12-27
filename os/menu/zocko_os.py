"""Private interface between the ZOCKO kiosk and the OS. Run with python3 -I -B."""
import contextlib
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import time
import uuid

updates = None
bluetooth = None
last_usb = 0
USER = 1000
OS_ID = Path("/etc/zocko-id")
INTRO_MODE = Path.home() / ".config/zocko/intro-mode"
INTRO_MODES = ("sound", "silent", "static")
REAL_WII = Path.home() / ".config/zocko/real-wii-remote"
SOCKET = Path("/run/zocko-os.sock")
NETWORKS = Path("/etc/NetworkManager/system-connections")
NM = "/usr/bin/nmcli"
LIMIT = 1024
POWER = {"reboot": "/sbin/reboot", "off": "/sbin/poweroff"}


def start_bluetooth():
    """Runs only in the OS launcher, with normal user permissions."""
    global bluetooth
    if bluetooth is None and os.getuid() == USER and OS_ID.is_file():
        from zocko_bluetooth import Bluetooth
        bluetooth = Bluetooth()
        bluetooth.start()


def announce_usb():
    """Offer pre-attached compatible USB pads to BlueZ after explicit setup.

    The sixaxis plugin listens for hidraw add events. The initial event on
    cold boot can precede both bluetoothd and the user's agent. No device,
    path, or event name is accepted from a caller.
    """
    global last_usb
    from zocko_bluetooth import cable_nodes
    now = time.monotonic()
    if now - last_usb < 4:
        return {"ok": False}
    last_usb = now
    for node, _ in cable_nodes():
        with contextlib.suppress(OSError):
            (node / "uevent").write_text("add\n")
    return {"ok": True}


def nm(*args, wait=8):
    result = subprocess.run(
        [NM, "--colors", "no", "--wait", str(wait), *args],
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"},
        shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, timeout=wait + 3, check=True,
    )
    return result.stdout.decode("utf-8", "replace")


def valid_ssid(text):
    return bool(text and text.isprintable() and "\ufffd" not in text and len(text.encode()) <= 32)


def status():
    devices = nm("-t", "-f", "TYPE,STATE", "device", "status").splitlines()
    active = {d.partition(":")[0] for d in devices if d.endswith(":connected")}
    result = dict(ok=True, ethernet="ethernet" in active, wifi="wifi" in active,
                  radio=any(d.startswith("wifi:") for d in devices), networks=[])
    if not result["radio"]:
        return result
    rows = nm("-t", "-e", "yes", "-f", "IN-USE,SIGNAL,SECURITY,SSID",
              "device", "wifi", "list", "--rescan", "auto")
    found = {}
    for line in rows.splitlines():
        fields = line.split(":", 3)
        if len(fields) != 4:
            continue
        used, strength, security, escaped = fields
        ssid = re.sub(r"\\([:\\])", r"\1", escaped)
        if not valid_ssid(ssid) or not re.fullmatch(r"[0-9]{1,3}", strength):
            continue
        if used == "*":
            result["current"] = ssid
        if "802.1X" in security or "8021X" in security:
            continue
        if "WPA3" in security and "WPA2" not in security:
            kind = "sae"
        elif "WPA2" in security:
            kind = "wpa-psk"
        else:
            continue
        entry = dict(ssid=ssid, strength=min(int(strength), 100), kind=kind)
        if ssid not in found or found[ssid]["strength"] < entry["strength"]:
            found[ssid] = entry
    result["networks"] = sorted(found.values(), key=lambda row: -row["strength"])[:30]
    return result


def connect(ssid, password, kind):
    if (kind not in ("wpa-psk", "sae") or not valid_ssid(ssid)
            or not password.isprintable() or not 8 <= len(password.encode()) <= 63):
        return {"ok": False, "error": "Das WLAN-Passwort muss 8 bis 63 Byte lang sein."}
    # Each attempt has a fresh identity. Never overwrite another connection.
    key = str(uuid.uuid4())
    NETWORKS.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = NETWORKS / ("zocko-" + key + ".nmconnection")
    # NM keyfile accepts integer lists for the byte-array SSID. Only the PSK
    # uses GLib string escaping. Neither field is ever used in a command line.
    octets = "".join(str(byte) + ";" for byte in ssid.encode())
    psk = password.replace("\\", "\\\\").replace(" ", "\\s")
    profile = (f"[connection]\nid=ZOCKO-{key[:8]}\nuuid={key}\ntype=wifi\nautoconnect=false\n"
               f"[wifi]\nmode=infrastructure\nssid={octets}\nsecurity=802-11-wireless-security\n"
               f"[wifi-security]\nkey-mgmt={kind}\npsk={psk}\n"
               "[ipv4]\nmethod=auto\n[ipv6]\nmethod=auto\n")
    fd = os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(profile)
            out.flush()
            os.fsync(out.fileno())
        nm("connection", "load", str(file))
        nm("connection", "up", "uuid", key, wait=30)
        nm("connection", "modify", "uuid", key, "connection.autoconnect", "yes")
    except (OSError, subprocess.SubprocessError):
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            nm("connection", "delete", "uuid", key, wait=3)
        file.unlink(missing_ok=True)
        return {"ok": False, "error": "WLAN-Verbindung fehlgeschlagen. Prüfe das Passwort und die Signalstärke."}
    return {"ok": True}


def dispatch(request):
    if not isinstance(request, dict) or not all(isinstance(s, str) for s in request.values()):
        return {"ok": False}
    action = request.get("action")
    if request == {"action": "usb-announce"}:
        return announce_usb()
    if updates is not None and action and action.startswith("ota-"):
        try:
            return updates.handle(request)
        except ota.Failure as exc:
            return {"ok":False,"error":str(exc)}
    if set(request) == {"action"} and action == "status":
        return status()
    if set(request) == {"action", "ssid", "password", "kind"} and action == "connect":
        return connect(request["ssid"], request["password"], request["kind"])
    if action in POWER and request == {"action": action, "confirm": "yes"}:
        if updates is not None and updates.busy:
            return {"ok": False, "error":"Die Updateprüfung oder Installation läuft noch."}
        os.sync()
        subprocess.run([POWER[action]], check=True, timeout=8, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    return {"ok": False}


def handle(client):
    client.settimeout(3)
    _, uid, _ = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != USER:
        return
    try:
        incoming = client.recv(LIMIT + 1)
        if len(incoming) > LIMIT:
            return
        response = dispatch(json.loads(incoming.decode("utf-8")))
    except (ValueError, OSError, RecursionError, subprocess.SubprocessError):
        response = {"ok": False, "error": "Systemdienst nicht erreichbar. Bitte erneut versuchen."}
    client.sendall(json.dumps(response, ensure_ascii=False).encode("utf-8"))


def serve():
    if os.getuid() != 0:
        raise SystemExit("OS-Dienst benötigt Systemrechte.")
    global updates, ota
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import ota
    os.environ["PATH"]="/sbin:/bin:/usr/sbin:/usr/bin"
    os.umask(0o077)
    updates = ota.Updater()
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(SOCKET))
        SOCKET.chmod(0o600)
        os.chown(SOCKET, USER, -1)
        listener.listen(3)
        while True:
            client, _ = listener.accept()
            with client, contextlib.suppress(OSError):
                handle(client)


def set_real_wii(data):
    """Only the kiosk user writes this opt-in. Never forward it to the root service."""
    if (set(data) != {"action", "enabled"} or type(data["enabled"]) is not bool
            or os.getuid() != USER or not OS_ID.is_file()):
        return {"ok": False}
    try:
        if data["enabled"]:
            REAL_WII.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            if not REAL_WII.is_file():
                REAL_WII.touch(mode=0o600, exist_ok=False)
        else:
            REAL_WII.unlink(missing_ok=True)
        return {"ok": True, "realWii": REAL_WII.is_file()}
    except OSError:
        return {"ok": False, "error": "Die Wii-Einstellung konnte nicht gespeichert werden."}


def intro_setting(data):
    """The kiosk reads this user preference once at startup. Never invoke a player here."""
    if os.getuid() != USER or os.geteuid() != USER or not OS_ID.is_file():
        return {"ok": False}
    try:
        if data == {"action": "intro-status"}:
            mode = "sound"
            if not INTRO_MODE.is_symlink() and INTRO_MODE.is_file():
                with INTRO_MODE.open("rb") as source:
                    value = source.read(8).removesuffix(b"\n").decode("ascii", "replace")
                if value in INTRO_MODES:
                    mode = value
            return {"ok": True, "mode": mode}
        if (set(data) != {"action", "mode"} or data["action"] != "intro-set"
                or data["mode"] not in INTRO_MODES):
            return {"ok": False}
        INTRO_MODE.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        # A restart or write error must leave the previous preference intact.
        out = tempfile.NamedTemporaryFile(dir=INTRO_MODE.parent, delete=False)
        try:
            with out:
                out.write(data["mode"].encode("ascii") + b"\n")
                out.flush()
                os.fsync(out.fileno())
            os.replace(out.name, INTRO_MODE)
        finally:
            Path(out.name).unlink(missing_ok=True)
        return {"ok": True, "mode": data["mode"]}
    except OSError:
        return {"ok": False, "error": "Die Einstellung für das Startlogo ist nicht verfügbar."}


def request(data):
    """Called from the unprivileged launcher after checking origin and session."""
    if type(data) is not dict: return {"ok":False}
    action = data.get("action")
    if isinstance(action, str) and action.startswith("intro-"):
        return intro_setting(data)
    if action == "bt-real-wii":
        return set_real_wii(data)
    if isinstance(action, str) and action.startswith("bt-"):
        if bluetooth is None:
            return {"ok": False, "realWii": REAL_WII.is_file(),
                    "error": "Bluetooth ist in diesem Startmodus nicht verfügbar."}
        response = bluetooth.request(data)
        if action == "bt-status":
            response = dict(response, realWii=REAL_WII.is_file())
        if action == "bt-usb" and response.get("usbReady"):
            _system({"action": "usb-announce"})
        return response
    if action == "usb-announce":
        return {"ok": False}
    return _system(data)


def _system(data):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.settimeout(360 if isinstance(data, dict) and data.get("action")=="ota-grow" else 65)
            channel.connect(str(SOCKET))
            channel.sendall(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return json.loads(channel.recv(8192))
    except (ValueError, OSError):
        return {"ok": False, "error": "Systemdienst nicht erreichbar. Bitte erneut versuchen."}


if __name__ == "__main__":
    serve()
