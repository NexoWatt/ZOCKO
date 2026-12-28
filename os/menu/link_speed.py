"""Local, unprivileged link diagnostics. No traffic generation or Wi-Fi scans."""
import os
from pathlib import Path
import re
import subprocess
import threading
import time

NET = Path("/sys/class/net")
PROC = Path("/proc/net")
NM = ("/usr/bin/nmcli", "--colors", "no", "--terse", "--escape", "no", "--fields")
IW = "/usr/sbin/iw"
BUS = ("/usr/bin/dbus-send", "--system", "--print-reply", "--reply-timeout=120",
       "--dest=org.freedesktop.NetworkManager")
DEVICE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}")
COUNTERS = ("rx_bytes", "tx_bytes", "rx_errors", "tx_errors", "rx_dropped", "tx_dropped")
_previous = {}
_lock = threading.Lock()


def _read(path, limit=64):
    try:
        with path.open("rb") as file:
            return file.read(limit).decode("ascii", "replace").strip()
    except OSError:
        return ""


def _counter(path):
    value = _read(path)
    return int(value) if re.fullmatch(r"[0-9]{1,20}", value) else None


def _probe(deadline, *args):
    remaining = deadline - time.monotonic()
    if remaining < .02:
        return ""
    try:
        proc = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=min(.25, remaining), check=True,
                              env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
        return proc.stdout[:65536].decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def _defaults():
    # Keep only interface and metric. Include tunnel routes in the comparison
    # so a physical adapter isn't called the default when a VPN supersedes it.
    best = {}
    for family, file in (("IPv4", "route"), ("IPv6", "ipv6_route")):
        for line in _read(PROC / file, 256 * 1024).splitlines():
            row = line.split()
            try:
                if family == "IPv4":
                    if row[1] != "00000000" or row[7] != "00000000":
                        continue
                    name, metric, flags = row[0], int(row[6]), int(row[3], 16)
                else:
                    if row[:4] != ["0" * 32, "00", "0" * 32, "00"]:
                        continue
                    name, metric, flags = row[9], int(row[5], 16), int(row[8], 16)
                if flags & 1 and not flags & 0x200 and metric >= 0:
                    if family not in best or metric < best[family][0]:
                        best[family] = metric, name
            except (ValueError, IndexError):
                continue
    return {family: item[1] for family, item in best.items()}


def _adapters(deadline):
    types = {}
    for row in _probe(deadline, *NM, "TYPE,STATE,DEVICE", "device", "status").splitlines():
        fields = row.split(":")
        if len(fields) == 3:
            connected = fields[1] == "connected" or fields[1].startswith("connected (")
            types[fields[2]] = fields[0] if connected and fields[0] in ("wifi", "ethernet") else ""
    try:
        paths = sorted(NET.iterdir())
    except OSError:
        return
    for path in paths:
        name = path.name
        # A hardware-backed netdev excludes loopback, tunnels, bridges and veth.
        if (not DEVICE.fullmatch(name) or not (path / "device").exists()
                or _read(path / "type") != "1" or _read(path / "carrier") != "1"):
            continue
        if name in types and not types[name]:
            continue
        wifi = types.get(name) == "wifi" or (path / "wireless").is_dir() or (path / "phy80211").exists()
        yield path, wifi


def _nm_rate(deadline, name):
    # Wireless.Bitrate is the current device rate, unlike the maximum RATE
    # advertised by an access point in 'nmcli device wifi list'.
    answer = _probe(deadline, *BUS, "/org/freedesktop/NetworkManager",
                    "org.freedesktop.NetworkManager.GetDeviceByIpIface", "string:" + name)
    obj = re.search(r'object path "(/org/freedesktop/NetworkManager/Devices/[0-9]{1,10})"', answer)
    if obj:
        rate = _probe(deadline, *BUS, obj[1], "org.freedesktop.DBus.Properties.Get",
                      "string:org.freedesktop.NetworkManager.Device.Wireless", "string:Bitrate")
        value = re.search(r"\buint32 ([0-9]{1,9})\b", rate)
        if value and int(value[1]) > 0:
            return int(value[1]) / 1000


def _rate(value):
    if 0 < value < .01:
        return "<0,01 Mbit/s"
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " Mbit/s"


def _signal(values):
    # Rough reception levels only. NetworkManager's percentage is a cached
    # estimate, so prefer a current association's measured power when present.
    if "dbm" in values:
        value, weak, strong = values["dbm"], -70, -60
    elif "signal" in values:
        value, weak, strong = values["signal"], 49, 75
    else:
        return ""
    return "Signal schwach" if value <= weak else "Signal stark" if value >= strong else "Signal mittel"


def _wifi(deadline, name):
    # No association identifiers, raw output or addresses are retained.
    info = _probe(deadline, IW, "dev", name, "link")
    values = {}
    for text in info.splitlines():
        line = text.strip()
        rate = re.match(r"(rx|tx) bitrate:\s*([0-9]{1,6}(?:\.[0-9]{1,3})?) MBit/s\b", line)
        signal = re.match(r"signal:\s*(-[0-9]{1,3})(?: \[[0-9, -]+\])? dBm\b", line)
        freq = re.fullmatch(r"freq:\s*([0-9]{4,5})(?:\.[0-9]+)?(?: MHz)?", line)
        if rate and float(rate[2]) > 0:
            values[rate[1]] = float(rate[2])
        if signal and -120 <= int(signal[1]) < 0:
            values["dbm"] = int(signal[1])
        if freq and 2300 <= int(freq[1]) <= 7200:
            values["freq"] = int(freq[1])
    scan = _probe(deadline, *NM, "IN-USE,SIGNAL,FREQ", "device", "wifi", "list",
                  "ifname", name, "--rescan", "no")
    for line in scan.splitlines():
        active = re.fullmatch(r"\*:([0-9]{1,3}):([0-9]{4,5})(?: MHz)?", line.strip())
        # A cached result for a different channel can linger after roaming.
        if (active and int(active[1]) <= 100 and
                ("freq" not in values or values["freq"] == int(active[2]))):
            values["signal"] = int(active[1])
            values.setdefault("freq", int(active[2]))
            break
    rates = [f"{label} {_rate(values[key])}" for key, label in (("rx", "RX"), ("tx", "TX")) if key in values]
    if not rates:
        current = _nm_rate(deadline, name)
        if current:
            rates.append(_rate(current))
    detail = []
    mhz = values.get("freq", 0)
    if 2300 <= mhz <= 7200:
        band = ("2,4 GHz" if 2400 <= mhz < 2500 else "5 GHz" if 4900 <= mhz < 5925
                else "6 GHz" if 5925 <= mhz <= 7125 else "")
        detail.append(f"{band} ({mhz} MHz)" if band else f"{mhz} MHz")
    if "dbm" in values:
        detail.append(f'{values["dbm"]} dBm')
    quality = _signal(values)
    if "signal" in values and _signal({"signal": values["signal"]}) == quality:
        # A stale percentage must not contradict a current dBm measurement.
        detail.append(f'{values["signal"]} % Signal')
    if quality == "Signal schwach":
        tip = (3, "Das WLAN-Signal ist schwach. Geh näher an den Router oder nutze LAN.")
    elif 2400 <= mhz < 2500:
        tip = (1, "Teste in Routernähe das 5-GHz-WLAN. Für Streaming empfiehlt sich ein LAN-Kabel.")
    else:
        tip = (0, "Bei Rucklern hilft oft ein LAN-Kabel. Pausiere parallele Downloads.")
    return " · ".join(rates) or "Funkrate unbekannt", detail, quality, tip


def _lan(path):
    speed = _counter(path / "speed")
    duplex = _read(path / "duplex").lower()
    detail = {"full": ["Vollduplex"], "half": ["Halbduplex"]}.get(duplex, [])
    tip = ((3, "Prüfe das LAN-Kabel und wechsle den Routeranschluss.") if duplex == "half" or speed == 10
           else (0, "Pausiere bei Rucklern andere Downloads oder senke die Streaming-Auflösung."))
    return _rate(speed) if speed and speed < 2**31 else "LAN-Rate unbekannt", detail, "", tip


def _traffic(path, now, samples):
    current = tuple(_counter(path / "statistics" / key) for key in COUNTERS)
    identity = (path.name, _counter(path / "ifindex"))
    previous = _previous.get(identity)
    samples[identity] = now, current
    traffic = "Datenfluss wird gemessen …" if None not in current[:2] else "Datenfluss unbekannt"
    recent = {}
    if previous:
        elapsed, before = now - previous[0], previous[1]
        if 0 <= elapsed < .25:
            samples[identity] = previous
        elif .25 <= elapsed <= 30:
            if all(a is not None and b is not None and a >= b for a, b in zip(current[:2], before[:2])):
                rx, tx = (_rate((a - b) * 8 / elapsed / 1e6) for a, b in zip(current[:2], before[:2]))
                traffic = f"↓ {rx} · ↑ {tx}"
            # Interface resets can invalidate the whole interval. Only report
            # deltas for complete, comparable RX/TX counter pairs.
            if identity[1] is not None and not any(
                    a is not None and b is not None and a < b for a, b in zip(current, before)):
                for label, start in (("Fehler", 2), ("Verworfen", 4)):
                    new, old = current[start:start+2], before[start:start+2]
                    if None not in new + old and sum(new) > sum(old):
                        recent[label] = sum(new) - sum(old)
    for label, counts in (("Fehler", current[2:4]), ("Verworfen", current[4:])):
        if None not in counts:
            traffic += f" · {label} {sum(counts)}"
    return traffic, recent


def status():
    """Called periodically from the local launcher. Never sleep to measure a rate."""
    if os.getuid() != 1000 or os.geteuid() != 1000:
        return {"ok": False}
    deadline = time.monotonic() + .85
    routes = _defaults()
    links, tips, samples = [], [], {}
    adapters = sorted(_adapters(deadline), key=lambda pair: pair[0].name not in routes.values())
    with _lock:
        now = time.monotonic()
        counters = {path: _traffic(path, now, samples) for path, _ in adapters}
        _previous.clear()
        _previous.update(samples)
    for path, wifi in adapters:
        families = [key for key, name in routes.items() if name == path.name]
        speed, detail, quality, tip = _wifi(deadline, path.name) if wifi else _lan(path)
        traffic, recent = counters[path]
        label = "WLAN" if wifi else "LAN"
        if families:
            detail.append("Standard für " + "/".join(families))
            if "Fehler" in recent:
                tip = (4, "WLAN-Fehler nehmen zu. Prüfe den Empfang oder nutze LAN." if wifi else
                       "LAN-Fehler nehmen zu. Prüfe Kabel und Routeranschluss.")
            elif "Verworfen" in recent and tip[0] < 2:
                # Kernel drops include local filtering, not necessarily
                # packet loss on a stream or a failing physical link.
                tip = (2, f"{label} verwirft lokal Pakete. Pausiere bei Rucklern parallele Downloads.")
            tips.append(tip)
        changes = " · ".join(f"{key} +{count}" for key, count in recent.items())
        links.append(dict(label=label, speed=speed, detail=" · ".join(detail), quality=quality,
                          traffic=traffic, recent=changes, active=bool(families)))
    if not links:
        note = "Keine aktive Verbindung. Stecke ein LAN-Kabel ein oder verbinde das WLAN."
    else:
        # IPv4 and IPv6 may use different adapters. A healthy first device
        # must not hide a warning on the other default route.
        hint = max(tips, key=lambda tip: tip[0])[1] if tips else "Keine direkte Standardroute erkannt. Prüfe die Routerverbindung."
        note = hint + " Die Internetgeschwindigkeit wird hier nicht gemessen."
    return dict(ok=True, links=links, note=note)
