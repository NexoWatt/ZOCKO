#!/usr/bin/python3 -I
"""One native port per streaming profile. Only confirmed launches are saved in the device history."""
import hashlib
import json
import os
from pathlib import Path
import re
import select
import socket
import stat
import struct
import sys
import time
from urllib.parse import urlsplit

ORIGIN = "chrome-extension://poncelkccloiocibpcgcifdfbonldnhc/"
RUNTIME = Path("/run/user/1000")
SITES = {"luna": ("luna.amazon.de", "luna.amazon.com"), "xbox": ("play.xbox.com", "www.xbox.com")}
LUNA = re.compile(r"/game/([A-Za-z0-9_-]{1,100})(?:/[A-Z0-9]{10})?")
XBOX = re.compile(r"/(?:[a-z]{2}-[a-z]{2}/)?(?:play/)?(?:products|games)/(?:([A-Za-z0-9_-]{1,100})/)?([A-Z0-9]{12})",re.I)
PRODUCT = re.compile(r"/(?:[a-z]{2}-[a-z]{2}/)?products/([A-Z0-9]{12})/([A-Za-z0-9_-]{1,100})",re.I)
MAX = 1024
# quality.js samples every four seconds. Hidden or paused pages may stop
# reporting altogether. Allow one missed sample, then forget the live hint.
LIVE_SECONDS = 10
# Keep the last measurement briefly for the player returning to Home. This
# lifetime is independent of the current-play hint and cannot extend it.
HEALTH_SECONDS = 60
HEALTH_MAX = (4000, 1000, 2000, 8192, 8192, 240, 4000, 5, 10000)
CPU_STAT = Path("/proc/stat")
PRESSURE = Path("/proc/pressure")
DEVFREQ = Path("/sys/class/devfreq")


def title(provider, address):
    if not isinstance(address, str) or not address.isascii() or not address.isprintable() or len(address)>200:
        return None
    try:
        u = urlsplit(address)
    except ValueError:
        return None
    if u.netloc not in SITES[provider] or address != "https://" + u.netloc + u.path:
        return None
    match = (LUNA if provider == "luna" else XBOX).fullmatch(u.path)
    if provider == "xbox" and (product := PRODUCT.fullmatch(u.path)):
        label = product[2]
    elif match:
        label = match[1] or match[2]
    else:
        return None
    label = label.replace("-", " ").replace("_", " ").strip()
    if not label:
        return None
    return dict(id=hashlib.sha256(address.encode()).hexdigest()[:24], name=label.title()[:80],
                provider=provider, url=address)


def valid_video(value):
    return (type(value) is list and len(value)==2 and all(type(n) is int for n in value)
            and 0<=value[0]<=240 and 0<=value[1]<=100)


def valid_health(value):
    """Jitter, loss, decode, width, height, FPS and optional buffer time, codec and RTT."""
    if type(value) is not list or len(value) not in (6, 7, 8, 9):
        return False
    # Codec IDs 1..5 are H.264, HEVC, VP8, VP9, AV1. Missing buffer time
    # (-1) or codec (0) is only useful as a placeholder before another field.
    minimum = (0, 0, 0, 1, 1, 0, -1 if len(value) >= 8 else 0, 0 if len(value) == 9 else 1, 0)
    return all(type(n) is int and lo <= n <= hi for n, lo, hi in zip(value, minimum, HEALTH_MAX))


def valid_delay(value):
    return type(value) is int and 0 <= value <= 4000


def valid_decoder(value):
    """Fixed decoder ID and efficiency hint (unknown, false, true), never raw names."""
    return (type(value) is list and len(value) == 2 and all(type(n) is int for n in value)
            and 0 <= value[0] <= 10 and 0 <= value[1] <= 2 and any(value))


def valid_cores(value):
    return (type(value) is list and len(value) == 4 and
            all(type(n) is int and 0 <= n <= 100 for n in value))


def valid_resources(value):
    """CPU, memory and I/O pressure in percent, current and maximum V3D MHz."""
    return (type(value) is list and len(value) == 5 and all(type(n) is int for n in value)
            and all(-1 <= n <= 100 for n in value[:3])
            and all(n == -1 or 1 <= n <= 10000 for n in value[3:])
            and any(n != -1 for n in value))


def pressure_us(resource):
    # PSI's "some" total is cumulative microseconds. The avg10 values
    # include time outside this game interval, so do not substitute them.
    try:
        with (PRESSURE / resource).open("rb") as stream:
            row = stream.readline(512).strip()
        match = re.fullmatch(rb"some(?:\s+avg(?:10|60|300)=\d+(?:\.\d+)?)*\s+total=(\d{1,20})", row)
        if match and (total := int(match[1])) < 1 << 64:
            return total
    except OSError:
        pass
    return None


def v3d_clocks():
    """Use only a unique V3D device. Never substitute a display or CPU clock."""
    def is_v3d(node):
        # A platform device can be named e.g. 1002000000.gpu. In that
        # case only the bound driver identifies it as V3D.
        try:
            return (node / "device/driver").readlink().name == "v3d"
        except OSError:
            return re.fullmatch(r"(?:[a-fA-F0-9]+\.)?v3d", node.name)

    def mhz(path):
        try:
            raw = path.read_bytes().strip()
            if raw.isdigit() and len(raw) <= 11 and 1_000_000 <= (hz := int(raw)) <= 10_000_000_000:
                return round(hz / 1_000_000)
        except OSError:
            pass
        return -1

    try:
        devices = [node for node in DEVFREQ.iterdir() if is_v3d(node)]
        if len(devices) == 1:
            return [mhz(devices[0] / key) for key in ("cur_freq", "max_freq")]
    except OSError:
        pass
    return [-1, -1]


def resource_load(before, after, elapsed):
    interval = round(elapsed * 1_000_000)
    waits = []
    for previous, current in zip(before, after):
        delta = current - previous if current is not None and previous is not None else -1
        waits.append(round(100 * delta / interval) if interval > 0 and 0 <= delta <= interval else -1)
    return waits + v3d_clocks()


def core_ticks():
    """System-wide busy and idle ticks on the Pi 5. Only read the CPU rows."""
    try:
        rows = []
        with CPU_STAT.open("rb") as stream:
            if stream.readline(512).split()[:1] != [b"cpu"]:
                return None
            for core in range(4):
                row = stream.readline(512).split()
                if len(row) < 9 or row[0] != f"cpu{core}".encode():
                    return None
                # Guest time is already counted in user and nice. As in the
                # system menu, iowait does not indicate a busy processor.
                counters = list(map(int, row[1:9]))
                if min(counters) < 0 or max(counters) >= 1 << 64:
                    return None
                idle = counters[3] + counters[4]
                rows.append((sum(counters) - idle, idle))
        return rows
    except (OSError, ValueError):
        return None


def core_load(before, after):
    loads = []
    for (busy0, idle0), (busy1, idle1) in zip(before, after):
        busy, idle = busy1 - busy0, idle1 - idle0
        if busy < 0 or idle < 0 or busy + idle == 0:
            return None
        loads.append(round(100 * busy / (busy + idle)))
    return loads


def _chrome_children(proc):
    """Only direct children of an already verified Chromium process, never all PIDs."""
    children = set()
    with os.scandir(proc / "task") as threads:
        for n, thread in enumerate(threads):
            if n >= 128:
                raise ValueError
            try:
                with (Path(thread.path) / "children").open("rb") as f:
                    raw = f.read(1025)
            except FileNotFoundError:
                continue  # Short-lived browser thread.
            if len(raw) > 1024:
                raise ValueError
            children.update(map(int, raw.split()))
            if len(children) > 48:
                raise ValueError
    return children


def _i915_clients(proc, node):
    """Per-client video-engine nanoseconds, not render or video-enhance time."""
    clients = {}
    with os.scandir(proc / "fd") as files:
        for n, fd in enumerate(files):
            if n >= 256:
                raise ValueError
            try:
                if Path(fd.path).readlink() != node:
                    continue
                with (proc / "fdinfo" / fd.name).open("rb") as stream:
                    raw = stream.read(4096)
            except FileNotFoundError:
                continue
            if not re.search(rb"^drm-driver:[ \t]+i915$", raw, re.M):
                continue
            client = re.search(rb"^drm-client-id:[ \t]+([0-9]{1,20})$", raw, re.M)
            video = re.search(rb"^drm-engine-video:[ \t]+([0-9]{1,20}) ns$", raw, re.M)
            if client and video:
                # intel_render() requires a single render node. Shared or
                # duplicated descriptors of the same client count only once.
                key = client[1]
                clients[key] = max(clients.get(key, 0), int(video[1]))
    return clients


class IntelVideo:
    """Read-only, optional i915 indication for the dedicated browser session."""
    def __init__(self, provider, node):
        self.provider, self.node = provider, node
        self.gpu = self.previous = None
        self.next = 0

    def counters(self):
        import cloud_boost
        import stream_session
        browser = os.getppid()  # Native host, never a PID supplied by a page.
        profile = stream_session.PROFILES / ("zocko-" + self.provider)
        with cloud_boost.process(browser) as proc:
            if not cloud_boost.stream_process(proc, browser) or stream_session._owner(browser) != profile:
                return {}
            # Discover once, including a possible Chromium zygote. On subsequent
            # samples revalidate the cached GPU process in the same session.
            pending = [(self.gpu, 0)] if self.gpu else [(pid, 0) for pid in _chrome_children(proc)]
            for pid, depth in pending:
                try:
                    with cloud_boost.process(pid) as child:
                        if (child.stat().st_uid != cloud_boost.USER or os.getsid(pid) != browser or
                                str((child / "exe").readlink()) != cloud_boost.BROWSER):
                            continue
                        args = stream_session._arguments(pid) or []
                        flags = args[1:args.index("--")] if "--" in args else args[1:]
                        kind = [s for s in flags if s.partition("=")[0] == "--type"]
                        dirs = [s for s in flags if s.partition("=")[0] == "--user-data-dir"]
                        if dirs and dirs != ["--user-data-dir=" + str(profile)]:
                            continue
                        if kind == ["--type=gpu-process"]:
                            self.gpu = pid
                            return _i915_clients(child, self.node)
                        if not depth and kind == ["--type=zygote"] and len(pending) <= 48:
                            pending.extend((p, 1) for p in _chrome_children(child))
                except OSError:
                    continue  # Chromium's sandbox may withhold this information.
        return {}

    def active(self, now, game):
        if now < self.next:
            return False
        try:
            values = self.counters()
        except (OSError, ValueError):
            values = {}
        self.next = now + (2 if values else 30)
        before = self.previous
        if not values:
            self.gpu = self.previous = None
            return False
        busy = False
        if before and before[1] == game and 2 <= now - before[0] < LIVE_SECONDS:
            # DRM accounting can temporarily decrease. A correction to the
            # previous high-water mark alone does not establish new activity.
            for key in values.keys() & before[2].keys():
                busy |= values[key] > before[2][key]
                values[key] = max(values[key], before[2][key])
        self.previous = now, game, values
        return busy


# Independent expiry so a fresh screen measurement cannot revive old network data.
VIDEO_METRICS = {"networkHealth": valid_health, "displayDelay": valid_delay, "playback": valid_video}
MEASUREMENTS = {**VIDEO_METRICS, "decoder": valid_decoder, "displayPeak": valid_delay,
                "coreLoad": valid_cores, "resourceLoad": valid_resources,
                "intelVideo": lambda value: value is True}


def visit(games, item):
    """Keep the original start when revisiting a page, including during pause."""
    known = next((game for game in games if game["id"] == item["id"]), item)
    rows = [known] + [game for game in games if game["id"] != item["id"]]
    if len(rows) > 24:
        # A long run of previews must not evict the last confirmed game.
        newest = max(rows, key=lambda row: row.get("played", 0))
        rows.pop(-2 if newest is rows[-1] else -1)
    return rows


def endpoint(provider):
    if provider not in SITES or os.getuid()!=1000 or os.geteuid()!=1000:
        raise ValueError
    s=RUNTIME.lstat()
    if s.st_uid!=1000 or not stat.S_ISDIR(s.st_mode) or s.st_mode & 0o077:
        raise ValueError
    return str(RUNTIME / ("zocko-stream-" + provider + ".sock"))


def send(data):
    payload = json.dumps(data).encode()
    sys.stdout.buffer.write(struct.pack("=I",len(payload)) + payload)
    sys.stdout.buffer.flush()


def receive():
    def read_exact(count):
        result=b""
        while len(result)<count:
            block=os.read(0,count-len(result))
            if not block:
                raise EOFError
            result+=block
        return result
    size, = struct.unpack("=I",read_exact(4))
    if not 0<size<=MAX:
        raise ValueError
    data = json.loads(read_exact(size))
    if type(data) is not dict:
        raise ValueError
    return data


def serve(handoff=None):
    # Unbuffered reads keep select() and the two consecutive greeting messages in sync.
    hello = receive()
    provider=hello["provider"]
    path=endpoint(provider)
    import boost
    sample_pi = boost.pi5()
    baseline = None
    intel = None
    if not sample_pi and os.uname().machine == "x86_64":
        import hardware
        if node := hardware.intel_render():
            intel = IntelVideo(provider, node)
    with socket.socket(socket.AF_UNIX) as server:
        if os.path.lexists(path):
            if not stat.S_ISSOCK(os.lstat(path).st_mode):
                return
            try:
                with socket.socket(socket.AF_UNIX) as check:
                    check.settimeout(.2)
                    check.connect(path)
                return
            except ConnectionRefusedError:
                os.unlink(path)
        server.bind(path)
        os.chmod(path,0o600)
        server.listen(3)
        seq=0
        stats={}
        games=[]
        started=False
        pad_pending=False
        direct_playing=False
        remote_playing=False
        playing_until=0
        readings={}
        pending=None
        try:
            while True:
                ready,_,_=select.select([sys.stdin,server],[],[],2 if pending else None)
                if pending and time.monotonic()>deadline:
                    pending.close()
                    pending=None
                if sys.stdin in ready:
                    msg=receive()
                    if "game" in msg or "video" in msg or "playing" in msg or "clear" in msg:
                        playing_until=0
                    item=title(provider,msg.get("game"))
                    if provider=="xbox" and msg in ({"remote":"setup"}, {"remote":"playing"}):
                        # Controller mode only. A console session has no catalogue
                        # identifier and must never be attributed to a previous game.
                        playing_until=0
                        if msg["remote"]=="setup":
                            remote_playing=False
                            if handoff:
                                handoff(provider, remote_setup=True)
                        elif not remote_playing and handoff:
                            # Retry a lost X11 focus race, never a successful handoff.
                            remote_playing=handoff(provider) is not False
                    elif item:
                        direct_playing=False
                        remote_playing=False
                        if not games or games[0]["id"]!=item["id"]:
                            readings.clear()
                            pad_pending=True
                        games=visit(games,item)
                        started=False
                    elif msg=={"clear":True}:
                        direct_playing=False
                        remote_playing=False
                        games=[]
                        stats={}
                        readings.clear()
                    elif provider=="luna" and msg.get("lunaHint") is True:
                        stats["lunaHint"]=True
                    elif isinstance(msg.get("fresh"),list):
                        stats["fresh"]=[url for url in msg["fresh"][:4] if title(provider,url)]
                    elif valid_video(msg.get("video")):
                        stats["video"]=msg["video"]
                        if (provider=="xbox" and msg.get("directReady") is True
                                and set(msg)=={"video","directReady"} and msg["video"][0]>0
                                and not direct_playing and handoff):
                            direct_playing=handoff(provider) is not False
                            if direct_playing:
                                pad_pending=False
                        # The worker sends this canonical page only for a live
                        # track in the same foreground tab. Ignore client dates.
                        if games and msg["video"][0]>0 and msg.get("playing")==games[0]["url"]:
                            now=time.monotonic()
                            playing_until=now+LIVE_SECONDS
                            # Same-window sign-in can leave web controls on. Only
                            # hand off once per game so a later manual switch to
                            # the web keyboard survives pauses and reconnections.
                            if pad_pending and msg.get("padReady") is True and handoff:
                                pad_pending=False
                                handoff(provider)
                            # Only consecutive live intervals count. Never accept
                            # kernel measurements from Chromium or include a pause.
                            if sample_pi and (baseline is None or now >= baseline[0]+2):
                                ticks = core_ticks()
                                pressure = [pressure_us(name) for name in ("cpu", "memory", "io")]
                                readings.pop("coreLoad", None)
                                readings.pop("resourceLoad", None)
                                if baseline and now-baseline[0] < LIVE_SECONDS:
                                    loads = core_load(baseline[1], ticks) if ticks and baseline[1] else None
                                    if valid_cores(loads):
                                        readings["coreLoad"] = dict(at=now,game=games[0]["id"],values=loads)
                                    resources = resource_load(baseline[2], pressure, now-baseline[0])
                                    if valid_resources(resources):
                                        readings["resourceLoad"] = dict(at=now,game=games[0]["id"],values=resources)
                                baseline = (now, ticks, pressure)
                            readings.pop("intelVideo", None)
                            if intel and intel.active(now, games[0]["id"]):
                                readings["intelVideo"] = dict(at=now,game=games[0]["id"],values=True)
                            for key, valid in VIDEO_METRICS.items():
                                # Bind playback to the verified live sample. Ordinary video
                                # updates can describe trailers on the provider's game page.
                                value=msg.get("video" if key=="playback" else key)
                                if valid(value):
                                    readings[key]=dict(at=now,game=games[0]["id"],values=value)
                                    if key=="networkHealth":
                                        # A new sample may no longer expose the decoder or
                                        # may have fallen back to a different implementation.
                                        readings.pop("decoder",None)
                                        decoder=msg.get("decoder")
                                        if valid_decoder(decoder):
                                            readings["decoder"]=dict(at=now,game=games[0]["id"],values=decoder)
                                    if key=="displayDelay":
                                        # An older extension may send only the median.
                                        readings.pop("displayPeak",None)
                                        peak=msg.get("displayPeak")
                                        if valid_delay(peak) and peak>=value:
                                            readings["displayPeak"]=dict(at=now,game=games[0]["id"],values=peak)
                            if not started:
                                games[0]["played"]=time.time_ns()//1_000_000
                                started=True
                                if __name__=="__main__":
                                    # The kiosk may only regain focus after this window closes.
                                    try:
                                        stream_library.record(games[0])
                                    except OSError:
                                        pass
                    elif pending and type(msg.get("seq")) is int and msg.get("seq")==seq:
                        try:
                            pending.sendall(json.dumps({"ok":msg.get("ok") is True}).encode())
                        except OSError:
                            pass
                        pending.close()
                        pending=None
                    if not playing_until:
                        baseline = None
                        if intel:
                            intel.previous = None
                if server not in ready:
                    continue
                client,_=server.accept()
                try:
                    client.settimeout(.35)
                    req=json.loads(client.recv(MAX))
                    if req=={"action":"list"}:
                        reply={"ok":True,"games":games,**stats}
                        now=time.monotonic()
                        if games and now<playing_until:
                            reply["playing"]=games[0]["id"]
                        for key, reading in list(readings.items()):
                            if 0 <= now-reading["at"] < HEALTH_SECONDS:
                                reply[key]=reading
                            else:
                                del readings[key]
                        client.sendall(json.dumps(reply).encode())
                    elif req=={"action":"clear"}:
                        games=[]
                        stats={}
                        readings.clear()
                        playing_until=0
                        baseline=None
                        if intel:
                            intel.previous = None
                        client.sendall(b'{"ok":true}')
                    elif type(req) is dict and set(req)=={"open"} and not pending:
                        dest=req["open"]
                        if type(dest) is not str or len(dest)>200:
                            continue
                        if dest and not title(provider,dest):
                            if provider!="xbox":
                                continue
                            u=urlsplit(dest)
                            if (u.netloc not in SITES[provider] or dest!="https://"+u.netloc+u.path or
                                    not re.fullmatch(r"/(?:[a-zA-Z]{2}-[a-zA-Z]{2}/(?:play/)?gallery/all-games|remoteplay)/?",u.path)):
                                continue
                        seq+=1
                        send(dict(seq=seq,url=dest))
                        pending=client
                        deadline=time.monotonic()+1.6
                except (OSError,ValueError,TypeError):
                    pass
                finally:
                    if client is not pending:
                        client.close()
        finally:
            if pending:
                pending.close()
            os.unlink(path)


def contact(provider,request):
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(2 if "open" in request else .35)
            client.connect(endpoint(provider))
            client.sendall(json.dumps(request).encode())
            client.shutdown(socket.SHUT_WR)
            data=client.makefile("rb").read(24576)
            result=json.loads(data)
            return result if type(result) is dict else {}
    except (FileNotFoundError,ConnectionRefusedError,ValueError,OSError):
        return {}


def inventory(stats=None):
    entries=[]
    for provider in SITES:
        state=contact(provider,{"action":"list"})
        items=state.get("games")
        if stats is not None and provider=="luna" and state.get("lunaHint") is True:
            stats["lunaHint"]=True
        if stats is not None and isinstance(state.get("fresh"),list):
            for url in state["fresh"][:4]:
                if item:=title(provider,url):
                    stats.setdefault("fresh",[]).append(item)
        video=state.get("video")
        if stats is not None and valid_video(video):
            stats[provider]=video
        if type(items) is list:
            rows=[]
            now=time.time_ns()//1_000_000
            sampled=time.monotonic()
            for index,raw in enumerate(items[:24]):
                if type(raw) is dict and (item:=title(provider,raw.get("url"))):
                    # Check the first (current) page before history sorting.
                    # Only publish the locally derived ID, never a socket value.
                    if (stats is not None and index==0 and state.get("ok") is True
                            and valid_video(video) and video[0]>0):
                        if state.get("playing")==item["id"]:
                            stats.setdefault("playing",{})[provider]=item["id"]
                        # The socket is local but still untrusted. Never pass
                        # through timestamps, URLs, other games or extra fields.
                        accepted={}
                        for key, valid in MEASUREMENTS.items():
                            reading=state.get(key)
                            if (type(reading) is dict and reading.get("game")==item["id"] and
                                    state.get("playing",item["id"])==item["id"] and
                                    type(reading.get("at")) in (int,float) and reading["at"]>=0 and
                                    sampled-HEALTH_SECONDS < reading["at"] <= sampled and
                                    valid(reading.get("values"))):
                                accepted[key]=reading
                        delay,peak=accepted.get("displayDelay"),accepted.get("displayPeak")
                        if peak and (not delay or peak["at"]!=delay["at"] or peak["values"]<delay["values"]):
                            del accepted["displayPeak"]
                        health,decoder=accepted.get("networkHealth"),accepted.get("decoder")
                        if decoder and (not health or decoder["at"]!=health["at"]):
                            del accepted["decoder"]
                        engine,playback=accepted.get("intelVideo"),accepted.get("playback")
                        if engine and (not playback or engine["at"]!=playback["at"]):
                            del accepted["intelVideo"]
                        for key,reading in accepted.items():
                            stats.setdefault(key,{})[provider]=reading["values"]
                    stamp=raw.get("played")
                    if type(stamp) is int and 1_577_836_800_000<=stamp<=now:
                        item["played"]=stamp
                    rows.append(item)
            entries.extend(sorted(rows,key=lambda row:-row.get("played",0)))
    return entries


def request(data):
    if data=={"action":"stream-clear"}:
        done=True
        for provider in SITES:
            if contact(provider,{"action":"list"}).get("ok") and not contact(provider,{"action":"clear"}).get("ok"):
                done=False
        return {"ok":done}
    if data=={"action":"stream-library"}:
        stats={}
        rows=inventory(stats)
        stats.pop("fresh",None)
        metrics={key:stats.pop(key) for key in MEASUREMENTS if key in stats}
        return dict(ok=True,lunaHint=stats.pop("lunaHint",False),playing=stats.pop("playing",{}),
                    games=[{k:v for k,v in entry.items() if k!="url"} for entry in rows],video=stats,
                    **metrics)
    return {"ok":False}


if __name__=="__main__":
    if len(sys.argv)>=2 and sys.argv[1]==ORIGIN:
        try:
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            import stream_library
            import stream_session
            sys.path.insert(0,"/usr/lib/zocko")
            import web_keyboard
            serve(lambda provider, **options: stream_session.game_ready(provider, web_keyboard, **options))
        except (ValueError,OSError,EOFError,KeyError,struct.error,TypeError):
            pass
