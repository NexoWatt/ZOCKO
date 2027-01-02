"""Private per-title graphics choices for OS launches. No shell, game writes or global modesets."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading

import hardware
import device_profile
import native_games
import retro_graphics as retro
import standalone_graphics
import steam_requirements

LABELS = {"auto": "Automatisch", "performance": "Leistung", "balanced": "Ausgewogen",
          "quality": "Qualität", "off": "Spielvorgabe"}
EMULATORS = {"retroarch": "retroarch", "zocko-retro": "retroarch", "dolphin-emu": "dolphin",
             "PPSSPPQt": "ppsspp", "mednafen": "mednafen"}
PROFILES = Path.home() / ".config/zocko/game-graphics.json"
CACHE = Path.home() / ".local/share/zocko/compatibility"
LOCK = threading.Lock()
_LAUNCHER = None
_METER = None  # One selected title until the kiosk restarts. No telemetry or disk writes.
# Only send parameters understood by the game's own parser. The Steam process
# may be shared across launches, so don't attach environment overrides to it.
SOURCE = {"220", "240", "320", "380", "400", "420", "440", "500", "550", "570", "620", "730", "4000"}
UNITY = {"874390", "367520"}  # Reviewed separately from Steam's OS compatibility.
UNREAL = {"996580", "1172620", "1672970"}
RESOLUTION_BACKENDS = {"source", "unity", "unreal", "wine", "openttd", "supertux2",
                       "supertuxkart", "wesnoth", "pingus.bin"}


def _key(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 80:
        return None
    if value.startswith("zlocal:"):
        value = value[7:]
        if not value.startswith(("exe:", "native:")):
            return None
    if value.startswith("steam:"):
        return value if re.fullmatch(r"steam:[1-9][0-9]{0,9}", value) and int(value[6:]) < 0xffffffff else None
    if re.fullmatch(r"(?:rom|exe):[0-9a-f]{32}|pack:[a-z0-9_-]{1,48}", value):
        return value
    if value.startswith("native:") and (value[7:] in native_games.GAMES or
                                         native_games.studio_games.SLUG.fullmatch(value[7:])):
        return value


def _read(path, limit=131072):
    # No FIFO waits or symlink traversal through a user-owned profile.
    if path.resolve() != path:
        raise ValueError
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError
        return data


def _write(path, content):
    if not path.is_absolute() or path.parent.resolve() != path.parent or path.is_symlink():
        raise ValueError
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with file:
            file.write(content)
        os.replace(file.name, path)
    finally:
        Path(file.name).unlink(missing_ok=True)


def _mode(key, mode=None):
    with LOCK:
        try:
            settings = json.loads(_read(PROFILES))
        except FileNotFoundError:
            settings = {}
        if (type(settings) is not dict or len(settings) > 1024 or
                any(k != _key(k) or not isinstance(v, str) or v not in LABELS for k, v in settings.items())):
            raise ValueError
        if mode is not None:
            if mode == "auto":
                settings.pop(key, None)
            else:
                settings[key] = mode
            if len(settings) > 1024:
                raise ValueError
            _write(PROFILES, json.dumps(settings, sort_keys=True).encode())
        return settings.get(key, "auto")


def _runtime():
    return Path(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/1000")


def _fragment(contents, suffix=".cfg"):
    data = contents.encode()
    path = _runtime() / ("zocko-graphics-" + hashlib.sha256(data).hexdigest()[:24] + suffix)
    _write(path, data)
    return str(path)


def _screen(text, *, with_connector=False, default_refresh=60):
    """Use the primary output's *rotated* geometry, not the combined X11 desktop."""
    screens = []
    for line in text.splitlines():
        if line and not line[0].isspace():
            match = re.match(r"^\S+ connected (primary )?(\d{3,5})x(\d{3,5})[+-]\d+[+-]\d+", line)
            if match:
                w, h = int(match[2]), int(match[3])
                if 320 <= w <= 16384 and 240 <= h <= 16384:
                    screens.append([bool(match[1]), line.split()[0], w, h, default_refresh])
        elif screens and match and "*" in line:
            rate = re.search(r"\s(\d{1,3}(?:\.\d+)?)\*", line)
            if rate and 24 <= float(rate[1]) <= 500:
                screens[-1][-1] = round(float(rate[1]))
    if screens:
        primary = max(screens, key=lambda screen: screen[0])
        return tuple(primary[1:] if with_connector else primary[2:])


def _ram(key):
    if key.startswith("steam:"):
        number = key[6:]
        try:
            details = json.loads(_read(CACHE / (number + ".json")))
            if type(details) is dict and str(details.get("id")) == number:
                limit = details.get("ramMiB")
                if type(limit) is int and 0 < limit <= 1024 * 1024:
                    return limit
        except (OSError, ValueError, RuntimeError):
            pass
        return steam_requirements.MINIMUM.get(number, [0])[0]
    return 0


def set_launcher(launcher):
    """Reuse ZOCKO's own client selection and bounded Steam VDF reader."""
    global _LAUNCHER
    _LAUNCHER = launcher


def _installed_engine(root):
    # Inspect only file types, sizes and well-known relative names. Never
    # read launch options, load a library or run a command from a game.
    folder = _LAUNCHER.directory

    def regular(fd, name):
        try:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            return stat.S_ISREG(info.st_mode) and info.st_size > 0
        except OSError:
            return False

    found = set()
    with folder(root) as fd, os.scandir(fd) as entries:
        win, linux = regular(fd, "UnityPlayer.dll"), regular(fd, "UnityPlayer.so")
        try:
            engine = stat.S_ISDIR(os.stat("Engine", dir_fd=fd, follow_symlinks=False).st_mode)
        except OSError:
            engine = False
        if not (win or linux or engine):
            return "steam"
        for index, entry in enumerate(entries):
            if index >= 256:
                return "steam"
            if not entry.is_dir(follow_symlinks=False):
                continue
            name = entry.name
            if (win or linux) and name.endswith("_Data") and len(name) > 5:
                stem = name[:-5]
                if (win and regular(fd, stem + ".exe")) or (
                        linux and (regular(fd, stem + ".x86_64") or regular(fd, stem))):
                    try:
                        with folder(root / name) as data:
                            if regular(data, "globalgamemanagers"):
                                found.add("unity")
                    except OSError:
                        pass
            if engine and name != "Engine":
                for platform, extension in (("Win64", ".exe"), ("Linux", "")):
                    try:
                        with folder(root / name / "Binaries" / platform) as binaries:
                            if not regular(binaries, f"{name}-{platform}-Shipping{extension}"):
                                continue
                        with folder(root / name / "Content/Paks"):
                            found.add("unreal")
                    except OSError:
                        pass
    return found.pop() if len(found) == 1 else "steam"


def _detect_steam(number, client):
    if _LAUNCHER is None or not _LAUNCHER.steam_id(number):
        return "steam"
    client = client or _LAUNCHER.native_command("app_steam")
    if client:
        for root in _LAUNCHER.steam_libraries(client):
            apps = root / "steamapps"
            try:
                with _LAUNCHER.directory(apps) as fd:
                    spec = _LAUNCHER.steam_vdf(fd, f"appmanifest_{number}.acf", "appstate")
                title, name = spec.get("name"), spec.get("installdir")
                if (spec.get("appid") != number or spec.get("stateflags") != "4"
                        or not isinstance(title, str) or not title.strip() or not title.isprintable()
                        or not isinstance(name, str) or not name or not name.isprintable()
                        or "/" in name or "\\" in name or name in (".", "..")
                        or name.startswith(("SteamLinuxRuntime", "Steamworks Shared", "Proton "))):
                    continue
                return _installed_engine(apps / "common" / name)
            except (OSError, ValueError):
                continue
    return "steam"


def _backend(key, emulator, client=None):
    if key.startswith("steam:"):
        game = key[6:]
        if game in SOURCE:
            return "source"
        if game in UNITY:
            return "unity"
        if game in UNREAL:
            return "unreal"
        return "openttd" if game == "1536610" else _detect_steam(game, client)
    if key.startswith("exe:"):
        return "wine"
    if key.startswith("native:"):
        if key.startswith("native:zg-"):
            return "studio"
        return native_games.GAMES[key[7:]].executable
    return emulator or "retro"


def _j3455_hd500(device):
    """Only the J3455's own GPU. A separate GPU keeps the usual PC policy."""
    if device.get("arch") != "x86_64" or not re.search(
            r"\bIntel(?:\(R\)|®)?\s+Celeron(?:\(R\)|®)?\s+(?:CPU\s+)?J3455\b",
            device.get("cpuModel") or "", re.I):
        return False
    # New Mesa names the HD 500, older GL drivers may only report Broxton.
    # If GL and Vulkan disagree, the game may be using the other adapter.
    adapters = [device[key] for key in ("vulkan", "renderer") if device.get(key)]
    return bool(adapters) and all(
        not hardware.SOFTWARE.search(name) and re.search(
            r"\bIntel(?:\(R\)|®)?\s+(?:HD\s+Graphics\s+500\b|(?:HD\s+Graphics\s+)?\(?Broxton\b)",
            name, re.I) for name in adapters)


def _profile(key, emulator, mode, client=None, *, reset_pro=False):
    d = hardware.request({"action": "hardware"})
    if not d.get("ok"):
        raise ValueError
    screen = _screen(hardware._probe("/usr/bin/xrandr", "--current"), with_connector=True)
    connector, width, height, refresh = screen or ("", 1280, 720, 60)
    gpu = d.get("vulkan") or d.get("renderer") or "GPU unbekannt"
    cores, ram = d.get("cores") or 0, d.get("ramTotal") or 0
    arm = d.get("arch") == "aarch64"
    backend = _backend(key, emulator, client)
    required = _ram(key)
    accelerated = (d.get("accelerated") is True or bool(d.get("vulkan"))) and not hardware.SOFTWARE.search(gpu)
    mini = mode == "auto" and _j3455_hd500(d)
    pi5 = arm and (d.get("model") or "").startswith("Raspberry Pi 5")
    # A Vulkan device does not prove that the GL context used by a core is accelerated.
    retro_target = backend in (*retro.RETRO, "dolphin", "ppsspp", "mednafen")
    gl_fallback = (d.get("accelerated") is False or hardware.SOFTWARE.search(d.get("renderer") or ""))
    low = ((d.get("cpuTemp") or 0) >= 75 or
           (d.get("ramAvailable") is not None and d["ramAvailable"] < 768))
    policy, reason = device_profile.automatic(dict(d, gpuReady=d.get("gpuReady", accelerated)), required)
    limited = not accelerated or cores < 4 or ram < 3072 or ram < required
    if retro_target and (low or gl_fallback or (pi5 and not re.search(r"\bV3D[V]?\b", gpu + " " + (d.get("renderer") or ""), re.I))):
        limited = True
    # Automatic launch sizing reacts to current resource pressure on both
    # architectures. Keep a user's explicit quality selection and HDMI mode.
    pressure = mode == "auto" and backend in RESOLUTION_BACKENDS and bool(device_profile.pressure(d))
    # Keep inexpensive ARM ports and core-specific enhancements. On compact
    # PCs make the same savings as on AK1 without assuming an Intel renderer.
    compact = mode == "auto" and d.get("compactGPU") and backend not in ("ppsspp", retro.N64, "melonds", "desmume")
    if pressure or compact or (mode == "auto" and not arm and d.get("gpuReady") is False):
        limited = True
    if mini and backend not in ("ppsspp", retro.N64, "melonds", "desmume"):
        limited = True
    if backend == "flycast" and arm:
        limited = True
    if backend == "pcsx_rearmed" and key.startswith("pack:"):
        limited = True  # No extra detail from scaling the included 2D demos.
    native_pc = backend == retro.N64 and not arm and not mini and not limited and mode == "auto"
    effective = mode
    if mode == "auto":
        if limited or (arm and (key.startswith("steam:") or backend in ("dolphin", "supertuxkart", "play", "xemu", "xenia_edge"))):
            effective = "performance"
        elif policy == "quality":
            effective = "quality"
        else:
            effective = "balanced"

    if mode == "auto" and backend == retro.N64 and arm and not pi5:
        effective = "performance"
    level = {"performance": 0, "balanced": 1, "quality": 2, "off": 1}[effective]
    # Preserve the active aspect ratio (including a Deck's 16:10 display).
    max_width = (1280, 1600, 2560)[level]
    # Docking does not give the Deck a faster GPU. Limit only the game's
    # requested resolution, leaving the display mode and emulator clocks alone.
    docked_game = (d.get("model") in ("Steam Deck LCD", "Steam Deck OLED")
                   and connector and not connector.startswith("eDP")
                   and backend in RESOLUTION_BACKENDS)
    if mode == "auto" and (arm or docked_game):
        max_width = 1280
    if pressure and low:
        max_width = min(max_width, 960)
    factor = min(1.0, max_width / width, max_width * 0.75 / height)
    w, h = (int(edge * factor) // 2 * 2 for edge in (width, height))
    fps = min(refresh, (30 if arm or limited else 120, 60, 120)[level])
    if pressure:
        # Keep an integer number of display intervals per frame for 50/60 Hz.
        fps = max(1, refresh // max(1, (refresh + 29) // 30))
    scale = min((1, 2, 4)[level], max(1, round(height / (272 if backend == "ppsspp" else 528))))
    size = f"{w} × {h}"
    sync = ("VSync nach Spiel, Standard aus", "VSync nach Spiel, Standard an", "VSync an")[level]
    filter_name = "weich" if level == 2 else "scharf"
    note = "Zielwerte. Spiele können eigene Einstellungen bevorzugen."
    if effective == "off":
        summary = "Unveränderter Spielstart."
        note = "GALAXIO übergibt diesem Spiel keine Grafikoptionen."
    elif backend == "xenia_edge":
        scale = 1  # Display mode is independent of Xenia's draw resolution multiplier.
        summary = "Xbox 360 · Vulkan · 1× · " + ("848 × 480" if not level else "1280 × 720")
        note = "Die Auflösung gilt für Spiele mit wählbarem Videomodus. Das Spiel kann sie ignorieren."
    elif backend == "xemu":
        scale = min(2, scale) if level == 2 else 1
        summary = f"Xbox · Vulkan · {scale}× interne Auflösung"
        note = "Auf dem Pi 5 ist 1× empfohlen. Wähle bei Bildfehlern oder Ruckeln Leistung."
    elif backend == "play":
        # Play! accepts 1x, 2x, 4x and 8x. For example, a 1440p display
        # gives a 3x budget, so request 2x and show that same value in ZOCKO.
        scale = max(multiplier for multiplier in (1, 2, 4, 8) if multiplier <= scale)
        summary = f"PlayStation 2 · interne Auflösung {scale}× · Bildfilter {filter_name}"
        note = "PS2 im Originalformat. Mit „Spielvorgabe“ gelten die ursprünglichen Einstellungen."
    elif backend in retro.CORES:
        summary, note = retro.describe(backend, level, native_pc=native_pc,
                                       packed=key.startswith("pack:"), pi=arm)
        if backend in retro.LIBRARIES:
            note += " Eigene Einstellungen können Vorrang haben."
    elif backend in ("retroarch", "mednafen"):
        summary = f"Bildfilter {filter_name} · " + ("ganzzahlige Skalierung" if not level else "Seitenverhältnis erhalten")
        note = "Originaltempo der Konsole. Die interne 3D-Auflösung bleibt erhalten."
    elif backend in ("dolphin", "ppsspp"):
        summary = f"{scale}× interne Auflösung · " + ("ohne MSAA" if backend == "dolphin" else "Vollbild")
        note = "Das Spiel behält sein Originaltempo. Ein höherer Faktor benötigt mehr Grafikleistung."
        if backend == "ppsspp":
            note += " Einstellungen werden nur für diese Sitzung übernommen."
        else:
            note += " Bekannte Shader werden vorab geladen. Der Start kann länger dauern."
    elif backend == "retro":
        summary = "Je nach Konsole werden Bildfilter oder interne Auflösung angepasst."
        note = "Nur bei lokalem Spielstart. Das Spiel behält sein Originaltempo."
    elif backend in ("love", "luanti"):
        summary = "Mesa · " + sync
        note = "Nur bei kompatiblen OpenGL-Treibern. Die Auflösung wählt das Spiel."
    elif backend == "wine":
        summary = f"Wine-Desktop {size} · DXVK-Ziel {fps} FPS"
        note = "Der FPS-Wert greift nur bei aktivem, kompatiblem DXVK."
    elif backend == "steam":
        summary = f"Empfehlung im Spiel · {size} · {fps} FPS"
        note = "Für diesen Steam-Titel fehlen sichere Startoptionen. Stelle die Werte im Spiel selbst ein."
    else:
        summary = f"Startauflösung {size}" + (f" · Ziel {fps} FPS" if backend in ("source", "pingus.bin", "wesnoth") else "")
    if mini:
        note = f"GALAXIO wählt für den J3455 mit HD Graphics 500 automatisch „{LABELS[effective]}“. " + note
    elif compact and not pressure:
        note = "Hardware Manager · " + reason + ". " + note
    if mode == "auto" and retro_target and low and not native_pc:
        note += " Wenig freier RAM oder hohe CPU-Temperatur beim Start."
    if required and ram and ram < required:
        note += f" Steam nennt mindestens {required} MiB RAM. Grafikoptionen ersetzen keinen Speicher."
    if pressure:
        note += " Automatisch reduziert wegen CPU-Temperatur oder knappem Arbeitsspeicher."
    if arm and key.startswith("steam:"):
        note += " FEX und ARM64-Proton setzen einen kompatiblen Titel voraus."
    display = f"{width} × {height} · {refresh} Hz" if screen else "Bildschirm unbekannt · Ziel bis 1280 × 720"
    processor = d.get("cpuModel") or ("ARM64" if arm else "x86-64")
    device = " · ".join(filter(None, (d.get("model"), processor, gpu, f"{cores} Threads" if cores else None,
                                      f"{ram} MiB RAM" if ram else None, display)))
    profile = dict(ok=True, mode=mode, effective=effective, label=LABELS[effective], width=w, height=h,
                   fps=fps, summary=summary, note=note, device=device, scale=scale, level=level, backend=backend, nativePC=native_pc)
    if key == "native:aschorbit":
        profile.update(summary="Grafik im Spiel einstellen",
                       note="Wähle die Bildqualität direkt in ASCHORBIT.")
    elif key.startswith("native:zg-"):
        profile.update(summary="Grafik im Spiel einstellen",
                       note="Das Spiel verwaltet seine Grafikqualität selbst.")
    elif key == "native:kipu" and pi5:
        profile.update(width=1920, height=1080, summary="Feste Startauflösung · 1920 × 1080",
                       note="Änderungen unter Pause → Bildqualität gelten bis zum nächsten Spielstart.")
    elif key == "native:kipu":
        profile.update(summary="Automatische Bildqualität im Spiel",
                       note="Im Pausenmenü unter Bildqualität kannst du die Auflösung ändern.")
    elif key.startswith(("steam:", "exe:", "native:")):
        import premium_graphics
        premium_graphics.apply(profile, key, screen, reset=reset_pro)
    return profile


# The master boost switch, thermal cut-out and rollback remain in boost.Controller.
# These options can only narrow an existing lease or limit a local game's FPS.
# Older slots reject the entire document if they see a non-numeric cap.
# Import their choices only until the first v2 edit. Never rewrite their file.
PLAY = Path.home() / ".config/zocko/play-profiles-v2.json"
GODOT = ("native:aschorbit", "native:zg-aschorbit-free", "native:zg-kardyron")
HUD = ("native:kipu", *GODOT)
SCOPES = ("system", "cpu", "off")


def _play_key(value):
    key = _key(value)
    return key if key and key.startswith(("native:", "rom:", "pack:")) else None


def _valid_play(key, value):
    return (key and key == _play_key(key) and type(value) is dict and
            set(value) == {"scope", "limit", "meter"} and value["scope"] in SCOPES and
            ((type(value["limit"]) is int and value["limit"] in ((0, 30, 60) if key in GODOT else (0,)))
             or (key in GODOT and value["limit"] == "auto")) and
            (value["meter"] is None or key in HUD and type(value["meter"]) is bool))


def _play(key, change=None):
    # Existing zero values remain the explicit game default.
    default = dict(scope="system", limit="auto" if key in GODOT else 0, meter=None)
    with LOCK:
        try:
            settings = json.loads(_read(PLAY, 256 * 1024))
        except FileNotFoundError:
            try:
                settings = json.loads(_read(PLAY.with_name("play-profiles.json"), 256 * 1024))
            except FileNotFoundError:
                settings = {}
        if (type(settings) is not dict or len(settings) > 1024 or
                not all(_valid_play(k, v) for k, v in settings.items())):
            raise ValueError
        row = settings.get(key, default)
        if change is not None:
            row = dict(row, **change)
            if not _valid_play(key, row):
                raise ValueError
            if row == default:
                settings.pop(key, None)
            else:
                settings[key] = row
            if len(settings) > 1024:
                raise ValueError
            _write(PLAY, json.dumps(settings, sort_keys=True).encode())
        return row


def _limit(row):
    if row["limit"] == "auto":
        return 30 if row["scope"] == "off" else hardware.local_limit()
    return row["limit"] or (30 if row["scope"] == "off" else 0)


def _play_request(data):
    key = _play_key(data.get("id"))
    if not key:
        return {"ok": False}
    change = {k:v for k,v in data.items() if k not in ("action", "id")}
    if change and (len(change) != 1 or not set(change) <= {"scope", "limit", "meter"}):
        return {"ok": False}
    try:
        row = _play(key, change or None)
        return dict(ok=True, canLimit=key in GODOT, canMeter=key in HUD, effectiveLimit=_limit(row), **row)
    except (OSError, RuntimeError, TypeError, ValueError):
        return dict(ok=False, error="Das Spielprofil ist nicht verfügbar.")


def restrict_boost(record, runtime):
    """Send only a restriction and the kernel start tick to the X11 monitor."""
    key = _play_key(record.game)
    if not key or record.kind != "local" or not record.pid or not record.start:
        return
    scope = _play(key)["scope"]
    if scope != "system":
        _write(runtime / f"zocko-lease-{record.pid}-{record.start}", scope.encode("ascii"))


def play_options(argv, env, game_id, verified):
    """Only post-verification game parameters. No X11 modesets or arbitrary options."""
    if not verified or not argv or not env or os.getuid() != 1000 or os.geteuid() != 1000:
        return argv, env
    title = env.get("ZOCKO_GAME_ID")
    if title is None:
        title = "kipu" if env.get("SDL_APP_ID") == "ZockoKipu" else "aschorbit" if Path(argv[0]).name == "ASCHORBIT" else None
    key = {"kipu":"native:kipu", "aschorbit":"native:aschorbit",
           "aschorbit-free":"native:zg-aschorbit-free", "kardyron":"native:zg-kardyron"}.get(title)
    if not key:
        return argv, env
    row = _play(key)
    if row["meter"] is not None:
        env = {k:v for k,v in env.items() if not k.startswith("GALLIUM_HUD")}
        if row["meter"]:
            env.update(GALLIUM_HUD="simple,fps,frametime,cpu", GALLIUM_HUD_PERIOD="0.5")
    if key in GODOT and "--" in argv and "--rendering-method" in argv and "--max-fps" not in argv:
        # Keep Godot switches before the separator and preserve every game argument.
        limit = _limit(row)
        if limit:
            index = argv.index("--")
            argv = [*argv[:index], "--max-fps", str(limit), *argv[index:]]
    return argv, env


def _live(data):
    if set(data) != {"action", "id"} or type(data["id"]) is not str or not re.fullmatch("[a-f0-9]{32}|internal", data["id"]):
        return {"ok": False}
    result = dict(ok=True, cpu=hardware._temperature(), available=hardware._memory()[1], fps=None)
    if data["id"] == "internal" or os.uname().machine != "aarch64":
        return result
    try:
        import time
        import game_sessions
        import zge_live
        with game_sessions.LOCK:
            own = next((s for s,t in game_sessions._tokens.items() if t == data["id"] and s.kind == "local"), None)
        if own and own.pid and game_sessions._process(own.pid) == (own.pid, own.start):
            row = json.loads(_read(zge_live.LIVE, 4096))
            if (type(row) is dict and row.get("state") == "active" and
                    (row.get("pid"), row.get("start")) == (own.pid, own.start) and
                    type(row.get("updated")) in (int,float) and 0 <= time.monotonic()-row["updated"] <= 2.5 and
                    type(row.get("fps")) in (int,float) and 0 < row["fps"] < 1000):
                result["fps"] = row["fps"]
    except (ImportError, OSError, RuntimeError, ValueError):
        pass
    return result


def request(data):
    """Only a catalogue key, optional emulator tag and enumerated mode cross the API."""
    if type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000:
        return {"ok": False}
    if data.get("action") == "graphics-play":
        return _play_request(data)
    if data.get("action") == "graphics-live":
        return _live(data)
    if data.get("action") in ("graphics-pro-status", "graphics-pro-set"):
        import premium_graphics
        return premium_graphics.request(data)
    global _METER
    key, emulator = _key(data.get("id")), data.get("emulator", "")
    if not isinstance(emulator, str) or emulator not in ("", *retro.RETRO, *EMULATORS.values()):
        return {"ok": False}
    if emulator in retro.CORES and not (key and key.startswith(("rom:", "pack:"))):
        return {"ok": False}
    fields = {"action", "id"} | ({"emulator"} if "emulator" in data else set())
    mode = None
    if data.get("action") == "graphics-set":
        fields.add("mode")
        mode = data.get("mode")
        if not isinstance(mode, str) or mode not in LABELS:
            return {"ok": False}
    elif data.get("action") == "graphics-meter":
        fields.add("enabled")
        if (type(data.get("enabled")) is not bool or emulator not in retro.RETRO
                or not key or not key.startswith(("rom:", "pack:"))):
            return {"ok": False}
    elif data.get("action") != "graphics-status":
        return {"ok": False}
    if not key or fields != set(data):
        return {"ok": False}
    try:
        profile = _profile(key, emulator, _mode(key, mode), reset_pro=mode is not None)
        if emulator in retro.RETRO and key.startswith(("rom:", "pack:")):
            with LOCK:
                if data.get("enabled") is True:
                    _METER = key
                elif data.get("enabled") is False and key == _METER:
                    _METER = None
                profile["meter"] = key == _METER
        return profile
    except (OSError, RuntimeError, ValueError):
        return {"ok": False, "error": "Das Grafikprofil konnte nicht geladen oder gespeichert werden."}


def _identify(args, game_id):
    """Match only known ZOCKO launch recipes. Never infer a title from a ROM's basename."""
    program = Path(args[0]).name
    if (str(args[0]).startswith(str(native_games.STORE) + "/")
            or Path(args[0]).is_relative_to(native_games.studio_games.ZGE_DIR)):
        try:
            local = native_games.studio_games.resolve_command(args)
            if local:
                return "native:" + local[0].name, ""
        except (OSError, ValueError, RuntimeError):
            return None, ""
    if program in EMULATORS:
        key = _key(game_id)
        if key and key.startswith(("rom:", "pack:")) and len(args) > 1 and Path(args[-1]).is_absolute():
            if program in ("retroarch", "zocko-retro") and len(args) >= 4 and args[-3] == "-L":
                core = retro.identify(program, args[-2])
                if core != "retroarch":
                    return key, core
            return key, EMULATORS[program]
    elif program in ("flatpak", "bwrap") and len(args) >= 4 and args[-2] == "-applaunch":
        if ((program == "flatpak" and args[-3] == "com.valvesoftware.Steam") or
                (program == "bwrap" and args[-3].endswith("/steamrtarm64/steam"))):
            return _key("steam:" + args[-1]), ""
    elif (program == "flatpak" and len(args) >= 4 and args[-2] == "org.winehq.Wine" and
          args[-3].startswith("--env=WINEPREFIX=") and args[-1].lower().endswith(".exe")):
        return _key("exe:" + Path(args[-3]).name), ""
    elif args[:2] == ["/bin/busybox", "env"] or program in ("Spielen.sh", "ASCHORBIT"):
        if program == "ASCHORBIT":
            from aschorbit import PORTABLE, command
            if args == command(PORTABLE, os.uname().machine):
                return "native:aschorbit", ""
        for slug, game in native_games.GAMES.items():
            root = native_games.STORE / os.uname().machine / slug
            if args == native_games._argv(game, root):
                return "native:" + slug, ""
    return None, ""


def _core_options(values, session):
    text = "".join(f'{key} = "{value}"\n' for key, value in values.items())
    if session is None:
        return _fragment(text, ".opt")
    # RetroArch writes the .opt file back on exit. Never let a background
    # game rewrite another game's current settings or leave options behind.
    private = session.enter_context(tempfile.TemporaryDirectory(prefix="zocko-core-", dir=_runtime()))
    target = Path(private) / "graphics.opt"
    _write(target, text.encode())
    return str(target)


def xbox_options(engine, level=None, scale=1, *, session=None):
    # Fixed local-only settings also apply when automatic graphics is off.
    # This version of Xenia defaults to a license override. Explicitly disable it.
    if engine == "xemu":
        opts = {"xemu_renderer": "vulkan", "xemu_network_backend": "disabled", "xemu_language": "german"}
        if level is not None:
            opts.update(xemu_surface_scale=str(scale), xemu_async_pipelines="enabled")
    elif engine == "xenia_edge":
        opts = {"xenia_graphics_api": "vulkan", "xenia_license_mask": "0", "xenia_user_language": "German"}
        if level is not None:
            opts.update(xenia_draw_resolution_scale="1", xenia_render_target_path="performance",
                        xenia_internal_display_resolution="5" if level == 0 else "8",
                        xenia_unlock_framerate="disabled", xenia_async_shader_compilation="enabled")
    else:
        raise ValueError
    return _core_options(opts, session)


def _append_retroarch(args, fragment):
    # RetroArch accepts a single list of files. Later entries win, so leave
    # controller bindings, save paths and core options in their original order.
    if "|" in fragment:
        return args
    if "--appendconfig" in args:
        index = args.index("--appendconfig") + 1
        if index >= len(args) or args[index].startswith("-"):
            return args
        return [*args[:index], args[index] + "|" + fragment, *args[index + 1:]]
    for index, value in enumerate(args):
        if value.startswith("--appendconfig="):
            previous = value.partition("=")[2]
            if not previous:
                return args
            return [*args[:index], "--appendconfig", previous + "|" + fragment, *args[index + 1:]]
    return [args[0], "--appendconfig", fragment, *args[1:]]


# RetroArch checks the null menu driver even if the joypad driver supplies
# its own Guide binding. Apply this only to a core launch, never rewrite the
# player's existing settings or interfere with the independent ZOCKO dock.
PLAY_ONLY = str(Path(__file__).with_name("retroarch-play.cfg"))


# Dolphin 2606a's Qt frontend checks PermissionAsked even in batch mode.
# -C overrides the base INI in memory. A non-identifying placeholder keeps
# Dolphin from generating and saving a new ID even when reporting is disabled.
_DOLPHIN_PLAY = (
    "Dolphin.Interface.PauseOnFocusLost=True",
    "Dolphin.Display.Fullscreen=True",
    "Dolphin.Display.FullscreenDisplayRes=Auto",
    "Dolphin.Analytics.Enabled=False",
    "Dolphin.Analytics.PermissionAsked=True",
    "Dolphin.Analytics.ID=" + "0" * 32,
)


def _dolphin_play(argv):
    args = [os.fsdecode(arg) for arg in argv]
    for i, flag in enumerate(args[1:], 1):
        if ((flag in ("-e", "--exec") and i + 1 < len(args) and args[i + 1])
                or (flag.startswith("--exec=") and flag != "--exec=")):
            # Keep controller and game-specific graphics arguments. Batch
            # hides the main window and turns off RenderToMain for this run.
            if "-b" not in args and "--batch" not in args:
                args.insert(i, "-b")
            return [args[0], *(part for option in _DOLPHIN_PLAY for part in ("-C", option)), *args[1:]]
    return argv


def focus_pause(argv):
    """Apply game-only UI and focus settings even when the graphics profile is off."""
    if not argv or os.getuid() != 1000 or os.geteuid() != 1000:
        return argv
    try:
        app = Path(argv[0]).name
        if app == "dolphin-emu":
            return _dolphin_play(argv)
        if app in ("retroarch", "zocko-retro") and "-L" in argv:
            args = [os.fsdecode(arg) for arg in argv]
            # RetroArch's X11 backend treats exclusive fullscreen as always
            # focused. Keep borderless fullscreen for old OTA profiles too.
            return _append_retroarch(args, PLAY_ONLY)
    except (OSError, ValueError):
        pass  # Invalid arguments cannot supply a session profile.
    return argv


def with_meter(argv, key):
    """RetroArch reports frontend FPS, not unique frames rendered by the game."""
    if (not key or key != _METER or not argv or Path(argv[0]).name not in ("retroarch", "zocko-retro")
            or "-L" not in argv or os.getuid() != 1000 or os.geteuid() != 1000):
        return argv
    try:
        return _append_retroarch(argv, _fragment('fps_show = "true"\nfps_update_interval = "60"\n'))
    except (OSError, ValueError, RuntimeError):
        return argv


def _retroarch(args, level, *, engine="retroarch", core_opt=None, private=False):
    if "-L" not in args:
        return args
    options = ""
    if core_opt is not None:
        if not re.fullmatch(r"/[A-Za-z0-9._/-]+", core_opt):
            return args
        options = f'core_options_path = "{core_opt}"\nglobal_core_options = "true"\n'
        # RetroArch checks title and folder .opt files before core_options_path.
        # Play! exposes just the three graphics options managed by this profile.
        # Xbox also needs this for the dashboard and unmanaged graphics, so its
        # wrapper applies the setting at the end of the config chain.
        if engine == "play":
            options += 'game_specific_options = "false"\n'
    if engine == "pcsx_rearmed" and level == 0:
        # Keep the core's own renderer and BIOS choice. Performance mode
        # needs neither a second presentation queue nor a frontend shader.
        options += 'video_threaded = "false"\nvideo_shader_enable = "false"\n'
    # PS2 and Xbox use 1x internally on the Pi. Integer scaling here would
    # shrink a 480-line frame to just 480 of 720 lines despite Fit Screen.
    integer = level == 0 and core_opt is None
    smooth = level == 2 and engine not in retro.LIBRARIES
    config = (options + 'config_save_on_exit = "false"\nvideo_force_aspect = "true"\n'
              f'video_scale_integer = "{str(integer).lower()}"\n'
              f'video_smooth = "{str(smooth).lower()}"\n')
    if private and core_opt is not None:
        # Keep the config with its one-off options so both leave with the session.
        cfg = Path(core_opt).with_name("session.cfg")
        _write(cfg, config.encode())
        fragment = str(cfg)
    else:
        fragment = _fragment(config)
    return _append_retroarch(args, fragment)


def _mednafen(args, level):
    if "-force_module" not in args:
        return args
    system = args[args.index("-force_module") + 1]
    if system not in ("md", "sms", "gg", "ss", "pce", "pcfx"):
        return args
    text = ""
    if "-ovconfig" in args:
        index = args.index("-ovconfig") + 1
        path = Path(args[index])
        if path != _runtime() / f"zocko-pad-{system}.cfg":
            return args
        text = _read(path).decode() + "\n"
    text += f"{system}.videoip {int(level == 2)}\n{system}.stretch {'aspect' if level else 'aspect_int'}\n"
    fragment = _fragment(text)
    if "-ovconfig" in args:
        args[index] = fragment
        return args
    return args[:-1] + ["-ovconfig", fragment, args[-1]]


def _wine(args, size, fps):
    # explorer creates a virtual desktop in this game's existing prefix.
    # Preserve the selected EXE as one argument even when its path has spaces.
    path = args[-1]
    if not path.startswith("/") or any(ch in path for ch in ('"', ':', '\\')):
        return args
    windows_path = "Z:" + path.replace("/", "\\")
    return [*args[:-2], f"--env=DXVK_CONFIG=dxvk.maxFrameRate = {fps}", args[-2],
            r"C:\windows\explorer.exe", f"/desktop=ZOCKO,{size}", windows_path]


def prepare(argv, game_id=None, *, session=None):
    """Return a launch-local command. Diagnostics and profile I/O must never block normal play."""
    if not argv or os.getuid() != 1000 or os.geteuid() != 1000:
        return argv
    try:
        args = [os.fsdecode(arg) for arg in argv]
        key, emulator = _identify(args, game_id)
        if not key or key.startswith("native:zg-") or key in ("native:kipu", "native:aschorbit") or emulator == retro.N64:
            # n64_session applies its own user choice after checking the cartridge.
            return argv
        mode = _mode(key)
        if mode == "off":
            import premium_graphics
            if not premium_graphics.selected(key):
                return argv
        p = _profile(key, emulator, mode, args[:-2] if key.startswith("steam:") else None)
        if mode == "off" and not p.get("proActive"):
            return argv
        target, level, scale = p["backend"], p["level"], p["scale"]
        w, h, fps = str(p["width"]), str(p["height"]), str(p["fps"])
        size = f"{w}x{h}"
        if target in ("dolphin", "ppsspp"):
            return standalone_graphics.prepare(args, p, _read, _fragment)
        if target in retro.LIBRARIES:
            values = retro.options(target, level, key, args[-1])
            opt = retro.session_file(target, values, _runtime(), session, _read)
            return _retroarch(args, level, engine=target, core_opt=opt, private=True)
        if target in retro.XBOX or target == "play":
            if target == "play":
                opt = _core_options({"play_res_multi": f"{scale}x", "play_presentation_mode": "Fit Screen",
                                     "play_bilinear_filtering": str(level == 2).lower()}, session)
            else:
                opt = xbox_options(target, level, scale, session=session)
            return _retroarch(args, level, engine=target, core_opt=opt, private=session is not None)
        if target == "retroarch":
            return _retroarch(args, level)
        if target == "mednafen":
            return _mednafen(args, level)
        if target == "wine":
            return _wine(args, size, fps)
        if target == "supertux2":
            return args + ["--geometry", size]
        if target == "supertuxkart":
            return args + ["--screensize=" + size]
        if target == "openttd":
            return args + ["-r", size]
        if target == "wesnoth":
            return args + ["--resolution", size, "--max-fps", fps]
        if target == "pingus.bin":
            return args + ["--geometry", size, "--fps", fps]
        if target in ("love", "luanti"):
            return [*args[:2], "vblank_mode=" + str(level + 1), *args[2:]]
        if target == "source":
            return args + ["-w", w, "-h", h, "+fps_max", fps]
        if target == "unity":
            return args + ["-screen-width", w, "-screen-height", h]
        if target == "unreal":
            return args + ["-ResX=" + w, "-ResY=" + h]
    except (OSError, RuntimeError, TypeError, ValueError, IndexError):
        pass
    return argv
