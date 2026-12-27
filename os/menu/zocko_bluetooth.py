"""Bluetooth HID setup for the OS launcher. Only the BlueZ daemon manages keys.

All D-Bus objects, timers and requests run on one GLib thread as the gaming
user. Pair/Connect are asynchronous so the UI can answer Agent1 challenges.
"""
from pathlib import Path
import contextlib
import re
import secrets
import threading
import time

BLUEZ = "org.bluez"
ADAPTER, DEVICE, AGENT = [BLUEZ + "." + s + "1" for s in ("Adapter", "Device", "Agent")]
PROPS = "org.freedesktop.DBus.Properties"
OBJECTS = "org.freedesktop.DBus.ObjectManager"
PATH = "/org/zocko/Controller"
HID = "00001124-0000-1000-8000-00805f9b34fb"
HOG = "00001812-0000-1000-8000-00805f9b34fb"
# BlueZ 5.88 plugins/sixaxis.c and profiles/input/sixaxis.h
CABLE = {"0268", "042f", "05c4", "09cc"}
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
                result.append(dict(name=label((node / "device/name").read_text(errors="replace")),
                                   bus={"0003": "usb", "0005": "bluetooth"}.get(bus, "other"), kind=kind))
        except OSError:
            continue
    return result[:24]


def nintendo_pad(p):
    # A name only affects presentation and the follow-up HID connection.
    # Trust still requires selection and successful pairing by BlueZ.
    return any(re.fullmatch(r"Nintendo RVL-CNT-01(?:-TR)?|Joy-Con \([LR]\)", str(p.get(key, "")), re.I)
               for key in ("Name", "Alias"))


def kind_of(p):
    if nintendo_pad(p):
        return "pad"
    icon = str(p.get("Icon", ""))
    appearance = int(p.get("Appearance", 0))
    cls = int(p.get("Class", 0))
    minor = cls & 252 if cls & 0x1f00 == 0x0500 else 0
    if icon in ("input-gaming", "input-joystick") or appearance in (963, 964) or minor & 60 in (4, 8):
        return "pad"
    if icon == "input-keyboard" or appearance == 961 or minor & 64:
        return "keyboard"
    if icon == "input-mouse" or appearance == 962 or minor & 128:
        return "mouse"
    if p.get("CablePairing") or re.search(r"controller|gamepad|joystick|dualshock|dualsense|joy.con|xbox|8bitdo",
                                         str(p.get("Name", "")), re.I):
        return "pad"
    if {HID, HOG}.intersection(p.get("UUIDs", ())) or appearance == 960 or cls & 0x1f00 == 0x0500:
        return "other"
    return None


def saved(p):
    return bool(p.get("Paired") or p.get("Bonded") or p.get("CablePairing"))


def failure(message):
    return {"ok": False, "error": message}


def offline():
    return dict(ok=True, available=False, powered=False, scanning=False, usbReady=False, busy=False,
                message="Kein Bluetooth-Adapter bereit. USB funktioniert weiterhin.", inputs=inputs(),
                devices=[], prompt=None)


class Controller:
    """State is scoped to the current adapter and the ZOCKO session."""
    def __init__(self, transport):
        self.io = transport
        self.adapter = self.pending = self.challenge = None
        self.devices = {}
        self.scan_end = self.usb_end = 0
        self.message = ""
        self.powered = False
        self.retries = {}
        self.started = time.monotonic()

    def cancel_challenge(self, reject=True):
        if self.challenge:
            data, path, done, denied, until = self.challenge
            self.challenge = None
            if reject and denied:
                denied()

    def stop_search(self):
        if self.scan_end:
            self.scan_end = 0
            with contextlib.suppress(Exception):
                self.io.call(self.adapter, ADAPTER, "StopDiscovery")
        self.usb_end = 0

    def stop(self):
        self.stop_search()
        self.cancel_challenge()
        if self.pending and self.pending[0] in ("pair", "connect"):
            method = "CancelPairing" if self.pending[0] == "pair" else "Disconnect"
            path = self.pending[1]
            self.pending = None
            with contextlib.suppress(Exception):
                self.io.call(path, DEVICE, method)
        self.message = ""

    def refresh(self):
        now = time.monotonic()
        tree = self.io.objects()
        adapters = sorted(path for path, obj in tree.items() if ADAPTER in obj)
        active = [p for p in adapters if tree[p][ADAPTER].get("Powered")]
        choices = active or adapters
        current = self.adapter if self.adapter in choices else next(iter(choices), None)
        if current != self.adapter:
            self.stop()
            self.adapter, self.pending = current, None
            self.retries.clear()
            self.started = now
        props = tree.get(current, {}).get(ADAPTER, {})
        self.powered = bool(props.get("Powered"))
        self.devices = {
            str(path): row[DEVICE] for path, row in tree.items()
            if current and DEVICE in row and path.startswith(current + "/dev_")
            and ADDRESS.fullmatch(str(row[DEVICE].get("Address", "")))}
        if not current:
            return
        # A default agent can set Pairable back to true. Only initiate outbound
        # pairing on an explicit selection. Never advertise this console.
        for adapter in adapters:
            for key in ("Discoverable", "Pairable"):
                if tree[adapter][ADAPTER].get(key):
                    self.io.set(adapter, ADAPTER, key, False)
        if self.scan_end and now >= self.scan_end:
            self.stop_search()
            self.message = "Suche beendet. Bei Bedarf erneut suchen."
        if self.usb_end and now >= self.usb_end:
            self.usb_end = 0
            self.message = "USB-Kopplung beendet."
        if self.challenge and now >= self.challenge[4]:
            self.stop()
            self.message = "Die Bestätigung ist abgelaufen."
        if self.pending and self.pending[0] == "usb":
            _, path, until = self.pending
            if self.devices.get(path, {}).get("CablePairing"):
                self.io.set(path, DEVICE, "Trusted", True)
                self.message = "Per USB gekoppelt. Kabel abziehen und die PS-Taste drücken."
                self.pending = None
            elif now >= until:
                self.pending = None
                self.message = "USB-Kopplung fehlgeschlagen. Datenkabel prüfen und erneut einstecken."

    def tick(self):
        self.refresh()
        now = time.monotonic()
        if not self.powered or self.pending or self.challenge or self.scan_end or self.usb_end:
            return
        # Some pads initiate their own connection. Give them priority, then
        # try known HID devices twice at boot. Never loop after user disconnect.
        if 3 < now - self.started < 100:
            for path, p in self.devices.items():
                if p.get("Connected"):
                    self.retries[path] = (2, 0)
                    continue
                count, at = self.retries.get(path, (0, 0))
                if (count < 2 and at <= now and saved(p) and p.get("Trusted") and kind_of(p)
                        and not p.get("Blocked") and not p.get("CablePairing")):
                    self.retries[path] = (count + 1, now + 22)
                    self.io.invoke(path, "Connect", lambda: None, lambda exc: None, timeout=14)
                    break

    def state(self):
        if not self.adapter:
            return offline()
        rows = []
        for path, p in self.devices.items():
            kind = kind_of(p)
            if not kind or p.get("Blocked") or not (saved(p) or self.scan_end or p.get("Connected")):
                continue
            rows.append(dict(id=str(p["Address"]), name=label(p.get("Name") or p.get("Alias") or p["Address"]),
                             kind=kind, paired=saved(p), connected=bool(p.get("Connected"))))
        rows.sort(key=lambda row: (not row["connected"], not row["paired"], row["name"], row["id"]))
        return dict(ok=True, available=True, powered=self.powered, scanning=bool(self.scan_end),
                    usbReady=bool(self.usb_end), busy=bool(self.pending), inputs=inputs(),
                    devices=rows[:64], message=self.message, prompt=self.challenge[0] if self.challenge else None)

    def ask(self, path, mode, code="", done=None, denied=None):
        # No authorization of arbitrary nearby HID devices, even during discovery.
        self.refresh()
        p = self.devices.get(path, {})
        if mode == "usb":
            product = re.fullmatch(r"usb:v054Cp([0-9a-f]{4})d[0-9a-f]{4}", str(p.get("Modalias", "")), re.I)
            allowed = (self.usb_end and not self.pending and not p.get("Connected") and product
                       and any(pid == product[1].lower() for _, pid in cable_nodes()))
        else:
            allowed = self.pending and self.pending[:2] == ("pair", path)
        if self.challenge and self.challenge[0]["mode"] == mode == "display" and self.challenge[1] == path:
            self.challenge = None  # DisplayPasskey repeats as the user types.
        if not allowed or self.challenge or not p:
            return False
        prompt = dict(mode=mode, name=label(p.get("Name") or p.get("Alias") or p["Address"]),
                      code=code, token=secrets.token_hex(12))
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
                self.pending = ("usb", path, time.monotonic() + 6)
                self.message = "USB-Kopplung wird geprüft …"
            done()
        return self.state()

    def operation(self, action, path):
        job = (action, path, time.monotonic())
        self.pending = job
        self.retries[path] = (2, 0)
        self.message = {"pair": "Kopplung läuft …", "connect": "Verbindung wird hergestellt …",
                        "disconnect": "Verbindung wird getrennt …"}[action]

        def finish(error=None):
            if self.pending is not job:
                return
            self.pending = None
            self.cancel_challenge(False)
            if (action == "connect" and getattr(error, "get_dbus_name", lambda: None)()
                    == "org.bluez.Error.AlreadyConnected"):
                error = None
            if error is not None:
                self.message = {"pair": "Kopplung fehlgeschlagen. Kopplungsmodus starten und erneut suchen.",
                                "disconnect": "Trennen fehlgeschlagen.",
                                "connect": "Noch keine Verbindung. Gerät einschalten und erneut verbinden."}[action]
                return
            if action == "pair":
                try:
                    self.refresh()
                    device = self.devices.get(path, {})
                    if not saved(device) or not kind_of(device):
                        self.message = "Gerät wurde nicht als gekoppeltes Eingabegerät erkannt."
                        return
                    self.io.set(path, DEVICE, "Trusted", True)
                    # An ACL link during bonding doesn't imply a live HID profile.
                    if nintendo_pad(device) or not device.get("Connected"):
                        self.operation("connect", path)
                        return
                except Exception:
                    self.message = "Kopplung konnte nicht gespeichert werden. Erneut verbinden."
                    return
            self.message = "Getrennt." if action == "disconnect" else "Verbunden."

        try:
            self.io.invoke(path, action.capitalize(), finish, finish, timeout=65 if action == "pair" else 20)
        except Exception as exc:
            finish(exc)

    def handle(self, data):
        cmd = data.get("action")
        simple = {"bt-status", "bt-scan", "bt-usb", "bt-stop", "bt-enable"}
        by_id = {"bt-pair", "bt-forget", "bt-connect", "bt-disconnect"}
        if not all(type(v) is str for v in data.values()) or not (
            (cmd in simple and len(data) == 1) or
            (cmd in by_id and set(data) == {"action", "id"} and ADDRESS.fullmatch(data["id"])) or
            (cmd in ("bt-reject", "bt-accept") and set(data) == {"action", "token"})):
            return failure("Unbekannte Bluetooth-Aktion.")
        self.refresh()
        if cmd == "bt-stop":
            self.stop()
        elif cmd == "bt-status":
            pass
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
                if not self.scan_end or saved(p):
                    return failure("Bitte erneut suchen oder ein gekoppeltes Gerät verbinden.")
            elif not saved(p):
                return failure("Bitte zuerst koppeln.")
            self.stop_search()
            if cmd == "bt-forget":
                self.io.call(self.adapter, ADAPTER, "RemoveDevice", path)
                self.message = "Kopplung gelöscht."
                self.refresh()
            else:
                if cmd == "bt-connect" and not p.get("Trusted"):
                    self.io.set(path, DEVICE, "Trusted", True)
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
            transport.owner = None

        @handler("")
        def Cancel(self, sender=None):
            self.check(sender)
            service.cancel_challenge(False)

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
            if uuid in (HID, HOG) and service.pending and service.pending[:2] == ("pair", path):
                done()  # user selected this specific device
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
        method(reply_handler=success, error_handler=error, timeout=timeout)


class Bluetooth:
    def __init__(self):
        self.loop = self.service = None
        self.online = False

    def start(self):
        threading.Thread(name="zocko-bluez", target=self._run, daemon=True).start()

    def _run(self):
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        bus = dbus.SystemBus(private=True, mainloop=DBusGMainLoop())
        io = BlueZ(bus, dbus)
        self.service = service = Controller(io)
        self.agent = register_agent(io, service)

        def poll():
            try:
                owner = str(bus.get_name_owner(BLUEZ))
                if owner != io.owner:
                    service.cancel_challenge(False)
                    service.__init__(io)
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
            return True

        # A newly plugged adapter can appear after the desktop is already up.
        def appeared(path, interfaces):
            if ADAPTER in interfaces:
                GLib.idle_add(lambda: (poll(), False)[1])

        bus.add_signal_receiver(appeared, "InterfacesAdded", OBJECTS, bus_name=BLUEZ)
        self.loop = GLib
        poll()
        GLib.timeout_add_seconds(2, poll)
        GLib.MainLoop().run()

    def request(self, data):
        if not self.loop or not self.online:
            return offline() if data.get("action") in ("bt-status", "bt-stop") else failure(
                "Bluetooth ist noch nicht bereit. Versuche es erneut oder verwende USB.")
        reply = []
        complete = threading.Event()

        def run():
            if complete.is_set():
                return False
            try:
                reply.append(self.service.handle(data))
            except Exception:
                reply.append(failure("Bluetooth-Aktion fehlgeschlagen. Adapter prüfen und erneut versuchen."))
            finally:
                complete.set()
            return False

        self.loop.idle_add(run)
        if complete.wait(8) and reply:
            return reply[0]
        complete.set()
        return failure("Bluetooth antwortet gerade nicht.")
