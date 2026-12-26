#!/usr/bin/env python3
"""ZOCKO desktop launcher. No external Python dependencies."""
import argparse
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

WEB = Path(__file__).resolve().parents[1] / "web"
PROFILE = Path.home() / ".local/share/zocko-profile"
PORT = 38764  # Keep the origin stable so Chromium retains localStorage.
LOCAL = {
    "steam": ("Steam", ("steam",), "com.valvesoftware.Steam"),
    "moonlight": ("Moonlight", ("moonlight-qt", "moonlight"), "com.moonlight_stream.Moonlight"),
    "retroarch": ("RetroArch", ("retroarch",), "org.libretro.RetroArch"),
}
CLOUD = {
    "xbox": ("Xbox Cloud Gaming", "https://www.xbox.com/play"),
    "geforcenow": ("GeForce NOW", "https://play.geforcenow.com/"),
    "boosteroid": ("Boosteroid", "https://cloud.boosteroid.com/"),
    "luna": ("Amazon Luna", "https://luna.amazon.de/"),
    "shadow": ("Shadow PC", "https://pc.shadow.tech/"),
    "xboxremote": ("Xbox Remote Play", "https://play.xbox.com/remoteplay"),
}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
         ".mjs": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml",
         ".webmanifest": "application/manifest+json", ".png": "image/png", ".jpg": "image/jpeg",
         ".webp": "image/webp", ".woff2": "font/woff2", ".ico": "image/x-icon"}
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; "
       "frame-ancestors 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'; worker-src 'none'")


def executable(*names):
    for name in names:
        for folder in (Path.home() / ".local/bin", Path("/usr/local/bin"), Path("/usr/bin"), Path("/bin")):
            path = folder / name
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def command(app):
    """Only trusted, fixed arguments can reach Popen."""
    if app in CLOUD:
        opener = executable("xdg-open")
        return [opener, CLOUD[app][1]] if opener else None
    if app in LOCAL:
        _, names, flatpak_id = LOCAL[app]
        native = executable(*names)
        if native:
            return [native]
        flatpak = executable("flatpak")
        if flatpak and any((base / "app" / flatpak_id / "current/active").is_dir()
                           for base in (Path.home() / ".local/share/flatpak", Path("/var/lib/flatpak"))):
            return [flatpak, "run", flatpak_id]
    return None


def launch(argv):
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True)
    threading.Thread(target=proc.wait, daemon=True).start()


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, web=WEB, port=PORT):
        self.web = web.resolve()
        self.stop_requested = threading.Event()
        self.next_launch = 0.0
        self.lock = threading.Lock()
        self.session = "/" + secrets.token_urlsafe(32) + "/"
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def log_message(self, *args):
        # A session URL must not be copied to logs.
        pass

    def reply(self, status, payload, mime=None):
        if mime is None:
            payload = json.dumps(payload).encode()
            mime = "application/json"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(payload)

    def error(self, code, message):
        self.reply(code, {"ok": False, "error": message})

    def authorized(self):
        origins = self.headers.get_all("Origin", [])
        return (self.headers.get_all("Host") == [self.server.host]
                and (origins == [self.server.origin] or (self.command == "GET" and not origins))
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
                and self.path.startswith(self.server.session))

    def do_GET(self):
        if not self.authorized():
            return self.error(403, "Zugriff verweigert")
        route = self.path[len(self.server.session):].partition("?")[0]
        if route == "api/apps":
            apps = [{"id": key, "name": item[0], "kind": kind, "available": bool(command(key))}
                    for kind, group in (("local", LOCAL), ("cloud", CLOUD)) for key, item in group.items()]
            return self.reply(200, {"ok": True, "platform": "linux", "apps": apps})
        try:
            path = (self.server.web / unquote(route or "index.html")).resolve()
            mime = TYPES.get(path.suffix.lower())
            if path.is_relative_to(self.server.web) and mime and path.is_file():
                return self.reply(200, path.read_bytes(), mime)
        except (ValueError, RuntimeError, OSError):
            pass
        self.error(404, "Datei nicht gefunden")

    def do_POST(self):
        if not self.authorized():
            return self.error(403, "Zugriff verweigert")
        if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers:
            return self.error(415, "JSON erforderlich")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 512 or len(self.headers.get_all("Content-Length")) != 1:
                return self.error(400, "Ungültige Länge")
            data = json.loads(self.rfile.read(size).decode("utf-8"))
        except (ValueError, OSError):
            return self.error(400, "Ungültiges JSON")
        route = self.path[len(self.server.session):]
        if route == "api/exit" and data == {}:
            self.reply(200, {"ok": True})
            self.server.stop_requested.set()
            return
        if route != "api/launch" or not isinstance(data, dict) or set(data) != {"id"}:
            return self.error(400, "Ungültige Aktion")
        app = data["id"]
        if not isinstance(app, str) or (app not in LOCAL and app not in CLOUD):
            return self.error(400, "Unbekannte App")
        argv = command(app)
        if not argv:
            return self.error(404, "App oder Browserstarter fehlt")
        with self.server.lock:
            if time.monotonic() < self.server.next_launch:
                return self.error(429, "Bitte kurz warten")
            try:
                launch(argv)
            except OSError:
                return self.error(503, "Start fehlgeschlagen")
            self.server.next_launch = time.monotonic() + 1
        self.reply(200, {"ok": True})


def main():
    parser = argparse.ArgumentParser(description="ZOCKO auf dem Linux-Desktop starten")
    parser.add_argument("--windowed", action="store_true", help="Im Fenster starten")
    args = parser.parse_args()
    if os.getuid() == 0:
        sys.exit("Bitte als normaler Desktop-Benutzer starten.")
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        sys.exit("Bitte in einer grafischen Desktop-Sitzung starten.")
    browser = executable("chromium", "chromium-browser")
    if not browser or not (WEB / "index.html").is_file():
        sys.exit("Chromium oder web/index.html fehlt.")
    PROFILE.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        server = Server()
    except OSError as exc:
        sys.exit(f"Port {PORT} belegt oder nicht verfügbar. Läuft ZOCKO schon? {exc}")
    with server:
        args_browser = [browser, "--user-data-dir=" + str(PROFILE), "--no-first-run",
                        "--no-default-browser-check", "--disable-session-crashed-bubble",
                        "--app=" + server.origin + server.session]
        if not args.windowed:
            args_browser.append("--kiosk")
        with subprocess.Popen(args_browser) as chrome:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: server.stop_requested.set())
            server.timeout = 0.2
            try:
                while chrome.poll() is None and not server.stop_requested.is_set():
                    server.handle_request()
            finally:
                if chrome.poll() is None:
                    chrome.terminate()
                    try:
                        chrome.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        chrome.kill()


if __name__ == "__main__":
    main()
