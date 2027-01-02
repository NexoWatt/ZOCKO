#!/usr/bin/python3 -I
"""X11 login session. Start only our own manager, optional agent and launcher."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

OPENBOX = "/usr/bin/openbox"
CONFIG = "/usr/share/zocko/linux/console/openbox.xml"
POLKIT = "/usr/bin/lxpolkit"
LAUNCHER = "/usr/bin/zocko"
DBUS = "/usr/bin/dbus-run-session"
SESSION = "/usr/bin/zocko-session"


def stop_child(proc):
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        except ProcessLookupError:
            pass


def run_session(env, stopping):
    # A private, short-lived path serves as a readiness signal. No user paths enter --startup.
    # Do not use openbox-session, which would also run the desktop's autostart applications.
    wm = agent = menu = None
    try:
        with tempfile.TemporaryDirectory(prefix="zocko-session-", dir="/tmp") as work:
            ready = Path(work) / "ready"
            wm = subprocess.Popen([OPENBOX, "--sm-disable", "--config-file", CONFIG,
                                   "--startup", "/usr/bin/touch " + str(ready)], env=env)
            deadline = time.monotonic() + 12
            while not ready.exists():
                if stopping.wait(.1):
                    return 0
                if wm.poll() is not None or time.monotonic() >= deadline:
                    sys.exit("Openbox konnte die X11-Sitzung nicht starten.")
        if stopping.is_set() or wm.poll() is not None:
            return 1
        if os.access(POLKIT, os.X_OK):
            try:
                agent = subprocess.Popen([POLKIT], env=env)
            except OSError:
                print("Systemfreigabe nicht verfügbar.", file=sys.stderr)
        menu = subprocess.Popen([LAUNCHER], env=env)
        while not stopping.wait(.3):
            result = menu.poll()
            if result is not None:
                return result
            if wm.poll() is not None:
                return 1
        return 0
    finally:
        # Never kill by name, by process group or by user. Do not remove profiles or saves.
        for child in (menu, agent, wm):
            stop_child(child)


def main():
    if os.getuid() == 0 or os.geteuid() == 0:
        sys.exit("Die Sitzung von GALAXIO OS benötigt ein normales Benutzerkonto.")
    if (not os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
            or os.environ.get("XDG_SESSION_TYPE", "x11") != "x11"
            or os.environ.get("ZOCKO_SESSION")):
        sys.exit("Bitte GALAXIO OS im Sitzungsmenü einer X11-Anmeldung auswählen.")
    if not os.access(OPENBOX, os.X_OK) or not os.path.isfile(CONFIG):
        sys.exit("Openbox oder die Konfiguration von GALAXIO OS fehlt.")
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and os.access(DBUS, os.X_OK):
        os.execv(DBUS, [DBUS, "--", SESSION])
    env = dict(os.environ, ZOCKO_SESSION="1", XDG_CURRENT_DESKTOP="ZOCKO", XDG_SESSION_TYPE="x11")
    stopping = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: stopping.set())
    return run_session(env, stopping)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as err:
        sys.exit(f"GALAXIO OS konnte nicht gestartet werden. {err}")
