"""Checked Pi 5 sessions in the active AB1 slot. Root daemon only.

The bootloader consumes the flag. No OTA transaction or permanent slot
change is made. Firmware settings are fixed and supplied by this module.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess

import ota
import slots

PI = Path("/etc/pi5")
DT = Path("/proc/device-tree")
VCIO = Path("/dev/vcio")
HWMON = Path("/sys/class/hwmon")
FAN_STOPPED = "Lüfter meldet 0 U/min ab 60 °C. Kühlung prüfen."
FIXED_FAILURES = {
    "limits": "Die Firmware hat die Mindest- oder Höchstwerte für CPU und V3D nicht bestätigt.",
    "fan": FAN_STOPPED,
    "protection": "Temperatur oder Versorgung beim Start unsicher oder nicht messbar.",
}
# Pin only the two approved 512-byte factory sectors, independent of OS version.
STOCK = {
    "A": "2ef653c5faf82cb9d3be225e76a5aa3c83c4542aa15860dbab641cd6ec8390c4",
    "B": "2fa241ee3c10286261d85dbb21093770004c453db63cfbfb3594555475a06d0c",
}
PROFILE = b"# ZOCKO OC 1\n[all]\n[board-type=0x17]\narm_freq=2800\nv3d_freq=1050\n[all]\n#"
FIXED_PROFILE = PROFILE.replace(b"arm_freq=2800\n", b"arm_freq=2800\narm_freq_min=2800\n").replace(
    b"v3d_freq=1050\n", b"v3d_freq=1050\nv3d_freq_min=1050\n")
PROTECTED = ("ota-install", "ota-usb-install", "ota-apply", "ota-rollback", "ota-grow", "android-boot")
UPDATE = ("Systemprüfung, Update oder Teststart noch nicht abgeschlossen. Deine Wahl bleibt erhalten. "
          "Spieltakt und Änderungen sind vorübergehend gesperrt.")
NORMAL = "Für diese Aktion zuerst mit Werkstakt neu starten."
AFTER_UPDATE = ("Beim Update-Teststart ist der Spieltakt gesperrt. Deine Wahl bleibt erhalten. "
                "Wähle nach Abschluss des Updates einmal Energie → Neu starten.")
UNSAFE = "Startdateien oder Slot stimmen nicht mit dem bestätigten System überein."
ERRORS = (OSError, ValueError, ota.Failure, subprocess.SubprocessError)
MAX_CLOCK, MIN_CLOCK, MEASURED = 0x30004, 0x30007, 0x30047
PREF = "game-clock.json"
INTENT = "game-clock-once.json"
BOOST = "game-clock-boost.json"
TOKEN = re.compile("[0-9a-f]{64}")


def _private():
    # The existing /data/ota directory and save_record/forget_record are
    # root-owned. The two fixed names are independent of any OTA transaction.
    directory = ota.STATE.lstat()
    ota.check(stat.S_ISDIR(directory.st_mode) and directory.st_uid == os.geteuid()
              and not directory.st_mode & 0o022 and directory.st_dev == ota.STATE.parent.stat().st_dev,
              "Spieltakt-Einstellung nicht sicher lesbar.")


def _record(name):
    _private()
    try:
        fd = os.open(ota.STATE/name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {}
    try:
        info = os.fstat(fd)
        ota.check(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                  and info.st_nlink == 1 and not info.st_mode & 0o077 and 0 < info.st_size <= 256, UNSAFE)
        data = json.loads(os.read(fd, 257))
    finally:
        os.close(fd)
    # Only an absent file means there is no record. Never treat damaged
    # preferences as an explicit opt-out.
    ota.check(isinstance(data, dict) and data, UNSAFE)
    return data


def _enabled():
    pref = _record(PREF)
    if not pref:
        return False
    ota.check(set(pref) == {"enabled"} and type(pref["enabled"]) is bool, UNSAFE)
    return pref["enabled"]


def _boost_record():
    # Keep the original format for dynamic boost. Only an explicit oc-fixed
    # confirmation may add the higher minimum clocks to the saved preference.
    record = _record(BOOST)
    if not record:
        return record
    ota.check(record.get("phase") in ("starting", "active", "maintenance", "armed", "paused"), UNSAFE)
    if "fixed" in record:
        ota.check(record["fixed"] is True, UNSAFE)
    if "reason" in record:
        ota.check(record.get("fixed") and record["phase"] == "paused"
                  and isinstance(record["reason"], str) and record["reason"] in FIXED_FAILURES, UNSAFE)
    ota.check(set(record) <= {"phase", "fixed", "reason"}, UNSAFE)
    return record


def _boost():
    return _boost_record().get("phase", "")


def _phase(value, *, fixed=None, reason=None):
    _private()
    if fixed is None:
        fixed = _boost_record().get("fixed", False)
    record = {"phase":value, "fixed":True} if fixed else {"phase":value}
    if value == "paused" and fixed and reason in FIXED_FAILURES:
        record["reason"] = reason
    ota.save_record(BOOST, record)


def pause_for_previous_version():
    """A deliberate downgrade to an older OS cannot carry a fixed profile.

    Its reader only accepts {"phase": ...}. Keep boost paused until the user
    makes a new selection on the older build. Regular upgrades never use this.
    """
    if not os.path.lexists(ota.STATE/BOOST):
        return None
    try:
        record = _boost_record()
    except ERRORS:
        # Corrupt settings must not prevent recovery of a system slot.
        return None
    if record.get("fixed"):
        _phase("paused", fixed=False)
        return record
    return None


def _clean_shutdown(slot):
    # setup copies the previous root-owned phase to tmpfs, then records
    # the current boot as unfinished. A missing or ambiguous record is unsafe.
    try:
        path = ota.RUN/".zocko-start"
        info = path.lstat()
        return (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o022 and info.st_size == 6
                and path.read_bytes() == (slot+" stop").encode("ascii"))
    except OSError:
        return False


def _discard():
    _private()
    ota.forget_record(INTENT)


def profile(slot, *, fixed=False):
    ota.check(slot in STOCK, UNSAFE)
    raw = slots.config(slot)
    ota.check(len(raw) == 512 and hashlib.sha256(raw).hexdigest() == STOCK[slot], UNSAFE)
    data = raw[:raw.rindex(b"#")] + (FIXED_PROFILE if fixed else PROFILE)
    ota.check(len(data) <= 511, UNSAFE)
    return data.ljust(511, b" ") + b"\n"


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
    if tag not in (MAX_CLOCK, MIN_CLOCK, MEASURED) or ident not in (3, 5):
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


def _sample():
    """Fixed, read-only firmware queries. Never inspect boot files on the render path."""
    import android_boot
    import hardware
    try:
        flags = android_boot.property_call(0x30046)
    except android_boot.Unavailable:
        flags = None
    return dict(cpuNowMHz=_clock(MEASURED, 3), v3dNowMHz=_clock(MEASURED, 5),
                tempC=hardware._temperature(), throttled=flags)


def _sensors(*, fixed=False):
    values = dict(cpuMHz=_clock(MAX_CLOCK, 3), v3dMHz=_clock(MAX_CLOCK, 5), **_sample())
    if fixed:
        values.update(cpuMinMHz=_clock(MIN_CLOCK, 3), v3dMinMHz=_clock(MIN_CLOCK, 5))
    return values


def _confirmed(values, fixed):
    # Confirm the firmware limits. Never substitute a target or one instant
    # of measured frequency for the configured minimum.
    return (values["cpuMHz"] == 2800 and values["v3dMHz"] == 1050 and
            (not fixed or (values.get("cpuMinMHz") == 2800 and values.get("v3dMinMHz") == 1050)))


def _display_clocks(sample):
    """Fill missing instantaneous readings only after all permission checks."""
    if sample["cpuNowMHz"] is None or sample["v3dNowMHz"] is None:
        import pi_throttled
        if sample["cpuNowMHz"] is None:
            sample["cpuNowMHz"] = pi_throttled.arm_mhz()
        if sample["v3dNowMHz"] is None:
            sample["v3dNowMHz"] = pi_throttled.v3d_mhz()


def _fan_stopped(temp):
    # The Pi fan may be stopped at idle. A missing tachometer is not a
    # positive stall reading, e.g. with an externally powered cooler.
    if temp is None or temp < 60:
        return False
    for chip in HWMON.glob("hwmon[0-9]*"):
        try:
            if ((chip/"name").read_text().strip() in ("pwmfan", "pwm_fan", "cooling_fan")
                    and (chip/"fan1_input").read_text().strip() == "0"):
                return True
        except (OSError, UnicodeError):
            continue
    return False


def _safe(values):
    ota.check(values["tempC"] is not None and values["throttled"] is not None,
              "Temperatur oder Versorgung nicht prüfbar.")
    ota.check(0 < values["tempC"] < 70 and not values["throttled"] & 0x1ffff,
              "Vor dem Test abkühlen lassen und Stromversorgung prüfen.")
    ota.check(not _fan_stopped(values["tempC"]), FAN_STOPPED)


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
    ota.check(test in (stock, target, profile(slot, fixed=True)), UNSAFE)
    return test != stock


def _fixed_sector(slot):
    return _read("tryboot.txt") == profile(slot, fixed=True)


def _idle(updates):
    ota.check(updates.ok and not updates.busy and (ota.RUN/"healthy").is_file()
              and not _pending(), UPDATE)


def status(updates):
    out = dict(ok=True, supported=False, active=False, verified=False, bootProfile="unbekannt",
               continuous=False, paused=False, canBoost=False, fixed=False,
               gameOnly=True, enabled=None, canEnable=False, canDisable=False, cpuMHz=None, v3dMHz=None,
               cpuNowMHz=None, v3dNowMHz=None, tempC=None, throttled=None,
               message="Nur für Raspberry Pi 5 Model B unter GALAXIO OS.")
    try:
        if not _board():
            return out
        out.update(supported=True)
        # A/B updates deliberately point tryboot.txt at the other slot. The
        # saved preference belongs to /data, independent of either boot file.
        phase = None
        try:
            record = _boost_record()
            phase = record.get("phase", "")
            out["fixed"] = record.get("fixed", False)
            out["enabled"] = _enabled()
            out.update(continuous=bool(phase), paused=phase=="paused")
        except ERRORS:
            # Still identify an active game boot so it can return to stock.
            out.update(message="Gespeicherte Spieltakt-Einstellung nicht lesbar.")
        if _pending() or (updates.busy and getattr(updates, "install_job", False)):
            if out["enabled"] is not None:
                out.update(message=UPDATE)
            return out
        out.update(_sensors(fixed=out["fixed"]))
        slot = (ota.RUN/"slot").read_text().strip()
        trial = _trial()
        ours = _inspect(slot)
        active = trial and ours
        verified = (active and phase in ("", "active")
                    and _fixed_sector(slot) == out["fixed"] and _confirmed(out, out["fixed"]))
        out.update(active=active, verified=verified)
        if verified:
            out["bootProfile"] = "fixed2800-v3d1050" if out["fixed"] else "cpu2800-v3d1050"
        elif not ours:
            out["bootProfile"] = "werk"
        if out["enabled"] is None:
            _idle(updates)
            _private()
            out["canReset"] = active or (not trial and not ours)
            return out
        _idle(updates)
        if active:
            out.update(canDisable=True, message=(
                "Festtakt aktiv. Firmware bestätigt die Taktgrenzen." if verified and out["fixed"] else
                "Spieltakt aktiv. Firmware bestätigt beide Höchstwerte." if verified else
                "Spieltakt nicht bestätigt. Zum Werkstakt zurückkehren."))
        elif trial or ours:
            out.update(message=AFTER_UPDATE if trial else NORMAL)
        elif out["continuous"]:
            name = "Festtakt" if out["fixed"] else "Dauerboost"
            detail = FIXED_FAILURES.get(record.get("reason"), "Start oder Schutzwerte nicht bestätigt. Vor einem neuen Versuch prüfen.")
            out.update(canDisable=True, message=(
                f"{name} pausiert. {detail}"
                if out["paused"] else f"Für Wartung mit Werkstakt gestartet. {name} bleibt gespeichert."))
            _safe(out)
            out["canBoost"] = True
        elif out["enabled"]:
            out.update(canDisable=True, message="Werkstakt. Unterstützte lokale Spiele starten automatisch mit Spieltakt.")
            _safe(out)
            out["canBoost"] = True
        else:
            _safe(out)
            out.update(canEnable=True, canBoost=True, message="Werkstakt. Spieltakt ist ausgeschaltet.")
    except ota.Failure as exc:
        out.update(message=str(exc))
    except ERRORS:
        out.update(message="Pi-Startzustand nicht prüfbar.")
    if out["supported"] and out["bootProfile"] != "unbekannt":
        _display_clocks(out)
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


def healthy(updates, *, ota_trial=False):
    # Only the first healthy kiosk in a boot may request automatic re-entry.
    # Never turn an OTA trial into a clock boot.
    try:
        if not _board():
            return
        trial = _trial()
        # A normal boot never resumes an abandoned intent. Even a staged
        # update must not leave a previous game's token usable.
        if not trial and not os.path.lexists(ota.RUN/"tryboot"):
            _discard()
        if _pending():
            return
        slot = (ota.RUN/"slot").read_text().strip()
        ours = _inspect(slot)
        if trial and not ours:
            return
        try:
            record = _boost_record()
        except ERRORS:
            # Even a damaged profile must allow a return from *our* one-shot
            # boot. Do not repair preferences, write FAT while boosted, or
            # touch an OTA trial, an unrecognised sector or a busy session.
            if not ours or ota_trial:
                return
            with updates.session_marker.open("rb") as session:
                fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
                _idle(updates)
                ota.check(ota.devices()[2] == slot, UNSAFE)
                if trial:
                    _switch(updates, "")
                    updates.busy = True
                    return "Spieltakt-Einstellung beschädigt. Neustart mit Werkstakt."
                _restore(slot)
                return
        phase, fixed = record.get("phase", ""), record.get("fixed", False)
        if ota_trial and not trial and phase:
            # The new system failed before confirmation. Do not mask the
            # rollback with another automatic reboot.
            _phase("paused")
            return
        if not phase and (not ours or (trial and not _fixed_sector(slot))):
            return
        with updates.session_marker.open("rb") as session:
            fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _idle(updates)
            ota.check(ota.devices()[2] == slot, UNSAFE)
            if trial:
                # "starting" is durable BEFORE tryboot. Without positive
                # confirmation the next normal boot must never try again.
                reason = None
                try:
                    ota.check(phase == "starting" and _enabled() and _fixed_sector(slot) == fixed, UNSAFE)
                    reason = "protection"
                    values = _sensors(fixed=fixed)
                    _safe(values)
                    reason = "limits"
                    ota.check(_confirmed(values, fixed), UNSAFE)
                    reason = None
                    _phase("active")
                except ERRORS as exc:
                    with contextlib.suppress(*ERRORS):
                        _phase("paused", reason="fan" if str(exc)==FAN_STOPPED else reason)
                    _switch(updates, "")
                    updates.busy = True
                    return "Schutzprüfung fehlgeschlagen. Neustart mit Werkstakt."
                return
            matched = ours and _fixed_sector(slot) == fixed
            _restore(slot)
            if not phase or phase == "paused":
                return
            if os.path.lexists(ota.STATE/ota.MAINTENANCE) and (
                    phase != "maintenance" or not matched or not _clean_shutdown(slot)):
                # An incomplete handoff must never trigger another clock boot.
                _phase("paused")
                return
            if phase == "maintenance":
                # Allow one full stock session, even if no update is installed.
                _phase("armed")
                return
            if (phase not in ("active", "armed") or not _clean_shutdown(slot)
                    or (phase == "active" and not matched) or not _enabled()):
                _phase("paused")
                return
            try:
                _switch(updates, "", continuous=True, fixed=fixed)
            except ERRORS:
                _phase("paused")
                return
            updates.busy = True
            if fixed:
                return "Festtakt wird geladen. GALAXIO OS prüft die Taktgrenzen beim Start."
            return "Dauerboost wird geladen. GALAXIO OS startet mit Spieltakt."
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
        slot = (ota.RUN/"slot").read_text().strip()
        return _read("tryboot.txt") in (profile(slot), profile(slot, fixed=True))
    except ERRORS:
        return True


def check_boost_update(updates):
    """Only allow staging while this boot has a verified clock profile."""
    _idle(updates)
    _private()
    state = status(updates)
    ota.check(state["active"] and state["verified"] and state["enabled"] and state["continuous"]
              and updates.session_marker is not None, NORMAL)
    _safe(state)
    return state["bootProfile"]


def restart_update(updates):
    """Bind the user's restart to this package, OS and source slot."""
    try:
        profile_id = check_boost_update(updates)
        slot = ota.devices()[2]
        ota.check(slot in STOCK and (ota.RUN/"slot").read_text().strip()==slot, UNSAFE)
        ota.check(not os.path.lexists(ota.STATE/ota.MAINTENANCE), UPDATE)
        plan = dict(source=slots.VERSION, slot=slot, target=updates.prepared, profile=profile_id)
        try:
            ota.save_record(ota.MAINTENANCE, plan)
            # Reuse the exclusive session lock and the existing, reversible
            # maintenance transition. Never write the FAT on this boot.
            result = handle({"action":"oc-return", "confirm":"yes"}, updates)
            if not result.get("reboot"):
                ota.forget_record(ota.MAINTENANCE)
            return result
        except ERRORS:
            ota.forget_record(ota.MAINTENANCE)
            raise
    except ota.Failure as exc:
        return {"ok":False,"error":str(exc)}
    except ERRORS:
        return {"ok":False,"error":"Update-Neustart nicht bestätigt."}


def check_stock_update(updates):
    """Recheck the normal boot while holding the exclusive session lock."""
    slot = (ota.RUN/"slot").read_text().strip()
    ota.check(updates.ok and updates.session_marker is not None and _board()
              and (ota.RUN/"healthy").is_file() and not _pending() and not _trial()
              and _clean_shutdown(slot) and ota.devices()[2]==slot and not _inspect(slot)
              and _enabled() and _boost() == "armed", UNSAFE)
    values = _sensors()
    _safe(values)
    # Refuse contradictory firmware limits even on a nominal stock boot.
    ota.check((values["cpuMHz"] or 0) <= 2400 and (values["v3dMHz"] or 0) < 1050, UNSAFE)


def resume_update(updates, *, ota_trial=False):
    """Consume once on the very next healthy boot, never after a power cut."""
    if not os.path.lexists(ota.STATE/ota.MAINTENANCE):
        return False
    import time
    updates.last=time.monotonic()
    try:
        try:
            plan = _record(ota.MAINTENANCE)
        finally:
            ota.forget_record(ota.MAINTENANCE)
        target = plan.get("target")
        slot = (ota.RUN/"slot").read_text().strip()
        profile_id = "fixed2800-v3d1050" if _boost_record().get("fixed") else "cpu2800-v3d1050"
        ota.check(not ota_trial and type(target) is str
                  and re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:[.](?:0|[1-9][0-9]{0,7})){2}",target)
                  and ota.numeric(target)>ota.numeric(slots.VERSION)
                  and plan==dict(source=slots.VERSION, slot=slot, target=target, profile=profile_id), UNSAFE)
        check_stock_update(updates)
        updates.prepared=""
        updates.resuming=target
        updates.message="Update mit Werkstakt wird fortgesetzt …"
        updates.start(updates.install_staged)
    except ERRORS:
        updates.resuming=False
        ota.clear_boost_files()
        updates.message="Update nicht fortgesetzt. Start und Schutzwerte prüfen. Das bisherige System bleibt aktiv."
    return True


def _reboot():
    os.sync()
    subprocess.run(["/sbin/reboot"], check=True, timeout=8, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _switch(updates, token, *, continuous=False, fixed=False):
    ota.check(not fixed or (continuous and not token), UNSAFE)
    _idle(updates)
    ota.check(_board(), "Dieses Gerät wird nicht unterstützt.")
    _, _, slot, _, _ = ota.devices()
    ota.check(slot == (ota.RUN/"slot").read_text().strip(), UNSAFE)
    ours, trial = _inspect(slot), _trial()
    if not token and not continuous:
        ota.check(ours and trial, "Kein aktiver Spieltakt.")
        # Normal reboot, no flag. Do not write to the FAT while overclocked.
        _reboot()
        return
    ota.check(not ours and not trial, AFTER_UPDATE if trial and not ours else NORMAL)
    if not continuous:
        ota.check(_enabled() and not _boost(), "Spieltakt zuerst unter System und Konsole erlauben.")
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
        # The trusted service never receives an executable, path or arguments.
        if continuous:
            _discard()
            _phase("starting", fixed=fixed)
            ota.save_record(PREF, {"enabled":True})
        else:
            ota.save_record(INTENT, {"slot":slot, "token":token})
        _sector(profile(slot, fixed=fixed))
        ota.check(_inspect(slot) and _fixed_sector(slot) == fixed, UNSAFE)
        _idle(updates)
        _safe(_sensors())
        # os/bin/shutdown consumes only this transient marker and runs
        # RESTART2 "0 tryboot" after unmounting data. No OTA trial marker.
        flag.touch(mode=0o600, exist_ok=False)
        owned = True
        _reboot()
    except ERRORS:
        if continuous:
            with contextlib.suppress(*ERRORS):
                _phase("paused")
        if owned:
            flag.unlink(missing_ok=True)
        with contextlib.suppress(*ERRORS):
            _discard()
        with contextlib.suppress(*ERRORS):
            _restore(slot)
        raise


def _resume(updates):
    # Consume before validation or delivery. A rejected or lost response
    # must never cause a second launch. A verified continuous session
    # has no game plan and must never consume a stale one.
    out = dict(ok=True, active=False, token="")
    try:
        if not _board() or not _trial():
            return out
        slot = (ota.RUN/"slot").read_text().strip()
        if not _inspect(slot):
            return out
        out["active"] = True
        if _boost() or _fixed_sector(slot):
            return out
        try:
            record = _record(INTENT)
        finally:
            _discard()
        token = record.get("token")
        if (set(record) != {"slot", "token"} or record["slot"] != slot
                or not isinstance(token, str) or not TOKEN.fullmatch(token)):
            return out
        _idle(updates)
        if not _enabled() or ota.devices()[2] != slot:
            return out
        values = _sensors()
        _safe(values)
        if values["cpuMHz"] == 2800 and values["v3dMHz"] == 1050:
            out["token"] = token
    except ERRORS:
        pass
    return out


def _toggle(updates, enable):
    _idle(updates)
    ota.check(_board(), "Dieses Gerät wird nicht unterstützt.")
    slot = (ota.RUN/"slot").read_text().strip()
    trial, ours = _trial(), _inspect(slot)
    ota.check(not trial or ours, AFTER_UPDATE)
    _private()
    if enable:
        ota.check(not trial and not ours, NORMAL)
        ota.check(not _boost(), "Dauerboost ist bereits eingerichtet.")
        _safe(_sensors())
        ota.save_record(PREF, {"enabled":True})
    else:
        _discard()
        ota.forget_record(PREF)
        ota.forget_record(BOOST)
        if trial and ours:
            _switch(updates, "")
            return True
    return False


def handle(request, updates):
    if request == {"action": "oc-sample"}:
        try:
            if _board():
                sample = _sample()
                if sample["throttled"] is None:
                    # The diagnostic fallback is read-only and restricted to
                    # benchmark sampling. It must never authorize a clock change.
                    import pi_throttled
                    sample["throttled"] = pi_throttled.read()
                _display_clocks(sample)
                return dict(ok=True, **sample)
        except ERRORS:
            pass
        return {"ok": False}
    if request == {"action": "oc-status"}:
        return status(updates)
    if request == {"action": "oc-resume"}:
        return _resume(updates)
    action = request.get("action")
    if action == "oc-game":
        if (set(request) != {"action", "confirm", "token"} or request["confirm"] != "yes"
                or not isinstance(request["token"], str) or not TOKEN.fullmatch(request["token"])):
            return {"ok": False, "error": "Spielstart nicht bestätigt."}
    elif action not in ("oc-on", "oc-off", "oc-boost", "oc-fixed", "oc-return") or request != {"action":action, "confirm":"yes"}:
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
            if action in ("oc-on", "oc-off"):
                enable = action == "oc-on"
                reboot = _toggle(updates, enable)
                if reboot:
                    updates.busy = True
                return {"ok":True, "enabled":enable, "reboot":reboot}
            if action in ("oc-boost", "oc-fixed"):
                _private()
                _enabled()
                _boost()
                _switch(updates, "", continuous=True, fixed=action == "oc-fixed")
                updates.busy = True
                return {"ok":True, "enabled":True, "reboot":True}
            maintenance = False
            if action == "oc-return" and _board() and _trial():
                # Read failures must never block an explicit return to stock.
                with contextlib.suppress(*ERRORS):
                    maintenance = _boost() == "active"
            if maintenance:
                _phase("maintenance")
            try:
                _switch(updates, request["token"] if action == "oc-game" else "")
            except ERRORS:
                if maintenance:
                    _phase("active")
                raise
            updates.busy = True
        return {"ok": True, "reboot": True}
    except ota.Failure as exc:
        return {"ok": False, "error": str(exc)}
    except ERRORS:
        return {"ok": False, "error": "Teststart nicht bestätigt. Startmedium prüfen."}
