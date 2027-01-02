"""Per-game launch targets for the signed Premium test package.

Only the existing, recognised launch recipes consume these values. The OS
desktop, emulator clocks, Steam configuration and standard profiles stay intact.
"""
import json

import game_graphics as gfx
import premium_service

BOUNDS = {"1080p": (1920, 1080), "1440p": (2560, 1440), "2160p": (3840, 2160)}
RATES = (30, 60, 90, 120, 144, 165, 180, 240, 360)
FPS_BACKENDS = {"source", "pingus.bin", "wesnoth", "wine"}
LOCAL = ("steam:", "exe:", "native:")
ERRORS = (OSError, RuntimeError, TypeError, ValueError)


def _valid(choice):
    return (type(choice) is list and len(choice) == 2 and isinstance(choice[0], str)
            and choice[0] in (*BOUNDS, "native") and type(choice[1]) is int and choice[1] in RATES)


def _settings(key, update=None):
    """Use a separate, bounded file. An empty list clears just this title."""
    path = gfx.PROFILES.with_name("premium-graphics.json")
    with gfx.LOCK:
        try:
            rows = json.loads(gfx._read(path))
        except FileNotFoundError:
            rows = {}
        if (type(rows) is not dict or len(rows) > 1024 or
                any(not k.startswith(LOCAL) or k != gfx._key(k) or not _valid(v)
                    for k, v in rows.items())):
            raise ValueError
        if update is not None and (update or key in rows):
            if update:
                rows[key] = update
            else:
                del rows[key]
            if len(rows) > 1024:
                raise ValueError
            gfx._write(path, json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())
        return rows.get(key)


def selected(key):
    # A missing or unreadable extra must never block the regular launch.
    try:
        return _settings(key) if key.startswith(LOCAL) else None
    except ERRORS:
        return None


def _licensed():
    # Status is verified locally. No payment or activation requests on launch.
    try:
        response = premium_service.handle({"action": "premium-status"})
        return isinstance(response, dict) and response.get("ok") is True and response.get("active") is True
    except ERRORS:
        return False


def _fit(width, height, bounds):
    # Preserve the current aspect ratio, e.g. 16:10 on a handheld. Even pixels.
    w = min(width, bounds[0], width * bounds[1] // height) // 2 * 2
    h = min(height, bounds[1], height * bounds[0] // width) // 2 * 2
    return dict(width=w, height=h)


def _describe(backend, screen, choice):
    _, sw, sh, refresh = screen or ("", None, None, None)
    supported = backend in gfx.RESOLUTION_BACKENDS and screen is not None
    targets = {name: _fit(sw, sh, box) for name, box in BOUNDS.items()} if supported else {}
    if supported:
        targets["native"] = _fit(sw, sh, (sw, sh))
    resolution, fps = choice or ("off", 60)
    chosen = targets.get(resolution)
    fps_supported = backend in FPS_BACKENDS and supported
    # High-refresh targets only for Source and DXVK. The other recipes keep
    # their previously supported range, even if a config file is moved.
    rates = RATES if backend in ("source", "wine") else (30, 60, 90, 120)
    target_fps = min(fps, refresh, max(rates)) if chosen and fps_supported else None
    note = "Beim nächsten Start über GALAXIO. Spiel und Hardware bestimmen die tatsächliche Ausgabe."
    if backend not in gfx.RESOLUTION_BACKENDS:
        summary = "Für dieses Spiel fehlen passende Startoptionen."
    elif not screen:
        summary = "Aktive Bildschirmauflösung nicht erkannt."
    elif not chosen:
        summary = "Das bisherige Grafikprofil ist aktiv."
    else:
        size = f"{chosen['width']} × {chosen['height']}"
        summary = ("Wine-Desktop " if backend == "wine" else "Startauflösung ") + size
        if target_fps:
            summary += f" · Ziel {target_fps} FPS"
    if not supported:
        note = "GALAXIO verwendet das bisherige Grafikprofil."
    elif backend == "wine":
        note += " Das FPS-Ziel benötigt kompatibles DXVK."
    elif not fps_supported:
        note += " Die Bildrate bestimmt das Spiel."
    return dict(ok=True, supported=supported, active=bool(chosen), resolution=resolution, fps=fps,
                width=chosen and chosen["width"], height=chosen and chosen["height"],
                displayWidth=sw, displayHeight=sh, refresh=refresh, targets=targets,
                rates=list(rates) if fps_supported else [], targetFps=target_fps, fpsSupported=fps_supported, backend=backend,
                summary=summary, note=note)


def apply(profile, key, screen, *, reset):
    """Overlay only after a local entitlement check on a saved, supported title."""
    if reset and selected(key):
        _settings(key, [])
    if profile["backend"] not in gfx.RESOLUTION_BACKENDS:
        return
    profile.update(proSupported=True, proActive=False)
    if not screen or reset:
        return
    choice = selected(key)
    if not choice or not _licensed():
        return
    result = _describe(profile["backend"], screen, choice)
    profile.update(proActive=True, effective="premium", label="Premium",
                   width=result["width"], height=result["height"], fps=result["targetFps"] or profile["fps"],
                   summary=result["summary"], note=result["note"])


def request(data):
    """Dispatched by the unprivileged game_graphics.request after the UID check."""
    if type(data) is not dict or "action" not in data:
        return {"ok": False}
    key = gfx._key(data.get("id"))
    if not key or not key.startswith(LOCAL):
        return {"ok": False}
    update = None
    if data["action"] == "graphics-pro-set":
        if set(data) != {"action", "id", "resolution", "fps"}:
            return {"ok": False}
        update = [data["resolution"], data["fps"]]
        if update[0] == "off":
            if type(update[1]) is not int or update[1] not in RATES:
                return {"ok": False}
            update = []
        elif not _valid(update):
            return {"ok": False}
    elif data["action"] != "graphics-pro-status" or set(data) != {"action", "id"}:
        return {"ok": False}
    try:
        if not _licensed():
            return {"ok": False, "error": "Eine aktive Premium-Testlizenz ist erforderlich."}
        backend = gfx._backend(key, "")
        screen = gfx._screen(gfx.hardware._probe("/usr/bin/xrandr", "--current"), with_connector=True)
        if update and (backend not in gfx.RESOLUTION_BACKENDS or not screen):
            return {"ok": False, "error": "Kein unterstütztes Spiel oder aktiver Bildschirm erkannt."}
        return _describe(backend, screen, _settings(key, update))
    except ERRORS:
        return {"ok": False, "error": "Premium-Grafik konnte nicht geladen oder gespeichert werden."}
