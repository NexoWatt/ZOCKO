"""One cloud window per provider. The caller serializes launches under the launcher lock."""
import json
from pathlib import Path
import re
import time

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
MODES = {"buffer": "/usr/share/zocko/stream-buffer", "direct": "/usr/share/zocko/stream-direct"}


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


def prepare(token, build):
    """Return None after activating an existing tab, or argv for the first window."""
    mode, sep, title = token.partition(":")
    extension = MODES.get(mode) if sep else None
    if extension:
        token = title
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
    if re.fullmatch(r"recent-[a-f0-9]{24}", token):
        item = next((row for row in stream_bridge.inventory() if row["id"] == token[7:]), None)
        if not item:
            item = stream_library.lookup(token[7:])
        if not item:
            raise ValueError("Diese Sitzung ist beendet. Öffne den Dienst erneut.")
        token, deep = item["provider"], item["url"]
    compat = token == "luna-compat"
    argv = _luna_compat(build) if compat else build(token)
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
    if provider:
        index = next(i for i, flag in enumerate(argv) if flag.startswith("--load-extension="))
        argv[index] += "," + EXTENSION
        if deep:
            argv[-1] = deep
    if extension and not compat and (provider or token in ("geforcenow","boosteroid","shadow")):
        where = next((i for i, flag in enumerate(argv) if flag.startswith("--load-extension=")), None)
        if where is not None:
            argv[where] += "," + extension
    STARTED[profile] = now
    # Do not keep an empty provider profile resident for background apps.
    # An explicit download helper window may still outlive the stream.
    args = [*argv[:2], "--disable-background-mode", *argv[2:]]
    return args if compat else stream_performance.tune(args)
