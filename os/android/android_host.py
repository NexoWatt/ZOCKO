"""Opt-in Android host for the Pi 5. Only zocko_os.dispatch calls handle().

The kiosk supplies no URLs, paths, command arguments, process IDs or images.
Installation and starting the system service are separate operations. The
graphical Android session always belongs to the unprivileged kiosk.
"""
import configparser
import errno
import hashlib
import http.client
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import threading
import time
from typing import NamedTuple
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
import zipfile


DATA = Path("/data")
WORK = Path("/var/lib/waydroid")
PREINSTALLED = Path("/usr/share/waydroid-extra/images")
OTHER_IMAGES = Path("/etc/waydroid-extra/images")
CLI = "/usr/bin/waydroid"
DBUS = "/usr/bin/dbus-send"
NFT = "/usr/sbin/nft"
RULES = "/usr/lib/zocko/waydroid.nft"
ROOT = 0
MIB = 1024 * 1024
REQUIRED = 8192
RESERVE = 1536 * MIB
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root", "LANG": "C.UTF-8"}
QUIET = dict(env=ENV, cwd="/", umask=0o022, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
             stderr=subprocess.DEVNULL)
UNSAFE = "Android-Speicher nicht sicher verfügbar. Prüfe die Datenpartition."
SPACE = "Für die Einrichtung werden 8 GiB freier Speicher benötigt."
INVALID = "Android-Download unvollständig oder ungültig. Bitte erneut versuchen."
FAILED = "Android konnte nicht eingerichtet werden. Bitte erneut versuchen."


class Image(NamedTuple):
    name: str
    filename: str
    size: int
    sha256: str
    unpacked: int

    @property
    def path(self):
        channel = "system/lineage" if self.name == "system" else "vendor"
        return f"/project/waydroid/images/{channel}/waydroid_arm64/{self.filename}"


# OTA metadata from https://ota.waydro.id/system/lineage/waydroid_arm64/GAPPS.json
# and https://ota.waydro.id/vendor/waydroid_arm64/MAINLINE.json. Their id is
# SHA-256 of the entire ZIP. Also pin the single member's uncompressed size.
IMAGES = (
    Image("system", "lineage-20.0-20260927-GAPPS-waydroid_arm64-system.zip", 1326476767,
          "a892171f65209078d44f4b85151143665d89ffecf0e6e1c189908937fca155e8", 2907893760),
    Image("vendor", "lineage-20.0-20261022-MAINLINE-waydroid_arm64-vendor.zip", 147676229,
          "89d5fb9a5c977adcc9fc7755483d3762c397b9c8579524f9d1df052b51c83fb3", 421629952),
)


class Error(Exception):
    """Only fixed, localised messages may be returned to the kiosk."""


def require(condition, message):
    if not condition:
        raise Error(message)


def trusted(path, directory=False):
    info = path.lstat()
    correct_type = stat.S_ISDIR(info.st_mode) if directory else (
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    require(correct_type and info.st_uid == ROOT and not info.st_mode & 0o022, UNSAFE)
    return info


def free():
    return shutil.disk_usage(DATA).free


def directory(path):
    path.mkdir(mode=0o755, exist_ok=True)
    trusted(path, True)
    path.chmod(0o755)


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def run(command, message, timeout=15):
    try:
        subprocess.run(command, timeout=timeout, check=True, **QUIET)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Error(message) from exc


def bind():
    # /var is tmpfs. Never bind a directory from the kiosk's home or a USB drive.
    trusted(DATA, True)
    trusted(WORK.parent, True)
    base = DATA / "waydroid"
    directory(base)
    directory(WORK)
    if not WORK.samefile(base):
        require(not WORK.is_mount() and not any(WORK.iterdir()), UNSAFE)
        run(["/bin/mount", "-o", "bind", str(base), str(WORK)], UNSAFE)
    require(WORK.samefile(base) and not os.path.lexists(OTHER_IMAGES)
            and PREINSTALLED.is_symlink() and PREINSTALLED.readlink() == WORK / "images", UNSAFE)


def valid_url(url, item):
    parts = urlsplit(url)
    return (len(url) <= 2048 and parts.scheme == "https" and parts.path == item.path
            and not parts.fragment and re.fullmatch(
                r"(?:downloads|[a-z0-9-]+\.dl)\.sourceforge\.net", parts.netloc) is not None)


class Mirrors(HTTPRedirectHandler):
    max_redirections = 4
    max_repeats = 1

    def __init__(self, item):
        self.item = item

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # urllib otherwise reads the whole redirect body before following it.
        fp.close()
        require(valid_url(newurl, self.item), INVALID)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def copy_exact(source, output, size, progress, deadline):
    digest = hashlib.sha256()
    done = 0
    while done < size:
        require(time.monotonic() < deadline, "Zeitlimit erreicht. Bitte erneut versuchen.")
        # A slow response must yield control to the deadline check before
        # filling a whole MiB. Both HTTPResponse and ZipExtFile have read1().
        block = source.read1(min(MIB, size - done))
        require(block and len(block) <= size - done, INVALID)
        output.write(block)
        digest.update(block)
        done += len(block)
        progress(done)
    require(not source.read(1), INVALID)
    return digest.hexdigest()


def open_download(item):
    opener = build_opener(ProxyHandler({}), Mirrors(item))
    # Retry only failures before streaming starts. Never accept a different
    # path or a different digest, even if a mirror is currently unavailable.
    for query in ("", "?use_mirror=altushost-swe", "?use_mirror=sf-eu-introserv-3"):
        request = Request("https://downloads.sourceforge.net" + item.path + query,
                          headers={"Accept-Encoding": "identity", "User-Agent": "ZOCKO-OS/1"})
        try:
            return opener.open(request, timeout=25)
        except (OSError, http.client.HTTPException):
            continue
    raise Error("Android-Download nicht erreichbar. Prüfe Internet und Uhrzeit.")


def download(item, target, progress):
    deadline = time.monotonic() + 3600
    with open_download(item) as response:
        require(response.status == 200 and valid_url(response.url, item)
                and response.headers.get("Content-Length", str(item.size)) == str(item.size)
                and response.headers.get("Content-Encoding", "identity") == "identity", INVALID)
        with target.open("xb") as output:
            digest = copy_exact(response, output, item.size, progress, deadline)
        require(digest == item.sha256, INVALID)


def unpack(item, archive, stage, progress):
    # Only open archives whose complete SHA-256 has already matched. Do not
    # honour any filename, Unix permissions or ownership provided by the ZIP.
    name = item.name + ".img"
    with zipfile.ZipFile(archive) as package:
        members = package.infolist()
        require(len(members) == 1, INVALID)
        info = members[0]
        require(info.orig_filename == name and info.file_size == item.unpacked
                and stat.S_ISREG(info.external_attr >> 16) and not info.flag_bits & 1
                and info.compress_type == zipfile.ZIP_DEFLATED, INVALID)
        require(free() >= item.unpacked + RESERVE, SPACE)
        with package.open(info) as source, (stage / name).open("xb") as output:
            copy_exact(source, output, item.unpacked, progress, time.monotonic() + 1800)
            output.flush()
            os.fsync(output.fileno())


def receipt():
    return "".join(item.sha256 + "\n" for item in IMAGES)


def verified(images):
    try:
        trusted(images, True)
        stamp = images / ".verified"
        return (trusted(stamp).st_size == len(receipt()) and stamp.read_bytes() == receipt().encode()
                and all(trusted(images / (i.name + ".img")).st_size == i.unpacked for i in IMAGES))
    except FileNotFoundError:
        return False


def provision(report):
    images = WORK / "images"
    if verified(images):
        return
    # A previous interrupted installation can leave only our private stage.
    # Never delete an unknown image directory or any Android user data.
    require(not images.exists(), UNSAFE)
    stage = WORK / ".zocko-download"
    if os.path.lexists(stage):
        trusted(stage, True)
        shutil.rmtree(stage)
    require(free() >= REQUIRED * MIB, SPACE)
    stage.mkdir(mode=0o700)
    try:
        archive = stage / "download.zip"
        for item, start, middle, end in zip(IMAGES, (1, 79), (58, 89), (79, 96)):
            def fetching(n):
                report(start + n * (middle - start) // item.size, "Android wird heruntergeladen …")

            def extracting(n):
                report(middle + n * (end - middle) // item.unpacked, "Android wird entpackt …")

            require(free() >= item.size + item.unpacked + RESERVE, SPACE)
            download(item, archive, fetching)
            unpack(item, archive, stage, extracting)
            archive.unlink()
        with (stage / ".verified").open("x") as stamp:
            stamp.write(receipt())
            stamp.flush()
            os.fsync(stamp.fileno())
        sync_dir(stage)
        stage.rename(images)
        sync_dir(WORK)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def configured(base):
    path = base / "waydroid.cfg"
    require(trusted(path).st_size <= 65536, UNSAFE)
    config = configparser.ConfigParser(interpolation=None)
    config.read(path)
    options = config["waydroid"]
    require(options.get("images_path") == str(PREINSTALLED)
            and options.get("system_ota") == options.get("vendor_ota") == "None"
            and not options.getboolean("auto_adb", fallback=False), UNSAFE)
    trusted(base / "waydroid_base.prop")
    trusted(base / "lxc", True)
    trusted(base / "lxc/waydroid", True)
    trusted(base / "lxc/waydroid/config")
    # This is a mount point while LXC is active. Its visible permissions
    # are those of Android, not a trust signal for our host-owned files.
    require(stat.S_ISDIR((base / "rootfs").lstat().st_mode), UNSAFE)


def installed():
    base = DATA / "waydroid"
    try:
        trusted(DATA, True)
        trusted(base, True)
        if not verified(base / "images"):
            return False
        configured(base)
        return True
    except (FileNotFoundError, configparser.Error, KeyError, ValueError):
        return False


def prepare():
    bind()
    require(Path("/run/dbus/system_bus_socket").is_socket()
            and Path("/sys/fs/cgroup/cgroup.controllers").is_file(),
            "Systembus oder Prozessverwaltung fehlt. Starte ZOCKO neu.")
    for module in ("loop", "overlay", "bridge", "veth", "nf_tables", "fuse"):
        if not (Path("/sys/module") / module).is_dir():
            run(["/sbin/modprobe", module], "Ein erforderliches Android-Kernelmodul fehlt.")
    # Waydroid records the available device nodes during the first init.
    require(Path("/dev/fuse").is_char_device(), "Android-Speichermodul ist nicht bereit.")
    require(all((Path("/dev") / name).is_char_device()
                for name in ("binder", "hwbinder", "vndbinder"))
            or "binder" in Path("/proc/filesystems").read_text().split(),
            "Android-Binder ist auf diesem System nicht verfügbar.")


def initialize(report):
    prepare()
    provision(report)
    report(97, "Android wird eingerichtet …")
    # Waydroid 1.6.3 checks /etc before /usr/share. Both conditions in bind()
    # and both verified files are mandatory to keep init entirely offline.
    require(verified(WORK / "images") and PREINSTALLED.samefile(WORK / "images"), UNSAFE)
    config = WORK / "waydroid.cfg"
    if os.path.lexists(config):
        trusted(config)
    run([CLI, "init"], "Android konnte nicht initialisiert werden. Bitte erneut versuchen.", 120)
    configured(WORK)
    # Existing files retain their original modes even with the child's 022
    # umask. The kiosk reads this configuration during 'session start'.
    config.chmod(0o644)


def bus_ready():
    try:
        return subprocess.run([DBUS, "--system", "--print-reply", "--reply-timeout=500",
                               "--dest=id.waydro.Container", "/ContainerManager",
                               "id.waydro.ContainerManager.GetSession"],
                              timeout=0.8, **QUIET).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def registration_id():
    """Only the decimal GSF identifier, on explicit request. No host database access."""
    # Waydroid's documented registration aid, scoped to Google Services
    # Framework in the primary Android profile. No glob or shell interpreter.
    args = [CLI, "shell", "--", "/system/bin/sqlite3", "-readonly",
            "/data/data/com.google.android.gsf/databases/gservices.db",
            "SELECT value FROM main WHERE name='android_id' LIMIT 1;"]
    try:
        raw = subprocess.run(args, timeout=2, check=True,
                             **dict(QUIET, stdout=subprocess.PIPE)).stdout.strip()
        if re.fullmatch(rb"[1-9][0-9]{0,19}", raw) and int(raw) < 2 ** 64:
            return {"ok": True, "gsfId": raw.decode("ascii")}
    except (OSError, subprocess.SubprocessError):
        pass
    return {"ok": False, "error": "Keine Geräte-ID verfügbar. Öffne zuerst den Play Store und versuche es später erneut."}


def available():
    return (os.geteuid() == ROOT and os.uname().machine == "aarch64"
            and Path("/etc/pi5").is_file() and DATA.is_mount()
            and PREINSTALLED.is_symlink() and Path(RULES).is_file()
            and all(os.access(path, os.X_OK) for path in
                    (CLI, DBUS, NFT, "/usr/bin/lxc-info", "/sbin/modprobe", "/bin/mount")))


ACTIONS = {
    "droid-install": ("installing", "Android wird vorbereitet …"),
    "droid-start": ("starting", "Android wird gestartet …"),
    "droid-stop": ("stopping", "Android wird beendet …"),
}


class Host:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.job = None
        self.progress = 0
        self.message = ""

    def report(self, percent, message):
        with self.lock:
            self.progress, self.message = percent, message

    def start(self):
        prepare()
        require(installed(), "Installiere zuerst Android.")
        run([NFT, "-f", RULES], "Android-Netzschutz konnte nicht aktiviert werden.")
        self.process = subprocess.Popen([CLI, "container", "start"], start_new_session=True, **QUIET)
        deadline = time.monotonic() + 30
        while self.process.poll() is None and time.monotonic() < deadline:
            if bus_ready() and self.process.poll() is None:
                return
            time.sleep(0.25)
        self.stop()
        raise Error("Android-Dienst antwortet nicht. Bitte erneut starten.")

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            # Waydroid's GLib SIGTERM handler stops the session and LXC, then
            # quits its main loop. Never kill a PID supplied by another process.
            self.process.terminate()
            try:
                self.process.wait(timeout=45)
            except subprocess.TimeoutExpired as exc:
                raise Error("Android reagiert nicht. Starte ZOCKO neu.") from exc
        self.process = None

    def worker(self, updates, action):
        failure = ""
        try:
            with updates.transfer_guard():
                if action == "droid-install":
                    initialize(self.report)
                elif action == "droid-start":
                    self.start()
                else:
                    self.stop()
        except Error as exc:
            failure = str(exc)
        except (zipfile.BadZipFile, EOFError):
            failure = INVALID
        except OSError as exc:
            failure = SPACE if exc.errno == errno.ENOSPC else (
                "Android-Vorgang fehlgeschlagen. Prüfe Internet, Uhrzeit und Speicher.")
        except Exception:
            failure = "Übertragung oder Android-Vorgang fehlgeschlagen. Bitte erneut versuchen."
        finally:
            with self.lock:
                self.job = None
                self.message = failure
                updates.busy = False

    def status(self):
        usable = available()
        ready = False
        space = 0
        try:
            if usable:
                space = free() // MIB
                ready = installed()
        except (OSError, Error):
            usable = False
        progress = 100 if ready else 0
        if self.job:
            state, message, progress = self.job, self.message, self.progress
        elif not usable:
            state, message = "error", "Android ist auf diesem System nicht verfügbar."
        elif self.process is not None and self.process.poll() is not None:
            self.process = None
            self.message = "Android wurde unerwartet beendet. Bitte erneut starten."
            state, message = "error", self.message
        elif self.message:
            state, message = "error", self.message
        elif self.process is not None:
            if bus_ready():
                state, message = "running", "Android-Dienst läuft."
            else:
                state, message = "error", "Android-Dienst antwortet nicht. Beende Android."
        elif ready:
            state, message = "ready", "Android ist installiert."
        else:
            state, message = "missing", "Android ist noch nicht installiert."
        return dict(ok=True, available=usable, state=state, installed=ready, progress=progress,
                    message=message, freeMiB=space, requiredMiB=REQUIRED)

    def handle(self, request, updates):
        if request not in ({"action": "droid-status"}, {"action": "droid-start"},
                           {"action": "droid-install", "confirm": "yes"},
                           {"action": "droid-gsf", "confirm": "yes"},
                           {"action": "droid-stop", "confirm": "yes"}):
            return {"ok": False, "error": "Ungültige Android-Anfrage."}
        action = request["action"]
        with self.lock:
            status = self.status()
            if action == "droid-status":
                return status
            if action == "droid-gsf":
                if status["state"] != "running":
                    return {"ok": False, "error": "Starte zuerst Android."}
                return registration_id()
            if (self.job or not updates or updates.busy or not updates.ok
                    or any((DATA / "ota" / name).exists() for name in ("ready", "trial", "pending"))):
                return {"ok": False, "error": "Schließe zuerst das Update oder die Übertragung ab."}
            if not status["available"] and action != "droid-stop":
                return {"ok": False, "error": status["message"]}
            if action == "droid-start" and not status["installed"]:
                return {"ok": False, "error": "Installiere zuerst Android."}
            if action == "droid-install" and status["installed"]:
                return status
            if self.process is not None and action != "droid-stop":
                return status
            self.job, self.message = ACTIONS[action]
            self.progress = 0
            updates.busy = True
            try:
                threading.Thread(target=self.worker, args=(updates, action),
                                 name="android-host", daemon=True).start()
            except RuntimeError:
                updates.busy = False
                self.job = None
                self.message = FAILED
            return self.status()


handle = Host().handle
