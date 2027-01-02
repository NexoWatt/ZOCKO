"""Bluetooth HID setup for the OS launcher. Only the BlueZ daemon manages keys.

All D-Bus objects, timers and requests run on one GLib thread as the gaming
user. Pair/Connect are asynchronous so the UI can answer Agent1 challenges.
"""
from dataclasses import dataclass
from pathlib import Path
import contextlib
import hashlib
import os
import re
import secrets
import sys
import threading
import time

if __name__ == "__main__":
    # -I during the boot splash. Import only our installed sibling modules.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import player_slots
import pro_recovery

BLUEZ = "org.bluez"
ADAPTER, DEVICE, AGENT = [BLUEZ + "." + s + "1" for s in ("Adapter", "Device", "Agent")]
PROPS = "org.freedesktop.DBus.Properties"
OBJECTS = "org.freedesktop.DBus.ObjectManager"
PATH = "/org/zocko/Controller"
HID = "00001124-0000-1000-8000-00805f9b34fb"
HOG = "00001812-0000-1000-8000-00805f9b34fb"
PNP = "00001200-0000-1000-8000-00805f9b34fb"
HID_DEVICES = Path("/sys/bus/hid/devices")
RUNTIME = Path("/run/user/1000")
# BlueZ 5.88 plugins/sixaxis.c and profiles/input/sixaxis.h
CABLE = {"0268", "042f", "05c4", "09cc"}
# In seconds. Device.Connect gets its own deadline, plus a small watchdog
# allowance for a delayed D-Bus reply. Paging sleeping pads is serialized.
BACKOFF = (16, 30, 45, 60)
# A live link has a much shorter wake window than a sleeping pad. BlueZ
# can complete an existing ACL while another peer is still being paged.
PRO_BACKOFF = (8, 12, 16, 24)
# A single bonded pad that does not advertise can go back to sleep before
# the next idle page. Never overlap Connect, or accelerate paging of a
# second controller during play or when several peers share the radio.
IDLE_BACKOFF = (4,) * len(BACKOFF)
HID_DELAYS = (1, 3)
HID_TIMEOUT = 4
HID_GRACE = 2
HID_RESOLUTION_GRACE = 8  # bounded wait for ServicesResolved or Input1 after profile replies
HID_PARALLEL = 2
WAKE_GRACE = 0.4  # only for a saved controller initiating its own input link
SHORT_LINK = 30
LOSS_WINDOW = 60
REJOIN_WINDOW = 6
LOCAL_SETTLE = 2  # let a local BlueZ teardown finish before recovering a lost player
DRIVER_GRACE = 45  # Allow the kernel and the Pi HID fallback to finish probing.
# DS4: two-second probe poll, ten seconds before drivers_probe, then two
# three-second BlueZ feature requests. Any partial interface cancels repair.
DS4_DRIVER_GRACE = 20
# Allow the Pi's two three-second feature transactions to finish. A BlueZ
# discovery/Connect already in progress is separate from the two HID tries.
DS4_TIMEOUT = 9
DS4_BUSY_GRACE = 10
DS4_MODEL = re.compile(r"(?:usb|bluetooth):v054cp(05c4|09cc)d[0-9a-f]{4}", re.I)
# The OS also configures a 60-second BlueZ timeout in case the kiosk exits.
PAIR_WINDOW = 55
PAIR_RETRY = 0.8
PAIR_ERRORS = {
    "AuthenticationRejected": "Kopplung abgelehnt. Kopplungsmodus am Gerät erneut starten.",
    "AuthenticationCanceled": "Kopplung wurde abgebrochen. Kopplungsmodus erneut starten.",
    "AuthenticationFailed": "Gerätebestätigung fehlgeschlagen. Kopplungsmodus erneut starten.",
    "AuthenticationTimeout": "Zeit für die Bestätigung abgelaufen. Kopplungsmodus erneut starten.",
    "ConnectionAttemptFailed": "Gerät antwortet nicht. Kopplungsmodus starten und erneut suchen.",
    "NotReady": "Bluetooth ist noch nicht bereit. Kurz warten und erneut versuchen.",
    "InProgress": "Bluetooth ist noch beschäftigt. Kurz warten und erneut koppeln.",
    "Busy": "Bluetooth ist noch beschäftigt. Kurz warten und erneut koppeln.",
    "NoReply": "Keine Antwort auf die Kopplung. Kopplungsmodus starten und erneut suchen.",
    "Window": "Kopplung konnte nicht gestartet werden. Bluetooth-Adapter prüfen.",
    "Changed": "Gerät nicht mehr verfügbar. Erneut suchen und das gewünschte Gerät wählen.",
    "Storage": "Kopplung konnte nicht gespeichert werden. Erneut verbinden.",
    "Bond": "Kopplung nicht dauerhaft bestätigt. Kopplungsmodus starten und erneut suchen.",
    "Failed": "Kopplung fehlgeschlagen. Kopplungsmodus starten und erneut suchen.",
}
CONNECT_TIMEOUT = 12
RADIO_GAP = 8
ADDRESS = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")


def label(name):
    return "".join(c for c in str(name) if c.isprintable()).strip()[:60] or "Eingabegerät"


def cable_nodes(base=Path("/sys/class/hidraw")):
    for node in base.glob("hidraw[0-9]*"):
        with contextlib.suppress(OSError, ValueError):
            data = (node / "device/uevent").read_text(errors="replace")
            match = re.search(r"^HID_ID=0003:0000054C:0000([0-9A-F]{4})$", data, re.I | re.M)
            if match and match[1].lower() in CABLE:
                yield node, match[1].lower()


def inputs(base=Path("/sys/class/input"), udev=Path("/run/udev/data")):
    """Summarize attached devices from udev metadata, never read keystrokes."""
    result = []
    for node in sorted(base.glob("event[0-9]*")):
        try:
            flags = (udev / ("c" + (node / "dev").read_text().strip())).read_text().splitlines()
            kind = next((k for flag, k in (("JOYSTICK", "pad"), ("KEYBOARD", "keyboard"), ("MOUSE", "mouse"))
                         if "E:ID_INPUT_" + flag + "=1" in flags), None)
            if kind:
                bus = (node / "device/id/bustype").read_text().strip()
                name = label((node / "device/name").read_text(errors="replace"))
                if kind == "pad" and re.fullmatch(r"ZOCKO (?:Pro Controller [0-9]+|Player [1-4])", name):
                    continue  # Chromium proxy. The physical player slot reports the actual bus.
                result.append(dict(name=name,
                                   bus={"0003": "usb", "0005": "bluetooth"}.get(bus, "other"), kind=kind))
        except OSError:
            continue
    return result[:24]


def nintendo_pad(p):
    # A name only affects presentation and the follow-up HID connection.
    # Trust still requires selection and successful pairing by BlueZ.
    return any(re.fullmatch(r"Nintendo RVL-CNT-01(?:-TR)?|Joy-Con \([LR]\)", str(p.get(key, "")), re.I)
               for key in ("Name", "Alias"))


def pro_model(p):
    return bool(re.fullmatch(r"(?:usb|bluetooth):v057ep2009d[0-9a-f]{4}", str(p.get("Modalias", "")), re.I))


def pro_controller(p):
    # Names can select a retry schedule, never grant trust or authorize
    # reconnect on their own.
    names = [str(p.get(key, "")).strip() for key in ("Name", "Alias")]
    hid = any(str(uuid).lower() in (HID, HOG) for uuid in p.get("UUIDs", ()))
    if p.get("UUIDs") and not hid:
        return False
    return pro_model(p) or any((name.lower() == "ggiking" and (hid or gamepad_class(p))) or
               re.fullmatch(r"(?:(?:Nintendo|GGiking) )?(?:Wireless )?(?:Switch )?Pro Controller"
                            r"|GGiking (?:Wireless )?(?:Controller|Gamepad)", name, re.I)
               for name in names)


def gamepad_class(p):
    cls = int(p.get("Class", 0))
    return (p.get("Icon") in ("input-gaming", "input-joystick")
            or int(p.get("Appearance", 0)) in (963, 964)
            or (cls & 0x1f00 == 0x0500 and cls & 60 in (4, 8)))


def wireless_controller(p):
    """Identify DS4 hardware or a gamepad advertising the same wireless name.

    Third-party pads may not publish a PnP ID. Never use a user-edited
    Alias or a name alone to select a profile repair.
    """
    model = str(p.get("Modalias", ""))
    if DS4_MODEL.fullmatch(model):
        return True
    return (gamepad_class(p) and not re.match(r"(?:usb|bluetooth):v(?:054c|057e)", model, re.I)
            and bool(re.fullmatch(r"(?:ACEGAMER )?Wireless Controller", str(p.get("Name", "")).strip(), re.I)))


def reconnectable(p):
    # CablePairing alone identifies an approved USB setup, not necessarily
    # a completed wireless bond. Never initiate pairing in the background.
    if (p.get("Blocked") or not p.get("Trusted") or not (p.get("Paired") or p.get("Bonded"))
            or kind_of(p) != "pad" or temporary_pad(p)):
        return False
    # BlueZ may not have populated UUIDs yet on boot. Require a gamepad
    # class or a known model in that case, never just a generic name match.
    services = p.get("UUIDs", ())
    if services and not ((wireless_controller(p) or pro_model(p))
                         and {str(uuid).lower() for uuid in services} == {PNP}):
        return any(str(uuid).lower() in (HID, HOG) for uuid in services)
    return (gamepad_class(p) or nintendo_pad(p) or pro_model(p) or wireless_controller(p)
            or p.get("Name") == "Wireless Controller"
            or bool(p.get("CablePairing")))


def device_properties(row):
    """BlueZ can register classic Input1 before its cached UUIDs are visible."""
    device = row[DEVICE]
    interface = row.get(BLUEZ + ".Input1")
    if interface is None:
        return device
    uuids = {str(uuid).lower() for uuid in device.get("UUIDs", ())}
    if HOG in uuids or device.get("AddressType") == "random":
        return device
    # Keep other advertised services, even when the cache is incomplete.
    # This evidence is internal, never supplied by the UI.
    mode = interface.get("ReconnectMode")
    return dict(device, UUIDs=sorted(uuids | {HID}),
                _classic_input=mode in ("none", "host", "device", "any"),
                _pad_initiates=mode in ("device", "any"),
                _no_host_reconnect=mode in ("device", "none"))


def classic_controls(p):
    cls = int(p.get("Class", 0))
    return (p.get("AddressType", "public") == "public"
            and p.get("Icon") not in ("input-keyboard", "input-mouse")
            and int(p.get("Appearance", 0)) not in (961, 962)
            and not (cls & 0x1f00 == 0x0500 and cls & 0xc0))


def classic_pad(p):
    """Only request BR/EDR HID for an identified pad, never HOG or mixed LE."""
    uuids = {str(uuid).lower() for uuid in p.get("UUIDs", ())}
    return HID in uuids and HOG not in uuids and classic_controls(p) and reconnectable(p)


def incomplete_wireless(p):
    """A known DS4-style or identified Pro link before SDP exposes HID."""
    return (p.get("Connected") and p.get("Bonded") and p.get("AddressType") == "public"
            and (wireless_controller(p) or pro_model(p)) and reconnectable(p)
            and not {str(u).lower() for u in p.get("UUIDs", ())} - {PNP}
            and classic_controls(p))


@dataclass(frozen=True)
class InputStatus:
    state: str
    unbound: tuple | None = None  # Verified Switch Pro or DS4 node, never sent to the UI.


def input_status(address):
    """Distinguish a missing Bluetooth HID link from an incomplete Linux probe.

    BlueZ sets HID_UNIQ to the remote peer and HID_PHYS to the local adapter.
    Never infer a peer from a controller name, probe order or input node number.
    """
    try:
        found = None
        for node in HID_DEVICES.iterdir():
            if not node.name.startswith("0005:"):
                continue
            info = (node / "uevent").read_text()
            peers = re.findall(r"^HID_UNIQ=(.*)$", info, re.M)
            peer = player_slots._address(peers[0]) if len(peers) == 1 else None
            if not peer:
                return InputStatus("initializing")
            if peer == address:
                if found is not None:
                    return InputStatus("initializing")
                found = node, info
        if not found:
            return InputStatus("missing")
        node, info = found
        entries = {item.name for item in node.iterdir()}
        if "input" in entries:
            for source in (node / "input").iterdir():
                if not re.fullmatch(r"input[0-9]+", source.name):
                    continue
                keys = player_slots._bits(source / "capabilities/key")
                axes = player_slots._bits(source / "capabilities/abs")
                if not player_slots.playable(keys, axes):
                    continue
                for event in source.iterdir():
                    if re.fullmatch(r"event[0-9]+", event.name):
                        if not player_slots._readable(player_slots.DEV / event.name):
                            return InputStatus("permission")
                        return InputStatus("initializing")  # Newer than our player snapshot.
            return InputStatus("unsupported")
        if entries.intersection(("driver", "hidraw", "leds", "power_supply")) or re.search(r"^DRIVER=", info, re.M):
            return InputStatus("initializing")
        # Use the same read-only identity check as the root probe. In
        # particular, a DS4 on USB may still lack its own player seat.
        candidate = pro_recovery._candidate(node)
        if candidate and candidate[1] == address:
            return InputStatus("driver", (node.name, candidate[0]))
        return InputStatus("driver")
    except (OSError, ValueError):
        return InputStatus("initializing")


def _wireless_player(pad):
    # A translated Pro controller reports BUS_USB on its virtual node.
    return pad["bus"] == 5 or bool(pad.get("wireless") and pad.get("proxy"))


def player_links(devices, *, refresh=False, pads=None):
    """Match physical controllers by address, never by name, count or index.

    A missing key means unknown, None means a pad link without a player.
    Never redial a working controller whose driver omits its address.
    """
    if pads is None:
        try:
            pads = player_slots.snapshot(refresh=refresh)
        except (OSError, ValueError):
            return {}, set(), {}
    # The Pro proxy presents XInput on a virtual USB bus. Match the physical
    # Bluetooth source, keeping it distinct from a genuinely wired player.
    wired = {pad["address"] for pad in pads
             if pad["bus"] == 3 and not pad.get("wireless") and pad.get("address")}
    wireless = [pad for pad in pads if _wireless_player(pad)]
    unknown = any(not pad.get("address") for pad in wireless)
    links, waiting = {}, {}
    for p in devices:
        address = p["Address"]
        if not p.get("Connected") or kind_of(p) != "pad" or address in wired:
            continue
        matching = [pad["id"] for pad in wireless if pad.get("address") == address]
        if len(matching) == 1:
            links[address] = matching[0]
        elif not matching and not unknown and not nintendo_pad(p):
            links[address] = None
            waiting[address] = input_status(address)
    return links, wired, waiting


@dataclass
class MissingInput:
    due: float
    discovery: bool = False
    attempts: int = 0
    busy: int = 0
    acknowledged: int = 0
    deferred: bool = False
    unavailable: bool = False
    resolve_until: float = 0
    unbound: tuple | None = None
    reconnect: bool = False
    pending: tuple | None = None
    action: str = "request"
    response: str = ""
    discovery_until: float = 0
    transport_errors: int = 0
    target: tuple | None = None

    def stalled(self, p):
        # A DS4-compatible peer can go from busy to already connected
        # while the Linux device is still missing. Count only known channel
        # failures for a verified Pi DS4. InProgress never counts as EBUSY.
        n = len(HID_DELAYS)
        return (n in (self.busy, self.acknowledged) or
                (self.target is not None and self.transport_errors and
                 self.busy + self.acknowledged + self.transport_errors == n) or
                (self.busy + self.acknowledged == n and wireless_controller(p)))


def ds4_error(name, detail):
    """BlueZ 5.88 classic connection replies. Never forward a raw message."""
    if name in (BLUEZ + ".Error.AuthenticationFailed", BLUEZ + ".Error.AuthenticationRejected"):
        return "auth"
    if name in ("org.freedesktop.DBus.Error.NoReply", "org.freedesktop.DBus.Error.Timeout"):
        return "timeout"
    if name != BLUEZ + ".Error.Failed":
        return "error"
    return {
        "br-connection-key-missing": "auth",
        "br-connection-page-timeout": "timeout",
        "br-connection-timeout": "timeout",
        "br-connection-refused": "refused",
        "br-connection-bad-socket": "socket",
        "br-connection-aborted-by-remote": "interrupted",
        "br-connection-aborted-by-local": "interrupted",
        "br-connection-unknown": "unknown",
    }.get(detail, "error")


@dataclass
class DroppedLink:
    reason: str
    until: float
    retry_until: float
    retry_after: float = 0
    player: bool = False


def sole_hid(p):
    """Only consider an exclusive, bonded classic HID for link repair."""
    services = {str(uuid).lower() for uuid in p.get("UUIDs", ())}
    return (classic_pad(p) and p.get("Connected") and p.get("Bonded")
            and p.get("AddressType") == "public" and not services - {HID, PNP})


def single_hid_link(p):
    return sole_hid(p) and (p.get("ServicesResolved") or p.get("_classic_input"))


def already_connected(name, detail):
    # BlueZ 5.88 src/error.c maps asynchronous EISCONN / EALREADY to
    # Error.Failed with this BR/EDR reason. Neither form proves input.
    return (name == BLUEZ + ".Error.AlreadyConnected" or
            (name == BLUEZ + ".Error.Failed" and detail == "br-connection-already-connected"))


def still_stalled(p, unbound=None):
    """Recheck either a half-open classic link or the same unbound HID node.

    Require a known model or a matching wireless gamepad if no HID is present. A kernel-confirmed
    Switch Pro or DS4 may lack a cached Modalias. On a reconnect BlueZ 5.88 uses
    cached SDP for ConnectProfile, but ServicesResolved indicates a fresh
    service discovery and can stay false until after profile activation.
    Never disturb a raw client, another profile or a newly registered pad.
    """
    address = p["Address"]
    if not single_hid_link(p):
        return False
    if unbound:
        model = pro_recovery.PAD.fullmatch(unbound[0])
        if not model:
            return False
        vendor, product = model[1].split(":")
        if p.get("Modalias") and not re.fullmatch(
                rf"(?:usb|bluetooth):v{vendor}p{product}d[0-9a-f]{{4}}", str(p["Modalias"]), re.I):
            return False
    elif not (pro_model(p) or wireless_controller(p)):
        return False
    links, _, waiting = player_links((p,), refresh=True)
    expected = InputStatus("driver", unbound) if unbound else InputStatus("missing")
    return links == {address: None} and waiting.get(address) == expected


def claim_stalled_pad(p, unbound=None):
    if not still_stalled(p, unbound):
        return False
    address = p["Address"]
    try:
        # /run is fresh at boot and survives kiosk and bluetoothd restarts.
        token = hashlib.blake2s(address.encode(), digest_size=16).hexdigest()
        (RUNTIME / ("zocko-bt-reset-" + token)).touch(mode=0o600, exist_ok=False)
    except (OSError, ValueError):
        return False
    return True


def kind_of(p):
    if nintendo_pad(p):
        return "pad"
    icon = str(p.get("Icon", ""))
    appearance = int(p.get("Appearance", 0))
    cls = int(p.get("Class", 0))
    minor = cls & 252 if cls & 0x1f00 == 0x0500 else 0
    if gamepad_class(p):
        return "pad"
    if icon == "input-keyboard" or appearance == 961 or minor & 64:
        return "keyboard"
    if icon == "input-mouse" or appearance == 962 or minor & 128:
        return "mouse"
    if pro_controller(p) or pro_model(p) or wireless_controller(p) or p.get("CablePairing") or re.search(r"controller|gamepad|joystick|dualshock|dualsense|joy.con|xbox|8bitdo",
                                         str(p.get("Name", "")), re.I):
        return "pad"
    if {HID, HOG}.intersection(p.get("UUIDs", ())) or appearance == 960 or cls & 0x1f00 == 0x0500:
        return "other"
    return None


def saved(p):
    return bool(p.get("Paired") or p.get("Bonded") or p.get("CablePairing"))


def classic_pair(p):
    # Recovery and direct profile requests are classic only.
    return (kind_of(p) == "pad" and not p.get("CablePairing") and classic_controls(p)
            and not any(str(u).lower() == HOG for u in p.get("UUIDs", ())))


def temporary_pad(p):
    # Older agents may omit Bonded. Never infer a failed bond from an ACL.
    # On LE too, Paired may briefly be true before authentication fails.
    return bool(p.get("Paired") and "Bonded" in p and not p["Bonded"]
                and kind_of(p) == "pad" and not p.get("CablePairing"))


def selected_wireless(p):
    # This exception for incomplete SDP data is for explicit recovery only.
    # Never extend unattended profile or disconnect jobs to a name match.
    return wireless_controller(p) or (not p.get("Class") and not p.get("Icon")
            and not p.get("Modalias") and HID in {str(u).lower() for u in p.get("UUIDs", ())}
            and bool(re.fullmatch(r"(?:ACEGAMER )?Wireless Controller", str(p.get("Name", "")).strip(), re.I)))


def restart_pair(p, status):
    # Only an explicit Pair may retire a session-only classic ACL.
    # Do not disturb partial or composite inputs.
    services = {str(u).lower() for u in p.get("UUIDs", ())}
    return (temporary_pad(p) and classic_pair(p) and p.get("Connected") and p.get("AddressType") == "public"
            and (p.get("ServicesResolved") or p.get("_classic_input"))
            and HID in services and services <= {HID, PNP}
            and selected_wireless(p) and status == InputStatus("missing"))


def failure(message):
    return {"ok": False, "error": message}


def offline():
    return dict(ok=True, available=False, powered=False, scanning=False, usbReady=False, busy=False,
                message="Kein Bluetooth-Adapter bereit. USB funktioniert weiterhin.", inputs=inputs(),
                devices=[], prompt=None)


class Controller:
    """State is scoped to the current adapter and the ZOCKO session."""
    def __init__(self, transport, paused=None):
        self.io = transport
        self.pi5 = Path("/etc/pi5").is_file()
        self.ds4_connecting = {}
        self.ds4_restore = {}
        self.adapter = self.pending = self.challenge = None
        self.pair_adapter = None
        self.resolved_identity = None
        self.pair_error = ""
        self.held_hid = None
        self.devices = {}
        self.connected_pads = {}
        self.incoming = {}
        self.new_bonds = {}
        self.scan_end = self.usb_end = 0
        self.message = ""
        self.powered = False
        self.retries = {}
        self.advertised = {}
        self.auth_failed = set()
        self.link_start = {}
        self.played = set()
        self.dropped = {}
        self.profiles = {}
        self.restore = {}
        self.paused = set() if paused is None else paused
        self.background = None
        self.next_attempt = 0
        self.discovering = False
        self.started = time.monotonic()
        self.boot_until = self.started + 17 if (RUNTIME / "zocko-bt-boot/active").is_dir() else 0

    def pi_ds4(self, p):
        # A Bluetooth PnP record may use the USB vendor namespace. Never
        # opt a pad into Pi-specific recovery based on a display name.
        if self.pi5 and classic_controls(p) and all(
                str(u).lower() in (HID, PNP) for u in p.get("UUIDs", ())):
            match = DS4_MODEL.fullmatch(str(p.get("Modalias", "")))
            if match:
                return match[1].upper()
        return None

    def _connect(self, path, done, failed, timeout):
        """Track the original Device1.Connect past Connected=true on Pi.

        BlueZ raises Connected for the ACL before HID finishes. The menu
        and radio scheduler can move on, but that same pad must not race
        its own host request. Late replies cannot unlock a newer request.
        """
        p = self.devices[path]
        model = self.pi_ds4(p)
        if not model:
            return self.io.invoke(path, "Connect", done, failed, timeout=timeout)
        address = p["Address"]
        job = (path, model, time.monotonic() + timeout + 2)
        self.ds4_connecting[address] = job

        def finish(error=None):
            if self.ds4_connecting.get(address) is job:
                self.ds4_connecting.pop(address)
                if error is not None and ds4_error(
                        getattr(error, "get_dbus_name", lambda: None)(),
                        getattr(error, "get_dbus_message", lambda: None)()) == "auth":
                    self.auth_failed.add(address)
                    self.restore.pop(address, None)
            if error is None:
                done()
            else:
                failed(error)

        try:
            self.io.invoke(path, "Connect", finish, finish, timeout=timeout)
        except Exception as exc:
            finish(exc)

    def boot_busy(self, now):
        if self.boot_until > now and (RUNTIME / "zocko-bt-boot/active").is_dir():
            return True
        self.boot_until = 0
        return False

    def cancel_challenge(self, reject=True):
        if self.challenge:
            data, path, done, denied, until = self.challenge
            self.challenge = None
            if reject and denied:
                denied()

    def agent_cancelled(self):
        # A cancelled confirmation is not a user's approval, even when a
        # late Pair reply or a Bonded notification follows the cancellation.
        confirm = self.challenge and self.challenge[0]["mode"] == "confirm"
        self.cancel_challenge(False)
        self.held_hid = None
        if confirm and self.pending and self.pending[0] in ("pair", "bond"):
            self._pair_failure("AuthenticationCanceled")

    def _same_target(self, path, address, private_le):
        peer = self.devices.get(path, {})
        current = peer.get("Address")
        if (not current or peer.get("Blocked")
                or sum(p["Address"] == current for p in self.devices.values()) != 1):
            return False
        # A private address may resolve while the original Pair call and
        # its user confirmation are both outstanding. Pin the first change.
        if private_le and current != address and not self.resolved_identity:
            self.resolved_identity = current
        return current == (self.resolved_identity or address)

    def stop_search(self):
        if self.scan_end:
            self.scan_end = 0
            with contextlib.suppress(Exception):
                self.io.call(self.adapter, ADAPTER, "StopDiscovery")
        self.usb_end = 0

    def _close_pairing(self):
        adapter, self.pair_adapter = self.pair_adapter, None
        self.resolved_identity = None
        if adapter:
            # Retry a lost Set via the idle policy in refresh. BlueZ also
            # has its own PairableTimeout in case the process disappears.
            with contextlib.suppress(Exception):
                self.io.set(adapter, ADAPTER, "Pairable", False)

    def _pair_failure(self, reason):
        self.cancel_challenge()
        self._finish_hid()
        self.pending = None
        self._close_pairing()
        self.pair_error = reason if reason in PAIR_ERRORS else "Failed"
        self.message = PAIR_ERRORS[self.pair_error]

    def stop(self):
        self.stop_search()
        self._close_pairing()
        self._finish_hid()
        self.pair_error = ""
        self.cancel_challenge()
        self.message = ""
        # A manual input repair was requested on an already connected
        # controller. Leaving the menu must never tear down that link.
        if self.pending and self.pending[0] in ("input", "bond", "retry", "usb", "reopen"):
            self.pending = None
        if self.pending and self.pending[0] in ("pair", "connect"):
            method = "CancelPairing" if self.pending[0] == "pair" else "Disconnect"
            _, path, _, address = self.pending[:4]
            self.pending = None
            with contextlib.suppress(Exception):
                # BlueZ 5.88 src/device.c:cancel_pairing can UNPAIR if Pair
                # already completed. Check again after closing the adapter,
                # including on a user abort or an adapter change.
                peer = self.io.objects().get(path, {}).get(DEVICE, {})
                if (peer.get("Address") != address or peer.get("Blocked")
                        or (method == "CancelPairing" and peer.get("Bonded", peer.get("Paired")))
                        or (method == "Disconnect" and peer.get("Connected"))):
                    return
                self.io.call(path, DEVICE, method)

    def refresh(self, *, settle=True, tree=None):
        now = time.monotonic()
        if tree is None:
            tree = self.io.objects()
        adapters = sorted(path for path, obj in tree.items() if ADAPTER in obj)
        active = [p for p in adapters if tree[p][ADAPTER].get("Powered")
                  and tree[p][ADAPTER].get("PowerState", "on") == "on"]
        choices = active or adapters
        current = self.adapter if self.adapter in choices else next(iter(choices), None)
        if (len(active) > 1 and not (self.pending or self.pair_adapter or self.challenge or self.scan_end
                                     or self.usb_end or self.background)):
            # An external dongle may own the bond, even when hci0 is powered.
            # Prefer a live HID connection, then a saved device. Keep ties
            # stable and never move a running setup to a different radio.
            def preference(adapter):
                rank = 0
                for path, obj in tree.items():
                    p = obj.get(DEVICE)
                    if (p and path.startswith(adapter + "/dev_") and not p.get("Blocked")
                            and ADDRESS.fullmatch(str(p.get("Address", ""))) and kind_of(p)):
                        # A keyboard on hci0 must not indefinitely mask the
                        # bonded pad on hci1. Keep a playing gamepad first.
                        rating = 2 if p.get("Connected") else int(saved(p))
                        if kind_of(p) == "pad":
                            if p.get("Connected"):
                                rating = 4
                            elif reconnectable(p) and p["Address"] not in self.paused:
                                rating = 3
                        rank = max(rank, rating)
                return rank, adapter == self.adapter
            current = max(active, key=preference)
        if current != self.adapter or (current in active) != self.powered:
            self.ds4_connecting.clear()
            self.ds4_restore.clear()
        if current != self.adapter:
            self.stop()
            self.adapter, self.pending = current, None
            self.retries.clear()
            self.advertised.clear()
            self.auth_failed.clear()
            self.link_start.clear()
            self.played.clear()
            self.dropped.clear()
            self.profiles.clear()
            self.restore.clear()
            self.connected_pads.clear()
            self.incoming.clear()
            self.new_bonds.clear()
            self.background = None
            self.started = now
        props = tree.get(current, {}).get(ADAPTER, {})
        powered = current in active
        if powered != self.powered:
            self.retries.clear()
            self.advertised.clear()
            self.auth_failed.clear()
            self.link_start.clear()
            self.played.clear()
            self.dropped.clear()
            self.profiles.clear()
            self.restore.clear()
            self.connected_pads.clear()
            self.incoming.clear()
            self.new_bonds.clear()
            self.background = None
            self.started = now
        self.powered = powered
        self.discovering = bool(props.get("Discovering"))
        previous = self.devices
        self.devices = {
            str(path): device_properties(row) for path, row in tree.items()
            if current and DEVICE in row and path.startswith(current + "/dev_")
            and ADDRESS.fullmatch(str(row[DEVICE].get("Address", "")))}
        # Keep arrival order across refreshes even if BlueZ reorders its object tree.
        connected = {p["Address"]: None for p in self.devices.values()
                     if powered and p.get("Connected") and not p.get("Blocked") and kind_of(p) == "pad"}
        for address, (path, model, until) in list(self.ds4_connecting.items()):
            peer = self.devices.get(path, {})
            if (now >= until or peer.get("Address") != address or self.pi_ds4(peer) != model
                    or not reconnectable(peer) or address in self.paused
                    or (address in self.connected_pads and address not in connected)):
                self.ds4_connecting.pop(address)
        for path, p in self.devices.items():
            address = p["Address"]
            pi_wake = (address not in self.connected_pads and self.pi_ds4(p)
                       and (p.get("_pad_initiates") or not p.get("_classic_input")))
            if address in connected and (path not in previous or pi_wake):
                # The ACL can already be up at agent startup, or appear via
                # InterfacesAdded without a separate Connected signal. A
                # Pi status read can also beat that signal for a known pad.
                if ((pi_wake or p.get("_pad_initiates")) and p.get("Bonded")
                        and p.get("Trusted") and wireless_controller(p)):
                    self.incoming.setdefault(address, now + WAKE_GRACE)
            elif (powered and not p.get("Connected") and address in self.link_start
                  and now - self.link_start[address] <= SHORT_LINK and address not in self.dropped):
                # Some transports expose just the property transition. A
                # specific Disconnected reason consumes link_start first.
                self.disconnected(path, BLUEZ + ".Reason.Unknown")
        self.connected_pads = {a: None for a in self.connected_pads if a in connected}
        self.connected_pads.update(connected)
        self.link_start = {a: self.link_start.get(a, now) for a in connected}
        self.played.intersection_update(connected)
        self.dropped = {a: drop for a, drop in self.dropped.items() if drop.until > now}
        for address in connected:
            if address in self.dropped:
                self.dropped[address].retry_until = 0
        self.incoming = {a: t for a, t in self.incoming.items() if a in connected and t > now}
        self.new_bonds = {key: t for key, t in self.new_bonds.items() if key[1] in connected and t > now}
        self.profiles = {a: profile for a, profile in self.profiles.items() if a in connected}
        if not current:
            return
        # BlueZ maps Pairable to MGMT_SETTING_BONDABLE. Linux can force
        # SSP to no-bonding even as initiator if we clear it during Pair.
        # Stay non-discoverable and scope the exception to the one radio.
        for adapter in adapters:
            for key in ("Discoverable", "Pairable"):
                if key == "Pairable" and adapter == self.pair_adapter:
                    continue
                if tree[adapter][ADAPTER].get(key):
                    self.io.set(adapter, ADAPTER, key, False)
        if self.pending and self.pending[0] in ("pair", "retry"):
            action, path, started, address = self.pending[:4]
            peer = self.devices.get(path, {})
            if not powered or not self._same_target(path, address, self.pending[5]):
                self.pending = None  # never cancel a replacement
                self._pair_failure("Changed")
            elif (settle and not self.challenge and self.pending[4] and peer.get("Address") == address
                  and peer.get("Bonded") and peer.get("Paired") and classic_pair(peer)):
                # The last poll can be the timeout itself. A confirmed bond
                # on the exact selected pad wins over a missing Pair reply.
                self._close_pairing()
                self.pending = ("bond", path, now + 6, address, False, 0)
            elif now >= started + PAIR_WINDOW or not props.get("Pairable"):
                self.stop()
                self._pair_failure("NoReply" if now >= started + PAIR_WINDOW else "Window")
        if self.scan_end and now >= self.scan_end:
            self.stop_search()
            self.message = "Suche beendet. Bei Bedarf erneut suchen."
        if self.usb_end and now >= self.usb_end:
            self.usb_end = 0
            self.message = "USB-Kopplung beendet."
        if self.challenge and now >= self.challenge[4]:
            self.stop()
            self.pair_error = "AuthenticationTimeout"
            self.message = "Die Bestätigung ist abgelaufen."
        if self.pending and self.pending[0] == "connect":
            _, path, _, address = self.pending
            peer = self.devices.get(path, {})
            if peer.get("Address") != address:
                self.pending = None
            elif peer.get("Connected") and reconnectable(peer):
                # The ACL can be ready long before Device1.Connect replies.
                # Don't cancel that link at menu close or block other pads.
                self.pending = None
                self.message = "Bluetooth verbunden."
                if incomplete_wireless(peer) and address not in self.ds4_connecting:
                    self.profiles[address] = MissingInput(float("inf"), discovery=True, action="failed")
        if self.pending and self.pending[0] == "bond":
            # BlueZ can replace an LE private address with the identity
            # address on the same Device1 object. Follow that transition
            # once, never a different path, a second change or a duplicate.
            _, path, until, address, private_le, le_until = self.pending
            device = self.devices.get(path, {})
            if (not powered or now >= until or not self._same_target(path, address, private_le)
                    or (self.pair_adapter and not props.get("Pairable")) or kind_of(device) != "pad"):
                self._pair_failure("Bond")
            elif device["Address"] != address:
                self.pending = ("bond", path, until, device["Address"], False, le_until)
        if not settle:
            return
        if self.pending and self.pending[0] == "usb":
            _, path, until, address = self.pending
            peer = self.devices.get(path, {})
            if (not powered or now >= until or peer.get("Address") != address or peer.get("Blocked")):
                self.pending = None
                self.message = "USB-Kopplung fehlgeschlagen. Datenkabel prüfen und erneut einstecken."
            elif peer.get("CablePairing"):
                self.io.set(path, DEVICE, "Trusted", True)
                self.paused.discard(address)
                self.message = "Per USB gekoppelt. Kabel abziehen und die PS-Taste drücken."
                self.pending = None
        if self.pending and self.pending[0] == "reopen":
            _, path, until, address = self.pending
            peer = self.devices.get(path, {})
            if (not powered or peer.get("Address") != address or peer.get("Blocked")
                    or peer.get("AddressType") != "public" or not classic_pair(peer)
                    or not selected_wireless(peer) or "Bonded" not in peer or peer["Bonded"]
                    or {str(u).lower() for u in peer.get("UUIDs", ())} - {HID, PNP}
                    or not self._pair_target_free(peer)):
                self._pair_failure("Changed")
            elif now >= until:
                self._pair_failure("Bond")
            elif not peer.get("Connected") and not peer.get("Paired"):
                self._begin_pair(path)
        if self.pending and self.pending[0] == "retry" and not self.challenge:
            _, path, started, address, pad, private_le, retry_at = self.pending
            peer = self.devices.get(path, {})
            if now >= retry_at:
                if (not pad or private_le or not wireless_controller(peer) or not classic_controls(peer)
                        or kind_of(peer) != "pad" or peer.get("Bonded")
                        or not self._pair_target_free(peer)):
                    self._pair_failure("Changed")
                else:
                    self._send_pair(path, started, retried=True)
        if self.pending and self.pending[0] == "bond":
            # Pair() can finish before BlueZ publishes the final properties.
            # Never initiate a new pairing or trust an unrelated link here.
            job = self.pending
            path = job[1]
            device = self.devices[path]
            if not self.challenge and (device.get("Bonded") or (device.get("Paired") and "Bonded" not in device)):
                self.pending = None
                self._close_pairing()
                try:
                    self._trust_pair(path, device)
                except Exception:
                    self._pair_failure("Storage")
                    return
                self.message = "Bluetooth-Kopplung bestätigt."
                self._finish_hid(confirmed=job)
                if nintendo_pad(device) or not device.get("Connected"):
                    self.operation("connect", path)
            elif self.held_hid and (not device.get("Connected") or now >= self.held_hid[1]):
                self._finish_hid()

    def _trust_pair(self, path, device):
        self.io.set(path, DEVICE, "Trusted", True)
        self.devices[path] = dict(device, Trusted=True)
        address = device["Address"]
        self.paused.discard(address)
        self.auth_failed.discard(address)
        self.dropped.pop(address, None)
        if device.get("Bonded") and device.get("Connected") and kind_of(device) == "pad":
            # A request queued before Set(Trusted) may reach Agent1 after
            # the last Bonded poll. Keep a single, short, device-bound grant.
            self.new_bonds[path, address] = time.monotonic() + 6
            # A fresh DS4-style pad can leave pairing mode in the usual
            # discovery grace period. Start its bounded profile job now.
            if incomplete_wireless(self.devices[path]):
                self.profiles[address] = MissingInput(time.monotonic(), discovery=True)

    def wake_hint(self, path, advertisement=None):
        """A fresh advertisement or timeout is more useful than a stale retry timer.

        Never initiate a connection from a D-Bus signal. Only bring the
        deadline forward. tick() rechecks the exact address, bond, USB,
        scan, existing players and radio budget before doing anything.
        """
        p = self.devices.get(path)
        if not (p and p.get("Bonded") and reconnectable(p)):
            return False
        address = p["Address"]
        if (address in self.paused or address in self.auth_failed
                or address in self.restore or (self.background and self.background[0] == path)):
            return False
        if advertisement is not None:
            now = time.monotonic()
            if (p.get("Connected") or not advertisement.get("Connectable", p.get("Connectable", True))
                    or self.advertised.get(address, 0) > now):
                return False
            # RSSI changes can arrive repeatedly with Connectable unchanged.
            # Prioritize the first report behind any in-flight attempt, then
            # leave the normal backoff intact until this window expires.
            self.advertised[address] = now + CONNECT_TIMEOUT + 2 + REJOIN_WINDOW
        self.retries[address] = (0, 0)
        return True

    def _connect_auth_failed(self, path, address, error):
        # A failed Connect can return before BlueZ ever reports an ACL or
        # Disconnected. Only mark an explicit authentication error for the
        # same, still offline bond. A timeout is not evidence of a bad key.
        name = getattr(error, "get_dbus_name", lambda: None)()
        if name not in (BLUEZ + ".Error.AuthenticationFailed", BLUEZ + ".Error.AuthenticationRejected"):
            return False
        peer = self.devices.get(path, {})
        if peer.get("Address") != address or peer.get("Connected"):
            return False
        self.disconnected(path, BLUEZ + ".Reason.Authentication")
        return address in self.auth_failed

    def disconnected(self, path, reason):
        """Device1.Disconnected precedes Connected=false on BlueZ 5.88."""
        p = self.devices.get(path)
        if not (p and p.get("Bonded") and reconnectable(p)):
            return
        address = p["Address"]
        started = self.link_start.pop(address, None)
        if reason == BLUEZ + ".Reason.Authentication" and self.pi_ds4(p):
            self.restore.pop(address, None)
            self.ds4_restore.pop(address, None)
            self.ds4_connecting.pop(address, None)
        if address in self.paused or address in self.restore:
            return
        if reason == BLUEZ + ".Reason.Authentication":
            # Do not keep forcing Connect through bluetoothd's own auth
            # backoff. Explicit Connect or a future good link can resume.
            self.auth_failed.add(address)
            self.dropped.pop(address, None)
            self.retries.pop(address, None)
            return
        now = time.monotonic()
        if (started is not None and now - started <= SHORT_LINK and address not in self.auth_failed
                and reason != BLUEZ + ".Reason.Suspend"):
            # A pad can disappear shortly after receiving a player number.
            # Never keep paging a switched-off controller at a high rate.
            # Give a short-lived link one priority retry per minute, after
            # Linux has dropped its old seat. An explicit Disconnect or Stop
            # is in paused. BlueZ can also close a working pad on its own.
            code = {BLUEZ + ".Reason.Timeout": "timeout", BLUEZ + ".Reason.Remote": "remote",
                    BLUEZ + ".Reason.Local": "local"}.get(reason, "unknown")
            drop = self.dropped.get(address)
            if drop and drop.until > now:
                drop.reason = code
                drop.retry_until = 0
            else:
                player = address in self.played
                retry_after = now + LOCAL_SETTLE if code == "local" else now
                ready = retry_after
                if self.background and self.background[0] != path:
                    ready = max(ready, self.background[1])
                self.dropped[address] = DroppedLink(
                    code, now + LOSS_WINDOW, 0 if code == "local" and not player else ready + REJOIN_WINDOW,
                    retry_after, player)
        elif reason in (BLUEZ + ".Reason.Timeout", BLUEZ + ".Reason.Unknown"):
            self.wake_hint(path)

    def link_changed(self, path, connected):
        """Invalidate stale callbacks even when a whole reconnect fits between polls."""
        p = self.devices.get(path)
        if not p:
            return
        now = time.monotonic()
        if self.background and self.background[0] == path:
            self.background = None
        # A previous failed page (or an overlapping one) does not mean
        # the *new* ACL was initiated by the host. A device-initiated HID
        # can fail if we open the control channel in the same interval.
        if (connected and p.get("Bonded") and p.get("Trusted") and wireless_controller(p)
                and p.get("Address") not in self.connected_pads):
            self.incoming.setdefault(p["Address"], now + WAKE_GRACE)
        if not connected:
            if self.held_hid and self.held_hid[0][1] == path:
                self._finish_hid()
            self.new_bonds.pop((path, p["Address"]), None)
            self.incoming.pop(p["Address"], None)
            self.ds4_connecting.pop(p["Address"], None)
            self.profiles.pop(p["Address"], None)
            self.connected_pads.pop(p["Address"], None)
            # Retain the timestamp until Disconnected or the next refresh.
            # Either signal order can occur across a busy GLib iteration.
            # Keep seat evidence until Disconnected or the next refresh.
        elif kind_of(p) == "pad" and not p.get("Blocked"):
            # Preserve the order of two wake-ups within one coalesced poll.
            if p["Address"] not in self.connected_pads:
                self.played.discard(p["Address"])
                self.link_start[p["Address"]] = now
            self.connected_pads.setdefault(p["Address"], None)

    def tick(self):
        self.refresh()
        now = time.monotonic()
        if self.background and now >= self.background[1]:
            self.background = None  # watchdog if the transport lost a reply
        if not self.powered:
            return
        if self.boot_busy(now):
            return  # The one-shot wake still owns the radio.

        # Give controllers time to initiate their own connection. A real link
        # resets the delay even if it drops hours later. Do not retain retries
        # for devices removed from the current adapter.
        present = {p["Address"] for p in self.devices.values()}
        self.retries = {k: v for k, v in self.retries.items() if k in present}
        self.auth_failed.intersection_update(present)
        connected = {p["Address"] for p in self.devices.values() if p.get("Connected")}
        for address in connected - self.auth_failed:
            self.retries[address] = (0, now + 4)
        if self.background and self.devices.get(self.background[0], {}).get("Connected"):
            # The ACL can be up while Device1.Connect waits for a profile.
            # A late Connect reply cannot affect the new per-device job.
            self.background = None
        known = {path: p for path, p in self.devices.items()
                 if p["Address"] not in self.paused and reconnectable(p)}
        self.advertised = {p["Address"]: self.advertised[p["Address"]] for p in known.values()
                           if not p.get("Connected") and self.advertised.get(p["Address"], 0) > now}
        # If every pad is offline, reading evdev during a pending page or
        # its cooldown cannot affect the decision. Recheck uncached on the
        # first eligible attempt, including early rejoin and new ACLs.
        if known and not self.connected_pads and not self.restore:
            if self.background:
                return
            if (not any(drop.retry_until > now for drop in self.dropped.values())
                    and (now < self.next_attempt or all(
                        self.retries.get(p["Address"], (0, 0))[1] > now for p in known.values()))):
                return
        # A player can already be usable while bluetoothd still reports
        # Connected=false, e.g. across a daemon restart. Check Linux before
        # paging sleepers, including a forced restore after profile repair.
        try:
            offline = any(not p.get("Connected") for p in known.values())
            pads = player_slots.snapshot(refresh=offline) if known else ()
        except (OSError, ValueError):
            return  # Missing evidence is not permission to change a live link.
        wireless = {pad.get("address") or None for pad in pads if _wireless_player(pad)}
        self.auth_failed.difference_update(wireless & connected)
        self.played.update(wireless & connected)
        for address in wireless & connected:
            self.ds4_connecting.pop(address, None)
        _, wired, waiting = player_links(known.values(), pads=pads)
        # A connected pad with no HID node is already awake. Do not spend
        # its wake window waiting for a scan or for a different sleeping pad.
        profiles, restore = {}, {}
        for path, p in known.items():
            address = p["Address"]
            if address in self.auth_failed or address in self.ds4_connecting:
                continue
            deadline = self.restore.get(address, 0)
            # Input1 and the HID UUID can disappear during the deliberate
            # disconnect. Restore only the same verified Pi DS4 on this
            # adapter with an empty/PNP-only cache, never a new service.
            target = self.ds4_restore.get(address)
            same = target is not None and target == (path, self.pi_ds4(p))
            if (deadline > now and address not in wired and address not in wireless
                    and p.get("Bonded") and (classic_pad(p) or same)
                    and (not target or (same and self._same_target(path, address, False)))
                    and p.get("AddressType") == "public"
                    and all(str(uuid).lower() in (HID, PNP) for uuid in p.get("UUIDs", ()))
                    and (address in waiting or not p.get("Connected"))):
                restore[address] = deadline
            status = waiting.get(address)
            if not status:
                continue
            old = self.profiles.get(address)
            if old and old.target and old.target != (path, self.pi_ds4(p)):
                old = None
            # A PnP-only Connect may publish Input1 before its callback,
            # and vice versa. Preserve its deadline and any auth failure.
            if old and old.target and status.state == "missing" and (
                    old.pending or (same and address in restore and old.action == "reset")):
                profiles[address] = old
                continue
            # A paired controller can wake with only its PnP record.
            # Let BlueZ finish enumeration first, then ask it once to
            # connect. Input1 or HID replaces this job immediately.
            if status.state == "missing" and incomplete_wireless(p):
                profiles[address] = (old if old and old.discovery else
                                     MissingInput(now + 2, discovery=True))
                continue
            if not classic_pad(p):
                continue
            if old and old.discovery:
                old = None
            # A node can disappear before DisconnectProfile returns.
            if old and old.unbound and (old.reconnect or old.pending) and status.state == "missing":
                profiles[address] = old
            elif status.unbound:
                delay = DS4_DRIVER_GRACE if status.unbound[0].startswith("0005:054C:") else DRIVER_GRACE
                profiles[address] = (old if old and old.unbound == status.unbound else
                                     MissingInput(now + delay, unbound=status.unbound))
            elif status.state == "missing":
                # If the pad initiates HID itself, give its channel time
                # to arrive before adding our own profile request.
                due = now if wireless_controller(p) else now + HID_DELAYS[0]
                if p.get("_pad_initiates") or not p.get("_classic_input"):
                    due = max(due, self.incoming.get(address, 0))
                profiles[address] = old if old and not old.unbound else MissingInput(due)
        self.profiles = profiles
        self.restore = restore
        self.ds4_restore = {a: target for a, target in self.ds4_restore.items() if a in restore}
        for address, profile in profiles.items():
            if (profile.action == "reset" and not profile.pending and not profile.reconnect
                    and address not in self.restore):
                profile.action = "failed"
            if profile.pending and now >= profile.pending[1]:
                # Lost D-Bus reply. Never interpret a timeout as a hung link.
                profile.pending = None
                profile.response = "timeout"
                if profile.due == float("inf"):
                    profile.action = "failed"
        if self.pending or self.challenge:
            return

        # Do not let a slow first pad block the next one. Only the matching
        # device can advance its own profile request.
        active = sum(bool(profile.pending) for profile in profiles.values())
        due = []
        sleeping = []
        rejoin = []
        settling = False
        order = {a: i for i, a in enumerate(self.connected_pads)}
        for path, p in known.items():
            address = p["Address"]
            if address in wired:
                self.retries.pop(address, None)
                self.dropped.pop(address, None)
                continue
            # A stale evdev node or local teardown can outlive the radio
            # link. A normal page to a sleeping pad can then take longer
            # than the whole rejoin window. Reserve just this short window
            # for a known player, without delaying a fresh advertisement.
            drop = self.dropped.get(address)
            if (drop and drop.player and drop.retry_until > now and address not in connected
                    and address not in self.auth_failed and not (wireless - {address} and p.get("_no_host_reconnect"))
                    and (address in wireless or now < drop.retry_after)):
                settling = True
            if address in self.ds4_connecting:
                continue
            if address in wireless or None in wireless:
                self.retries[address] = (0, now + 4)
                continue
            if self.background and self.background[0] == path:
                continue
            if address in connected:
                profile = profiles.get(address)
                if profile and not profile.pending and profile.due <= now:
                    due.append((profile.due, order[address], path))
            else:
                deadline = self.retries.get(address, (0, 0))[1]
                if address in self.restore:
                    # A deliberate one-shot profile repair can also drop the
                    # ACL. Restore the same bonded pad before its wake timeout.
                    due.append((now, len(order), path))
                # With a radio pad already in use, avoid repeatedly paging
                # sleeping peers that do not accept host reconnects (BlueZ
                # profiles/input/device.c). Incoming links, manual requests
                # and the explicit restore above are still handled normally.
                elif address not in self.auth_failed and not (wireless and p.get("_no_host_reconnect")):
                    if drop and drop.retry_until > now and (not wireless or drop.player):
                        if now < drop.retry_after:
                            continue
                        rejoin.append((drop.retry_until, path))
                    elif deadline <= now:
                        fresh = address in self.advertised and deadline == 0
                        sleeping.append((not fresh, deadline, path))
        for _, _, path in sorted(due):
            if active >= HID_PARALLEL:
                break
            p = known[path]
            address = p["Address"]
            if address in self.restore and address not in connected:
                self.restore.pop(address)
                self.ds4_restore.pop(address, None)
                self.retries[address] = (1, now + PRO_BACKOFF[0])
                self.next_attempt = now + RADIO_GAP
                # The next poll verifies the actual ACL and input node.
                # Replies cannot overwrite a manual disconnect or another job.
                with contextlib.suppress(Exception):
                    self._connect(path, lambda: None, lambda exc: None,
                                  timeout=CONNECT_TIMEOUT if self.pi_ds4(p) else HID_TIMEOUT)
                active += 1
            elif self._profile_request(path, p, profiles[address], now):
                active += 1
        if (self.background or active or self.scan_end or self.usb_end or self.discovering
                or (not rejoin and (not sleeping or (settling and min(sleeping)[0]) or now < self.next_attempt
                                    or (now - self.started < 4 and not self.advertised)))):
            return
        path = min(rejoin or sleeping)[-1]
        address = known[path]["Address"]
        if rejoin:
            self.dropped[address].retry_until = 0
        count = self.retries.get(address, (0, 0))[0]
        pad = known[path]
        fast = pro_controller(pad) or pro_model(pad) or wireless_controller(pad)
        delays = PRO_BACKOFF if fast else BACKOFF
        gap = RADIO_GAP
        if not wireless and pad.get("Bonded"):
            if len(known) == 1:
                delays = IDLE_BACKOFF
                gap = delays[count]
            else:
                delays = (RADIO_GAP,) * len(BACKOFF)
        self.retries[address] = (min(count + 1, len(delays) - 1), now + delays[count])
        self.next_attempt = now + gap
        job = (path, now + CONNECT_TIMEOUT + 2)
        self.background = job

        def finished(error=None):
            if self.background is job:
                self.background = None
                if error is not None:
                    self._connect_auth_failed(path, address, error)

        try:
            self._connect(path, finished, finished, timeout=CONNECT_TIMEOUT)
        except Exception as exc:
            finished(exc)

    def _profile_request(self, path, p, profile, now):
        """Two requests, bounded discovery wait, at most one repair per peer per boot."""
        address = p["Address"]
        model = self.pi_ds4(p)
        profile.target = (path, model) if model else None
        profile.due = float("inf")
        if profile.discovery:
            if not incomplete_wireless(p) or player_links((p,), refresh=True)[2].get(address) != InputStatus("missing"):
                return False
            method = "Connect"
        elif profile.reconnect:
            profile.reconnect = False
            if model and (address in self.played or not self._same_target(path, address, False)
                          or not still_stalled(p, profile.unbound)):
                profile.action = "failed"
                return False
            method = "ConnectProfile"
        elif profile.unbound or profile.attempts >= len(HID_DELAYS):
            # BlueZ may acknowledge both requests before Input1 appears.
            # Wait briefly for its signal, without issuing any more radio
            # requests. The ordinary uncached player check still applies.
            if profile.resolve_until:
                if now >= profile.resolve_until or not sole_hid(p) or not wireless_controller(p):
                    profile.action = "failed"
                    return False
                if not single_hid_link(p):
                    profile.due = now
                    return False
                profile.resolve_until = 0
            if (address in self.played or (not profile.unbound and not profile.stalled(p))
                    or (model and not self._same_target(path, address, False))
                    or not claim_stalled_pad(p, profile.unbound)):
                profile.action = "failed"
                return False
            # A half-open control socket reports EBUSY and has no complete
            # profile to close. For acknowledged requests, cycle only HID.
            # On the Pi, a DS4 can stay connected without any usable HID
            # after DisconnectProfile. Rebuild only that bonded link.
            method = "Disconnect" if model or profile.busy == len(HID_DELAYS) else "DisconnectProfile"
            profile.action = "reset"
            if model:
                profile.response = ""
            self._schedule_restore(path, p, now)
        else:
            # A hot-plug can finish after the cached player scan, notably
            # on a fast DS4 wake. Do not send a redundant profile command
            # or consume a retry until the missing input is confirmed.
            if player_links((p,), refresh=True)[2].get(address) != InputStatus("missing"):
                profile.due = now + HID_DELAYS[0]
                return False
            # If BlueZ has no handler for the cached remote UUID, use
            # Device1.Connect for the second attempt on HID-only pads.
            # No broad reconnect on authentication failures or timeouts.
            method = ("Connect" if (profile.unavailable or (model and profile.transport_errors))
                      and wireless_controller(p) and single_hid_link(p)
                      else "ConnectProfile")
            profile.attempts += 1
            if profile.attempts < len(HID_DELAYS):
                profile.due = now + HID_DELAYS[profile.attempts]
        timeout = DS4_TIMEOUT if model else HID_TIMEOUT
        job = (method, now + timeout + 1)
        profile.pending = job

        def finished(error=None):
            if self.profiles.get(address) is not profile or profile.pending is not job:
                return
            profile.pending = None
            if method == "DisconnectProfile" and error is None:
                profile.reconnect = True
                profile.due = time.monotonic()
            elif model and method == "Disconnect" and (error is None or
                    getattr(error, "get_dbus_name", lambda: None)() == BLUEZ + ".Error.NotConnected"):
                self._after_ds4_disconnect(address, profile)
            elif method in ("ConnectProfile", "Connect") and profile.action != "reset":
                name = getattr(error, "get_dbus_name", lambda: None)()
                detail = getattr(error, "get_dbus_message", lambda: None)()
                profile.response = ds4_error(name, detail) if model else "error"
                if error is None or already_connected(name, detail):
                    # BlueZ returns success for EALREADY. Wait for actual HID.
                    profile.acknowledged += 1
                    profile.response = "accepted"
                elif name == BLUEZ + ".Error.Failed" and detail == "br-connection-busy":
                    profile.busy += 1
                    profile.response = "busy"
                elif name == BLUEZ + ".Error.Failed" and detail == "br-connection-create-socket":
                    profile.response = "channel"
                elif name == BLUEZ + ".Error.Failed" and detail == "br-connection-sdp-search":
                    profile.response = "services"
                elif (name in (BLUEZ + ".Error.NotAvailable", BLUEZ + ".Error.BREDR.ProfileUnavailable")
                      or (name == BLUEZ + ".Error.Failed" and detail == "br-connection-profile-unavailable")):
                    profile.unavailable = True
                    profile.response = "unavailable"
                elif model and name == BLUEZ + ".Error.InProgress":
                    # A pending SDP/Connect is not evidence of a stuck HID
                    # socket. Wait with a hard deadline, never disconnect.
                    current = time.monotonic()
                    if not profile.discovery_until:
                        profile.discovery_until = current + DS4_BUSY_GRACE
                    if not profile.discovery:
                        profile.attempts -= 1
                    profile.due = (current + HID_DELAYS[-1] if current + HID_DELAYS[-1] <= profile.discovery_until
                                   else float("inf"))
                    profile.response = "pending" if profile.due != float("inf") else "timeout"
                elif (name == BLUEZ + ".Error.InProgress" and (method == "ConnectProfile" or profile.discovery)
                      and not profile.deferred):
                    # Service discovery is still pending. This is not EBUSY.
                    profile.deferred = True
                    profile.response = "discovery"
                    if not profile.discovery:
                        profile.attempts -= 1
                    profile.due = time.monotonic() + HID_DELAYS[-1]
                if model:
                    if profile.response == "auth":
                        self.auth_failed.add(address)
                        profile.due = float("inf")
                    elif profile.response in ("socket", "unknown", "channel", "unavailable"):
                        profile.transport_errors += 1
                    # A late reply must not immediately collide with retry 2.
                    profile.due = max(profile.due, time.monotonic() + WAKE_GRACE)
                if profile.stalled(p):
                    profile.due = time.monotonic() + HID_GRACE
                    if wireless_controller(p) and sole_hid(p):
                        profile.resolve_until = profile.due + HID_RESOLUTION_GRACE
                profile.action = "retry" if profile.due != float("inf") else "failed"
            elif error is not None:
                self.restore.pop(address, None)
                profile.action = "failed"
                profile.response = ds4_error(getattr(error, "get_dbus_name", lambda: None)(),
                                             getattr(error, "get_dbus_message", lambda: None)()) if model else "error"
                if profile.response == "auth":
                    self.auth_failed.add(address)

        try:
            self.io.invoke(path, method, finished, finished, timeout=timeout)
        except Exception as exc:
            finished(exc)
        return True

    def _schedule_restore(self, path, p, now):
        address = p["Address"]
        model = self.pi_ds4(p)
        if model:
            self.ds4_restore[address] = (path, model)
        self.restore[address] = now + (DS4_TIMEOUT if model else HID_TIMEOUT) + 3

    def _after_ds4_disconnect(self, address, profile):
        # A complete disconnect/reconnect can fit between polls. If BlueZ
        # never reports the down edge, recheck this pad once after settling.
        # A real down edge discards the profile and uses restore instead.
        if self.profiles.get(address) is profile and address in self.restore:
            profile.reconnect = True
            profile.due = time.monotonic() + HID_GRACE

    def can_relink(self, p):
        """A user may request one host connection after profile repair failed."""
        address = p["Address"]
        profile = self.profiles.get(address)
        return (profile is not None and profile.action == "failed" and not profile.pending
                and address not in self.paused and address not in self.restore
                and address not in self.auth_failed and address not in self.ds4_connecting
                and single_hid_link(p) and (wireless_controller(p) or
                bool(profile.unbound and profile.unbound[0].startswith("0005:054C:"))))

    def relink(self, path, p):
        # Check again even when a fresh panel offered the action. Never
        # interrupt a peer that has gained a usable or partial interface.
        address = p["Address"]
        model = self.pi_ds4(p)
        if model and self.can_relink(p) and (self.scan_end or self.usb_end):
            self.stop_search()
            self.refresh()
            p = self.devices.get(path, {})
            if (not self.powered or p.get("Address") != address or self.pi_ds4(p) != model
                    or not self._same_target(path, address, False)):
                return failure("Controller-Status geändert. Prüfe den Spielerplatz.")
        if (not self.can_relink(p) or (self.background and self.background[0] == path)
                or self.profiles[address].target not in (None, (path, model))
                or (model and not self._same_target(path, address, False))
                or not still_stalled(p, self.profiles[address].unbound)):
            return failure("Controller-Status geändert. Prüfe den Spielerplatz.")
        profile = self.profiles[address]
        now = time.monotonic()
        profile.target = (path, model) if model else None
        profile.action = "reset"
        if model:
            profile.response = ""
        profile.due = float("inf")
        # The existing restore logic starts Connect only after BlueZ reports
        # this exact peer disconnected. An explicit Disconnect cancels it.
        self._schedule_restore(path, p, now)
        def disconnected():
            if model:
                self._after_ds4_disconnect(address, profile)
        def failed(_error):
            if self.profiles.get(address) is profile and profile.action == "reset":
                name = getattr(_error, "get_dbus_name", lambda: None)()
                if model and name == BLUEZ + ".Error.NotConnected":
                    disconnected()
                    return
                self.restore.pop(address, None)
                profile.action = "failed"
                profile.response = (ds4_error(name, getattr(_error, "get_dbus_message", lambda: None)())
                                    if model else "error")
                if profile.response == "auth":
                    self.auth_failed.add(address)
        try:
            self.io.invoke(path, "Disconnect", disconnected, failed,
                           timeout=DS4_TIMEOUT if model else HID_TIMEOUT)
        except Exception as exc:
            failed(exc)
        return self.state()

    def input_action(self, p):
        address = p["Address"]
        if not (p.get("Paired") or p.get("Bonded")):
            return "unpaired"
        if address in self.paused:
            return "paused"
        if not p.get("Trusted"):
            return "untrusted"
        if p.get("AddressType") == "random" or HOG in (str(u).lower() for u in p.get("UUIDs", ())):
            return "le"
        profile = self.profiles.get(address)
        if not classic_pad(p) and not (profile and profile.discovery and incomplete_wireless(p)):
            return "no-hid"
        return profile.action if profile else "request"

    def state(self):
        if not self.adapter:
            return offline()
        rows = []
        order = {a: i for i, a in enumerate(self.connected_pads, 1)}
        links, wired, waiting = player_links(self.devices.values())
        for path, p in self.devices.items():
            kind = kind_of(p)
            if not kind or p.get("Blocked") or not (saved(p) or self.scan_end or p.get("Connected")):
                continue
            rows.append(dict(id=str(p["Address"]), name=label(p.get("Name") or p.get("Alias") or p["Address"]),
                             kind=kind, paired=saved(p), connected=bool(p.get("Connected"))))
            address = p["Address"]
            if address in order:
                rows[-1]["connectedOrder"] = order[address]
            if temporary_pad(p):
                rows[-1]["temporary"] = True
                if (self.scan_end and not p.get("Connected")
                        and self._pair_target_free(p, (links, wired, waiting))):
                    rows[-1]["canPair"] = True
                if restart_pair(p, waiting.get(address)):
                    rows[-1]["restartPair"] = True
            if kind == "pad" and "Bonded" in p:
                rows[-1]["bonded"] = bool(p["Bonded"])
                rows[-1]["trusted"] = bool(p.get("Trusted"))
            if kind == "pad" and not p.get("Connected") and p.get("Bonded", p.get("Paired")):
                # Local, bounded states only. Never expose controller data
                # from a D-Bus error or treat a pending page as a player.
                if address in wired:
                    state = "wired"
                elif address in self.paused:
                    state = "paused"
                elif not p.get("Trusted"):
                    state = "permission"
                elif address in self.auth_failed:
                    state = "auth"
                elif address in self.dropped:
                    state = "lost"
                    rows[-1]["linkReason"] = self.dropped[address].reason
                elif not self.powered or not reconnectable(p):
                    state = "pending"
                elif ((self.background and self.background[0] == path)
                      or (self.pending and self.pending[:2] == ("connect", path))):
                    state = "trying"
                else:
                    state = "ready"
                rows[-1]["autoLink"] = state
            if address in links:
                rows[-1]["playerId"] = links[address]
            if address in waiting:
                rows[-1]["inputStatus"] = waiting[address].state
                # Only expose bounded status codes. Never show D-Bus error
                # strings or device paths in a screenshot of the seat list.
                model = re.fullmatch(r"(?:usb|bluetooth):v([0-9a-f]{4})p([0-9a-f]{4})d[0-9a-f]{4}",
                                     str(p.get("Modalias", "")), re.I)
                if model:
                    rows[-1]["padModel"] = ":".join(model.groups()).upper()
                profile = self.profiles.get(address)
                if self.pi_ds4(p) and address in self.auth_failed:
                    rows[-1].update(inputAction="auth", inputReply="auth")
                    continue
                if address in self.ds4_connecting:
                    rows[-1].update(inputAction="settling", inputReply="pending")
                    continue
                if profile:
                    rows[-1]["inputReply"] = profile.response
                    if waiting[address].state in ("missing", "driver") and self.can_relink(p):
                        rows[-1]["canRelink"] = True
                    if waiting[address].state == "driver" and profile.unbound:
                        rows[-1]["inputAction"] = profile.action
                if waiting[address].state == "missing" or not (p.get("Paired") or p.get("Bonded")):
                    rows[-1]["inputAction"] = self.input_action(p)
                if temporary_pad(p):
                    rows[-1]["inputAction"] = "temporary"
        rows.sort(key=lambda row: (not row["connected"], not row["paired"], row["name"], row["id"]))
        return dict(ok=True, available=True, powered=self.powered, scanning=bool(self.scan_end),
                    usbReady=bool(self.usb_end), busy=bool(self.pending), inputs=inputs(),
                    devices=rows[:64], message=self.message, prompt=self.challenge[0] if self.challenge else None,
                    pairingId=(str(self.pending[3]) if self.pending and
                               self.pending[0] in ("pair", "retry", "bond", "reopen") else ""),
                    pairError=self.pair_error)

    def hold_hid(self, path, uuid, done, denied):
        # A queued classic AuthorizeService can arrive just after Pair()
        # replied but before Bonded appeared. Do not approve it early or
        # refuse the only incoming channel while the 200 ms poll catches up.
        job = self.pending
        peer = self.devices.get(path, {})
        if (self.held_hid or uuid != HID or not job or job[:2] != ("bond", path)
                or not peer.get("Connected") or peer.get("Address") != job[3]
                or peer.get("Blocked") or self.pair_adapter or not classic_pair(peer)):
            return False
        self.held_hid = (job, min(job[2], time.monotonic() + 1), done, denied)
        return True

    def _finish_hid(self, confirmed=None):
        if not self.held_hid:
            return
        (job, deadline, done, denied), self.held_hid = self.held_hid, None
        _, path, _, address = job[:4]
        if confirmed is job and time.monotonic() < deadline and self._grant_hid(path, address):
            done()
        else:
            denied()

    def authorize_input(self, path, uuid):
        """Only the selected device can finish its HID setup during Pair."""
        job = self.pending
        if uuid not in (HID, HOG):
            return False
        if job and job[:2] == ("pair", path):
            self.refresh(settle=False)
            peer = self.devices.get(path, {})
            return bool(self.pending is job and self.pair_adapter == self.adapter
                        and self.powered and not peer.get("Blocked")
                        and (peer.get("Address") == job[3] or (job[5] and peer))
                        and time.monotonic() < job[2] + PAIR_WINDOW)
        address = self.devices.get(path, {}).get("Address")
        if not ((job and job[:2] == ("bond", path)) or (path, address) in self.new_bonds):
            return False
        # Service authorization and the Bonded signal may arrive in either order.
        self.refresh()
        return self._grant_hid(path, address)

    def _grant_hid(self, path, address):
        peer = self.devices.get(path, {})
        until = self.new_bonds.pop((path, address), 0)
        return bool(self.powered and peer.get("Address") == address and peer.get("Connected")
                    and peer.get("Bonded") and peer.get("Trusted") and not peer.get("Blocked")
                    and address not in self.paused and kind_of(peer) == "pad" and time.monotonic() < until)

    def ask(self, path, mode, code="", done=None, denied=None):
        # No authorization of arbitrary nearby HID devices, even during discovery.
        self.refresh(settle=False)
        p = self.devices.get(path, {})
        if mode == "usb":
            product = re.fullmatch(r"usb:v054Cp([0-9a-f]{4})d[0-9a-f]{4}", str(p.get("Modalias", "")), re.I)
            allowed = (self.usb_end and not self.pending and not p.get("Connected") and product
                       and any(pid == product[1].lower() for _, pid in cable_nodes()))
        else:
            allowed = self.pending and self.pending[:2] == ("pair", path)
            # BlueZ 5.88 HOG can start its security request after Pair()
            # replies. Only the exact selected LE peer may show this one
            # confirmation. No background pairing or automatic acceptance.
            if (mode == "confirm" and not self.challenge and self.pending
                    and self.pending[:2] == ("bond", path) and self.pending[5]
                    and self.pair_adapter == self.adapter and self.powered
                    and p.get("Connected") and not p.get("Blocked") and kind_of(p) == "pad"
                    and p.get("Address") == self.pending[3] and time.monotonic() < self.pending[2]):
                _, _, _, address, private_le, deadline = self.pending
                self.pending = ("bond", path, deadline, address, private_le, 0)
                allowed = True
        if self.challenge and self.challenge[0]["mode"] == mode == "display" and self.challenge[1] == path:
            self.challenge = None  # DisplayPasskey repeats as the user types.
        if not allowed or self.challenge or not p:
            return False
        prompt = dict(mode=mode, name=label(p.get("Name") or p.get("Alias") or p["Address"]),
                      code=code, token=secrets.token_hex(12))
        if mode == "confirm" and kind_of(p) == "pad":
            prompt["pad"] = True
        self.challenge = (prompt, path, done, denied, time.monotonic() + 45)
        return True

    def answer(self, data):
        if not self.challenge or data["token"] != self.challenge[0]["token"]:
            return failure("Diese Anfrage ist abgelaufen.")
        prompt, path, done, denied, _ = self.challenge
        if data["action"] == "bt-reject":
            self.stop()
            self.message = "Kopplung abgebrochen."
        elif prompt["mode"] == "display":
            return failure("Gib den angezeigten Code an der Bluetooth-Tastatur ein.")
        else:
            self.challenge = None
            if prompt["mode"] == "usb":
                self.stop_search()
                self.pending = ("usb", path, time.monotonic() + 6, self.devices[path]["Address"])
                self.message = "USB-Kopplung wird geprüft …"
            done()
        return self.state()

    def _pair_target_free(self, p, snapshot=None):
        address = p["Address"]
        links, wired, waiting = snapshot if snapshot is not None else player_links((p,), refresh=True)
        return (address not in wired and address not in self.restore
                and not (self.background and self.devices.get(self.background[0], {}).get("Address") == address)
                and not (address in self.profiles and self.profiles[address].pending)
                and (not p.get("Connected") or (address in waiting and links == {address: None})))

    def _begin_pair(self, path):
        # Pairable is adapter-wide, so only open it after a validated
        # explicit selection. The Agent still checks the exact target.
        self.pair_adapter = self.adapter
        try:
            self.io.set(self.adapter, ADAPTER, "Pairable", True)
        except Exception:
            self._pair_failure("Window")
            return
        self._send_pair(path, time.monotonic())

    def _reopen_pair(self, path, address):
        # Linux mgmt.c:pair_device reports AlreadyPaired even for an
        # in-memory link key. BlueZ 5.88 device_remove_connection clears
        # this temporary state on disconnect. Never delete a device.
        self.pending = job = ("reopen", path, time.monotonic() + HID_TIMEOUT + 1, address)
        self.message = "Die vorübergehende Verbindung wird neu aufgebaut …"

        def failed(_error):
            if self.pending is job:
                self._pair_failure("Bond")

        try:
            self.io.invoke(path, "Disconnect", lambda: None, failed, timeout=HID_TIMEOUT)
        except Exception as exc:
            failed(exc)

    def _send_pair(self, path, started, *, retried=False):
        device = self.devices[path]
        address = device["Address"]
        private_le = device.get("AddressType") == "random"
        le_pad = kind_of(device) == "pad" and (private_le or
                  any(str(u).lower() == HOG for u in device.get("UUIDs", ())))
        pad = classic_pair(device)
        job = ("pair", path, started, address, pad, private_le, 0)
        self.pending = job
        self.message = "Kopplung läuft …" if not retried else "Zweiter Kopplungsversuch …"

        def finish(error=None):
            if self.pending is not job:
                return
            name = str(getattr(error, "get_dbus_name", lambda: "")())
            code = name.removeprefix(BLUEZ + ".Error.") if name.startswith(BLUEZ + ".Error.") else "Failed"
            if name == "org.freedesktop.DBus.Error.NoReply" or isinstance(error, TimeoutError):
                code = "NoReply"
            now = time.monotonic()
            if now >= started + PAIR_WINDOW or code == "NoReply":
                # A D-Bus timeout does not cancel BlueZ's outstanding Pair.
                # Re-read identity before cancellation, never affect a new
                # peer, another agent's retry, or a bond that arrived late.
                try:
                    self.refresh()
                except Exception:
                    self.pending = None
                if self.pending is job:
                    self.stop()
                    self._pair_failure("NoReply")
                elif self.pair_adapter:
                    self.cancel_challenge()
                    self._pair_failure("NoReply")
                return
            if (pad and wireless_controller(self.devices.get(path, {})) and not retried and not self.challenge
                    and code in ("InProgress", "Busy")
                    and now + PAIR_RETRY < started + PAIR_WINDOW):
                # BlueZ reports InProgress when a Connect is still completing.
                # Never remove the device, retry authentication failures or
                # cancel another client's operation.
                self.pending = ("retry", *job[1:-1], now + PAIR_RETRY)
                self.message = "Bluetooth ist beschäftigt. GALAXIO versucht die Kopplung erneut …"
                return
            if self.challenge and self.challenge[0]["mode"] != "display":
                if error is None and le_pad and self.challenge[1] == path:
                    # The LE confirmation and the early Pair reply can be
                    # delivered in either order. Preserve the unanswered UI.
                    self.pending = ("bond", path, started + PAIR_WINDOW, address, private_le, 0)
                else:
                    self._pair_failure("AuthenticationRejected")
                return
            self.cancel_challenge(False)
            self.pending = None
            if error is not None and code != "AlreadyExists":
                self._pair_failure(code)
                return
            try:
                self.refresh()
                device = self.devices.get(path, {})
                if (not self.powered or not self._same_target(path, address, private_le)
                        or not kind_of(device)):
                    self._pair_failure("Changed")
                    return
                # Pair() and AlreadyExists can precede the final properties.
                # Never promote a session-only or cable-only association.
                if (kind_of(device) == "pad"
                        and not device.get("Bonded") and ("Bonded" in device or not device.get("Paired"))):
                    current = device["Address"]
                    le = le_pad or any(str(u).lower() == HOG for u in device.get("UUIDs", ()))
                    deadline = started + PAIR_WINDOW if le and error is None else 0
                    if not deadline:
                        self._close_pairing()
                    until = min(deadline, now + 6) if deadline else now + 6
                    self.pending = ("bond", path, until, current, private_le and current == address, deadline)
                    self.message = "Warte auf die Bestätigung der dauerhaften Kopplung …"
                    return
                self._close_pairing()
                if not (device.get("Paired") or device.get("Bonded")):
                    self._pair_failure("Bond")
                    return
                self._trust_pair(path, device)
                if (device.get("Connected") and wireless_controller(device)
                        and (classic_pad(self.devices[path]) or incomplete_wireless(self.devices[path]))):
                    self.message = "Gekoppelt."
                    self.tick()
                elif (nintendo_pad(device) or not device.get("Connected") or wireless_controller(device)
                      or (kind_of(device) == "pad" and pro_controller(device))):
                    self.operation("connect", path)
                else:
                    self.message = "Gekoppelt."
            except Exception:
                self._pair_failure("Storage")

        try:
            self.io.invoke(path, "Pair", finish, finish,
                           timeout=max(1, started + PAIR_WINDOW - time.monotonic()))
        except Exception as exc:
            finish(exc)

    def operation(self, action, path):
        if action == "pair":
            peer = self.devices[path]
            if temporary_pad(peer) and peer.get("Connected"):
                # Check once more after StopDiscovery. Only ever rebuild
                # the selected, still inputless session.
                self.refresh()
                fresh = self.devices.get(path, {})
                if (not self.powered or fresh.get("Address") != peer["Address"] or fresh.get("Blocked")
                        or not temporary_pad(fresh)):
                    self._pair_failure("Changed")
                    return
                snapshot = player_links((fresh,), refresh=True)
                if not self._pair_target_free(fresh, snapshot):
                    self._pair_failure("Changed")
                    return
                if restart_pair(fresh, snapshot[2].get(peer["Address"])):
                    self._reopen_pair(path, peer["Address"])
                    return
            self._begin_pair(path)
            return
        linked_pad = (action == "connect" and self.devices[path].get("Connected")
                      and classic_pad(self.devices[path]))
        address = self.devices[path]["Address"]
        job = ("input" if linked_pad else action, path, time.monotonic(), address)
        self.pending = job
        self.profiles.pop(address, None)
        self.restore.pop(address, None)
        self.ds4_restore.pop(address, None)
        self.ds4_connecting.pop(address, None)
        if action == "disconnect":
            self.paused.add(address)
        elif action == "connect":
            self.paused.discard(address)
            self.auth_failed.discard(address)
            self.dropped.pop(address, None)
            self.retries[address] = (0, time.monotonic() + BACKOFF[0])
        self.message = {"connect": "Verbindung wird hergestellt …",
                        "disconnect": "Verbindung wird getrennt …"}[action]

        def finish(error=None):
            if self.pending is not job:
                return
            self.pending = None
            self.cancel_challenge(False)
            if action == "connect" and already_connected(
                    getattr(error, "get_dbus_name", lambda: None)(),
                    getattr(error, "get_dbus_message", lambda: None)()):
                error = None
            if error is not None:
                if action == "connect" and self._connect_auth_failed(path, address, error):
                    self.message = ("Gespeicherte Kopplung abgelehnt. Nach einem Konsolenwechsel "
                                    "bei diesem Pad „Kopplung entfernen“ wählen und erneut koppeln.")
                    return
                self.message = ("Trennen fehlgeschlagen." if action == "disconnect" else
                                "Noch keine Verbindung. Gerät einschalten und erneut verbinden.")
                return
            self.message = "Getrennt." if action == "disconnect" else "Verbunden."

        try:
            if action == "connect" and not linked_pad:
                self._connect(path, finish, finish, timeout=20)
            else:
                timeout = DS4_TIMEOUT if self.pi_ds4(self.devices[path]) else HID_TIMEOUT
                self.io.invoke(path, "ConnectProfile" if linked_pad else action.capitalize(), finish, finish,
                               timeout=timeout if linked_pad else 20)
        except Exception as exc:
            finish(exc)

    def _forget(self, path, address):
        # Only RemoveDevice on an explicit, unambiguous selection. Failed
        # requests must not disarm the old page, input repair or retry.
        if not self._same_target(path, address, False):
            return failure("Eingabegerät nicht eindeutig. Bitte erneut suchen.")
        self.stop_search()
        error = "Kopplung konnte nicht entfernt werden. Prüfe den Eintrag und versuche es erneut."
        try:
            self.io.call(self.adapter, ADAPTER, "RemoveDevice", path)
        except Exception:
            return failure(error)
        try:
            tree = self.io.objects()
        except Exception:
            # RemoveDevice succeeded. If reading the adapter then fails,
            # retire stale jobs anyway and do not claim a verified state.
            tree = None
        if tree is not None:
            remaining = tree.get(path, {}).get(DEVICE, {})
            if (remaining.get("Address") == address and saved(remaining)
                    and (not temporary_pad(remaining) or temporary_pad(self.devices[path]))):
                return failure(error)

        # BlueZ can reuse exactly the same path on the next discovery.
        # Retire callbacks by job identity before reading the new link.
        if self.background and self.background[0] == path:
            self.background = None
        for records in (self.profiles, self.restore, self.ds4_connecting, self.ds4_restore,
                        self.retries, self.advertised, self.link_start,
                        self.dropped, self.incoming, self.connected_pads):
            records.pop(address, None)
        self.auth_failed.discard(address)
        self.played.discard(address)
        self.new_bonds = {key: t for key, t in self.new_bonds.items() if key[1] != address}
        self.devices.pop(path, None)
        self.paused.add(address)  # Only an explicitly approved setup may resume.
        self.pair_error = ""
        if tree is None:
            self.message = "Kopplungsstatus unbekannt. Bitte die Geräteliste erneut prüfen."
            return failure(self.message)
        self.refresh(tree=tree)
        self.message = "Kopplung gelöscht."
        return self.state()

    def handle(self, data):
        cmd = data.get("action")
        simple = {"bt-status", "bt-scan", "bt-usb", "bt-stop", "bt-close", "bt-enable"}
        by_id = {"bt-pair", "bt-forget", "bt-connect", "bt-disconnect", "bt-relink", "bt-trust"}
        if not all(type(v) is str for v in data.values()) or not (
            (cmd in simple and len(data) == 1) or
            (cmd in by_id and set(data) == {"action", "id"} and ADDRESS.fullmatch(data["id"])) or
            (cmd in ("bt-reject", "bt-accept") and set(data) == {"action", "token"})):
            return failure("Unbekannte Bluetooth-Aktion.")
        self.refresh(settle=cmd not in ("bt-stop", "bt-close"))
        if cmd in ("bt-stop", "bt-close"):
            if cmd == "bt-close" and self.pending and self.pending[0] == "connect":
                _, path, _, address = self.pending
                peer = self.devices.get(path, {})
                if (peer.get("Address") == address and reconnectable(peer)
                        and not self.challenge and not self.pair_adapter):
                    # The automatic Connect after successful pairing may
                    # still be outstanding when the panel vanishes. Keep
                    # its callbacks. Only an explicit Stop should pause it.
                    self.stop_search()
                    return self.state()
            if self.pending and self.pending[0] == "connect" and self.pending[1] in self.devices:
                self.paused.add(self.devices[self.pending[1]]["Address"])
            self.stop()
        elif cmd == "bt-status":
            pass
        elif self.boot_busy(time.monotonic()):
            return failure("Beim Start wird ein gespeicherter Controller verbunden. Bitte kurz warten.")
        elif not self.adapter:
            return failure("Kein Bluetooth-Adapter bereit. Verwende USB.")
        elif cmd in ("bt-accept", "bt-reject"):
            return self.answer(data)
        elif self.pending or self.challenge:
            return failure("Bitte die laufende Kopplung oder Verbindung abwarten.")
        elif cmd == "bt-enable":
            self.io.set(self.adapter, ADAPTER, "Powered", True)
            self.refresh()
            self.message = "Bluetooth ist eingeschaltet." if self.powered else "Bluetooth startet …"
        elif not self.powered:
            return failure("Bitte Bluetooth einschalten.")
        elif cmd in ("bt-scan", "bt-usb"):
            self.pair_error = ""
            self.stop_search()
            if cmd == "bt-scan":
                self.io.call(self.adapter, ADAPTER, "StartDiscovery")
                self.scan_end = time.monotonic() + 30
                self.message = "Kopplungsmodus am Gerät aktivieren und das Gerät auswählen."
            else:
                self.message = "Passenden PS3- oder PS4-Controller per USB anschließen."
            self.usb_end = time.monotonic() + (30 if self.scan_end else 60)
        else:
            path = next((k for k, p in self.devices.items() if p["Address"] == data["id"]), None)
            p = self.devices.get(path, {})
            if not path or not kind_of(p) or p.get("Blocked"):
                return failure("Eingabegerät nicht gefunden.")
            if cmd == "bt-pair":
                # The ACL can outlive discovery. The user can explicitly
                # finish pairing this connected, waiting pad from its seat.
                # Do not let a stale click pair a replacement or active pad.
                if p.get("Connected") and kind_of(p) == "pad":
                    if (p.get("Bonded") or (p.get("Paired") and not temporary_pad(p))
                            or not self._pair_target_free(p)):
                        return failure("Controller-Status geändert. Prüfe den Spielerplatz.")
                elif not self.scan_end or (saved(p) and not (temporary_pad(p)
                                                             and self._pair_target_free(p))):
                    return failure("Bitte erneut suchen oder ein gekoppeltes Gerät verbinden.")
            elif not saved(p) and not (cmd == "bt-disconnect" and p.get("Connected")):
                return failure("Bitte zuerst koppeln.")
            elif cmd == "bt-forget":
                return self._forget(path, p["Address"])
            elif cmd == "bt-connect" and temporary_pad(p):
                return failure("Die Kopplung ist nur vorübergehend. Bitte erneut koppeln.")
            self.pair_error = ""
            if cmd == "bt-relink":
                return self.relink(path, p)
            if cmd == "bt-trust":
                if not (p.get("Connected") and p.get("Bonded") and kind_of(p) == "pad"):
                    return failure("Die gespeicherte Kopplung ist nicht mehr verfügbar.")
                self.io.set(path, DEVICE, "Trusted", True)
                self.devices[path] = dict(p, Trusted=True)
                self.paused.discard(p["Address"])
                self.message = "Dieses Pad darf sich automatisch verbinden."
                return self.state()
            self.stop_search()
            if cmd == "bt-connect":
                profile = self.profiles.get(p["Address"])
                if ((self.background and self.background[0] == path) or (profile and profile.pending)
                        or p["Address"] in self.ds4_connecting):
                    return failure("Verbindung läuft bereits. Bitte kurz warten.")
                if not p.get("Trusted"):
                    self.io.set(path, DEVICE, "Trusted", True)
                    self.devices[path] = dict(p, Trusted=True)
            self.operation(cmd[3:], path)
        return self.state()


def register_agent(transport, service):
    import dbus.service

    class Rejected(dbus.DBusException):
        _dbus_error_name = BLUEZ + ".Error.Rejected"

    def handler(signature, pending=False):
        return dbus.service.method(AGENT, in_signature=signature, out_signature="", sender_keyword="sender",
                                   async_callbacks=("done", "error") if pending else None)

    class Agent(dbus.service.Object):
        def check(self, sender):
            if not sender or sender != transport.owner:
                raise Rejected("Invalid sender")

        @handler("")
        def Release(self, sender=None):
            self.check(sender)
            service.cancel_challenge(False)
            service.held_hid = None
            transport.owner = None

        @handler("")
        def Cancel(self, sender=None):
            self.check(sender)
            service.agent_cancelled()

        def ask(self, sender, path, mode, code, done, error):
            self.check(sender)
            deny = lambda: error(Rejected("Not authorized"))
            if not service.ask(str(path), mode, code, done, deny):
                deny()

        @handler("o", True)
        def RequestAuthorization(self, path, done, error, sender=None):
            self.ask(sender, path, "confirm", "", done, error)

        @handler("ou", True)
        def RequestConfirmation(self, path, key, done, error, sender=None):
            self.ask(sender, path, "confirm", f"{int(key):06d}", done, error)

        @handler("os", True)
        def AuthorizeService(self, path, uuid, done, error, sender=None):
            self.check(sender)
            if service.authorize_input(str(path), str(uuid)):
                done()  # user selected this specific device
            elif service.hold_hid(str(path), str(uuid), done, lambda: error(Rejected("Not authorized"))):
                return
            elif uuid == HID:
                self.ask(sender, path, "usb", "", done, error)
            else:
                error(Rejected("Not an input device"))

        @handler("ouq")
        def DisplayPasskey(self, path, key, entered, sender=None):
            self.check(sender)
            if not service.ask(str(path), "display", f"{int(key):06d}"):
                raise Rejected()

        @handler("os")
        def DisplayPinCode(self, path, pin, sender=None):
            self.check(sender)
            if not pin.isdigit() or not service.ask(str(path), "display", str(pin)[:16]):
                raise Rejected()

        @dbus.service.method(AGENT, in_signature="o", out_signature="s", sender_keyword="sender")
        def RequestPinCode(self, path, sender=None):
            self.check(sender)
            pin = f"{secrets.randbelow(1000000):06d}"
            if kind_of(service.devices.get(path, {})) != "keyboard" or not service.ask(str(path), "display", pin):
                raise Rejected()
            return pin

        @dbus.service.method(AGENT, in_signature="o", out_signature="u", sender_keyword="sender")
        def RequestPasskey(self, path, sender=None):
            self.check(sender)
            raise Rejected("Use a keyboard with passkey display on the host")

    return Agent(transport.bus, PATH)


class BlueZ:
    def __init__(self, bus, dbus):
        self.bus, self.dbus = bus, dbus
        self.owner = None

    def interface(self, path, api):
        return self.dbus.Interface(self.bus.get_object(BLUEZ, path, introspect=False), api)

    def objects(self):
        return self.interface("/", OBJECTS).GetManagedObjects(timeout=2)

    def call(self, path, api, action, *args):
        method = getattr(self.interface(path, api), action)
        return method(*(self.dbus.ObjectPath(arg) for arg in args), timeout=3)

    def set(self, path, api, prop, value):
        self.interface(path, PROPS).Set(api, prop, self.dbus.Boolean(value, variant_level=1), timeout=2)

    def invoke(self, path, action, success, error, timeout):
        method = getattr(self.interface(path, DEVICE), action)
        args = (HID,) if action in ("ConnectProfile", "DisconnectProfile") else ()
        method(*args, reply_handler=success, error_handler=error, timeout=timeout)


class Bluetooth:
    def __init__(self):
        self.loop = self.service = None
        self.online = False
        self.paused = set()

    def start(self):
        threading.Thread(name="zocko-bluez", target=self._run, daemon=True).start()

    def _run(self):
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        # The launcher may come up before the bus socket does. A private
        # connection also needs replacing if the system bus itself restarts.
        while True:
            bus = None
            try:
                bus = dbus.SystemBus(private=True, mainloop=DBusGMainLoop())
                bus.set_exit_on_disconnect(False)
                self._serve(bus, dbus, GLib)
            except (dbus.DBusException, OSError):
                pass
            finally:
                self.online = False
                self.loop = self.service = self.agent = None
                if bus is not None:
                    with contextlib.suppress(dbus.DBusException, OSError):
                        bus.close()
            time.sleep(2)

    def _serve(self, bus, dbus, GLib):
        loop = GLib.MainLoop()
        bus.call_on_disconnection(lambda _: loop.quit())
        io = BlueZ(bus, dbus)
        self.service = service = Controller(io, self.paused)
        self.agent = register_agent(io, service)
        next_poll = None
        urgent = False

        def poll():
            nonlocal next_poll, urgent
            next_poll = None
            urgent = False
            try:
                owner = str(bus.get_name_owner(BLUEZ))
                if owner != io.owner:
                    service.cancel_challenge(False)
                    service.__init__(io, service.paused)
                    manager = BLUEZ + ".AgentManager1"
                    with contextlib.suppress(dbus.DBusException):
                        io.call("/org/bluez", manager, "UnregisterAgent", PATH)
                    io.interface("/org/bluez", manager).RegisterAgent(dbus.ObjectPath(PATH), "DisplayYesNo", timeout=3)
                    io.call("/org/bluez", manager, "RequestDefaultAgent", PATH)
                    io.owner = owner
                service.tick()
                self.online = True
            except (dbus.DBusException, OSError, ValueError):
                self.online = False
            quick = self.online and (service.pending or service.restore or any(
                item.pending or item.reconnect or (not item.unbound and item.due != float("inf"))
                for item in service.profiles.values()))
            if next_poll is None:
                delay = 1000 if quick else 2000
                if self.online and service.pending and service.pending[0] in ("retry", "bond", "reopen"):
                    delay = 200
                if self.online and service.incoming:
                    delay = min(delay, max(50, int(1000 * (min(service.incoming.values()) - time.monotonic())) + 1))
                next_poll = GLib.timeout_add(delay, poll)
            return False

        def soon():
            nonlocal next_poll, urgent
            # A burst of advertisements must not keep postponing a poll.
            if urgent or self.service is not service:
                return
            urgent = True
            if next_poll is not None:
                GLib.source_remove(next_poll)
            next_poll = GLib.timeout_add(75, poll)

        # A newly plugged adapter can appear after the desktop is already up.
        def appeared(path, interfaces):
            if (ADAPTER in interfaces or interfaces.get(DEVICE, {}).get("Connected")
                    or (BLUEZ + ".Input1" in interfaces and service.devices.get(path, {}).get("Connected"))):
                soon()

        def changed(interface, values, invalidated, path=None):
            if interface == DEVICE and "Connected" in values:
                service.link_changed(path, values["Connected"])
                soon()
            elif (interface == DEVICE and (values.get("Connectable") or "RSSI" in values)
                  and service.wake_hint(path, values)):
                soon()
            elif (interface == DEVICE and service.devices.get(path, {}).get("Connected")
                  and (values.get("ServicesResolved") or "UUIDs" in values or "Modalias" in values
                       or "Bonded" in values or "Paired" in values)):
                # SDP and Input1 can arrive after the link. Keep the same
                # bounded profile job, but don't wait for the next idle poll.
                soon()

        def disconnected(reason, _message, path=None):
            service.disconnected(path, reason)
            soon()

        bus.add_signal_receiver(appeared, "InterfacesAdded", OBJECTS, bus_name=BLUEZ)
        bus.add_signal_receiver(disconnected, "Disconnected", DEVICE, bus_name=BLUEZ, path_keyword="path")
        bus.add_signal_receiver(changed, "PropertiesChanged", PROPS, bus_name=BLUEZ,
                                arg0=DEVICE, path_keyword="path")
        self.loop = GLib
        try:
            poll()
            if bus.get_is_connected():
                loop.run()
        finally:
            if next_poll is not None:
                GLib.source_remove(next_poll)

    def request(self, data):
        loop, service = self.loop, self.service
        if not loop or not self.online or not service:
            return offline() if data.get("action") in ("bt-status", "bt-stop", "bt-close") else failure(
                "Bluetooth ist noch nicht bereit. Versuche es erneut oder verwende USB.")
        reply = []
        complete = threading.Event()

        def run():
            if complete.is_set():
                return False
            try:
                if self.online and self.service is service:
                    reply.append(service.handle(data))
            except Exception:
                reply.append(failure("Bluetooth-Aktion fehlgeschlagen. Adapter prüfen und erneut versuchen."))
            finally:
                complete.set()
            return False

        loop.idle_add(run)
        if complete.wait(8) and reply:
            return reply[0]
        complete.set()
        return failure("Bluetooth antwortet gerade nicht.")


def boot_target(tree, pads):
    """One trusted pad only. No search, pairing, adapter change or profile reset."""
    if any(row.get(ADAPTER, {}).get("Discovering") for row in tree.values()):
        return
    peers = []
    for path, row in tree.items():
        if DEVICE not in row:
            continue
        radio = tree.get(path.rpartition("/dev_")[0], {}).get(ADAPTER, {})
        if not radio.get("Powered") or radio.get("PowerState", "on") != "on":
            continue
        peer = device_properties(row)
        if peer.get("Connected") and kind_of(peer) == "pad":
            return
        address = str(peer.get("Address", ""))
        if (peer.get("Bonded") and reconnectable(peer) and ADDRESS.fullmatch(address)
                and path.endswith("/dev_" + address.replace(":", "_"))
                and not any(p.get("address") == address or _wireless_player(p) for p in pads)):
            peers.append((not bool(peer.get("Connectable")), str(path)))
    if peers:
        return min(peers)[1]


def boot_wake():
    active = RUNTIME / "zocko-bt-boot/active"
    if os.getuid() != 1000 or os.geteuid() != 1000 or not active.is_dir():
        return
    import dbus
    bus = None
    started = time.monotonic()
    try:
        # X can win the race with bluetoothd, USB firmware and AutoEnable.
        # Retry only read-only readiness checks for up to two seconds.
        for attempt in range(9):
            if attempt:
                if time.monotonic() - started > 1.75:
                    return
                time.sleep(.25)
                if not active.is_dir():
                    return
            try:
                if bus is None:
                    bus = dbus.SystemBus(private=True)
                    bus.set_exit_on_disconnect(False)
                    io = BlueZ(bus, dbus)
                tree = io.objects()
            except (dbus.DBusException, OSError):
                if bus is not None:
                    bus.close()
                    bus = None
                continue
            radios = [row[ADAPTER] for row in tree.values() if ADAPTER in row]
            if any(r.get("Discovering") for r in radios):
                return
            if radios and all(r.get("PowerState") in ("off-blocked", "on-disabling") for r in radios):
                return
            # A cached keyboard, headset or untrusted pad may be published
            # before the saved controller. Do not spend the one boot attempt
            # on that partial snapshot. No scan or pairing is requested.
            if boot_target(tree, ()):
                break
        else:
            return
        # Never retry Connect. Reserve its full timeout plus a margin inside
        # the kiosk's 16-second watchdog, even after a slow D-Bus response.
        peer = boot_target(tree, player_slots.snapshot(refresh=True))
        if (peer and peer == boot_target(io.objects(), player_slots.snapshot(refresh=True))
                and active.is_dir() and time.monotonic() - started <= 15 - CONNECT_TIMEOUT):
            io.interface(peer, DEVICE).Connect(timeout=CONNECT_TIMEOUT)
    except (dbus.DBusException, OSError, ValueError):
        pass  # The kiosk retries with the current adapter and player inventory.
    finally:
        if bus is not None:
            bus.close()


if __name__ == "__main__" and sys.argv[1:] == ["--boot"]:
    boot_wake()
