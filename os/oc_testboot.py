"""One Pi 5 test session in the confirmed AB1 slot. Root daemon only.

The bootloader consumes the flag. No OTA transaction or permanent slot
change is made. Firmware settings are fixed and supplied by this module.
"""
import contextlib
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import struct
import subprocess

import ota
import slots

PI = Path("/etc/pi5")
DT = Path("/proc/device-tree")
VCIO = Path("/dev/vcio")
# Pin only the two approved 512-byte factory sectors, independent of OS version.
STOCK = {
    "A": "2ef653c5faf82cb9d3be225e76a5aa3c83c4542aa15860dbab641cd6ec8390c4",
    "B": "2fa241ee3c10286261d85dbb21093770004c453db63cfbfb3594555475a06d0c",
}
PROFILE = b"# ZOCKO OC 1\n[all]\n[board-type=0x17]\narm_freq=2800\nv3d_freq=1050\n[all]\n#"
PROTECTED = ("ota-install", "ota-usb-install", "ota-apply", "ota-rollback", "ota-grow", "android-boot")
UPDATE = "Zuerst Systemprüfung, Update oder Teststart abschließen."
NORMAL = "Für diese Aktion zuerst mit Werkstakt neu starten."
UNSAFE = "Startdateien oder Slot stimmen nicht mit dem bestätigten System überein."
ERRORS = (OSError, ValueError, ota.Failure, subprocess.SubprocessError)
MAX_CLOCK, MEASURED = 0x30004, 0x30047


def profile(slot):
    ota.check(slot in STOCK, UNSAFE)
    raw = slots.config(slot)
    ota.check(len(raw) == 512 and hashlib.sha256(raw).hexdigest() == STOCK[slot], UNSAFE)
    return (raw[:raw.rindex(b"#")] + PROFILE).ljust(511, b" ") + b"\n"


def _board():
    return (ota.ARCH == "aarch64" and PI.is_file() and
            b"raspberrypi,5-model-b" in (DT/"compatible").read_bytes().split(b"\0"))


def _trial():
    prop = DT/"chosen/bootloader/tryboot"
    try:
        data = prop.read_bytes()
    except FileNotFoundError:
        # Some firmware omits a zero property. Never infer a successful trial.
        ota.check(not (ota.RUN/"trial").exists(), "Teststart nicht eindeutig erkennbar.")
        return False
    ota.check(data in (bytes(4), b"\0\0\0\1"), "Bootloader-Status unklar.")
    return data[-1] == 1


def _pending():
    for path in (ota.STATE/"ready", ota.STATE/"pending", ota.STATE/"trial", ota.RUN/"tryboot"):
        try:
            path.lstat()  # A dangling marker must also block a second transaction.
        except FileNotFoundError:
            continue
        return True
    return False


def _clock(tag, ident):
    # Read-only property channel, clock IDs 3 (ARM) and 5 (V3D).
    if tag not in (MAX_CLOCK, MEASURED) or ident not in (3, 5):
        return None
    packet = struct.pack("<8I", 32, 0, tag, 8, 4, ident, 0, 0)
    try:
        fd = os.open(VCIO, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            if not stat.S_ISCHR(os.fstat(fd).st_mode):
                return None
            answer = struct.unpack("<8I", fcntl.ioctl(fd, 0xc0086400, packet))
        finally:
            os.close(fd)
    except (OSError, struct.error):
        return None
    if (answer[:6] != (32, 0x80000000, tag, 8, 0x80000008, ident) or answer[7] or
            not 1_000_000 <= answer[6] <= (4_000_000_000 if ident == 3 else 2_000_000_000)):
        return None
    return round(answer[6] / 1e6, 1)


def _sensors():
    import android_boot
    import hardware
    try:
        flags = android_boot.property_call(0x30046)
    except android_boot.Unavailable:
        flags = None
    return dict(cpuMHz=_clock(MAX_CLOCK, 3), v3dMHz=_clock(MAX_CLOCK, 5),
                cpuNowMHz=_clock(MEASURED, 3), v3dNowMHz=_clock(MEASURED, 5),
                tempC=hardware._temperature(), throttled=flags)


def _safe(values):
    ota.check(values["tempC"] is not None and values["throttled"] is not None,
              "Temperatur oder Versorgung nicht prüfbar.")
    ota.check(0 < values["tempC"] < 70 and not values["throttled"] & 0x1ffff,
              "Vor dem Test abkühlen lassen und Stromversorgung prüfen.")


def _read(name):
    path = ota.BOOT/name
    info = path.lstat()
    ota.check(stat.S_ISREG(info.st_mode) and info.st_size == 512 and
              info.st_dev == ota.BOOT.stat().st_dev and info.st_nlink == 1, UNSAFE)
    return ota.pi_read(path, 512)


def _inspect(slot):
    target = profile(slot)
    stock = slots.config(slot)
    ota.check(_read("config.txt") == stock, UNSAFE)
    test = _read("tryboot.txt")
    ota.check(test in (stock, target), UNSAFE)
    return test == target


def _idle(updates):
    ota.check(updates.ok and not updates.busy and (ota.RUN/"healthy").is_file()
              and not _pending(), UPDATE)


def status(updates):
    out = dict(ok=True, supported=False, active=False, verified=False,
               canEnable=False, canDisable=False, cpuMHz=None, v3dMHz=None,
               cpuNowMHz=None, v3dNowMHz=None, tempC=None, throttled=None,
               message="Nur für Raspberry Pi 5 Model B unter ZOCKO OS.")
    try:
        if not _board():
            return out
        out.update(supported=True)
        out.update(_sensors())
        slot = (ota.RUN/"slot").read_text().strip()
        trial = _trial()
        ours = _inspect(slot)
        active = trial and ours
        verified = active and out["cpuMHz"] == 2800 and out["v3dMHz"] == 1050
        out.update(active=active, verified=verified)
        _idle(updates)
        if active:
            out.update(canDisable=True, message=(
                "Teststart aktiv. Firmware bestätigt beide Höchstwerte." if verified else
                "Teststart aktiv. Höchstwerte nicht vollständig bestätigt."))
        elif trial or ours:
            out.update(message=NORMAL)
        else:
            _safe(out)
            out.update(canEnable=True, message="Werkstakt. Test gilt für einen Start.")
    except ota.Failure as exc:
        out.update(message=str(exc))
    except ERRORS:
        out.update(message="Pi-Startzustand nicht prüfbar.")
    return out


def _sector(data):
    # Only the existing FAT sector is writable. Preserve file size and location.
    path = ota.BOOT/"tryboot.txt"
    ota.check(len(data) == 512, UNSAFE)
    with ota.writable():
        ota.write(path, data, True)
    ota.check(_read("tryboot.txt") == data, "Teststartdatei nicht bestätigt.")


def _restore(slot):
    if not _pending() and _inspect(slot):
        _sector(slots.config(slot))


def healthy(updates):
    # Called after ota.confirm(). A normal boot after a crash or a finished
    # test can retire our exact, now inert tryboot file. Never touch OTA files.
    try:
        if not _board() or _trial() or _pending():
            return
        slot = (ota.RUN/"slot").read_text().strip()
        if not _inspect(slot):
            return
        with updates.session_marker.open("rb") as session:
            fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _idle(updates)
            ota.check(ota.devices()[2] == slot, UNSAFE)
            _restore(slot)
    except ERRORS:
        # Never interfere with confirmation of a real OTA boot.
        return


def blocked(action):
    if action not in PROTECTED or ota.ARCH != "aarch64":
        return False
    try:
        if os.path.lexists(ota.RUN/"tryboot"):
            return True
        if not _board() or not _trial():
            return False
        return _read("tryboot.txt") == profile((ota.RUN/"slot").read_text().strip())
    except ERRORS:
        return True


def _reboot():
    os.sync()
    subprocess.run(["/sbin/reboot"], check=True, timeout=8, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _switch(updates, enable):
    _idle(updates)
    ota.check(_board(), "Dieses Gerät wird nicht unterstützt.")
    _, _, slot, _, _ = ota.devices()
    ota.check(slot == (ota.RUN/"slot").read_text().strip(), UNSAFE)
    ours, trial = _inspect(slot), _trial()
    if not enable:
        ota.check(ours and trial, "Kein aktiver Takt-Test.")
        # Normal reboot, no flag. Do not write to the FAT while overclocked.
        _reboot()
        return
    ota.check(not ours and not trial, NORMAL)
    ota.check(not any(os.path.lexists(ota.BOOT/p)
                      for p in ("autoboot.txt", "boot.img", "tryboot.img")), UNSAFE)
    ota.check((DT/"chosen/bootloader/partition").read_bytes() == b"\0\0\0\1", UNSAFE)
    import android_boot
    try:
        rev = android_boot.property_call(android_boot.GET_BOARD_REVISION)
    except android_boot.Unavailable as exc:
        raise ota.Failure("Pi-Revision nicht prüfbar.") from exc
    ota.check(rev & (1 << 23) and (rev >> 4) & 255 == 0x17, UNSAFE)
    _safe(_sensors())
    # Validate cmdline, kernel, initramfs, DTBs and overlays of the active slot.
    ota.boot_hashes(slot, ota.PI_FILES)
    _idle(updates)
    ota.check(not _inspect(slot), UNSAFE)
    flag = ota.RUN/"tryboot"
    owned = False
    try:
        _sector(profile(slot))
        ota.check(_inspect(slot), UNSAFE)
        _idle(updates)
        _safe(_sensors())
        # os/bin/shutdown consumes only this transient marker and runs
        # RESTART2 "0 tryboot" after unmounting data. No OTA trial marker.
        flag.touch(mode=0o600, exist_ok=False)
        owned = True
        _reboot()
    except ERRORS:
        if owned:
            flag.unlink(missing_ok=True)
        with contextlib.suppress(*ERRORS):
            _restore(slot)
        raise


def handle(request, updates):
    if request == {"action": "oc-status"}:
        return status(updates)
    if request not in ({"action": "oc-on", "confirm": "yes"},
                       {"action": "oc-off", "confirm": "yes"}):
        return {"ok": False, "error": "Taktwechsel ausdrücklich bestätigen."}
    try:
        # Root daemon dispatches serially. OTA workers and game sessions
        # take shared locks on exactly this file. Refuse concurrent work.
        ota.check(updates.session_marker is not None and not updates.busy, UPDATE)
        with updates.session_marker.open("rb") as session:
            try:
                fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ota.Failure("Zuerst Spiele, Apps und Übertragungen beenden.") from exc
            _switch(updates, request["action"] == "oc-on")
            updates.busy = True
        return {"ok": True, "reboot": True}
    except ota.Failure as exc:
        return {"ok": False, "error": str(exc)}
    except ERRORS:
        return {"ok": False, "error": "Teststart nicht bestätigt. Startmedium prüfen."}
