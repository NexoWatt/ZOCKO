"""One cloud window per provider. The caller serializes launches under the launcher lock."""
import json
import os
from pathlib import Path
import re
import time

import boost
import hardware
import stream_bridge
import stream_performance
import stream_session
import stream_library

LUNA = {"luna-"+row[0]:"https://luna.amazon.de/game/"+row[2]
        for row in json.loads(Path(__file__).with_name("luna.json").read_text())}
XBOX = {"pick-"+row[0]:"https://play.xbox.com/de-de/products/"+row[2]
        for row in json.loads(Path(__file__).with_name("xbox_picks.json").read_text())}
STARTED = {}
EXTENSION = "/usr/share/zocko/stream-tab"
LUNA_VIDEO = "/usr/share/zocko/luna-video"
CLOUD_VIDEO = "/usr/share/zocko/cloud-video"
MODES = {"buffer": "/usr/share/zocko/stream-buffer", "direct": "/usr/share/zocko/stream-direct"}


# Only by explicit request for a fresh regular provider process on Pi 5.
# This Chromium trial overrides the sender's video playout range and can
# trade A/V sync or late frames for latency. Never part of automatic tuning.
PLAYOUT_TRIAL = "--force-fieldtrials=WebRTC-ForcePlayoutDelay/min_ms:0,max_ms:40/"
TRIALS = {"luna": ("Luna", "https://luna.amazon.de/"),
          "xbox": ("Xbox", "https://www.xbox.com/de-DE/play")}


def launch_mode(pid, game):
    """What the verified browser was started with, not the current menu preference."""
    argv = stream_session._arguments(pid)
    name = game.removeprefix("screen:")
    if (name not in stream_session.PROVIDERS or not argv or
            stream_session._profile(argv) != stream_session.PROFILES / ("zocko-" + name)):
        return None
    if name == "luna-compat":
        return "compat"
    flags = argv[1:argv.index("--")] if "--" in argv else argv[1:]
    # The playout range belongs to the Chromium process even if the
    # extension was disabled or failed to start.
    if name in TRIALS and PLAYOUT_TRIAL in flags:
        return "trial"
    extensions = [flag.split("=", 1)[1] for flag in flags if flag.startswith("--load-extension=")]
    if len(extensions) != 1 or "--disable-extensions" in flags:
        return None
    paths = extensions[0].split(",")
    if "/usr/share/zocko/web-keyboard" not in paths:
        return None
    loaded = [mode for mode, path in MODES.items() if path in paths]
    if len(loaded) > 1:
        return None
    return loaded[0] if loaded else "default"


def closed(game):
    """A confirmed window close permits an immediate restart on the same provider."""
    name = game.removeprefix("screen:")
    if name in stream_session.PROVIDERS:
        profile = stream_session.PROFILES / ("zocko-" + name)
        STARTED.pop("--user-data-dir=" + str(profile), None)


def _luna_compat(build):
    """Separate Chromium data, native navigation and default media/graphics settings."""
    base = build("luna")
    expected = "--user-data-dir=" + str(stream_session.PROFILES / "zocko-luna")
    if (len(base) < 5 or base[1] != expected or base[-2:] != ["--", "https://luna.amazon.de/"]
            or "--class=ZockoStream" not in base):
        raise ValueError("Das Luna-Profil konnte nicht geprüft werden.")
    # No user-supplied path, URL, UA or flags. Never load the regular stream
    # bridge here. It owns the normal Luna profile and its session only.
    return [base[0], expected + "-compat", "--profile-directory=Default",
            "--no-first-run", "--no-default-browser-check", "--class=ZockoStream",
            "--ozone-platform=x11", "--start-fullscreen", "--disable-extensions",
            "--", base[-1]]


def _video_extension(token, argv):
    """Choose a video preference only for a fresh, isolated game browser."""
    # Remote Play shares Xbox's profile. Match both the launch token and URL.
    address = argv[-1]
    if token == "luna" and (address == TRIALS["luna"][1] or stream_bridge.title("luna", address)):
        name, helper = "luna", LUNA_VIDEO
    elif token == "geforcenow" and address == "https://play.geforcenow.com/":
        name, helper = "geforcenow", CLOUD_VIDEO
    elif ((token == "xbox" and address == TRIALS["xbox"][1])
          or (token == "xbox_all" and address == "https://play.xbox.com/de-de/gallery/all-games")
          or ((token == "xbox" or token.startswith("stream_")) and stream_bridge.title("xbox", address))):
        name, helper = "xbox", CLOUD_VIDEO
    else:
        return None

    flags = argv[1:-2]
    loads = [s.partition("=")[2] for s in flags if s.partition("=")[0] == "--load-extension"]
    if (os.getenv("CHROMIUM_USER_FLAGS") or argv[0] not in ("/usr/bin/chromium", "/usr/bin/chromium-browser")
            or stream_session._profile(argv, require_class=True) != stream_session.PROFILES / ("zocko-" + name)
            or [s for s in flags if s.partition("=")[0] == "--ozone-platform"] != ["--ozone-platform=x11"]
            or [s for s in flags if s.partition("=")[0] == "--profile-directory"] not in ([], ["--profile-directory=Default"])
            or any(s.partition("=")[0] in ("--disable-extensions", "--disable-extensions-except",
                                            "--guest", "--incognito") for s in flags)
            or loads not in (["/usr/share/zocko/web-keyboard"],
                             ["/usr/share/zocko/download-keeper,/usr/share/zocko/web-keyboard"])
            or "--" in flags or argv[-2] != "--"):
        return None
    arch = os.uname().machine
    if ((arch == "aarch64" and boost.pi5()) or
            (arch == "x86_64" and (hardware._model(arch) in ("Steam Deck LCD", "Steam Deck OLED")
                                    or hardware.intel_compact() or hardware.compact_adapter()[1]))):
        return helper
    return None


def prepare(token, build):
    """Return None after activating an existing tab, or argv for the first window."""
    # Independent choices: Intel browser tuning, provider resolution, WebRTC
    # buffer. None of the prefixes belongs to the provider or its session key.
    stock = token.startswith("stock:")
    if stock:
        if os.uname().machine != "x86_64" or not (hardware.intel_compact() or hardware.compact_adapter()[1]):
            raise ValueError("Die PC-Optimierung ist auf diesem Gerät nicht verfügbar.")
        token = token.removeprefix("stock:")
    native = token.startswith("native:")
    if native:
        token = token.removeprefix("native:")
    trial = token.startswith("trial:")
    if trial:
        name = token[6:]
        if name not in TRIALS:
            raise ValueError("Für dieses Ziel gibt es keinen Puffertest.")
        label, start = TRIALS[name]
        if (os.uname().machine != "aarch64" or not boost.pi5()
                or os.getenv("CHROMIUM_USER_FLAGS")):
            raise ValueError(f"Der {label}-Test benötigt den GALAXIO-Browser auf einem Raspberry Pi 5.")
        token = "direct:" + name
    mode, sep, title = token.partition(":")
    extension = MODES.get(mode) if sep else None
    if extension:
        token = title
    if not token or ":" in token:
        raise ValueError("Unbekanntes Streaming-Ziel.")
    deep = ""
    if token in XBOX:
        deep = XBOX[token]
        if not stream_bridge.title("xbox",deep):
            raise ValueError("Prüfe die Xbox-Spielseite.")
        token = "xbox"
    if token in LUNA:
        deep = LUNA[token]
        if not stream_bridge.title("luna",deep):
            raise ValueError("Prüfe die Luna-Spielseite.")
        token = "luna"
    if token.startswith("new-"):
        import cloud_titles
        item = cloud_titles.lookup(token[4:]) if re.fullmatch(r"new-[a-f0-9]{24}", token) else None
        if not item or item.get("provider") not in ("xbox", "luna"):
            raise ValueError("Diese Empfehlung ist abgelaufen. Öffne die Neuheiten erneut.")
        checked = stream_bridge.title(item["provider"], item.get("url"))
        if not checked or checked["id"] != token[4:]:
            raise ValueError("Ungültige Spielseite.")
        token, deep = checked["provider"], checked["url"]
    if re.fullmatch(r"recent-[a-f0-9]{24}", token):
        item = next((row for row in stream_bridge.inventory() if row["id"] == token[7:]), None)
        if not item:
            item = stream_library.lookup(token[7:])
        if not item:
            raise ValueError("Diese Sitzung ist beendet. Öffne den Dienst erneut.")
        token, deep = item["provider"], item["url"]
    compat = token == "luna-compat"
    argv = _luna_compat(build) if compat else build(token)
    if trial:
        directory = stream_session.PROFILES / ("zocko-" + name)
        expected = "--user-data-dir=" + str(directory)
        if (not argv or argv[0] not in ("/usr/bin/chromium", "/usr/bin/chromium-browser")
                or argv[1:2] != [expected] or stream_session._profile(argv, require_class=True) != directory
                or argv[-2:] != ["--", start] or "--" in argv[1:-2]
                or "--ozone-platform=x11" not in argv or "--disable-extensions" in argv
                or len([a for a in argv if a.startswith("--load-extension=")]) != 1
                or any(s.startswith("--force-fieldtrial") for s in argv)):
            raise ValueError(f"Der {label}-Test ist mit diesem Browserstart nicht verfügbar.")
        if stream_session._running(directory):
            raise ValueError(f"Beende zuerst {label} und warte, bis alle Downloads abgeschlossen sind.")
        argv = [*argv[:-2], PLAYOUT_TRIAL, *argv[-2:]]
    if "--class=ZockoStream" not in argv:
        return argv
    import game_sessions
    if game_sessions.guard(game_sessions.stream_key(argv)):
        return None
    profile = next((v for v in argv if v.startswith("--user-data-dir=")), "")
    provider = next((key for key in stream_bridge.SITES if profile.endswith("/zocko-"+key)), None)
    if provider:
        if token != provider:
            deep = argv[-1]
        if stream_bridge.contact(provider, {"open":deep}).get("ok") is True:
            return None
    # Prefer the exact live tab. During login or after extension loss, resume
    # the verified provider process without navigating away or opening a tab.
    if stream_session.resume(argv):
        return None
    now = time.monotonic()
    if now - STARTED.get(profile, -10) < 6:
        raise ValueError("Die Cloud startet bereits. Warte kurz auf das Fenster.")
    if provider in TRIALS and not trial:
        # A download can keep the process alive after the last window closes.
        # Don't inherit a previous experiment on a new, ordinary launch.
        try:
            link = stream_session.PROFILES / ("zocko-" + provider) / "SingletonLock"
            suffix = link.readlink().name.rsplit("-", 1)[-1]
            if re.fullmatch(r"[1-9][0-9]{0,8}", suffix) and launch_mode(int(suffix), "screen:" + provider) == "trial":
                raise ValueError(f"Der {TRIALS[provider][0]}-Test wird noch beendet. Warte offene Downloads ab und versuche es erneut.")
        except OSError:
            pass
    if provider and deep:
        argv[-1] = deep
    where = next((i for i, flag in enumerate(argv) if flag.startswith("--load-extension=")), None)
    if where is not None and not compat:
        video = None if native else _video_extension(token, argv)
        if provider:
            argv[where] += "," + EXTENSION
        if extension and (provider or token in ("geforcenow","boosteroid","shadow")):
            argv[where] += "," + extension
        if video:
            argv[where] += "," + video
    STARTED[profile] = now
    # Do not keep an empty provider profile resident for background apps.
    # An explicit download helper window may still outlive the stream.
    args = [*argv[:2], "--disable-background-mode", *argv[2:]]
    return args if compat or stock else stream_performance.tune(args)
