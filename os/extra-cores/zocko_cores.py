"""Non-privileged, hash-locked Libretro installation for ZOCKO and its SD preparer."""
import argparse
import functools
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import tempfile
import threading
import time
import urllib.request
import zipfile
import zlib

BASE = Path(__file__).resolve().parent
PINS = json.loads((BASE / "provenance.json").read_text(encoding="utf-8"))
ARCH = platform.machine()
STOCK = Path("/usr/lib/libretro")
BUNDLED = Path("/opt/zocko-retro/cores")
HOME = Path.home() / ".local/share/zocko/retro"
SD = Path("/media/zocko/Retro")
WRAPPER = "/usr/local/bin/zocko-retro"
SYSTEMS = {
    "psx": "pcsx_rearmed",
    "n64": "mupen64plus_next", "ps2": "play", "3ds": "citra",
    "32x": "picodrive", "segacd": "picodrive", "dreamcast": "flycast",
    "a5200": "a5200", "arcade": "fbneo", "neogeo": "fbneo",
    "naomi": "flycast", "atomiswave": "flycast", "3do": "opera",
    "coleco": "gearcoleco", "intv": "freeintv", "c64": "vice_x64",
    "amiga": "puae", "amstrad": "cap32", "msx": "bluemsx",
    "zxspectrum": "fuse", "dos": "dosbox_pure", "scummvm": "scummvm",
}
# These cores ship inside both OS images and the signed A/B updates.
PUBLIC = {"mupen64plus_next", "a5200", "dosbox_pure", "gearcoleco", "pcsx_rearmed", "play"}
assert set(PINS) == set(SYSTEMS.values())

# Separate, opt-in providers. Never add these to the bulk SD installer, the
# 56 retro profiles, the x86-64 installation or either public image.
XEMU = {
    "name": "xemu",
    "source": "https://github.com/WizzardSK/xemu-libretro",
    "commit": "ba39f0c272d970ffe3b82b47f65e2673fca9cd1f",
    "date": "2026-12-28",
    "url": "https://buildbot.libretro.com/nightly/linux/aarch64/latest/xemu_libretro.so.zip",
    "zip_sha256": "a7a6eed7ba41df88c4da803f2fc63cf472c3fa168373914d6da37fbf27d59785",
    "zip_size": 10827264,
    "so_sha256": "b61f80404d89affcc788ab83948ce953eedbc50fef9eb72451914dd43fe837cc",
    "size": 31852376,
    "needed": ("libepoxy.so.0", "libz.so.1", "libusb-1.0.so.0", "libsamplerate.so.0",
               "libstdc++.so.6", "libm.so.6", "libgcc_s.so.1", "libc.so.6", "ld-linux-aarch64.so.1"),
    "license": "xemu.txt",
}
XENIA_EDGE = {
    "name": "Xenia Edge",
    "source": "https://github.com/WizzardSK/xenia-libretro",
    "commit": "b17420e73889e3ce5ee33874195666d726643e5d",
    "date": "2026-12-28",
    "url": "https://buildbot.libretro.com/nightly/linux/aarch64/latest/xenia_edge_libretro.so.zip",
    "zip_sha256": "68e8336fe66f8a06174f031a482f6f073669fa7d090d6615247905658129b7bb",
    "zip_size": 7722337,
    "so_sha256": "45d110bd02c2a0a88b3ca5279f5d1a964c7f82b6b242cef2a123455b2327e1df",
    "size": 25299336,
    "needed": ("libm.so.6", "liblz4.so.1", "libfontconfig.so.1", "libstdc++.so.6",
               "libgcc_s.so.1", "libc.so.6"),
    "license": "Xenia-Edge.txt",
}
XBOX_PINS = {"xemu": XEMU, "xenia_edge": XENIA_EDGE}


def spec_for(name, arch):
    if name in XBOX_PINS:
        if arch != "aarch64":
            raise ValueError("Dieser Xbox-Kern ist nur für ARM64 bestimmt.")
        return XBOX_PINS[name]
    return PINS[name][arch]


def check_format(name, suffix):
    if name == "xemu" and suffix.lower() != ".iso":
        raise ValueError("Für xemu ein Xbox-Disc-Abbild im XISO-Format (.iso) auswählen.")
    if name == "xenia_edge" and suffix.lower() != ".iso":
        raise ValueError("Für Xenia Edge ein Xbox-360-Disc-Abbild (.iso) auswählen.")
    if name == "play" and suffix.lower() not in (".iso", ".chd", ".elf", ".cso", ".isz", ".cue"):
        raise ValueError("Für Play! ein unterstütztes PS2-Abbild oder eine MIPS-ELF-Datei wählen.")
    if name == "citra" and suffix.lower() not in (".3ds", ".3dsx"):
        raise ValueError("Citra benötigt ein unverschlüsseltes 3DS- oder 3DSX-Abbild.")


def filename(name):
    if name not in PINS and name not in XBOX_PINS:
        raise ValueError("Unbekannter Kern")
    return name + "_libretro.so"


def required(arch):
    if arch not in ("aarch64", "x86_64"):
        raise ValueError("Unbekannte Architektur")
    return [n for n in PINS if n not in PUBLIC]


def target(name, arch, directory):
    return directory / arch / spec_for(name, arch)["so_sha256"] / filename(name)


@functools.lru_cache(maxsize=128)
def file_digest(path, stamp):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        while data := stream.read(1024 * 1024):
            digest.update(data)
        return digest.hexdigest()


def verified(path, spec):
    try:
        s = path.lstat()
        return (stat.S_ISREG(s.st_mode) and s.st_size == spec["size"] and
                file_digest(path, (s.st_dev, s.st_ino, s.st_ctime_ns, s.st_mtime_ns)) == spec["so_sha256"])
    except OSError:
        return False


@functools.lru_cache(maxsize=1)
def bundled_specs(path):
    try:
        return json.loads((path / "bundled.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def installed(name):
    if name in XBOX_PINS:
        if ARCH != "aarch64" or not os.access(WRAPPER, os.X_OK):
            return None
        path = target(name, ARCH, HOME)
        try:
            if path.resolve() == path and path.lstat().st_nlink == 1 and verified(path, XBOX_PINS[name]):
                return path
        except (OSError, RuntimeError):
            pass
        return None
    if name not in PINS or ARCH not in ("aarch64", "x86_64") or not os.access(WRAPPER, os.X_OK):
        return None
    if name in PUBLIC:
        spec = bundled_specs(BUNDLED).get(name)
        path = BUNDLED / filename(name)
        return path if spec and verified(path, spec) else None
    path = target(name, ARCH, HOME)
    return path if verified(path, PINS[name][ARCH]) else None


def download(name, arch, stream, cancel):
    spec = spec_for(name, arch)
    url = f"https://buildbot.libretro.com/nightly/linux/{arch}/latest/{filename(name)}.zip"
    if spec["url"] != url:
        raise ValueError("Falscher Anbieter")
    class Direct(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("Unerwartete Weiterleitung")
    opener = urllib.request.build_opener(Direct)
    with opener.open(url, timeout=30) as response:
        limit = spec["zip_size"] + 1024 * 1024
        deadline = time.monotonic() + 240
        while data := response.read(256 * 1024):
            if cancel.is_set() or time.monotonic() > deadline:
                raise TimeoutError("Abgebrochen")
            if stream.tell() + len(data) > limit:
                raise ValueError("Archivgröße geändert")
            stream.write(data)
    stream.seek(0)


def extract(source, name, arch, directory, cancel, save=True):
    """No extractall, no native code loaded. The inner ELF digest is authoritative."""
    spec = spec_for(name, arch)
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if (len(entries) != 1 or entries[0].filename != filename(name)
                or entries[0].file_size != spec["size"]):
            raise ValueError("Das Archiv passt nicht zu dieser ZOCKO-Version. ZOCKO-Update prüfen.")
        if name in XBOX_PINS and (entries[0].compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                                 or entries[0].flag_bits & 1):
            raise ValueError("Nicht unterstütztes Xbox-Archiv.")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory)
        try:
            with os.fdopen(fd, "wb") as out, archive.open(entries[0]) as src:
                first = src.read(20)
                if (first[:6] != b"\x7fELF\x02\x01" or first[16:18] != b"\x03\x00"
                        or int.from_bytes(first[18:], "little") != {"aarch64": 183, "x86_64": 62}[arch]):
                    raise ValueError("Falsches Dateiformat")
                out.write(first)
                while chunk := src.read(256 * 1024):
                    if cancel.is_set():
                        raise InterruptedError()
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if not verified(Path(tmp), spec):
                raise ValueError("Prüfsumme geändert. ZOCKO-Update prüfen.")
            if save:
                os.replace(tmp, directory / filename(name))
        finally:
            Path(tmp).unlink(missing_ok=True)


def valid_archive(path, spec):
    try:
        s = path.lstat()
        return stat.S_ISREG(s.st_mode) and 0 < s.st_size <= spec["zip_size"] + 1024 * 1024
    except OSError:
        return False


def on_card(name):
    """Only a candidate. The ELF and its digest must still pass extract()."""
    return valid_archive(SD / ARCH / (filename(name) + ".zip"), spec_for(name, ARCH))


def obtain(name, arch, directory, sd, online, cancel, *, prepare=False):
    """Online requests are possible only via explicit user action."""
    archive = sd / arch / (filename(name) + ".zip")
    spec = spec_for(name, arch)
    if valid_archive(archive, spec):
        try:
            extract(archive, name, arch, directory, cancel, save=not prepare)
            return
        except (ValueError, zipfile.BadZipFile, zlib.error, EOFError):
            if not online:
                raise
    if not online:
        raise ValueError("Archiv auf SD fehlt")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as out:
        path = Path(out.name)
    try:
        with path.open("w+b") as out:
            download(name, arch, out, cancel)
            extract(out, name, arch, directory, cancel, save=not prepare)
        if prepare:
            os.replace(path, archive)
    finally:
        path.unlink(missing_ok=True)


def _install_xbox(name):
    """Blocking. Called only by the Xbox worker after explicit confirmation."""
    title = XBOX_PINS[name]["name"]
    if (ARCH != "aarch64" or os.getuid() != 1000 or os.geteuid() != 1000
            or not os.access(WRAPPER, os.X_OK)):
        raise ValueError(f"{title} benötigt die ZOCKO-Sitzung auf dem Pi 5.")
    path = target(name, ARCH, HOME)
    if installed(name):
        return path
    try:
        if path.resolve() != path:
            raise ValueError(f"Verknüpfung im Ordner für {title}. Prüfe den Datenbereich.")
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if shutil.disk_usage(path.parent).free < 128 * 1024**2:
            raise ValueError(f"Für die Einrichtung von {title} werden 128 MiB freier Platz benötigt.")
        obtain(name, ARCH, path.parent, SD, True, threading.Event())
    except (OSError, HTTPException, RuntimeError) as error:
        raise ValueError(f"{title} konnte nicht geladen werden. Prüfe die Verbindung und den Datenbereich.") from error
    except (zipfile.BadZipFile, zlib.error, EOFError) as error:
        raise ValueError(f"Archiv für {title} unvollständig. Bitte erneut versuchen.") from error
    if installed(name) != path:
        raise ValueError(f"{title} wurde nach der Einrichtung nicht erkannt.")
    return path


def install_xemu():
    return _install_xbox("xemu")


def install_xenia_edge():
    return _install_xbox("xenia_edge")


class Manager:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.busy = False
        self.failed = []
        self.current = ""
        self.offline = False
        self.progress = (0, 0)

    def state(self):
        names = required(ARCH)
        with self.lock:
            missing = [n for n in names if installed(n) is None]
            return dict(ok=True, busy=self.busy, current=self.current, failed=list(self.failed),
                        offline=self.offline, onCard=sum(on_card(n) for n in missing),
                        missing=[PINS[n]["name"] for n in missing], total=len(names),
                        mb=sum(PINS[n][ARCH]["zip_size"] for n in missing) // 1048576,
                        mib=sum(PINS[n][ARCH]["size"] for n in missing) // 1048576)

    def start(self, online, subset=None, *, wait=False):
        with self.lock:
            if self.busy:
                return
            names = [n for n in required(ARCH) if (subset is None or n in subset)
                     and (online or on_card(n)) and not installed(n)]
            self.offline = not online
            self.failed = []
            if not names:
                return
            self.busy = True
            self.progress = (0, len(names))
            self.cancel.clear()
        if wait:
            self.worker(names, online)
        else:
            threading.Thread(target=self.worker, args=(names, online), daemon=True).start()

    def worker(self, names, online):
        try:
            for index, name in enumerate(names, 1):
                if self.cancel.is_set():
                    break
                with self.lock:
                    self.current = PINS[name]["name"]
                    self.progress = (index, len(names))
                try:
                    spec = PINS[name][ARCH]
                    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
                    space = spec["size"] + (spec["zip_size"] if online else 0)
                    if shutil.disk_usage(HOME).free < space + 64 * 1024**2:
                        raise OSError("Speicher")
                    obtain(name, ARCH, target(name, ARCH, HOME).parent, SD, online, self.cancel)
                except Exception as exc:
                    cause = ("Archiv oder Prüfsumme geändert" if isinstance(exc, (ValueError, zipfile.BadZipFile))
                             else "Verbindung, SD oder freier Speicher" if online else "SD oder freier Speicher")
                    if not self.cancel.is_set():
                        with self.lock:
                            self.failed.append(PINS[name]["name"] + " (" + cause + ")")
        finally:
            with self.lock:
                self.current = ""
                self.busy = False

    def request(self, data):
        if data == {"action": "cores-install", "confirm": "yes"}:
            self.start(True)
        elif data == {"action": "cores-repair", "confirm": "yes"}:
            self.start(False)
        elif data == {"action": "cores-cancel"}:
            self.cancel.set()
        elif data != {"action": "cores-status"}:
            return {"ok": False, "error": "Unbekannte Aktion"}
        return self.state()


manager = Manager()


def show_import():
    """Show only local work, leaving GTK on its main thread and I/O in the worker."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    window = Gtk.Window(type=Gtk.WindowType.POPUP)
    window.set_accept_focus(False)
    try:
        screen = window.get_display()
        box = (screen.get_primary_monitor() or screen.get_monitor(0)).get_geometry()
        width = min(round(box.width * .76), box.height)
        height = round(box.height * .11)
        window.move(box.x + (box.width - width) // 2, box.y + round(box.height * .79))
        window.set_default_size(width, height)
        label = Gtk.Label()
        style = Gtk.CssProvider()
        style.load_from_data(b"window { background: #070b13; }")
        window.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        window.add(label)
        previous = None
        while True:
            with manager.lock:
                if not manager.busy:
                    return
                index, count = manager.progress
                name = manager.current
            if index != previous:
                previous = index
                size = max(10, height // 4) * 1024
                label.set_markup(f'<span foreground="#dfff54" size="{size}" weight="bold">Retro einrichten</span>'
                                 f'<span foreground="white" size="{size}">   {index} / {count}  ·  {name}</span>')
                window.show_all()
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            time.sleep(.05)
    finally:
        window.destroy()


def main():
    parser = argparse.ArgumentParser(description="Bereitet die ZOCKO-Startpartition vor.")
    parser.add_argument("--arch", choices=("aarch64", "x86_64"))
    parser.add_argument("--sd", type=Path, default=BASE.parent)
    parser.add_argument("--import-sd", action="store_true")
    parser.add_argument("--show-progress", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    if args.import_sd:
        # Finish before the kiosk scans the library. Never fall back to a download.
        display = args.show_progress and bool(os.getenv("DISPLAY"))
        manager.start(False, wait=not display)
        if display and manager.busy:
            try:
                show_import()
            except Exception:
                # The launcher must still wait for the offline import without GTK.
                while manager.busy:
                    time.sleep(.1)
        for error in manager.failed:
            print("SD-Import fehlgeschlagen:", error, flush=True)
        return
    arch = args.arch or (BASE / "arch.txt").read_text().strip()
    keys = required(arch)
    print("ZOCKO Retro für", arch, "·", len(keys), "Kerne · Ziel", args.sd)
    if not args.offline and not args.yes:
        print("Bezug direkt von buildbot.libretro.com. Bitte zuerst NOTICE.md lesen.")
        if input("Für den eigenen privaten Gebrauch vorbereiten? [ja/Nein] ").strip().lower() != "ja":
            return
    out = args.sd / "Retro"
    bad = []
    for name in keys:
        try:
            obtain(name, arch, out / arch, out, not args.offline, manager.cancel, prepare=True)
            print("OK", PINS[name]["name"], flush=True)
        except Exception as exc:
            print("Fehler", name, exc, flush=True)
            bad.append(name)
    if bad:
        raise SystemExit("Fehlgeschlagen: " + ", ".join(bad))
    print("Vollständig. SD-Karte sicher auswerfen. ZOCKO importiert beim Start automatisch.")


if __name__ == "__main__":
    main()
