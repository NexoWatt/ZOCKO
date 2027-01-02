"""Private interface between the ZOCKO kiosk and the OS. Run with python3 -I -B."""
import contextlib
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import threading
import time
import uuid

updates = None
booster = None
fan = None
bluetooth = None
last_usb = 0
USER = 1000
OS_ID = Path("/etc/zocko-id")
INTRO_MODE = Path.home() / ".config/zocko/intro-mode"
INPUT_READY = Path.home() / ".config/zocko/input-ready"
INTRO_MODES = ("sound", "silent", "static")
REAL_WII = Path.home() / ".config/zocko/real-wii-remote"
SOCKET = Path("/run/zocko-os.sock")
SENSOR_SOCKET = Path("/run/zocko-sensors.sock")
NETWORKS = Path("/etc/NetworkManager/system-connections")
NM = "/usr/bin/nmcli"
LIMIT = 1024
POWER = {"reboot": "/sbin/reboot", "off": "/sbin/poweroff"}


# Session only. Don't retain a ROM path, a command line or process output.
_last_emulator = None


def emulator_name(argv):
    if not argv:
        return
    app = Path(argv[0]).name
    if app == "flatpak":
        if "app.xemu.xemu" in argv:
            return "xemu"
        if any(str(arg).startswith("--command=") and str(arg).endswith("xenia_canary_linux.AppImage") for arg in argv):
            return "Xenia Canary"
    if app in ("retroarch", "zocko-retro") and "-L" in argv:
        index = argv.index("-L") + 1
        if index < len(argv):
            name = Path(argv[index]).name
            if re.fullmatch(r"[a-zA-Z0-9_+-]{1,48}_libretro[.]so", name):
                return name.removesuffix("_libretro.so")
    return {"mednafen": "Mednafen", "PPSSPPQt": "PPSSPP", "dolphin-emu": "Dolphin"}.get(app)


def launch_native(argv, game_id=None, n64="auto", *, quiet=False, session_id=None):
    """Serialize identical game starts across the ROM, port and PC launch paths."""
    import game_sessions
    stream = game_sessions.stream_key(argv)
    key = game_id or stream or session_id
    if not key:
        return _launch_native(argv, game_id, n64, quiet=quiet)
    with game_sessions.LOCK:
        if game_sessions.guard(key):
            return None
        proc = _launch_native(argv, game_id, n64, quiet=quiet)
        kind = "stream" if stream or key == "geforcenow" else "remote" if key == "steam" else "local"
        game_sessions.register(proc, kind, key)
        if kind == "local" and key.startswith(("rom:", "pack:", "zlocal:native:")):
            # Attach only a process the launcher just started. Home and pause
            # retain the process. A failure to attach must never replay it.
            with contextlib.suppress(ImportError, OSError, RuntimeError, ValueError):
                import game_clock
                game_clock.observe(key, proc)
        return proc


def _launch_steam(spawn, resources):
    """Keep the thread that started bubblewrap alive until Steam exits."""
    from concurrent.futures import Future
    started = Future()

    def owner():
        try:
            proc = spawn()
        except BaseException as exc:
            started.set_exception(exc)  # The caller releases its update lock.
            return
        with resources:
            started.set_result(proc)
            proc.wait()

    threading.Thread(target=owner, daemon=True).start()
    return started.result()


def _is_kipu(argv):
    if len(argv) != 1 or Path(argv[0]).name != "Spielen.sh":
        return False
    import native_games
    root = native_games.STORE / os.uname().machine / "kipu"
    return argv == native_games._argv(native_games.KIPU, root)


def _pairing_environment(argv):
    """Give exact launch recipes their process-local window settings."""
    if _is_kipu(argv):
        return dict(os.environ, SDL_APP_ID="ZockoKipu", SDL_VIDEO_X11_WMCLASS="ZockoKipu")
    if len(argv) == 5 and argv[:3] == ["/usr/bin/chiaki", "--fullscreen", "stream"]:
        return dict(os.environ, QT_STYLE_OVERRIDE="Zocko", QT_PLUGIN_PATH="/usr/lib/zocko/remote")
    if not argv or len(argv) != 3 or argv[:2] != ["/usr/bin/moonlight", "pair"]:
        return
    import remote_pc
    try:
        if argv != remote_pc.command({"action": "remote-pair", "host": argv[2]}):
            return
    except ValueError:
        return
    if (os.environ.get("XDG_SESSION_TYPE") != "x11" or not os.environ.get("DISPLAY")
            or os.environ.get("QT_QPA_PLATFORM", "xcb") != "xcb"
            or any(key in os.environ for key in ("QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS",
                                                  "QT_AUTO_SCREEN_SCALE_FACTOR", "QT_DEVICE_PIXEL_RATIO",
                                                  "QT_FONT_DPI"))):
        return
    import hardware
    display = hardware.request({"action": "display-mode"}).get("display")
    if display:
        # Use the active output, not the combined desktop. Keep at least a
        # 1920x1080 logical workspace for dialogs and limit scaling to 2x.
        quarters = min(8, display["width"] * 4 // 1920, display["height"] * 4 // 1080)
        if quarters > 4:
            return dict(os.environ, QT_SCALE_FACTOR=f"{quarters / 4:g}")


# ZGE launcher profile v1
_ZGE_HOME = Path("/home/zocko")
_ZGE_USER = 1000
_ZGE_CACHE = (".local", "share", "zocko", "graphics", "mesa-v1")
_ZGE_STEAM = (".local", "share", "zocko", "steam-home")
_ZGE_EMULATORS = frozenset({
    "retroarch", "zocko-retro", "mednafen", "PPSSPPQt", "PPSSPPSDL", "ppsspp",
    "dolphin-emu", "dolphin-emu-qt2", "duckstation", "duckstation-qt", "pcsx2", "pcsx2-qt",
    "flycast", "melonDS", "melonds", "mgba", "mgba-qt", "mame", "scummvm",
})


def _zge_kind(recipe, game_id):
    """Only accepted OS launch recipes. No inference from user-supplied filenames."""
    if not recipe:
        return None
    args = [os.fsdecode(arg) for arg in recipe]
    program = Path(args[0])
    if program.name in _ZGE_EMULATORS and program.parent in {
            Path("/usr/bin"), Path("/usr/local/bin"), Path("/usr/games"),
            Path("/usr/local/games"), Path("/bin"), _ZGE_HOME / ".local/bin"}:
        if len(args) > 1 and (re.fullmatch(r"rom:[0-9a-f]{32}|pack:[a-z0-9_-]{1,48}", game_id or "")
                              or (program.name in {"retroarch", "zocko-retro"} and "-L" in args)):
            return "local"
    if (args[:2] == ["/bin/busybox", "env"] or program.name in ("Spielen.sh", "ASCHORBIT", "KARDYRON")
            or program.is_relative_to(_ZGE_HOME / ".local/share/zocko-native")):
        import game_graphics
        title, _ = game_graphics._identify(args, game_id)
        if title and title.startswith("native:"):
            return "local"
    if (args[:5] == ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--unshare-pid", "--clearenv"]
            and args[-2] == "-applaunch" and re.fullmatch(r"[1-9][0-9]{0,9}", args[-1])
            and int(args[-1]) < 0xffffffff):
        import arm_steam
        root = str(_ZGE_HOME / ".local/share/Steam")
        end = ["--chdir", root, "--", "/usr/bin/dbus-run-session", "--", *arm_steam._entry(root)]
        guest = ["--bind", str(_ZGE_HOME.joinpath(*_ZGE_STEAM)), str(_ZGE_HOME)]
        if (args[-len(end)-2:-2] == end and args.count("--clearenv") == 1
                and any(args[i:i+3] == guest for i in range(len(args)))):
            return "steam"
    return None


def _zge_cache_options(steam):
    """Anchor lookups at the user's real home and reject foreign or linked paths."""
    import stat
    try:
        # Even a dangling marker is an opt-out. Never open a user-provided FIFO.
        (_ZGE_HOME / ".config/zocko/zge-cache.off").lstat()
        return {}
    except FileNotFoundError:
        pass
    flags = os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_RDONLY
    with contextlib.ExitStack() as stack:
        def folder(name, parent=None, *, create=False, private=False):
            if create:
                try:
                    os.mkdir(name, 0o700, dir_fd=parent)
                except FileExistsError:
                    pass
            fd = os.open(name, flags, dir_fd=parent)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if info.st_uid != _ZGE_USER or info.st_mode & (0o077 if private else 0o022):
                raise PermissionError
            if parent is not None and info.st_dev != os.fstat(parent).st_dev:
                raise PermissionError
            return fd

        fd = folder(_ZGE_HOME)
        space = os.fstatvfs(fd)
        if space.f_flag & os.ST_RDONLY:
            return {}
        mib = (space.f_bavail * space.f_frsize) // (1024 ** 2)
        if mib < 1024 or (space.f_files > 0 and space.f_favail < 1024):
            # Avoid an unbounded fallback to Mesa's default when space is scarce.
            return {"MESA_SHADER_CACHE_DISABLE": "true"}
        if steam:
            # This private home is already bound by arm_steam. No extra mounts.
            for component in _ZGE_STEAM:
                fd = folder(component, fd)
        for component in _ZGE_CACHE:
            fd = folder(component, fd, create=True, private=component == _ZGE_CACHE[-1])
        for item in ("mesa_shader_cache", "mesa_shader_cache_db", "mesa_shader_cache_sf"):
            try:
                meta = os.stat(item, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != _ZGE_USER or meta.st_mode & 0o022:
                return {}
        # The guest path is relative to Steam's isolated home. No cross-sandbox sharing.
        return {"MESA_SHADER_CACHE_DIR": str(_ZGE_HOME.joinpath(*_ZGE_CACHE)),
                "MESA_SHADER_CACHE_MAX_SIZE": "192M" if mib >= 4096 else "96M" if mib >= 2048 else "32M"}


def _zge_prepare(recipe, game_id, argv, env, observers=None):
    """One call per actual local launch. Preserve all prior env and game options."""
    try:
        base = os.environ if env is None else env
        if (os.getuid() != _ZGE_USER or os.geteuid() != _ZGE_USER or _ZGE_USER == 0
                or os.uname().machine != "aarch64" or base.get("ZOCKO_SESSION") != "1"
                or base.get("HOME") != str(_ZGE_HOME)):
            return argv, env
        kind = _zge_kind(recipe, game_id)
        if not kind:
            return argv, env
        import stream_performance
        if not stream_performance._v3d_available():
            return argv, env
        child = dict(base)
        observer = None
        try:
            import video_driver
        except ModuleNotFoundError as exc:
            if exc.name != "video_driver":
                raise
            # Standalone cache build, without the optional driver menu.
        else:
            if video_driver.prepare(child, argv, game_id) is not True:
                return argv, env
            observer = getattr(video_driver, "observe", None)
        options = {}
        if (child.get("ZOCKO_ZGE_CACHE", "1") == "1"
                and not any(k.startswith(("MESA_SHADER_CACHE_", "MESA_DISK_CACHE_"))
                            for k in child)
                and not any(k in child for k in ("LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE"))
                and not any(str(arg).startswith(("MESA_SHADER_CACHE_", "MESA_DISK_CACHE_")) for arg in argv)):
            try:
                options = _zge_cache_options(kind == "steam")
            except (OSError, ValueError):
                pass
        if kind == "steam":
            # Bubblewrap clears the environment. Only these cache keys enter
            # its existing user sandbox. Never pass host GL paths or add binds.
            if not options:
                return argv, env
            flags = [value for key, text in options.items() for value in ("--setenv", key, text)]
            return [*argv[:5], *flags, *argv[5:]], env
        child.update(options)
        if observers is not None and callable(observer):
            observers.append((observer, child))
            return argv, child
        return argv, child if child != base else env
    except (ImportError, OSError, ValueError, TypeError, IndexError, AttributeError, RuntimeError):
        # A failed optimisation cannot change the approved launch command.
        return argv, env


# End ZGE profile
_START_COVER = "/usr/lib/zocko/start_cover.py"


def _game_cover(resources):
    """Map the X11 cover before spawn, with a bounded, optional handshake."""
    if (os.getenv("ZOCKO_SESSION") != "1" or os.getenv("XDG_SESSION_TYPE") != "x11"
            or not os.getenv("DISPLAY")):
        return
    helper = channel = None
    try:
        channel, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        resources.enter_context(channel)
        with child:
            helper = subprocess.Popen(["/usr/bin/python3", "-B", _START_COVER, "--game"],
                                      stdin=child, stdout=child, stderr=subprocess.DEVNULL,
                                      start_new_session=True)
        threading.Thread(target=helper.wait, daemon=True).start()
        channel.settimeout(.75)
        if channel.recv(1) == b"+":
            return channel
        channel.close()
    except (OSError, RuntimeError):
        # A missing helper or stalled X server must never block gameplay.
        if channel is not None:
            channel.close()
        if helper is not None:
            with contextlib.suppress(OSError):
                helper.terminate()


def _launch_native(argv, game_id=None, n64="auto", *, quiet=False):
    """Keep rollback out of a running emulator, streaming client or browser."""
    # Both processes see the same immutable inode. Neither writes the marker
    # or consults a PID or path supplied by the UI. Browsers can coexist with a game.
    import game_graphics
    label = emulator_name(argv)
    resources = contextlib.ExitStack()
    try:
        import emulator_pads
        # A controller can join while a large N64 archive is unpacked.
        # Resolve udev indices only after that work, before spawning the core.
        deferred = None
        if (isinstance(argv, emulator_pads.Launch) and argv.emulator == "retroarch"
                and label == "mupen64plus_next" and "--appendconfig" not in argv):
            deferred, argv = argv, list(argv)
        elif isinstance(argv, emulator_pads.Launch):
            argv = argv.prepare(resources)
        zge_recipe = tuple(argv)
        argv = game_graphics.prepare(argv, game_id, session=resources)
        argv = game_graphics.focus_pause(argv)
        argv = game_graphics.with_meter(argv, game_id)
        session = resources.enter_context(OS_ID.open("rb"))
        fcntl.flock(session, fcntl.LOCK_SH | fcntl.LOCK_NB)
        if label == "mupen64plus_next":
            import n64_session
            argv = n64_session.command(argv, n64, resources, game_id=game_id)
            if deferred is not None:
                configured = deferred.prepare(resources)
                if configured[1:2] == ["--appendconfig"]:
                    # Preserve the prepared ROM path, graphics and probe flags.
                    index = argv.index("--appendconfig") + 1
                    argv[index] = configured[2] + "|" + argv[index]
        elif n64 != "auto":
            raise ValueError("Die N64-Bildhilfe ist für die gewählte Variante nicht verfügbar.")
        zge_observers = []
        extra = {}
        cover_game = False
        scratch = None
        if argv and argv[0] in ("/usr/bin/chromium", "/usr/bin/chromium-browser") and "--class=ZockoStream" in argv:
            import stream_performance
            env = stream_performance.mesa_environment(argv)
            argv, env, scratch = stream_performance.private_caches(argv, env, resources)
        else:
            import studio_games
            bundle = studio_games.launch(argv, session)
            if bundle:
                extra["cwd"], env = bundle
                cover_game = (env.get("ZOCKO_GAME_ID"), Path(argv[0]).name) in {
                    ("kipu", "Spielen.sh"), ("aschorbit", "ASCHORBIT"),
                    ("aschorbit-free", "ASCHORBIT"), ("kardyron", "KARDYRON")}
            elif argv and Path(argv[0]).name == "ASCHORBIT":
                import aschorbit
                env = aschorbit.launch_environment(argv, session, resources)
                cover_game = True
            else:
                env = _pairing_environment(argv)
                cover_game = bool(env and env.get("SDL_APP_ID") == "ZockoKipu" and _is_kipu(argv))
            argv, env = _zge_prepare(zge_recipe, game_id, argv, env, zge_observers)
            if cover_game and env and os.uname().machine == "x86_64":
                # Only after the local launch recipe and package have been checked.
                with contextlib.suppress(ImportError, OSError, RuntimeError, ValueError):
                    import pc_3d
                    env = pc_3d.game_meter(env)

        live = None
        if os.uname().machine == 'aarch64' and zge_recipe and zge_recipe[0] != '/usr/bin/bwrap':
            with contextlib.suppress(ImportError, OSError, RuntimeError, TypeError, ValueError, AttributeError):
                import zge_live
                live = zge_live.create(zge_recipe, env if env is not None else os.environ, game_id)

        # Keep the original command intact for package verification and ZGE.
        # Kipu's fixed render size applies only to this child, never to HDMI.
        if env and env.get("SDL_APP_ID") == "ZockoKipu" and _is_kipu(argv) and os.uname().machine == "aarch64":
            import hardware
            if hardware._model("aarch64").startswith("Raspberry Pi 5"):
                argv = [*argv, "--aufloesung=1080"]
        elif env and env.get("SDL_APP_ID") == "ZockoKipu" and _is_kipu(argv) and os.uname().machine == "x86_64":
            import zocko_games
            root = Path(argv[0]).parent
            command = zocko_games.pc_compatibility(root, env)
            if command:
                extra["cwd"], argv = root, command

        with contextlib.suppress(ImportError, OSError, ValueError, RuntimeError, TypeError, AttributeError):
            argv, env = game_graphics.play_options(argv, env, game_id, cover_game)

        def spawn():
            streams = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if quiet else {}
            if live and live.requested:
                streams['stderr'] = subprocess.PIPE
            cover = _game_cover(resources) if cover_game else None
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True,
                                    pass_fds=(session.fileno(),), **extra,
                                    **({"env": env} if env is not None else {}),
                                    **streams)
            if scratch is not None:
                scratch.proc = proc
            if cover is not None:
                # The pid is also the new Linux session ID. Keep the channel
                # open only while the title lives. No extra fd enters the game.
                with contextlib.suppress(OSError):
                    cover.sendall(struct.pack("=I", proc.pid))
            if live:
                try:
                    live.start(proc)
                    return proc
                except (OSError, RuntimeError, AttributeError):
                    if proc.stderr is not None:
                        proc.stderr.close()
                    # No duplicate launch or automatic retry.
            for observer, child in zge_observers:
                try:
                    observer(child, proc)
                except Exception:
                    # The child has started. Never retry or release its lock here.
                    pass
            return proc

        # Linux delivers bubblewrap's parent-death signal when the spawning
        # thread exits, even if the HTTP server and process session live on.
        if (argv and argv[0] == "/usr/bin/bwrap" and "--die-with-parent" in argv
                and "/home/zocko/.local/share/Steam/steamrtarm64/steam" in argv
                and os.uname().machine == "aarch64"):
            return _launch_steam(spawn, resources)
        proc = spawn()
        if (env and env.get("ZOCKO_GAME_ID") in ("aschorbit-free", "aschorbit")
                and zge_recipe and Path(zge_recipe[0]).name == "ASCHORBIT"):
            # A missing or full device must never replay or abort a game.
            with contextlib.suppress(Exception):
                import measurement_watch
                measurement_watch.start(resources)
    except BaseException:
        resources.close()
        raise

    global _last_emulator
    if label:
        # Keep a reference per launch so a late exit from a background game
        # can never replace the status of the latest one.
        status = {"name": label, "code": None}
        _last_emulator = status

    def wait():
        # Some programs close inherited descriptors during startup.
        with resources:
            code = proc.wait()
            if label:
                status["code"] = code

    threading.Thread(target=wait, daemon=True).start()
    return proc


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
        stderr=subprocess.PIPE, timeout=wait + 3, check=True,
    )
    return result.stdout.decode("utf-8", "replace")


def valid_ssid(text):
    return bool(text and text.isprintable() and "\ufffd" not in text and len(text.encode()) <= 32)


def local_ip(lines):
    # No external reachability test. Even a LAN-only profile may be useful.
    for row in lines.splitlines():
        if not row.startswith(("IP4.ADDRESS", "IP6.ADDRESS")):
            continue
        try:
            ip = ipaddress.ip_interface(row.partition(":")[2].strip()).ip
        except ValueError:
            continue
        if not (ip.is_link_local or ip.is_loopback or ip.is_unspecified or ip.is_multicast):
            return str(ip)
    return ""


def lan_policy(request):
    """NetworkManager owns per-device checks, route penalties and persistence."""
    action = request.get("action")
    if request != {"action":"lan-status"} and not (
            action in ("lan-check-on","lan-check-off") and request == {"action":action,"confirm":"yes"}):
        return {"ok":False}
    try:
        import dbus
    except ImportError:
        return {"ok":False,"error":"Netzwerkdienst nicht verfügbar. LAN bleibt bevorzugt."}
    bus = None
    try:
        service = "org.freedesktop.NetworkManager"
        bus = dbus.SystemBus(private=True)
        manager = bus.get_object(service, "/org/freedesktop/NetworkManager", introspect=False)
        props = dbus.Interface(manager, "org.freedesktop.DBus.Properties")
        if not props.Get(service, "ConnectivityCheckAvailable", timeout=2):
            return {"ok":False,"error":"Die optionale Internetprüfung ist nicht verfügbar."}
        if action != "lan-status":
            if action == "lan-check-on" and str(props.Get(service, "ConnectivityCheckUri", timeout=2)) not in (
                    "https://nexowatt.github.io/ZOCKO/net.txt", "https://nexowatt.github.io/GALAXIO/net.txt"):
                return {"ok":False,"error":"Unerwartete Prüfadresse. Aktualisiere das System."}
            props.Set(service, "ConnectivityCheckEnabled", dbus.Boolean(action=="lan-check-on",variant_level=1),
                      signature="ssv",timeout=3)
        enabled = bool(props.Get(service,"ConnectivityCheckEnabled",timeout=2))
        if action != "lan-status" and enabled != (action=="lan-check-on"):
            return {"ok":False,"error":"Die Einstellung wurde nicht übernommen."}
        return {"ok":True,"enabled":enabled}
    except (OSError, RuntimeError, TypeError, ValueError, dbus.exceptions.DBusException):
        return {"ok":False,"error":"Netzwerkdienst nicht erreichbar. LAN bleibt bevorzugt."}
    finally:
        if bus is not None:
            bus.close()


def status():
    devices = nm("-t", "-f", "TYPE,STATE,DEVICE", "device", "status").splitlines()
    import link_speed
    routes = link_speed._defaults()
    active = {}
    for row in devices:
        kind, _, rest = row.partition(":")
        state, _, name = rest.partition(":")
        if (state == "connected" or state.startswith("connected (")) and kind in ("ethernet","wifi") and link_speed.DEVICE.fullmatch(name):
            if kind not in active or name == routes.get("IPv4") or (
                    active[kind] != routes.get("IPv4") and name == routes.get("IPv6")):
                active[kind] = name
    result = dict(ok=True, ethernet="ethernet" in active, wifi="wifi" in active,
                  radio=any(d.startswith("wifi:") for d in devices), networks=[])
    labels = {dev: ("LAN" if kind == "ethernet" else "WLAN") for kind,dev in active.items()}
    result["routes"] = {family:labels.get(dev,"Andere") for family,dev in routes.items()}
    iface = next((routes[f] for f in ("IPv4","IPv6") if routes.get(f) in labels),
                 active.get("ethernet") or active.get("wifi"))
    if iface:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            result["ip"] = local_ip(nm("-t", "-e", "no", "-f", "IP4.ADDRESS,IP6.ADDRESS",
                                        "device", "show", iface, wait=3))
    if not result["radio"]:
        return result
    # Refreshes can be deferred by the radio after a slow association. Do
    # not lose a live connection or its address just because a scan failed.
    scan = ("-t", "-e", "yes", "-f", "IN-USE,SIGNAL,SECURITY,FREQ,SSID",
            "device", "wifi", "list", "--rescan")
    try:
        rows = nm(*scan, "auto", wait=12)
    except (OSError, subprocess.SubprocessError):
        result["scanDelayed"] = True
        try:
            rows = nm(*scan, "no", wait=3)
        except (OSError, subprocess.SubprocessError):
            return result
    found, bands, mixed = {}, {}, set()
    for line in rows.splitlines():
        fields = line.split(":", 4)
        if len(fields) != 5:
            continue
        used, strength, security, frequency, escaped = fields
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
        # An SAE-only access point can share its SSID with a transition-mode
        # access point. Keep selection and explicit retry options separate.
        key = (ssid, kind)
        if kind == "wpa-psk" and "WPA3" in security:
            mixed.add(key)
        band = re.match(r"(\d+)", frequency)
        if band:
            mhz = int(band[1])
            if 2400 <= mhz <= 2500 or 4900 <= mhz < 5925:
                bands.setdefault(key, set()).add(2 if mhz <= 2500 else 5)
        entry = dict(ssid=ssid, strength=min(int(strength), 100), kind=kind)
        if key not in found or found[key]["strength"] < entry["strength"]:
            found[key] = entry
    for key, entry in found.items():
        if key in mixed:
            entry["mixed"] = True
        if bands.get(key) == {2, 5}:
            entry["dualBand"] = True
    result["networks"] = sorted(found.values(), key=lambda row: -row["strength"])[:30]
    return result


def connection_error(exc):
    # Only these fixed descriptions reach the launcher. No raw nmcli output,
    # credentials or command arguments are returned, logged or retained.
    reason = (getattr(exc, "stderr", None) or b"").lower()
    if any(p in reason for p in (b"ip configuration", b"ip-config", b"dhcp", b"ip address")):
        return "WLAN 04 · Keine IP-Adresse erhalten. Prüfe DHCP und freie Adressen am Router."
    if any(p in reason for p in (b"secret", b"password", b"authentication", b"802.1x", b"supplicant")):
        return "WLAN 03 · Anmeldung fehlgeschlagen. Prüfe das Passwort und den WPA-Modus am Router."
    if any(p in reason for p in (b"ssid", b"no suitable device", b"network could not be found")):
        return "WLAN 02 · Netz oder Adapter nicht verfügbar. Suche erneut in der Nähe des Routers."
    if isinstance(exc, subprocess.TimeoutExpired) or getattr(exc, "returncode", 0) == 3:
        return "WLAN 05 · Zeitlimit erreicht. Prüfe den Netzwerkstatus und die Adressvergabe am Router."
    return "WLAN 06 · Verbindung abgebrochen. Prüfe Signal, Routerzugang und WPA-Modus."


def active_address(key):
    # Query the attempted UUID, never a LAN interface or a different active WLAN.
    data = nm("-t", "-e", "no", "-f", "GENERAL.STATE,IP4.ADDRESS,IP6.ADDRESS",
              "connection", "show", "--active", "uuid", key, wait=4)
    if "GENERAL.STATE:activated" not in data.splitlines():
        return ""
    return local_ip(data)


def connect(ssid, password, kind, band=""):
    if (kind not in ("wpa-psk", "sae", "wpa2-only") or band not in ("", "bg", "a")
            or not valid_ssid(ssid) or (kind == "wpa2-only" and band)):
        return {"ok": False, "error": "WLAN 01 · Ungültige Netzwerkauswahl. Bitte erneut suchen."}
    raw_key = kind != "sae" and re.fullmatch(r"[a-fA-F0-9]{64}", password)
    if (not password.isprintable() or
            not (raw_key or (1 if kind == "sae" else 8) <= len(password.encode()) <= 63)):
        return {"ok": False, "error": "WLAN 01 · Länge oder Zeichen des WLAN-Passworts prüfen."}
    key = str(uuid.uuid4())
    file = NETWORKS / ("zocko-" + key + ".nmconnection")
    # Personal networks only. Keep the normal WPA2/WPA3 negotiation intact.
    # The compatibility retry must be explicitly selected for this profile.
    method = "sae" if kind == "sae" else "wpa-psk"
    extra = "pmf=1\n" if kind == "wpa2-only" else ""
    radio = f"band={band}\n" if band else ""
    octets = "".join(str(byte) + ";" for byte in ssid.encode())
    psk = password.replace("\\", "\\\\").replace(" ", "\\s")
    profile = (f"[connection]\nid=ZOCKO-{key[:8]}\nuuid={key}\ntype=wifi\nautoconnect=false\n"
               f"[wifi]\nmode=infrastructure\nssid={octets}\n{radio}powersave=2\n"
               "security=802-11-wireless-security\n"
               f"[wifi-security]\nkey-mgmt={method}\nproto=rsn;\n{extra}psk={psk}\n"
               "[ipv4]\nmethod=auto\ndhcp-timeout=45\n[ipv6]\nmethod=auto\n")
    try:
        # Keep the temporary file hidden from NetworkManager until complete.
        NETWORKS.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=NETWORKS, prefix=".zocko-", mode="w", encoding="utf-8") as out:
            out.write(profile)
            out.flush()
            os.fsync(out.fileno())
            os.link(out.name, file)
    except OSError:
        return {"ok": False, "error": "WLAN 07 · Profil konnte nicht gespeichert werden. Prüfe den freien Speicher."}

    def discard():
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            nm("connection", "delete", "uuid", key, wait=3)
        file.unlink(missing_ok=True)

    try:
        nm("connection", "load", str(file))
    except (OSError, subprocess.SubprocessError):
        discard()
        return {"ok": False, "error": "WLAN 07 · Netzwerkdienst konnte das Profil nicht laden."}
    failure = None
    try:
        # Allow discovery + authentication + the full DHCP window. A 30 s
        # cancellation here used to remove even correctly authenticated networks.
        nm("connection", "up", "uuid", key, wait=90)
    except (OSError, subprocess.SubprocessError) as exc:
        failure = connection_error(exc)
    try:
        ip = active_address(key)
    except (OSError, subprocess.SubprocessError):
        # A failed status query must never tear down a successful activation.
        if not failure:
            return {"ok": False, "error": "WLAN 08 · Verbindungsstatus unklar. Öffne Netzwerk erneut."}
        ip = ""
    if not ip:
        discard()
        return {"ok": False, "error": failure or "WLAN 04 · Keine nutzbare IP-Adresse erhalten. Prüfe DHCP am Router."}
    result = {"ok": True, "ip": ip}
    try:
        nm("connection", "modify", "uuid", key, "connection.autoconnect", "yes")
    except (OSError, subprocess.SubprocessError):
        result["warning"] = "WLAN 09 · Verbunden. Automatische Wiederverbindung konnte nicht gespeichert werden."
    return result


def dispatch(request):
    if not isinstance(request, dict) or not all(isinstance(s, str) for s in request.values()):
        return {"ok": False}
    action = request.get("action")
    if fan is not None and action in ("fan-status", "fan-on", "fan-off"):
        return fan.handle(request)
    if booster is not None and action in ("boost-status", "boost-on", "boost-off", "boost-dynamic", "boost-play",
                                          "boost-stop", "boost-stream", "boost-cloud-on", "boost-cloud-off"):
        return booster.handle(request)
    if updates is not None and action in ("backup-usb-open", "backup-usb-eject"):
        import premium_usb
        return premium_usb.handle(request, updates)
    if updates is not None and action in ("rom-usb-status", "rom-usb-open", "rom-usb-eject",
                                         "rom-usb-remember", "rom-usb-forget",
                                         "rom-usb-measure-on", "rom-usb-measure-off"):
        import rom_usb
        return rom_usb.handle(request, updates)
    if updates is not None and action in ("rom-scan", "rom-card-scan", "rom-import", "rom-status", "rom-cancel"):
        import rom_import
        return rom_import.handle(request, updates)
    if updates is not None and action in ("oc-status", "oc-sample", "oc-on", "oc-off", "oc-boost", "oc-fixed", "oc-game", "oc-resume", "oc-return"):
        import oc_testboot
        reply = oc_testboot.handle(request, updates)
        # Keep the firmware preference intact. A live profile supersedes
        # implicit first-game reboots, never an explicit benchmark request.
        if action == "oc-status" and booster is not None and booster.dynamic and reply.get("ok"):
            reply["dynamicGames"] = True
        return reply
    if updates is not None and action in ("ota-install", "ota-usb-install", "ota-apply",
                                          "ota-rollback", "ota-grow", "android-boot"):
        import oc_testboot
        if oc_testboot.blocked(action):
            return {"ok": False, "error": oc_testboot.NORMAL}
    if updates is not None and action in ("android-check", "android-boot"):
        import android_boot
        return android_boot.handle(request, updates)
    if request == {"action": "usb-announce"}:
        return announce_usb()
    if updates is not None and action and action.startswith("ota-"):
        try:
            if action in ("ota-grow", "ota-apply"):
                with updates.transfer_guard():
                    return updates.handle(request)
            if action == "ota-rollback":
                if request != {"action": action, "confirm": "yes"}:
                    return {"ok": False}
                with OS_ID.open("rb") as session:
                    try:
                        fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        return {"ok": False, "error": "Beende zuerst alle Spiele, Apps und Browserfenster."}
                    return updates.handle(request)
            first_boot = action == "ota-healthy" and not updates.ok
            # /run survives service restarts, but never a firmware boot.
            first_kiosk = first_boot and not os.path.lexists(ota.RUN/"healthy")
            ota_trial = first_kiosk and os.path.lexists(ota.STATE/"trial")
            result = updates.handle(request)
            if first_boot and result.get("ok"):
                import oc_testboot
                message = oc_testboot.healthy(updates, ota_trial=ota_trial) if first_kiosk else None
                if message:
                    result["clockRestart"] = message
                    return result
                if first_kiosk and oc_testboot.resume_update(updates, ota_trial=ota_trial):
                    result["updateResumed"] = True
                    if updates.busy:
                        return result
                import rom_usb
                result["usbRestored"] = bool(rom_usb.restore(updates))
            return result
        except ota.Failure as exc:
            return {"ok":False,"error":str(exc)}
    if action in ("lan-status","lan-check-on","lan-check-off"):
        return lan_policy(request)
    if set(request) == {"action"} and action == "status":
        return status()
    if action == "connect" and set(request) in ({"action", "ssid", "password", "kind"},
                                                 {"action", "ssid", "password", "kind", "band"}):
        return connect(request["ssid"], request["password"], request["kind"], request.get("band", ""))
    if action in POWER and request == {"action": action, "confirm": "yes"}:
        if updates is not None and updates.busy:
            return {"ok": False, "error":"Die Updateprüfung oder Installation läuft noch."}
        os.sync()
        subprocess.run([POWER[action]], check=True, timeout=8, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}
    return {"ok": False}


def _kiosk_peer(client):
    _, uid, _ = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    return uid == USER


def handle(client):
    client.settimeout(3)
    if not _kiosk_peer(client):
        return
    try:
        incoming = client.recv(LIMIT + 1)
        if len(incoming) > LIMIT:
            return
        response = dispatch(json.loads(incoming.decode("utf-8")))
    except (ValueError, OSError, RecursionError, subprocess.SubprocessError):
        response = {"ok": False, "error": "Systemdienst nicht erreichbar. Bitte erneut versuchen."}
    client.sendall(json.dumps(response, ensure_ascii=False).encode("utf-8"))


def _sensor_request(client):
    """One fresh Pi reading. Never route a sensor packet to dispatch()."""
    client.settimeout(0.1)
    if not _kiosk_peer(client):
        return
    response = {"ok": False}
    try:
        incoming = client.recv(LIMIT + 1)
        # Preserve duplicate keys so only a single action is accepted.
        if (len(incoming) <= LIMIT and
                json.loads(incoming.decode("utf-8"), object_pairs_hook=tuple) == (("action", "oc-sample"),)):
            import oc_testboot
            response = oc_testboot.handle({"action": "oc-sample"}, updates)
    except (ValueError, RecursionError, ImportError, OSError):
        pass
    client.sendall(json.dumps(response).encode("utf-8"))


def _listen(path, handler):
    path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(path))
        try:
            path.chmod(0o600)
            os.chown(path, USER, -1)
            listener.listen(3)
            while True:
                client, _ = listener.accept()
                with client, contextlib.suppress(OSError):
                    handler(client)
        finally:
            path.unlink(missing_ok=True)


def _serve_sensors():
    # A slow network or storage request on the normal socket should not
    # interrupt monitoring. No polling, sample cache or per-client threads.
    with contextlib.suppress(OSError):
        _listen(SENSOR_SOCKET, _sensor_request)


def _start_sensors():
    # If unavailable, oc-sample remains supported on the regular socket.
    with contextlib.suppress(ImportError, OSError, RuntimeError):
        import oc_testboot
        if oc_testboot._board():
            worker = threading.Thread(target=_serve_sensors, name="zocko-sensors", daemon=True)
            worker.start()
            return worker


def serve():
    if os.getuid() != 0:
        raise SystemExit("OS-Dienst benötigt Systemrechte.")
    global updates, ota, booster, fan
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import ota
    os.environ["PATH"]="/sbin:/bin:/usr/sbin:/usr/bin"
    os.umask(0o077)
    updates = ota.Updater(OS_ID)
    import rom_usb
    rom_usb.handle({"action": "rom-usb-status"}, updates)
    import boost
    # A firmware-imposed floor can be higher than the cpufreq driver
    # advertises. This bit can only change across a reboot.
    fixed = False
    if boost.pi5():
        import oc_testboot
        state = oc_testboot.status(updates)
        fixed = state["fixed"] and state["active"]
    booster = boost.Controller(fixed=fixed)
    booster.start()
    if os.uname().machine == "x86_64":
        import pc_fan
        fan = pc_fan.Controller()
        with contextlib.suppress(OSError, RuntimeError):
            fan.start()
    import pro_recovery
    threading.Thread(target=pro_recovery.watch, name="zocko-pro-recovery", daemon=True).start()
    _start_sensors()
    _listen(SOCKET, handle)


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


def input_setup(data):
    """The first-run flag belongs to the OS profile, not to the web cache."""
    if (os.getuid() != USER or os.geteuid() != USER or not OS_ID.is_file()
            or data not in ({"action":"input-status"}, {"action":"input-done"})):
        return {"ok":False}
    try:
        if INPUT_READY.is_symlink() or INPUT_READY.parent.is_symlink():
            return {"ok":False}
        if data["action"] == "input-done" and not INPUT_READY.is_file():
            INPUT_READY.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            # Empty, fixed-name marker only. No addresses, keys or other
            # controller information are copied out of BlueZ.
            fd = os.open(INPUT_READY.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                try:
                    flag = os.open(INPUT_READY.name, os.O_WRONLY | os.O_CREAT |
                                   os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    os.close(flag)
                os.fsync(fd)
            finally:
                os.close(fd)
        return {"ok":True, "ready":INPUT_READY.is_file() and not INPUT_READY.is_symlink()}
    except OSError:
        return {"ok":False}


def diagnostics(runtime=Path('/run/user/1000'), proc=Path('/proc'), thermal=Path('/sys/class/thermal')):
    """Read-only snapshot. No URLs, account data, key history or device names."""
    result = {"ok": True, "dock": False}
    try:
        fd = os.open(runtime / 'zocko-pad-status', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            stamp, count = map(int, os.read(fd, 48).split())
        finally:
            os.close(fd)
        if 0 <= time.monotonic() - stamp <= 10 and 0 <= count <= 1024:
            result.update(dock=True, pads=count)
    except (OSError, ValueError):
        pass
    for name, field, key in [('meminfo','MemAvailable:', 'ram'), ('vmstat','oom_kill','oom')]:
        try:
            with (proc / name).open() as f:
                value = next(int(line.split()[1]) for line in f if line.startswith(field+' '))
            result[key] = value // 1024 if key == 'ram' else value
        except (OSError, StopIteration, IndexError, ValueError):
            pass
    # Linux PSI measures the fraction of time one or more tasks had to
    # wait. Only read an on-demand snapshot, no background sampler.
    for resource in ('cpu', 'io', 'memory'):
        try:
            line = (proc / 'pressure' / resource).read_text().splitlines()[0]
            match = re.match(r'some avg10=([0-9.]+) ', line)
            if match and 0 <= (percent := float(match[1])) <= 100:
                result[resource + 'Wait'] = round(percent, 1)
        except (OSError, ValueError, IndexError):
            pass
    for zone in thermal.glob('thermal_zone[0-9]*'):
        try:
            if (zone/'type').read_text().strip() in ('cpu-thermal', 'cpu_thermal', 'x86_pkg_temp'):
                result['cpu'] = round(int((zone/'temp').read_text()) / 1000)
                break
        except (OSError, ValueError):
            pass
    return result


def resume_web():
    import game_sessions
    if game_sessions.resume_web():
        return {"ok": True}
    return {"ok": False, "error": "Kein offenes Browserfenster. Gib eine Webadresse ein."}


def player_request(data):
    """The kiosk can assign existing controllers only. Do not send sysfs paths or addresses."""
    import player_slots
    try:
        if data == {"action":"players"}:
            devices = player_slots.snapshot(refresh=True)
        elif data == {"action":"players-auto"}:
            devices = player_slots.automatic()
        elif (set(data) == {"action", "id", "slot"} and data["action"] == "assign-player"
              and type(data["slot"]) is int and 1 <= data["slot"] <= 4
              and isinstance(data["id"],str) and re.fullmatch(r"[a-f0-9]{32}",data["id"])):
            devices = player_slots.assign(data["id"], data["slot"])
        else:
            return {"ok":False, "error":"Ungültige Spielerzuordnung."}
        order = player_slots.browser_order(devices)
        return {"ok":True, "players":[dict(
            id=p["id"], slot=p["slot"], name=p["name"][:96], kind=p["kind"],
            bus=p["bus"], vendor=p["vendor"], product=p["product"], order=order.index(p["path"]),
            **{k: p[k] for k in ("wireless", "proxy", "manual") if k in p})
            for p in devices]}
    except (OSError,ValueError):
        return {"ok":False, "error":"Zuweisung fehlgeschlagen. Prüfe, ob der Controller noch verbunden ist."}


def request(data):
    result = _dispatch_kiosk(data)
    # BlueZ reports Pair errors asynchronously. A successful status request
    # may be the first place the menu learns the outcome of an earlier Pair.
    if type(data) is dict and isinstance(result,dict) and (result.get("ok") is False or "pairError" in result):
        with contextlib.suppress(ImportError, OSError, ValueError):
            import console_report
            console_report.observe(data.get("action"), result)
    return result


def _dispatch_kiosk(data):
    """Called from the unprivileged launcher after checking origin and session."""
    if type(data) is not dict: return {"ok":False}
    action = data.get("action")
    if action in ("console-report","console-export"):
        import console_report
        return console_report.request(data, lambda: _dispatch_kiosk({"action":"diagnostics"}), _system)
    if action in ("rom-usb-status", "rom-usb-measure-on", "rom-usb-measure-off", "rom-usb-measure-sync"):
        import measurement_watch
        return measurement_watch.request(data, _system)
    if action in ("oc-game", "oc-resume", "oc-sample"):
        return {"ok":False}
    if action in ("oc-stage", "oc-startup", "oc-attached"):
        if os.getuid()!=USER or os.geteuid()!=USER:
            return {"ok":False}
        import game_clock
        return game_clock.request(data, _system)
    if action in ("boost-stop", "boost-stream"):
        # Native X11 helper only. The launcher UI never supplies a process ID.
        return {"ok":False}
    if action in ("sessions", "session-resume", "session-end"):
        import game_sessions
        return game_sessions.request(data)
    if isinstance(action, str) and action.startswith("remote-"):
        import remote_play
        return remote_play.current.request(data, launch_native)
    if isinstance(action, str) and action.startswith(("native-", "games-", "ports-", "graphics-", "requirements-", "share-")):
        if os.getuid() != USER or os.geteuid() != USER:
            return {"ok": False, "error": "Nur in der GALAXIO-Sitzung verfügbar."}
        if action.startswith("share-"):
            import rom_share
            return rom_share.request(data)
        if action.startswith("ports-"):
            import ports
            return ports.request(data)
        if action.startswith("graphics-"):
            import game_graphics
            return game_graphics.request(data)
        if action.startswith("requirements-"):
            import steam_requirements
            return steam_requirements.request(data)
        if action.startswith("native-"):
            import native_games
            return native_games.request(data)
        import gaming
        return gaming.request(data)
    if action in ("link-speed", "net-test", "net-result"):
        if os.getuid() != USER or os.geteuid() != USER:
            return {"ok": False}
        if action == "link-speed":
            import link_speed
            return link_speed.status() if set(data) == {"action"} else {"ok":False}
        import net_probe
        return net_probe.request(data)
    if action in ("players", "assign-player", "players-auto"):
        return player_request(data)
    if action == "pad-measure":
        if (os.getuid() != USER or os.geteuid() != USER
                or data not in ({"action":"pad-measure"}, {"action":"pad-measure", "stick":"right"})):
            return {"ok": False}
        import pad_measure
        return pad_measure.measure(right=data.get("stick") == "right")
    if action == "pc-3d":
        import pc_3d
        return pc_3d.request(data)
    if action in ("hdmi-status", "hdmi-test", "hdmi-keep", "hdmi-restore"):
        if os.getuid() != USER or os.geteuid() != USER:
            return {"ok":False}
        if action == "hdmi-test":
            import game_sessions
            live = game_sessions.request({"action":"sessions"})
            if not live.get("ok") or any(s["kind"] != "web" for s in live.get("sessions", [])):
                return {"ok":False,"error":"Speichere und beende zuerst das laufende Spiel."}
        import hdmi_test
        return hdmi_test.request(data)
    if isinstance(action, str) and action.startswith("video-driver"):
        status = data == {"action": "video-driver-status"}
        select = (action == "video-driver-select" and set(data) == {"action", "mode"}
                  and type(data["mode"]) is str and data["mode"] in ("stock", "once", "zge", "auto"))
        probe = (action == "video-driver-benchmark" and set(data) == {"action","task"}
                 and data["task"] in ("status", "stop", "720", "1080", "stress720", "stress1080", "combo1080"))
        if os.getuid() != USER or os.geteuid() != USER or not (status or select or probe):
            return {"ok": False, "error": "Ungültige Treiberauswahl."}
        try:
            import video_driver
            return video_driver.request(data)
        except (ImportError, OSError, ValueError, RuntimeError):
            return {"ok": False, "error": "Videotreiber konnten nicht geprüft werden."}
    if action in ("hardware", "performance", "display-mode"):
        import hardware
        return hardware.request(data)
    if isinstance(action, str) and action.startswith("audio-"):
        import audio_output
        return audio_output.request(data)
    if action == "web-action":
        if set(data) != {"action"}:
            return {"ok": False}
        import web_actions
        return {"ok": True, "menu": web_actions.take()}
    if action == "web-resume":
        return resume_web() if set(data) == {"action"} else {"ok":False}
    if action == "diagnostics":
        if set(data) != {"action"}:
            return {"ok": False}
        result = diagnostics()
        if _last_emulator:
            result["emulator"] = _last_emulator.copy()
        try:
            import emulator_pads
            result.update(emulator_pads.summary())
        except (OSError, ValueError):
            pass
        return result
    if action in ("input-status", "input-done"):
        return input_setup(data)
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
            assignment = player_request({"action":"players"})
            if assignment["ok"]:
                response["players"] = assignment["players"]
        if action == "bt-usb" and response.get("usbReady"):
            _system({"action": "usb-announce"})
        return response
    if action == "usb-announce":
        return {"ok": False}
    return _system(data)


def _system(data):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.settimeout({"ota-grow": 360, "ota-rollback": 240, "connect": 150}.get(str(data.get("action")), 65))
            channel.connect(str(SOCKET))
            channel.sendall(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return json.loads(channel.recv(8192))
    except (ValueError, OSError):
        return {"ok": False, "error": "Systemdienst nicht erreichbar. Bitte erneut versuchen."}


if __name__ == "__main__":
    serve()
