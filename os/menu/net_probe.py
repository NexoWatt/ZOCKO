"""Opt-in Cloudflare download and idle HTTPS timing for the unprivileged kiosk."""
import http.client
import json
import math
import os
import signal
import ssl
import statistics
import subprocess
import sys
import threading
import time


HOST = "speed.cloudflare.com"
TIMEOUT = 25
COOLDOWN = 60
# One warm-up, five timing samples and at most 8 MB of test payload.
# Leave headroom below 10 MB for headers, TLS and packet overhead.
SIZES = (500_000, 7_500_000)
SAMPLES = 5
_lock = threading.Lock()
_state = None
_next = 0.0
_failure = "Cloudflare hat keine gültigen Messdaten geliefert. Prüfe die Verbindung und versuche es später erneut."
_timeout = "Der Netztest hat zu lange gedauert. Pausiere andere Downloads und versuche es mit LAN."


def _download(connection, size):
    """Measure a complete GET, excluding DNS, TCP and TLS setup. No redirects."""
    if connection.sock is None:
        connection.connect()
    start = time.monotonic()
    connection.request("GET", f"/__down?bytes={size}",
                       headers={"Accept-Encoding": "identity", "Cache-Control": "no-store"})
    with connection.getresponse() as response:
        if response.status != 200:
            raise ValueError
        length = response.getheader("Content-Length")
        if ((length is not None and (length != str(size) or response.chunked))
                or response.getheader("Content-Encoding", "identity").lower() != "identity"
                or response.headers.get_content_type() in ("text/html", "application/json")):
            raise ValueError
        remaining = size
        while remaining:
            block = response.read(min(remaining, 64 * 1024))
            if not block:
                raise ValueError
            remaining -= len(block)
        if response.read(1):
            raise ValueError
    elapsed = time.monotonic() - start
    if elapsed <= 0:
        raise ValueError
    return elapsed


def _measure():
    connection = http.client.HTTPSConnection(HOST, timeout=5, context=ssl.create_default_context())
    try:
        _download(connection, 1)
        latency = [1000 * _download(connection, 1) for _ in range(SAMPLES)]
        size = SIZES[0]
        elapsed = _download(connection, size)
        # A slow link need not spend 25 s timing out on the larger sample.
        if elapsed < 0.9:
            elapsed += _download(connection, SIZES[1])
            size += SIZES[1]
    finally:
        connection.close()
    mbps = 8 * size / (elapsed * 1_000_000)
    median = statistics.median(latency)
    variation = statistics.mean(abs(a - b) for a, b in zip(latency, latency[1:]))
    if median > 60 or variation > 12:
        tip = "Teste LAN und pausiere andere Downloads."
    elif mbps < 25:
        tip = "Probiere 720p und eine niedrigere Bitrate."
    else:
        tip = "Bei Rucklern zuerst die Stream-Auflösung senken."
    speed = f"{mbps:.1f}".replace(".", ",")
    return (f"Cloudflare · Download ca. {speed} Mbit/s · HTTPS-Median {median:.0f} ms · "
            f"Schwankung Ø {variation:.0f} ms. Der Spielserver kann abweichen. {tip}")


def _run():
    """Isolate DNS stalls and trickle responses from the kiosk and its threads."""
    global _state, _next
    result = dict(ok=False, error=_failure)
    try:
        child = subprocess.run([sys.executable, "-I", "-B", __file__, "--confirmed"],
                               timeout=TIMEOUT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env={"LC_ALL": "C.UTF-8"}, check=True)
        message = json.loads(child.stdout)
        if isinstance(message, str) and 0 < len(message) <= 256:
            result = dict(ok=True, busy=False, message=message)
    except subprocess.TimeoutExpired:
        result = dict(ok=False, error=_timeout)
    except subprocess.CalledProcessError as error:
        if error.returncode in (2, -signal.SIGALRM):
            result = dict(ok=False, error=_timeout)
    except (OSError, ValueError):
        pass
    finally:
        with _lock:
            _state = result
            _next = time.monotonic() + COOLDOWN


def request(data):
    """One active test per kiosk. Polls never initiate or repeat network activity."""
    global _state
    with _lock:
        if data == {"action": "net-result"}:
            return dict(_state) if _state else dict(ok=True, busy=False, message="Noch kein Netztest gestartet.")
        if data != {"action": "net-test", "confirm": "yes"} or os.geteuid() == 0:
            return dict(ok=False, error="Bestätige den Netztest im GALAXIO-Menü.")
        if _state and _state.get("busy"):
            return dict(_state)
        wait = math.ceil(_next - time.monotonic())
        if wait > 0:
            return dict(ok=False, error=f"Bitte warte noch {wait} s bis zum nächsten Netztest.")
        _state = dict(ok=True, busy=True, message="GALAXIO misst die Verbindung zu Cloudflare …")
        try:
            threading.Thread(target=_run, name="zocko-net-test", daemon=True).start()
        except (OSError, RuntimeError):
            _state = dict(ok=False, error="Der Netztest konnte nicht starten.")
        return dict(_state)


if __name__ == "__main__":
    if sys.argv[1:] != ["--confirmed"] or os.geteuid() == 0:
        raise SystemExit(1)
    # Also bound the child if the launcher exits during a measurement.
    signal.alarm(TIMEOUT)
    try:
        print(json.dumps(_measure()))
    except TimeoutError:
        raise SystemExit(2)
    except (OSError, ValueError, http.client.HTTPException):
        raise SystemExit(1)
