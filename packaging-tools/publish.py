"""Prüft die ZOCKO-Pakete lokal. Nur --publish kontaktiert GitHub."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile

import linux_zip

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "os"))
import slots

REPOSITORIES = ("NexoWatt/ZOCKO", "NexoWatt/GALAXIO")
REPO = os.environ.get("GITHUB_REPOSITORY", REPOSITORIES[0])
REPOSITORY_ID = "1512853468"
PUBLIC = ROOT / "linux/update-public.pem"
TEST_CERT = "c25cac48b92e8dba4b115c194910a0750c0fabd68ce4c3cdad807babc014565a"
VERSION = r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}"
SUMS = "SHA256SUMS"
CORES = "ZOCKO-Android-Kerne.zip"
ANDROID_SRC = "ZOCKO-Android-Quellen.zip"
OS_SRC = "ZOCKO-OS-Quellen.zip"
COMPRESSION = {"x86_64": "zst", "aarch64": "xz"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def android_tool(name):
    sdk = os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT")
    if sdk:
        tool = Path(sdk) / "build-tools" / os.getenv("BUILD_TOOLS_VERSION", "35.0.0") / name
        if tool.is_file():
            return tool
    return name


def digest(stream):
    sha = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        sha.update(chunk)
    return sha.hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return digest(stream)


def check_zip(z, prefix=""):
    names = z.namelist()
    require(len(names) == len(set(names)), "Doppelter ZIP-Eintrag")
    sums = prefix + SUMS
    expected = []
    for name in names:
        require(name.startswith(prefix) and not name.startswith("/") and ".." not in name.split("/")
                and not any(c in name for c in "\\\r\n"), "Ungültiger ZIP-Pfad")
        if not name.endswith("/") and name != sums:
            with z.open(name) as stream:
                expected.append(f"{digest(stream)}  {name[len(prefix):]}")
    require(expected and sorted(expected) == sorted(z.read(sums).decode("utf-8").splitlines()),
            f"Prüfsummen fehlerhaft in {z.filename}")


def version():
    manifest = ET.parse(ROOT / "android/AndroidManifest.xml").getroot()
    ns = "{http://schemas.android.com/apk/res/android}"
    ver, code = manifest.attrib[ns+"versionName"], manifest.attrib[ns+"versionCode"]
    require(re.fullmatch(VERSION, ver) and code.isdigit(), "Ungültige Versionsnummer")
    require(ver == slots.VERSION == linux_zip.VERSION, "OS-, ZIP- und Android-Version weichen ab")
    linux = (ROOT / "linux/launcher.py").read_text(encoding="utf-8")
    require(f"const current='{ver}';" in (ROOT / "updates.js").read_text(encoding="utf-8"),
            "Update-Ansicht und Android-Version weichen voneinander ab")
    require(re.search(r'^VERSION\s*=\s*"' + re.escape(ver) + r'"\s*$', linux, re.M),
            "Linux- und Android-Version weichen voneinander ab")
    return ver, code


def os_pair(arch, ver):
    return (f"ZOCKO-OS-{ver}-{slots.MODELS[arch]}.img.{COMPRESSION[arch]}", slots.name(arch, ver))


def names(ver):
    signed = [f"ZOCKO-{ver}.zip", f"zocko_{ver}_all.deb", f"ZOCKO-SD-{ver}.zip"]
    for arch in COMPRESSION:
        signed.extend(os_pair(arch, ver))
    signed.append(slots.large_image(ver))
    return signed + [f"ZOCKO-{ver}.apk", CORES, ANDROID_SRC, OS_SRC], signed


def check_android(folder, ver, code, releasing):
    apk = folder / f"ZOCKO-{ver}.apk"
    require(apk.stat().st_size <= 768 << 20, "APK überschreitet das Downloadlimit")
    certs = run(android_tool("apksigner"), "verify", "--print-certs", apk)
    expected = os.getenv("ZOCKO_RELEASE_CERT_SHA256", "")
    actual = re.findall(r"^Signer #\d+ certificate SHA-256 digest: (\S+)", certs, re.M)
    require(len(actual) == 1, "Genau ein Signaturzertifikat erforderlich.")
    if releasing or expected:
        require(re.fullmatch("[0-9a-f]{64}", expected), "ZOCKO_RELEASE_CERT_SHA256 fehlt oder ist ungültig.")
        require(actual == [expected], "Die APK hat nicht das erwartete Signaturzertifikat.")
        require(expected != TEST_CERT and "CN=ZOCKO Local Test" not in certs,
                "Testzertifikate sind für die Veröffentlichung gesperrt.")
    else:
        print("APK-Signatur gültig. Kein unabhängiger Zertifikat-Fingerabdruck angegeben.")
    info = run(android_tool("aapt2"), "dump", "badging", apk)
    require(info.startswith(f"package: name='org.zocko.launcher' versionCode='{code}' versionName='{ver}'"),
            "APK-Paket oder Android-Version abweichend")
    with ZipFile(folder / ANDROID_SRC) as src:
        check_zip(src)
        require(src.read("APK.sha256").decode() == f"{file_digest(apk)}  {apk.name}\n",
                "Android-Quellen passen nicht zur APK")
        for name in ("android/AndroidManifest.xml", "windows64/sources.json", "windows64/server.py"):
            require(src.read(name) == (ROOT / name).read_bytes(), f"Veraltete Android-Quelle {name}")
        for name, sha in json.loads(src.read("windows64/sources.json")).items():
            require(hashlib.sha256(src.read("winlator/" + name)).hexdigest() == sha, name)
    with ZipFile(folder / CORES) as cores, ZipFile(apk) as app:
        require(cores.read("cores.json") == (ROOT / "nativecores/cores.json").read_bytes(),
                "Veraltetes Kernarchiv")
        for key, spec in json.loads(cores.read("cores.json")).items():
            for z, name, field in ((cores, key+".zip", "archive_sha256"),
                                   (cores, spec["source"], "source_sha256"),
                                   (app, f"lib/arm64-v8a/lib{key}.so", "so_sha256")):
                with z.open(name) as stream:
                    require(digest(stream) == spec[field], f"Kernarchiv oder APK weicht ab: {name}")


def check_desktop(folder, ver):
    deb = folder / f"zocko_{ver}_all.deb"
    sd = folder / f"ZOCKO-SD-{ver}.zip"
    bundle = folder / f"ZOCKO-{ver}.zip"
    require(deb.stat().st_size <= 256 << 20 and bundle.stat().st_size <= 1024 << 20,
            "Linux-Paket überschreitet das Downloadlimit")
    fields = run("dpkg-deb", "--show", "--showformat=${Package} ${Version} ${Architecture}", deb)
    require(fields == f"zocko {ver} all", "Falsches Debian-Paket oder falsche Version")
    with ZipFile(sd) as z:
        check_zip(z, "ZOCKO/")
    with ZipFile(bundle) as z, ZipFile(folder / f"ZOCKO-{ver}.apk") as app:
        check_zip(z)
        files = set(linux_zip.FILES) | {f"third-party/{p.name}" for p in (ROOT/"third-party").glob("*.txt")}
        require(set(z.namelist()) == files | {"__main__.py", SUMS}, "Falscher Linux-ZIP-Inhalt")
        starter = (ROOT / "packaging-tools/zip_start.py").read_text()
        require(z.read("__main__.py").decode() == starter.replace(f"APK = 'ZOCKO-{ver}.apk'", "APK = None"),
                "ZIP-Starter weicht ab")
        for name in files:
            require(z.read(name) == (ROOT / name).read_bytes(), f"Veraltete ZIP-Quelle: {name}")
        require(z.read("web/starter.zip") == app.read("assets/starter.zip") == sd.read_bytes(),
                "SD-Pakete weichen voneinander ab")
        require(z.read("web/index.html") == app.read("assets/index.html"), "Oberflächen weichen ab")
        require(z.read("linux/catalog.json") == app.read("assets/catalog.json"), "Kataloge weichen ab")
        # No package scripts are executed. Compare files, including the privileged helper.
        with tempfile.TemporaryDirectory() as work:
            run("dpkg-deb", "--extract", deb, work)
            for name in files:
                if name.startswith(("linux/", "web/")) and not name.endswith((".md", ".svg", "/install.py")):
                    require((Path(work)/"usr/share/zocko"/name).read_bytes() == z.read(name),
                            f"Abweichung im DEB: {name}")
            require((Path(work)/"usr/lib/zocko/update-deb").read_bytes() == z.read("linux/secureupdate.py"),
                    "Abweichender DEB-Installationshelfer")


def consume(stream, count, other=None, *, blank=False):
    require(count >= 0, "Ungültiger Partitionsabstand")
    zero = bytes(slots.MIB) if blank else None
    while count:
        block = stream.read(min(count, slots.MIB))
        require(block, "Abbild unvollständig")
        if other is not None:
            require(block == other.read(len(block)), "System in Image und OTA-Paket weicht ab")
        if blank:
            require(block == zero[:len(block)], "Systembereich B ist nicht leer")
        count -= len(block)


def check_system(folder, arch, ver, large=False):
    image, ota = (folder / n for n in os_pair(arch, ver))
    if large:
        image = folder / slots.large_image(ver)
        parts = slots.card_parts(40 * 1024, arch)
        image_size = (parts[-1][0] + parts[-1][1]) * slots.MIB
    else:
        # New releases must use the current build layout, even when older
        # installed PC disks remain valid targets for the same OTA format.
        parts = slots.image_parts(arch)
        image_size = slots.image_bytes(arch)
    require(ota.stat().st_size <= 1153 * slots.MIB, "OTA zu groß")
    with ZipFile(ota) as z:
        boot_files = slots.validate(z, arch, ver)
        for name in boot_files:
            z.read(name)  # CRC, bounded by slots.validate
        # Stream the compressed image exactly once. Never write an extracted disk image.
        tool = "xz" if arch == "aarch64" else "zstd"
        with subprocess.Popen([tool, "-dc", image], stdout=subprocess.PIPE) as proc:
            stream = proc.stdout
            header = stream.read(slots.MIB)
            require(len(header) == slots.MIB and header[510:512] == b"\x55\xaa"
                    and header[2047*512:2047*512+32] == slots.marker(arch).encode(),
                    f"Falsches Startmedium: {image.name}")
            for i, (start, size, kind) in enumerate(parts):
                entry = struct.unpack_from("<B3xB3xII", header, 446+i*16)
                require(entry == (128 if i == 0 else 0, kind, start*2048, size*2048),
                        f"Falsche Partitionsdaten: {image.name}")
            slot_a = parts[1][0] * slots.MIB
            slot_b = parts[2][0] * slots.MIB
            data = parts[3][0] * slots.MIB
            size = z.getinfo("rootfs").file_size
            require(len(header) <= slot_a < slot_a + size <= slot_b < data < image_size
                    and slot_b - slot_a == data - slot_b == parts[1][1] * slots.MIB == parts[2][1] * slots.MIB,
                    f"Ungültige Systemposition: {image.name}")
            consume(stream, slot_a - len(header))
            with z.open("rootfs") as system:
                consume(stream, size, system)
            consume(stream, slot_b - slot_a - size)
            consume(stream, data - slot_b, blank=True)
            consume(stream, image_size - data)
            require(not stream.read(1) and proc.wait() == 0, f"Fehler beim Entpacken: {image.name}")


def check_packages(folder, ver, code, releasing):
    check_android(folder, ver, code, releasing)
    check_desktop(folder, ver)
    with ZipFile(folder / OS_SRC) as src:
        check_zip(src)
        for name in ("linux/update-public.pem", "os/slots.py", "os/ota.py", "os/usb_update.py", "os/previous-system.json", "os/previous_manifest.py"):
            require(src.read("ZOCKO/" + name) == (ROOT / name).read_bytes(), f"Veraltete OS-Quelle {name}")
        for name in ("Pakete.tsv", "Distfiles.tsv", "abrufen.py"):
            require(src.getinfo(name).file_size > 0, f"Fehlende Quellreferenz {name}")
    for arch in COMPRESSION:
        print("Prüfe Image und OTA", arch, flush=True)
        check_system(folder, arch, ver)
    print("Prüfe zusätzliches Pi-Abbild mit 40 GiB für Windows und ROMs", flush=True)
    check_system(folder, "aarch64", ver, large=True)


def verify(path, signature):
    require(0 < signature.stat().st_size <= 1024, "Ungültige Signaturlänge")
    run("openssl", "dgst", "-sha256", "-verify", PUBLIC, "-signature", signature, path)


def sign(path, dest, key):
    run("openssl", "dgst", "-sha256", "-sign", key, "-out", dest, path)
    verify(path, dest)


def stamp(path):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size < 2**31,
            f"Datei fehlt, ist leer, ungültig oder zu groß: {path.name}")
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def manifest(paths):
    return "".join(f"{file_digest(p)}  {p.name}\n" for p in sorted(paths, key=lambda p:p.name))


def prepare(folder, signing=False, publishing=False):
    ver, code = version()
    base, signed = names(ver)
    files = [folder / n for n in base]
    sigs = [folder / (n+".sig") for n in signed]
    checksum = folder / SUMS
    complete = files + sigs + [checksum, folder / (SUMS+".sig")]
    original = {p:stamp(p) for p in (files if signing else complete)}
    if not signing:
        verify(checksum, complete[-1])
        require(sorted(manifest(files + sigs).splitlines()) == sorted(checksum.read_text("ascii").splitlines()),
                "SHA256SUMS passt nicht zum vollständigen Release")
        for name, sig in zip(signed, sigs):
            verify(folder / name, sig)
    check_packages(folder, ver, code, signing or publishing)
    if signing:
        key = Path(os.environ.get("ZOCKO_UPDATE_KEY", ""))
        require(key.is_absolute() and key.is_file() and not key.resolve().is_relative_to(ROOT),
                "ZOCKO_UPDATE_KEY muss ein absoluter Pfad zum privaten PEM außerhalb des Projekts sein.")
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            temporary = [Path(temp) / p.name for p in sigs]
            for name, sig in zip(signed, temporary):
                sign(folder / name, sig, key)
            sums = Path(temp) / SUMS
            sums.write_text(manifest(files + temporary), encoding="ascii")
            sums_sig = Path(temp) / (SUMS+".sig")
            sign(sums, sums_sig, key)
            require(all(stamp(p) == before for p, before in original.items()), "Build parallel geändert")
            for path in temporary + [sums, sums_sig]:
                path.replace(folder / path.name)
    require(all(stamp(p) == before for p, before in original.items()), "Build parallel geändert")
    return "v"+ver, complete


def api(path):
    return json.loads(run("gh", "api", "--hostname", "github.com", f"repos/{REPO}/{path}"))


def target(tag):
    require(REPO in REPOSITORIES, "Unbekanntes Repository")
    project = json.loads(run("gh", "api", "--hostname", "github.com", f"repos/{REPO}"))
    require(str(project["id"]) == REPOSITORY_ID and project["full_name"] == REPO,
            "Das Repository gehört nicht zu diesem Release")
    refs = api(f"git/matching-refs/tags/{tag}")
    ref = f"tags/{tag}" if any(t["ref"] == f"refs/tags/{tag}" for t in refs) else "heads/main"
    commit = api(f"commits/{ref}")
    require(re.fullmatch("[a-f0-9]{40}", commit["sha"]) and
            commit["commit"]["tree"]["sha"] == run("git", "rev-parse", "HEAD^{tree}"),
            f"Dateibaum von {ref} weicht von HEAD ab")
    return commit["sha"]


def check_upload(release, tag, sha, expected, beta, draft):
    require(release["draft"] is draft and release["prerelease"] is beta and release["tag_name"] == tag
            and release["target_commitish"] == sha, "Unerwarteter Entwurf, Kanal oder Ziel-Commit")
    uploaded = [(a["name"], a["size"], a["digest"]) for a in release["assets"] if a["state"] == "uploaded"]
    require(len(release["assets"]) == len(expected) and sorted(uploaded) == sorted(expected),
            "Upload unvollständig oder Prüfsummen falsch")
    if not draft:
        base = f"https://github.com/{REPO}/releases/download/{tag}/"
        require(all(a["browser_download_url"] == base+a["name"] for a in release["assets"]),
                "Öffentliche Downloadadressen weichen ab")


# Avoid saturating the upload connection with simultaneous 1 GiB disk images.
SERIAL_UPLOAD_BYTES = 128 * 1024 * 1024


def publish(tag, files, beta):
    require(not run("git", "status", "--porcelain"), "Bitte im sauberen Git-Arbeitsbaum veröffentlichen.")
    sha = target(tag)
    repo = ["--repo", "github.com/"+REPO]
    releases = run("gh", "api", "--hostname", "github.com", "--paginate", f"repos/{REPO}/releases",
                   "--jq", '.[] | select(.draft == false) | .tag_name')
    for prior in releases.splitlines():
        if re.fullmatch("v?"+VERSION, prior):
            require(tuple(map(int, prior.lstrip("v").split("."))) < tuple(map(int, tag[1:].split("."))),
                    f"Bereits eine gleiche oder neuere Veröffentlichung vorhanden: {prior}")

    def release_id():
        return run("gh", "api", "--hostname", "github.com", "--paginate", f"repos/{REPO}/releases",
                   "--jq", f'.[] | select(.tag_name == "{tag}") | .id')

    expected = [(p.name, p.stat().st_size, "sha256:"+file_digest(p)) for p in files]
    small = [p for p, (_, size, _) in zip(files, expected) if size < SERIAL_UPLOAD_BYTES]
    large = [p for p, (_, size, _) in zip(files, expected) if size >= SERIAL_UPLOAD_BYTES]
    require(not release_id(), "Für diesen Tag existiert bereits ein Release oder Entwurf.")
    channel = ["--prerelease"] if beta else []
    run("gh", "release", "create", tag, *repo, "--target", sha, "--draft", *channel,
        "--title", "GALAXIO OS "+tag+(" · Beta" if beta else ""),
        "--notes", f"[GALAXIO OS herunterladen](https://nexowatt.github.io/{REPO.split('/')[1]}/) · OS, Mobile und Desktop. "
        + ("\n\n**GALAXIO OS 0.12.55 · AK1 und Raspberry Pi 5**\n\n"
           "- **ZOCKO OS wird GALAXIO OS.** Das neue Startlogo und die Oberfläche werden nach dem Update beim Neustart aktiv.\n"
           "- **Startseite** · Aktive Sitzung, Weiterspielen, Schnellmenü und bis zu fünf Spiele im direkten Zugriff.\n"
           "- **Kompatibilität** · Spielordner, Speicherstände, Profile, Schlüssel und Paketnamen bleiben erhalten. Bitte keine Dateien umbenennen.\n"
           "- **Update** · Beende laufende Spiele und wähle unter System → Konsole → Softwareupdate den Beta-Kanal. Eine Neuinstallation ist nicht erforderlich."
           if tag == "v0.12.55" else "")
        + ("\n\n**ZOCKO OS 0.12.54 · AK1 und Raspberry Pi 5**\n\n"
           "- **HDMI am AK1** · Bleibt HDMI stumm, wähle unter **System → Geräte → Tonausgabe → Neu suchen** die Option **Intel Stereo (48 kHz)**, wenn dein Fernseher sie unterstützt. Der neue Testton prüft beide Kanäle gemeinsam und einzeln. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.54/os/HARDWARE-MANAGER.md)\n"
           "- **Menü** · Bei unveränderten Geräten bleibt die Controller-Zuordnung erhalten. Tasten und Sticks werden weiter bei jeder Abfrage gelesen. Die Retro-Übersicht zählt alle Spiele in einem Durchlauf.\n"
           "- **Hardwareanzeige** · ZOCKO vermeidet doppelte CPU- und Grafikabfragen. Temperatur und freier Arbeitsspeicher werden weiterhin aktuell erfasst.\n"
           "- **Update** · Wähle **System → Konsole → Softwareupdate → Kanal · Beta → Jetzt prüfen**. Die Tonausgabe wurde mit simulierten Anschlüssen getestet. Ein Hörtest am physischen AK1 steht aus.\n"
           if tag == "v0.12.54" else "")
        + ("\n\n**ZOCKO OS 0.12.53 · PS4-Controller am Raspberry Pi 5**\n\n"
           "- **Bluetooth** · Bei 054C:09CC und 054C:05C4 wartet der Pi auf die laufende Verbindung, bevor er das Eingabeprofil erneut anfordert.\n"
           "- **Pad neu verbinden** · Bei blockiertem Eingabekanal kann ZOCKO die Verbindung des betroffenen Pads neu aufbauen. Die Kopplung bleibt gespeichert. Die PC-Automatik bleibt unverändert.\n"
           "- **Spielerplätze** zeigen an, ob die Verbindung noch läuft, die Kopplung abgewiesen wurde oder der Treiber noch fehlt. [Test am Gerät](https://github.com/NexoWatt/ZOCKO/blob/v0.12.53/os/README.md#spielerplätze)\n"
           "- Update über **System → Konsole → Softwareupdate** im Beta-Kanal. Die Tests simulieren Bluetooth und Eingabegeräte. Ein Test am betroffenen Pi steht aus.\n"
           if tag == "v0.12.53" else "")
        + ("\n\n**ZOCKO OS 0.12.52 · Hardware Manager für PC und Raspberry Pi 5**\n\n"
           "- **Menü** · Steuerkreuz und Stick folgen der Anordnung der Kacheln. Die Systemeinstellungen merken sich die zuletzt besuchte Zeile.\n"
           "- **Aktive Cloud-Sitzung** · Mit Home zur Startseite, weiterspielen oder die lokale Verbindung nach Bestätigung beenden. Die Partie beim Anbieter kann weiterlaufen.\n"
           "- **System → Konsole → Hardware Manager** zeigt erkannte Treiber, fehlende Pakete und das automatische 3D-Profil. USB-Geräte lassen sich neu prüfen.\n"
           "- **Spiele** berücksichtigen im Automatikmodus die GPU, den verfügbaren RAM und die CPU-Temperatur. ASCHORBIT und KARDYRON erhalten eine wählbare FPS-Automatik.\n"
           "- **Cloud** bevorzugt auf weiteren kompakten Intel- und AMD-PCs 720p und prüft H.264. Browseroptimierung und Auflösung lassen sich getrennt wählen.\n"
           "- **HDMI am AK1** wird nach dem Bildschirmwechsel erneut auf Ton geprüft. Bei Bedarf unter System → Geräte → Tonausgabe den Testton starten.\n"
           "- [Bedienung, Grenzen und Gerätetest](https://github.com/NexoWatt/ZOCKO/blob/v0.12.52/os/HARDWARE-MANAGER.md) · Über System → Konsole → Softwareupdate im Beta-Kanal.\n"
           if tag == "v0.12.52" else "")
        + ("\n\n**ZOCKO OS 0.12.51 · PC und Raspberry Pi 5**\n\n"
           "- **Bluetooth** · Nach dem Wechsel zwischen AK1 und Pi 5 lässt sich der alte Controller-Eintrag gezielt entfernen und die Suche neu starten. Veraltete Verbindungsversuche blockieren die neue Kopplung nicht mehr. Die Systemdiagnose zeigt Kopplungsfehler an.\n"
           "- **AK1 und Intel** · Schnellere Kachelauswahl, weniger Hintergrundlast und 720p als Cloud-Voreinstellung mit 60 FPS als Ziel. Treiberprüfung und Messwerte für die Wiedergabe im Spiel.\n"
           "- **Start und Eingabe** · Früheres Startbild, HDMI-Auswahl, Bluetooth-Wiederverbindung und Spielerplätze. Bessere Steuerung der Codeeingabe bei der Cloud-Anmeldung.\n"
           "- **Spielen** · Boost je Titel, Schnellmenü für unterstützte Spiele und dynamische Renderauflösung in Jetstrom. Die PC-Spielelast vergleicht dieselben Szenen von 720p bis 4K. Spielupdates lassen sich unter System → Spiele einschalten.\n"
           "- **Startseite** · Spielinfos, Avatare, Vorschauen und nach dem ersten Cloud-Besuch regelmäßige Empfehlungen bei eingeschalteter Automatik.\n"
           "- **Diagnose** · Unter System → Hilfe → Systemdiagnose findest du Treiberhinweise, Startzeiten und den USB-Bericht.\n"
           "- **Beta** · System → Konsole → Softwareupdate. Die automatisierten Tests decken nicht jede Kombination aus Hardware, Fernseher, Controller und Anbieter ab.\n"
           if tag == "v0.12.51" else "")
        + ("\n\n**ZOCKO OS 0.12.49 · Neue Cloud-Spiele, Cover und Startmenü**\n\n"
           "- **Start** · Direkter Zugriff auf die Bibliothek, Favoriten und die letzten Spiele.\n"
           "- **Cloud → Neuheiten** · RT wechselt von den Spielen zu neuen Xbox-Spielseiten, Lunas Monatsauswahl und Meldungen der Dienste. Y öffnet die Suche. Region und Abo prüft der jeweilige Anbieter.\n"
           "- **Aktualisierung** · Alle sechs Stunden bei geöffneter Cloud-Seite, abschaltbar. Bei einem Ausfall bleibt der letzte Stand erhalten. Der Boosteroid-Blog war im Live-Test nicht erreichbar.\n"
           "- **Cover** · Produktbilder für Xbox und Luna, zusätzliche Steam-Bilder auf Wunsch und lokale Illustrationen für fehlende Cover.\n"
           "- **PC und Pi 5** · Über System → Konsole → Softwareupdate im Beta-Kanal. Eine Neuinstallation ist nicht erforderlich.\n"
           if tag == "v0.12.49" else "")
        + ("\n\n**ZOCKO OS 0.12.48 · PC-Grafik, Kühlung und Leerlauf**\n\n"
           "- **System → Konsole → Grafikeinstellungen → 3D-Test → Spielelast** · Drei Szenen in 30 Sekunden, intern bis 4K. FPS-Verlauf, Bildzeiten, 1 % Low, CPU und RAM. Die Ausgabe bleibt unverändert. Ab 75 °C CPU-Temperatur stoppt der Test.\n"
           "- **FPS im Spiel** · Optionale Live-Anzeige für lokale Starts von Kipu & Taro, ASCHORBIT und KARDYRON mit kompatiblen Mesa-OpenGL-Treibern. Der 3D-Test allein kann die Bildrate eines Spiels nicht vorhersagen.\n"
           "- **System → Konsole → Spiele-Boost → CPU-Lüfter** · Zeigt CPU-Temperatur und eine verfügbare Lüfterdrehzahl. Die Zusatzkühlung lässt sich unabhängig vom CPU-Boost aktivieren.\n"
           "- **Kompatible PCs** · Bei passender ACPI-Steuerung kann ZOCKO ab 60 °C eine Zwischenstufe und ab 70 °C die höchste Stufe anfordern. Die Automatik kann die Anforderung ändern. Ohne sichere Zuordnung bleibt sie allein zuständig.\n"
           "- **Leerlauf** · Weniger Abfragen ohne verbundenes Pad. Mit Controller bleibt die schnelle Eingabe aktiv.\n"
           "- **Teststand** · Sensoren, Lüfter und Controller wurden simuliert. Die Unterstützung hängt vom Board und der Firmware ab.\n"
           if tag == "v0.12.48" else "")
        + ("\n\n**ZOCKO OS 0.12.47 · HDMI, Controller und Gerätetreiber**\n\n"
           "- **PC und Pi 5** · Aktualisiere unter **System → Konsole → Softwareupdate → Beta**. Bestehende Installationen brauchen keine neue ISO.\n"
           "- **Bluetooth** · Bereits gekoppelte und freigegebene Pads normal einschalten. ZOCKO wartet beim Start kurz auf den Funkadapter und gibt einem gerade verlorenen Spieler Vorrang vor schlafenden Pads.\n"
           "- **Spielerplätze** · Ein einzelnes Pad bedient das Menü und behält seinen gewählten Platz für den Mehrspielermodus. Der Browser prüft die Belegung nach einem Gerätewechsel erneut.\n"
           "- **HDMI am PC** · Bei internen Soundkarten mit aktivem Analogprofil kann ZOCKO den digitalen Ausgang aktivieren. Fernseher vor dem PC einschalten und unter **System → Geräte → Tonausgabe** HDMI wählen und den Testton prüfen.\n"
           "- **Start und Steuerung** · Bei einem einzelnen passenden HDMI-Fernseher bevorzugt das PC-Menü 1080p mit 60 Hz. Früheres Standbild und schnellere Wiederholung bei gehaltenen Richtungstasten am PC. Bei niedriger Bildrate prüft das aktive Konsolenmenü Tastendrücke auch zwischen zwei Bildern.\n"
           "- **Geräte** · Zusätzliche Firmware für Bluetooth, WLAN und LAN. Der PC erhält außerdem Firmware für ältere Radeon-Grafik und Cirrus-Audio sowie frühe Unterstützung für Realtek-Kartenleser.\n"
           "- **Xbox Cloud** · Die Zeigersteuerung erkennt auch nachträglich eingeblendete Cookie-Fenster. Du triffst die Auswahl selbst.\n"
           "- **Teststand** · Die Wiederverbindung wurde mit simulierten Controllern geprüft. Die Unterstützung einzelner Adapter und Controller hängt vom Modell ab.\n"
           if tag == "v0.12.47" else "")
        + ("\n\n**ZOCKO OS 0.12.46 · PC-Grafik, Controller und HDMI**\n\n"
           "- **AK1 und PC** · Öffne **System → Softwareupdate** und wähle den Beta-Kanal. Für ein bereits installiertes ZOCKO OS ist keine Neuinstallation nötig.\n"
           "- **Grafikeinstellungen** · Teste unter **System → Konsole** eine 3D-Szene in 1080p oder 720p. Prüfe den Renderer, teste unterstützte HDMI-Modi und wähle Spielprofile.\n"
           "- **Treiber und Ton** · Der PC erhält Intel-SOF-Audiofirmware, weitere WLAN-Firmware und frühe Unterstützung für Intel VMD und ACPI-Speicherkarten. Der Startton wartet auf den gespeicherten Ausgang.\n"
           "- **Bluetooth** · Bereits gekoppelte und freigegebene Gamepads normal einschalten. ZOCKO beginnt die Verbindung früher und versucht nach kurzen Abbrüchen, den Spielerplatz wiederherzustellen.\n"
           "- **Kipu & Taro** · Für Version 1.7.0 auf PCs ohne AVX verwendet ZOCKO eine kompatible Zeichenbibliothek. Das installierte Spiel bleibt erhalten.\n"
           "- **Xbox Cloud** · Bei erkannten Cookiebannern wählst du mit dem linken Stick und A oder Kreuz selbst aus. Bei der Microsoft-Codeeingabe übernimmt die Bildschirmtastatur das Gamepad. Menü und Cloud-Suche vermeiden unnötige Berechnungen.\n"
           "- Getestet mit virtuellen Geräten und Softwaregrafik. Bitte prüfe Startton, Controller und Spiele auf deiner Hardware.\n"
           if tag == "v0.12.46" else "")
        + ("\n\n**ZOCKO OS 0.12.45 · Controller und Spiele-Boost**\n\n"
           "- **Bluetooth** · Bereits gekoppelte und freigegebene Pads normal einschalten. ZOCKO wartet auch auf einen verspäteten Systembus und reagiert auf kurze Verbindungsabbrüche.\n"
           "- **Spielerplätze** · Nach dem Wiederverbinden verwirft ZOCKO veraltete Eingaben. Bei unveränderten Geräten brauchen Emulatoren mit virtuellen Spieleranschlüssen weniger vollständige Gerätesuchen.\n"
           "- **Intel und AMD** · Wähle **System → Konsole → Spiele-Boost → Boost einschalten**. Bei unterstütztem CPU-Treiber und Temperatursensor verwendet ZOCKO im Spiel das Leistungsprofil innerhalb der bestehenden Taktgrenzen. Ab 75 °C pausiert der Boost.\n"
           "- **Pi 5** · ZOCKO prüft den Spielstart nach einem Profilwechsel genauer. Bei fehlenden Messwerten pausiert der Spiele-Boost. Die Bildrate hängt vom Spiel und vom Gerät ab.\n"
           "- **AK1** · Bereits installiertes ZOCKO OS über **System → Softwareupdate** aktualisieren. Die [Boot-ISO](https://nexowatt.github.io/ZOCKO/#ak1) ist nur für die Neuinstallation und löscht die ausgewählte interne Platte.\n"
           if tag == "v0.12.45" else "")
        + ("\n\n**ZOCKO OS 0.12.44 · ASCHORBIT-Messungen auf dem Spielestick**\n\n"
           "- **Einschalten** · Beende offene Spiele. Verbinde den Spielestick unter **System → Konsole → Speicherplatz → USB-Spielespeicher**. Wähle **ASCHORBIT-Messungen → Für diese Sitzung einschalten**.\n"
           "- **Messen** · In ASCHORBIT – Gratis ab 0.3.15 unter **Einstellungen** den **Gerätevergleich** oder **Boss-Stresstest** starten. ZOCKO kopiert vorhandene Berichte und speichert neue Messungen automatisch im passenden Unterordner von `ZOCKO-MESSUNGEN/ASCHORBIT`.\n"
           "- **Mitnehmen** · Beende das Spiel, prüfe den Kopierstatus und wähle **Sicher auswerfen**. Die Originalberichte und Spielstände bleiben lokal. Die Spiele sind separat erhältlich.\n"
           if tag == "v0.12.44" else "")
        + ("\n\n**ZOCKO OS 0.12.43 · Mehr Platz für Systemupdates auf dem PC**\n\n"
           "- **Neuinstallation auf PC und AK1** · Für Startdateien, System A und System B sind jeweils 5 GiB reserviert. Das PC-Abbild belegt entpackt 17 GiB. Für den direkten Start von USB empfehlen wir einen leeren Stick ab 32 GB. Das Schreiben des Abbilds löscht das gewählte Laufwerk.\n"
           "- **Spiele und Daten** · Die vierte Partition nimmt ROMs, installierte Spiele und Spielstände auf. Nach dem direkten Schreiben des Abbilds gibst du den restlichen Platz über **System → Konsole → Speicherplatz → Speicher erweitern** frei.\n"
           "- **Updates** · System A startet zuerst. Das nächste Update nutzt System B. Bestehende PC-Installationen behalten beim Update ihre Aufteilung. Die Aufteilung auf dem Pi 5 bleibt unverändert.\n"
           "- **Spiele** · ZOCKO Game Engine 1.1 wählt auf dem PC die Grafikeinstellungen für Intel und AMD automatisch. Die signierten Spieldaten werden separat installiert.\n"
           if tag == "v0.12.43" else "")
        + ("\n\n**ZOCKO OS 0.12.42 · ZOCKO Game Engine 1.1**\n\n"
           "- **PC und Pi 5** · Die gemeinsame Laufzeit steht jetzt auch im x86-64-System für PCs mit Intel- und AMD-Grafik bereit. Das 3D-Startlogo ist auf beiden Plattformen enthalten.\n"
           "- **Spiele installieren** · Zuerst das OS aktualisieren und neu starten. Die separat erhältlichen signierten Spiele im USB-Spielespeicher installieren. Für den PC die x86-64-Pakete und für den Pi die ARM64-Pakete verwenden.\n"
           "- **Automatik** · In den neuen PC-Versionen von ASCHORBIT und KARDYRON mit Auto bzw. Ausgewogen starten. Auf der Intel HD Graphics 500 beginnt die 3D-Szene bei 1080p-Ausgabe mit 720p intern. Details und Auflösung folgen der Last. Die 60 FPS müssen am Gerät gemessen werden.\n"
           if tag == "v0.12.42" else "")
        + ("\n\n**ZOCKO OS 0.12.41 · Bluetooth und Spielbetrieb am Pi 5**\n\n"
           "- **Bluetooth** · ZOCKO versucht bei später eingeschalteten Pads früher eine neue Verbindung. Das Schließen des Menüs stoppt die Automatik nicht. Unter **Controller & Bluetooth** siehst du den Status. [Hinweise](https://github.com/NexoWatt/ZOCKO/blob/v0.12.41/os/README.md#controller-und-bluetooth)\n"
           "- **Spiele-Boost** · Unter **System → Konsole → Spiele-Boost → Dynamisch** einmal aktivieren. Linux regelt die CPU im laufenden Spiel. V3D bleibt treibergeregelt. Das Profil pausiert den Neustart „Ab erstem Spiel“. Einen bereits aktiven Festtakt zuerst mit Neustart auf Werkstakt zurückstellen.\n"
           "- **Grafik** · ZGE 0.4.3 ist Standard für kompatible Pi-Spiele ohne gespeicherte Treiberwahl. Bisherige Einstellungen und der sichere Rückfall auf den Werkstreiber bleiben erhalten.\n"
           "- **Beenden** · Nach Home und bestätigtem Beenden prüft ZOCKO auch verbliebene Spiel- oder Cloud-Prozesse. Geprüfte temporäre Sitzungscaches werden nach Prozessende aufgeräumt. Downloads und andere Browserprofile bleiben geschützt.\n"
           "- **Startlogo** · Das gelbe Z dreht sich in 3D ins Bild. Die Animation unterstützt bis zu Full HD.\n"
           "- **Beta-Test** · Hardwaretest am Pi 5 steht aus. [Bedienung und Grenzen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.41/os/README.md#leistung-und-messwerte)\n"
           if tag == "v0.12.41" else "")
        + ("\n\n**ZOCKO OS 0.12.40 · Gemeinsame Game Engine auf dem Pi 5**\n\n"
           "- **ZOCKO Game Engine 1.0** · Angepasste Ausgaben von ASCHORBIT und KARDYRON teilen sich die Godot-Laufzeit und eine automatische Regelung der Grafikdetails. Ältere Spielpakete behalten ihren bisherigen Startweg.\n"
           "- **Installation** · Erst das System aktualisieren und neu starten, danach die separat erhältlichen signierten Spieldaten über USB-Spielespeicher einspielen. Die Spiele sind im Systemupdate nicht enthalten.\n"
           "- **Grafiktest** · Für 1920 × 1080 in ASCHORBIT „Pi 5 · 1080p“ wählen. In KARDYRON setzt „Qualität“ eine gültige Profilfreigabe voraus. 60 FPS sind ein Testziel, die Leistung hängt von der Szene ab.\n"
           if tag == "v0.12.40" else "")
        + ("\n\n**ZOCKO OS 0.12.39 · Xbox Cloud und Spielstart**\n\n"
           "- **Anmeldung** · Die Xbox-Webseite soll beim Tippen auf der Bildschirmtastatur keine zweite Eingabe erhalten. Im erkannten Google-E-Mail-Feld schließt **Start** die Tastatur. Wähle danach mit dem linken Stick und **A** den Knopf **Weiter**. **B** hilft bei Xbox-Hinweisen und separaten Anmeldefenstern.\n"
           "- **Sitzung beenden** · Drücke **Home, PS oder Guide**. Wähle **Spiel beenden** oder **Verbindung beenden** und bestätige. Verbliebene Zusatzfenster lassen sich einzeln schließen. Die Sitzung beim Cloud-Anbieter kann weiterlaufen. [Bedienung und Grenzen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.39/os/README.md#weiterspielen)\n"
           "- **Vollbild** · Das ZOCKO-Startbild verdeckt kurzzeitige Fenster beim Start von Kipu & Taro, ASCHORBIT und KARDYRON. KARDYRON ist in die Erkennung für das optionale Leistungsprofil aufgenommen.\n"
           "- **Beta-Test** · Anmeldung und Fensterwechsel wurden mit lokalen Tests geprüft. Der Test mit einem echten Konto und Controller am Pi 5 steht aus. Die Änderungen an Bluetooth und Startlogo aus 0.12.38 sind enthalten.\n"
           if tag == "v0.12.39" else "")
        + ("\n\n**ZOCKO OS 0.12.38 · Controller und Startlogo**\n\n"
           "- **Bluetooth** · ZOCKO erkennt weitere vorübergehende Kopplungen und wartet auf verspätete Bestätigungen. Bei einer hängenden Verbindung eines PS4-kompatiblen Pads wähle unter **System → Geräte → Controller & Bluetooth** dein Pad und **Jetzt koppeln**.\n"
           "- **Koop** · Schutz vor unnötigen Verbindungsversuchen bei bereits aktiven Controllern. Die Nintendo-Pro-Steuerung erhält gehaltene Eingaben nach einem Pufferüberlauf. Das separate PS4-Touchpad löst bei erkannten Bluetooth-Modellen keine Mausklicks mehr aus.\n"
           "- **Spielerplätze** · Bei gleichzeitig bewegten linken Sticks zeigt das Menü für jedes eindeutig zugeordnete Pad **Aktiv** an. Bei gleichen Controllern berücksichtigt das Menü die Reihenfolge der Linux-Joysticks. Prüfe **Kopplung gespeichert**, den Spielerplatz und das Steuerkreuz auch nach einem Neustart. Der Test mit echten ACEGAMER- und GGiking-Pads am Pi 5 steht noch aus. [Controller einrichten](https://github.com/NexoWatt/ZOCKO/blob/v0.12.38/os/README.md#controller-und-bluetooth)\n"
           "- **Startlogo** · Animation und Standbild bis Full HD (1920 × 1080). Der HDMI-Modus und die Toneinstellung bleiben erhalten.\n"
           if tag == "v0.12.38" else "")
        + ("\n\n**ZOCKO OS 0.12.37 · Bluetooth-Controller**\n\n"
           "- **Koppeln** · ZOCKO erlaubt dem Funkadapter während des von dir gestarteten Kopplungsvorgangs, die Verbindung dauerhaft zu speichern. Danach schaltet ZOCKO die Freigabe automatisch aus. Die Bluetooth-Sichtbarkeit bleibt ausgeschaltet.\n"
           "- **Erneut versuchen** · Bei fehlender oder vorübergehender Kopplung den Kopplungsmodus am Pad starten, unter **System → Geräte → Controller & Bluetooth** das Pad auswählen und **Jetzt koppeln** wählen. Das Menü zeigt den laufenden Versuch und meldet Fehler.\n"
           "- **Prüfen** · Achte auf **Kopplung gespeichert** und den Spielerplatz. Schalte das Pad aus und wieder ein und teste das Steuerkreuz. Der Praxistest mit dem ACEGAMER-Pad am Pi 5 steht noch aus. [Controller einrichten und Eingabe prüfen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.37/os/README.md#controller-und-bluetooth)\n"
           if tag == "v0.12.37" else "")
        + ("\n\n**ZOCKO 0.12.36 · ZOCKO Graphics Engine 0.4.3**\n\n"
           "- **Bluetooth** · Bei „Kopplung fehlt“ unter **System → Controller & Bluetooth → Spielerplätze** das Pad auswählen und **Jetzt koppeln** drücken. Das geht auch nach dem Ende der Suche. Für gespeicherte Pads prüft ZOCKO beim Einschalten die Eingabe und vergibt freie Plätze automatisch. USB hat Vorrang. Bleibt ein PS4-kompatibles Pad ohne Eingabe, gibt es zusätzliche Diagnose und je nach Zustand **Pad neu verbinden**.\n"
           "- **Wechsel aus 0.12.35** · Bei aktivem Boost zuerst **System → Softwareupdate → Mit Werkstakt neu starten** wählen. Anschließend **Beta → Jetzt prüfen**. Ab 0.12.36 lassen sich Online- und USB-Updates im bestätigten Dauerboost oder Festtakt vorbereiten. Nach deiner Freigabe wechselt ZOCKO zur Installation selbst zum Werkstakt, prüft das Paket erneut und startet zum Test. Das Profil bleibt gespeichert.\n"
           "- **Grafik am Pi 5** · Kipu & Taro behält 1080p. Die Starter für KARDYRON und ASCHORBIT fordern ebenfalls 1920 × 1080 an. ZGE verkürzt bei anhaltender Last die EGL-Wartefristen. Auf Controller 1 **L3 + R3** eine Sekunde halten und loslassen. Die Anzeige nennt bei unterstützter EGL-Ausgabe auch den längsten Bildabstand im Messfenster.\n"
           "- Bildrate und interne Auflösung hängen vom Spiel ab. Die Prüfung mit echten Bluetooth-Pads und einem Pi 5 steht noch aus. [Controller und Updates](https://github.com/NexoWatt/ZOCKO/blob/v0.12.36/os/README.md) · [Grafiktest](https://github.com/NexoWatt/ZOCKO/blob/v0.12.36/os/zge/3D-Test.md)\n"
           if tag == "v0.12.36" else "")
        + ("\n\n**ZOCKO 0.12.35 · ZOCKO Graphics Engine 0.4.2**\n\n"
           "- Bei erkannten PS4-kompatiblen Bluetooth-Pads prüft ZOCKO direkt nach dem Verbinden die Spieleingabe. Bleibt die Eingabe aus, den betroffenen Platz unter **System → Controller & Bluetooth → Spielerplätze** wählen und **Eingabe verbinden** drücken. USB hat weiterhin Vorrang.\n"
           "- Bei KARDYRON ab 1.0.1 sind die Bildprofile **Ausgewogen** und **Performance** frei. **Qualität** wird beim Spielstart mit Premium oder aktivem Entwicklertest verfügbar. Das Spiel ist separat erhältlich.\n"
           "- ZOCKO erkennt das separate USB-Paket ASCHORBIT – Gratis 0.3.8. Für dieses Spiel bevorzugt die Treiberautomatik die Ergebnisse des optionalen 720p-Tests.\n"
           "- Auf dem Pi 5 startet Kipu & Taro mit 1080p. Die EGL-Ausgabe spart Warteaufrufe und Speicher. Im Spiel L3 + R3 eine Sekunde drücken und loslassen, um den Treiber und verfügbare Messwerte anzuzeigen.\n"
           "- Neu unter **System → Konsole → Videotreiber → 3D-Test → Lasttest** ist der optionale Kombitest mit CPU und GPU in 1080p. Er zeigt auch V3D-Renderlast und Lüfterdrehzahl, sofern messbar. Die Zink-Prüfung kennt zusätzliche EGL-Startwege.\n"
           "- **Festtakt** ist standardmäßig aus. Nur mit Datensicherung, aktiver Kühlung und stabiler Versorgung testen. Die Einstellung fordert 2.800 MHz CPU und 1.050 MHz V3D an. Bei unbestätigten Taktgrenzen wechselt ZOCKO zum Werkstakt. Übertakten kann zu Abstürzen und Datenverlust führen.\n"
           "- Für Updates bei aktivem Boost unter **System → Softwareupdate** zuerst **Mit Werkstakt neu starten** wählen. Dann **Beta → Jetzt prüfen**. Bei einer Rückkehr zu einer älteren Beta ohne Festtakt bleibt der Boost pausiert.\n"
           "- [Testanleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.35/os/zge/3D-Test.md) · [Spiele per USB](https://github.com/NexoWatt/ZOCKO/blob/v0.12.35/os/README.md#testspiele-per-usb-installieren-und-aktualisieren)\n"
           if tag == "v0.12.35" else "")
        + ("\n\n**ZOCKO 0.12.34 · ZOCKO Graphics Engine 0.4.1**\n\n"
           "- Pi 5 · Kipu & Taro, ASCHORBIT und KARDYRON können bei aktiver ZGE die neue EGL-Bildausgabe nutzen. ZGE setzt bei freier GPU seltener Synchronisationsmarken und begrenzt wiederholte Wartezeiten. Die Treiberprüfung benötigt weniger Arbeitsspeicher.\n"
           "- Unter **System → Konsole → Videotreiber** ZGE manuell wählen. Im Spiel auf Controller 1 **L3 + R3** eine Sekunde halten und loslassen. Bei bestätigter EGL-Ausgabe zeigt das Fenster FPS und **Bildabstand P95**. Ein Strich steht für einen fehlenden Messwert.\n"
           "- ASCHORBIT 0.3.4 als entpackte `.zgame` installieren. Das private KARDYRON-Paket bleibt im ZIP. Beide Spiele werden separat verteilt und brauchen für den Test den Entwicklertest.\n"
           "- Bei aktivem Spieltakt zuerst **System → Softwareupdate → Mit Werkstakt neu starten** wählen. Die Boost-Einstellung bleibt erhalten. Anschließend unter **System → Softwareupdate → Beta → Jetzt prüfen** aktualisieren.\n"
           "- [Praxistest und Messwerte](https://github.com/NexoWatt/ZOCKO/blob/v0.12.34/os/zge/egl/README.md) · [Spielpakete installieren](https://github.com/NexoWatt/ZOCKO/blob/v0.12.34/os/README.md#testspiele-per-usb-installieren-und-aktualisieren)\n"
           if tag == "v0.12.34" else "")
        + ("\n\n**ZOCKO 0.12.33 · ZOCKO Graphics Engine 0.4.0**\n\n"
           "- Pi 5 · Unter **System → Konsole → Videotreiber** ZGE wählen. Im Spiel auf Controller 1 **L3 + R3** eine Sekunde drücken und loslassen. Die Anzeige zeigt den erkannten Treiber und verfügbare Leistungswerte. Bei erkannten Grafikfehlern greift der Werkstreiber beim nächsten Spielstart.\n"
           "- Kipu & Taro und passende LÖVE-Spiele erhalten eine eigene EGL-Bildausgabe. Für private KARDYRON-Testfassungen auf dem Pi 5 gibt es einen geprüften USB-Import. Die Spielarchive bleiben privat.\n"
           "- Bei aktivem Spieltakt zuerst **System → Softwareupdate → Mit Werkstakt neu starten** wählen. Die Boost-Einstellung bleibt erhalten. Anschließend unter **System → Softwareupdate → Beta → Jetzt prüfen** aktualisieren.\n"
           "- [Testanleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.33/os/README.md#grafik-und-takt-am-raspberry-pi-5) · [Wechsel von 0.12.22 oder 0.12.23](https://github.com/NexoWatt/ZOCKO/blob/v0.12.33/os/android/README.md)\n"
           if tag == "v0.12.33" else "")
        + ("\n\n**ZOCKO 0.12.32 · Suche, Pi-Startdiagnose und Grafiktests**\n\n"
           "- Auf der vorhandenen Karte **System → Softwareupdate → Beta → Jetzt prüfen** wählen. Aus einem laufenden Taktversuch vorher normal neu starten.\n"
           "- In Bibliothek, Retro, Game Center, Store und Cloud die Suchzeile antippen oder mit Y öffnen. Start oder Suchen markiert den ersten Treffer in der aktuellen Rubrik. B verwirft den Text.\n"
           "- Pi 5 · Für die Treiberautomatik genügt der 1080p-Kurztest. 720p und Lasttest sind optional. Die Anzeige nennt Runde, Treiber und bei einem Sicherheitsstopp den Grund. Die Bildzeit wird als „kürzer“ oder „länger“ als beim Werkstreiber angezeigt.\n"
           "- 1080p und 720p starten direkt. Der separate Spieltakt-Test aus dem Werkstakt zeigt das Ergebnis nach der Rückkehr erneut.\n"
           "- Pi 5 · Unter Übertaktung gilt der optionale Dauerboost auch im Menü. Keine Taktfrage und kein Neustart nach Spielende. Beim Einschalten nach sauberer Abschaltung folgt ein zusätzlicher Startschritt. Für Updates mit Werkstakt neu starten. Die Wahl bleibt gespeichert. Nur mit aktiver Kühlung, stabiler Stromversorgung und Sicherung testen. Abstürze und Datenverlust sind möglich.\n"
           "- System → Konsole → Grafik & Leistung zeigt den aktuellen Pi-Start und den letzten erfassten Systemlauf. Frühe Fehlstarts vor ZOCKO bleiben unsichtbar.\n"
           "- Signierte USB-Entwicklungsfassungen bleiben für diese Beta ohne Testpass spielbar. Premium-Vollversionen benötigen weiterhin eine Freischaltung.\n"
           "- [Testanleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.32/os/README.md#grafik-und-takt-am-raspberry-pi-5) · [Wechsel von 0.12.22 oder 0.12.23](https://github.com/NexoWatt/ZOCKO/blob/v0.12.32/os/android/README.md)\n"
           if tag == "v0.12.32" else "")
        + ("\n\n**ZOCKO 0.12.31 · USB-Spielespeicher und kostenlose Testfassungen**\n\n"
           "- Über **System → Softwareupdate → Beta → Jetzt prüfen** auf der vorhandenen Karte aktualisieren. Aus einem laufenden Taktversuch vorher normal neu starten.\n"
           "- **Retro → Spiel hinzufügen → USB-Spielespeicher** sucht schreibgeschützt nach einer geeigneten Partition mit ROMs. Zusätzliche Partitionen ohne Spieleordner können bleiben.\n"
           "- Signierte Entwicklungsfassungen lassen sich in dieser Beta ohne Testpass installieren, aktualisieren und offline starten. Spiele werden separat verteilt. Premium-Vollversionen bleiben geschützt.\n"
           "- **Cloud durchsuchen** · Drücke Y oder vom ersten Spiel aus ↑ und A. Die Bildschirmtastatur lässt sich per Steuerkreuz bedienen. A bestätigt ein Zeichen, X löscht, Y setzt ein Leerzeichen, Start übernimmt die Suche. B verwirft die Eingabe.\n"
           "- Das Premium-Menü unterscheidet einen fehlenden Stick, eine fehlende Datei und eine unpassende Signatur. [USB-Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.31/os/README.md#testspiele-per-usb-installieren-und-aktualisieren) · [Grafik und Spieltakt](https://github.com/NexoWatt/ZOCKO/blob/v0.12.31/os/README.md#grafik-und-takt-am-raspberry-pi-5) · [Wechsel von 0.12.22 oder 0.12.23](https://github.com/NexoWatt/ZOCKO/blob/v0.12.31/os/android/README.md)\n"
           if tag == "v0.12.31" else "")
        + ("\n\n**ZOCKO 0.12.30 · ZOCKO Graphics Engine 0.3.0 für Raspberry Pi 5**\n\n"
           "- **Update** · Aus einem aktiven Taktversuch einmal normal neu starten. Dann System → Softwareupdate → Beta → Jetzt prüfen. Nach dem Update-Teststart vor der ersten Übertaktung nochmals normal starten.\n"
           "- **System → Konsole → Videotreiber** · Drei Runden mit wechselnder Reihenfolge, Render-FPS, P95-Vergleich, Taktmessung über den Systemdienst und ein optionaler Lasttest. Zink-Start und OpenGL-Pufferverwaltung überarbeitet.\n"
           "- **Automatisch pro Spiel** nutzt die lokalen Messungen. Bei unklarem Vorteil bleibt der Werkstreiber aktiv.\n"
           "- **Übertaktung** ist zunächst aus. Auf Wunsch für einen bestätigten lokalen Spielstart mit 2.800 MHz CPU und 1.050 MHz V3D neu starten. Nach Spielende erfolgt der Neustart zum Werkstakt. Nur mit Sicherung, aktiver Kühlung und stabiler Stromversorgung testen. Abstürze und Datenverlust sind möglich.\n"
           "- [Testanleitung und Grenzen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.30/os/README.md#grafik-und-takt-am-raspberry-pi-5) · [Hinweise zum Wechsel von 0.12.22 oder 0.12.23](https://github.com/NexoWatt/ZOCKO/blob/v0.12.30/os/android/README.md)\n"
           if tag == "v0.12.30" else "")
        + ("\n\n**ZOCKO 0.12.29 · Spiele per USB installieren und aktualisieren**\n\n"
           "- Auf einer vorhandenen Karte unter **System → Softwareupdate → Beta → Jetzt prüfen** aktualisieren.\n"
           "- Signierte `.zgame`-Pakete für Pi 5 oder PC in `ROMs/ZOCKO-Spiele/` ablegen. Unter **Retro → Spiel hinzufügen → USB-Spielespeicher** verbinden und die Installation oder das Update bestätigen.\n"
           "- Eigene Spielstände bleiben bei Updates erhalten. Neue Testspiele und persönliche Testpässe werden separat verteilt. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.29/os/README.md#testspiele-per-usb-installieren-und-aktualisieren)\n"
           "- Beim Wechsel von 0.12.22 oder 0.12.23 zuerst [Hinweise zu Android auf dem Pi](https://github.com/NexoWatt/ZOCKO/blob/v0.12.29/os/android/README.md) beachten.\n"
           if tag == "v0.12.29" else "")
        + ("\n\n**ZOCKO 0.12.28 · Grafiktests für Raspberry Pi 5**\n\n"
           "- **Update** · System → Softwareupdate → Beta → Jetzt prüfen. Nach Installation und Teststart für den Taktversuch einmal normal neu starten. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.28/os/README.md#grafik-und-takt-am-raspberry-pi-5)\n"
           "- **System → Konsole → Videotreiber** · Der Werkstreiber bleibt voreingestellt. ZOCKO Graphics Engine 0.2.0 lässt sich für unterstützte lokale Spiele einmal oder dauerhaft wählen. Bei Problemen Werkstreiber wählen und das Spiel neu starten.\n"
           "- **3D-Test** · Vergleiche die Bildzeiten mit OpenGL ES, Vulkan und Zink in 720p oder 1080p. Die Ergebnisse bleiben lokal auf dem Pi.\n"
           "- **System → Konsole → Übertaktung** · Optionaler Teststart mit 2800 MHz CPU und 1050 MHz V3D. Ausschalten und neu starten oder normal neu starten, um den Werkstakt wieder zu nutzen. Der Grafiktreiber kann auch ohne Übertaktung getestet werden.\n"
           "- **Risiko** · Übertakten kann zu Startfehlern, Abstürzen und Datenverlust führen. Nur mit Backup, aktiver Kühlung und geeigneter Stromversorgung testen. Die Stabilität und Bildraten müssen am echten Pi geprüft werden.\n"
           "- Beim Wechsel von 0.12.22 oder 0.12.23 zuerst [Hinweise zu Android auf dem Pi](https://github.com/NexoWatt/ZOCKO/blob/v0.12.28/os/android/README.md) beachten.\n"
           if tag == "v0.12.28" else "")
        + ("\n\n**ZOCKO 0.12.27 · Kipu & Taro 1.7.0**\n\n"
           "- **Vor dem Wechsel von 0.12.22 oder 0.12.23** · Falls du Android im Hintergrund auf dem Pi genutzt hast, sichere dort deine Spielstände und melde dich ab. [Hinweise zum Wechsel](https://github.com/NexoWatt/ZOCKO/blob/v0.12.27/os/android/README.md)\n"
           "- **Pi 5 aktualisieren** · Beende das Spiel. Wähle System → Softwareupdate → Beta → Jetzt prüfen → Installieren und danach Neustart zum Testen. Die bisherige Karte bleibt im Pi.\n"
           "- **Spiel aktualisieren** · Wähle nach dem Neustart Store → Kostenlose Spiele → Kipu & Taro → Aktualisieren. Der Pi enthält das Paket. Auf dem PC bestätigst du den Download. Die drei Speicherplätze bleiben erhalten. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.27/os/README.md#kipu-und-taro-installieren)\n"
           "- **64 Level** · Die Streckenlängen aus 1.6.0 bleiben erhalten. Gegner werden von Level zu Level schneller. Goldhelme werfen Nüsse, springende Perlen und explosive Beeren. Mit B kannst du Würfe zurückschicken und rotierende Hindernisse kurz anhalten.\n"
           "- **Acht Wächter und das Finale** · Jeder Kampf hat eine eigene Regel. Sammle beispielsweise zwei Zahnräder oder locke einen Eiszapfen auf die Kristallrune. Die Anzeige in der Arena gibt dir den passenden Tipp.\n"
           "- **Grafik** · Die Inseln haben mehr räumliche Tiefe, neue Pflanzen und weichere Schatten. Die Helme der Werfer verraten die Art des nächsten Wurfs.\n"
           "- Die Tests liefen auf dem PC und unter ARM64-Emulation. Der Praxistest am Pi 5 mit V3D und HDMI-Ton steht noch aus. Für Kipu & Taro gelten eigene Nutzungsbedingungen.\n"
           "- **OS-Quellen** · [Quellstand 0.12.27](https://github.com/NexoWatt/ZOCKO/tree/v0.12.27). Die LIESMICH.md im OS-Quellarchiv verweist noch auf 0.12.26. Im Archiv steht der richtige Link in ZOCKO/os/README.md.\n"
           if tag == "v0.12.27" else "")
        + ("\n\n**ZOCKO 0.12.26 · Kipu & Taro 1.6.0 und Speicherplatz**\n\n"
           "- **Vor dem Wechsel von 0.12.22 oder 0.12.23** · Falls du Android im Hintergrund auf dem Pi genutzt hast, sichere dort deine Spielstände und melde dich ab. [Hinweise zum Wechsel](https://github.com/NexoWatt/ZOCKO/blob/v0.12.26/os/android/README.md)\n"
           "- **Pi 5 aktualisieren** · Beende das Spiel. Wähle System → Softwareupdate → Beta → Jetzt prüfen → Installieren und danach Neustart zum Testen. Die bisherige Karte bleibt im Pi.\n"
           "- **Spiel aktualisieren** · Wähle nach dem Neustart Store → Kostenlose Spiele → Kipu & Taro → Aktualisieren. Der Pi enthält das Paket. Auf dem PC bestätigst du den Download. Die drei Speicherplätze bleiben erhalten. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.26/os/README.md#kipu-und-taro-installieren)\n"
           "- **Im Spiel** · Alle 64 Level sind länger. Neue Wege und 248 Kontrollpunkte sorgen für Abwechslung. Springe mit A ins Portal. Der Vorspann wird mit 30 Bildern pro Sekunde abgespielt. Die Tonausgabe verarbeitet jetzt vollständige Stereo-Frames.\n"
           "- **Titelbilder** · Jedes eigene Spiel im ZOCKO-Store hat ein eigenes Titelbild. Es erscheint auch offline in der Bibliothek, im Schnellstart und in der Spielansicht.\n"
           "- **System → Speicherplatz** zeigt den freien Platz beider beschreibbarer Partitionen. Du kannst einen unterbrochenen Update-Download nach Bestätigung löschen. Beide Systemversionen und die Spielstände bleiben erhalten.\n"
           "- Getestet auf dem PC und unter ARM64-Emulation. Der Praxistest mit HDMI-Ton und V3D am Pi 5 steht aus. Für Kipu & Taro gelten eigene Nutzungsbedingungen.\n\n"
           if tag == "v0.12.26" else "")
        + ("\n\n**ZOCKO 0.12.25 · Kipu & Taro – Die Windinseln**\n\n"
           "- **Vor dem Wechsel von 0.12.22 oder 0.12.23** · Falls du Android im Hintergrund auf dem Pi genutzt hast, sichere die Spielstände dort und melde dich ab. [Hinweise zum Wechsel](https://github.com/NexoWatt/ZOCKO/blob/v0.12.25/os/android/README.md)\n"
           "- **Pi 5 aktualisieren** · System → Softwareupdate → Beta → Jetzt prüfen → Installieren → Neustart zum Testen. Die bisherige SD-Karte bleibt im Pi. Das Update enthält das Spielpaket.\n"
           "- **Kostenlos spielen** · Store → Kostenlose Spiele → Kipu & Taro. Die Installation auf dem Pi klappt auch offline. Auf dem x86-64-PC lädt ZOCKO OS das Paket bei der Installation herunter. Es gelten die eigenen Nutzungsbedingungen des Spiels.\n"
           "- **Bibliothek → Lokal** · Starte das Spiel mit A und spiele allein oder zu zweit. Select → Deinstallieren behält die drei Spielstände. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.25/os/README.md#kipu-und-taro-installieren)\n"
           "- Getestet mit simulierten Eingaben und unter ARM64-Emulation. Der Test mit zwei Controllern am Pi 5 steht aus."
           if tag == "v0.12.25" else "")
        + ("\n\n**ZOCKO 0.12.24 · Xbox-Anmeldung und Spielebibliothek**\n\n"
           "- **Vor dem Update auf dem Pi 5** · Die Android-Umgebung im Hintergrund entfällt. Sichere dort benötigte Spielstände und melde dich ab. Das Update belässt die Daten auf der Karte. [Hinweise zum Wechsel](https://github.com/NexoWatt/ZOCKO/blob/v0.12.24/os/android/README.md)\n"
           "- **Xbox Cloud** · Bei der Google- oder Microsoft-Kontoauswahl übernimmt die Websteuerung. L1 / R1 wechselt den Eintrag. A / Kreuz bestätigt. [Controller-Hilfe](https://github.com/NexoWatt/ZOCKO/blob/v0.12.24/os/README.md#zocko-web). Getestet mit lokalen Formularen in Chromium. Ein echter Login auf dem Pi steht aus.\n"
           "- **Bibliothek** · Google Play, Nintendo eShop und die Switch-Begleit-App entfallen. Emulatoren, Controller, Spielstände, ZOCKO für Android und die Linux-Fassung von OpenTTD bleiben erhalten.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen**"
           if tag == "v0.12.24" else "")
        + ("\n\n**ZOCKO 0.12.23 · Xbox Cloud mit Controller anmelden**\n\n"
           "- **E-Mail und Passwort** · Die Tastatur reagiert auf verzögert eingeblendete Microsoft-Felder. Halte eine Richtung zum Weitergehen. A / Kreuz wählt ein Zeichen. X / Quadrat löscht. Start / Options bestätigt.\n"
           "- **Schnelltasten** · L2 / LT schreibt @ und R2 / RT wechselt zu Sonderzeichen auf unterstützten Controllern. R3 verschiebt die Tastatur, wenn sie das Feld verdeckt. [Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.23/os/README.md#zocko-web)\n"
           "- **Pi 5** · [Android im Hintergrund](https://github.com/NexoWatt/ZOCKO/blob/v0.12.23/os/android/README.md) und die PlayStation-Kopplung bleiben enthalten. Die Google-Zertifizierung fehlt. Tests mit simulierten Anmeldeformularen, noch kein echter Login am Pi.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen**"
           if tag == "v0.12.23" else "")
        + ("\n\n**ZOCKO 0.12.22 · Android im Hintergrund auf dem Pi 5**\n\n"
           "- **Apps → Google Play → Android auf dem Pi 5** richtet Waydroid auf Wunsch ein. Download rund 1,47 GB, mindestens 8 GiB freier Speicher. Kein Neustart oder zusätzliches USB-Laufwerk nötig.\n"
           "- **Android starten → Android öffnen** führt zur Ersteinrichtung. Bei erkanntem Play Store kannst du weitere Spiele direkt dort suchen. Über **Installierte Apps** lassen sich auch Spiele außerhalb des ZOCKO-Katalogs aufrufen.\n"
           "- **Experimentell** · Der Pi ist nicht Play-Protect-zertifiziert. Google-Anmeldung, Spiele, Grafik und Controller sind auf echter Pi-Hardware noch zu prüfen. Halte Maus und Tastatur bereit. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.22/os/android/README.md)\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen**"
           if tag == "v0.12.22" else "")
        + ("\n\n**ZOCKO 0.12.21 · PlayStation Remote Play und lokale Installation**\n\n"
           "- **Remote → PlayStation → PS5 koppeln** sucht deine eingeschaltete Konsole im Heimnetz. Gib den öffentlichen PSN-Namen und die achtstellige PIN in ZOCKO ein. A/Kreuz öffnet die Bildschirmtastatur. Auch eine USB-Tastatur und PS4 werden unterstützt.\n"
           "- **Jetzt koppeln** fragt die Konto-ID bei FlipScreen mit deinem PSN-Namen ab. Die PIN bleibt im Heimnetz. Bei einem privaten Profil oder blockierter Suche wähle **Manuelle Konto-ID**. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.21/os/README.md#playstation-mit-psn-namen-und-pin-koppeln)\n"
           "- **Apps → Google Play → OpenTTD → Auf ZOCKO installieren** öffnet die Linux-Installation auf Pi 5 und PC. Auf der Google-Play-Produktseite führt **ZOCKO · Linux-Version** zum selben Ziel. Google Play selbst installiert auf dem ausgewählten Android-Gerät.\n"
           "- **Android** zeigt nach Freigabe erkannte Spiele im Katalog an. Unter **Gerät bei Google Play** findest du die Geräteverwaltung.\n"
           "- **Teststand** · Die Konsolenantworten wurden simuliert. Namenssuche, Kopplung und Streaming an einer echten PS5 sowie die Bedienung auf Pi 5 und Android TV sind noch zu prüfen.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen**"
           if tag == "v0.12.21" else "")
        + ("\n\n**ZOCKO OS 0.12.20 · Premium im Testbetrieb**\n\n"
           "- **Store → Premium** zeigt die Funktionen aus [Entwurf #43](https://github.com/NexoWatt/ZOCKO/pull/43), darunter Spielerprofile, Controller Pro, Grafik Pro, Spielstände, Family und Party-Stream. Die [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.20/commerce/README.md) nennt die unterstützten Spiele und Geräte.\n"
           "- **Entwicklercode → Test starten** aktiviert die Vorschau mit deinem privaten Testcode bis zum Beenden oder Neustart des Launchers. Die Beta enthält keine aktive Kasse. Es fließt kein Geld.\n"
           "- **Party-Stream** im Heimnetz mit Neonpass oder Orbit-Duell starten. Bis zu drei Gäste können ohne Premium mitspielen oder zuschauen. Bestätige jeden Gast einzeln. Für Fernverbindungen ist ein eigener Dienst nötig.\n"
           "- **Bluetooth** · Bei verbundenen klassischen Gamepads ohne Tastenreaktion fordert ZOCKO das fehlende Eingabeprofil automatisch an. Unterstützte Pro Controller erhalten die Spieler-LEDs zweimal bestätigt. Nur der erste einsatzbereite Controller steuert das Menü. USB hat Vorrang.\n"
           "- Apps, Konsolenauswahl und automatische Controller-Zuordnung bleiben erhalten. Premium ist Teil der OS-Abbilder für Pi 5 und PC. Party-Stream wurde mit vier Browsern getestet, die LED-Befehle mit simulierten Controllern am Linux-Treiber. Der Praxistest mit GGiking am Pi 5 steht aus.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen**"
           if tag == "v0.12.20" else "")
        + ("\n\n**ZOCKO 0.12.19 · Apps, Streaming und Konsolen**\n\n"
           "- **Apps → Google Play** öffnet unter Android den vorhandenen Play Store. Die Installation bestätigst du dort. **Apps → Installiert** zeigt nach Freigabe die lokalen Apps. Sortiere nach Name oder Kategorie und starte mit A.\n"
           "- **Apps → Streaming** verbindet YouTube, Netflix, Prime Video und Disney+. App-Verfügbarkeit, Wiedergabe und Bedienung beim Anbieter hängen vom Gerät ab.\n"
           "- **Pi 5 mit X11** nutzt die Webzugänge. Play im Web installiert auf kompatiblen Android-Geräten. Das Pi-Abbild enthält keine Android-Laufzeit. Der separate Android-USB-Start bleibt experimentell. Auf Linux-Desktops unterstützt ZOCKO bereits laufende Waydroid-Sitzungen.\n"
           "- **Retro → Konsolen** zeigt die Systeme beim Namen. Bestehende Spielprofile bleiben erhalten. Die Lizenzangaben stehen weiter unter System.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · Hardwaretests für Android TV, Pi 5 und geschützte Videos stehen aus."
           if tag == "v0.12.19" else "")
        + ("\n\n**ZOCKO OS 0.12.18 · Zweiten Controller im laufenden Spiel einschalten**\n\n"
           "- ZOCKO vergibt freie Plätze automatisch in der Reihenfolge der erkannten Eingabegeräte. **USB hat Vorrang.** Für zwei Funkcontroller auf Platz 1 und 2 ziehe weitere USB-Gamepads ab.\n"
           "- **System → Controller & Bluetooth → Spielerplätze** zeigt auch, wenn Bluetooth verbunden ist und die Spieleingabe noch fehlt. Bei erkannten Pro Controllern versucht ZOCKO, eine fehlgeschlagene Treiberanmeldung selbst zu beheben.\n"
           "- In den Standardprofilen von RetroArch, Dolphin und unterstützten Mednafen-Systemen kannst du Pads während des Spiels verbinden und wechseln. Wähle im Spiel selbst die menschlichen Spieler. Eigene Belegungen, Spezialgeräte und die Regeln des Spiels gelten weiterhin.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.18/os/README.md#gamepads-im-emulator). Getestet mit RetroArch und simulierten Geräten unter Linux. Der Praxistest mit zwei GGiking-Pads auf dem Pi 5 steht aus."
           if tag == "v0.12.18" else "")
        + ("\n\n**ZOCKO OS 0.12.17 · Pro Controller und automatische Spielerplätze**\n\n"
           "- Schalte gekoppelte Pro Controller nacheinander ein. ZOCKO verbindet bekannte Pads erneut und vergibt die Plätze 1 bis 4, sobald Linux ihre Spieleingaben bereitstellt.\n"
           "- **USB hat Vorrang.** Ein USB-Pad übernimmt Platz 1. Zwei Funkcontroller rücken auf 2 und 3 und nach dem Abziehen wieder auf 1 und 2. Bei unterstützten Pro Controllern zeigt die Zahl der leuchtenden Spieler-LEDs die Nummer an.\n"
           "- **System → Controller & Bluetooth → Spielerplätze** zeigt die Zuordnung. Mit **Automatisch zuordnen** hebst du manuelle Platzwechsel auf. Die Kopplung bleibt erhalten.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.17/os/README.md#spielerpl%C3%A4tze). Mit virtuellen Linux-Gamepads und simulierten Bluetooth-Geräten und LEDs getestet. Der Praxistest am Pi 5 mit GGiking steht aus."
           if tag == "v0.12.17" else "")
        + ("\n\n**ZOCKO OS 0.12.16 · Steam in ZOCKO und Controller in den Einstellungen**\n\n"
           "- **Start → Steam** zeigt deine installierten Spiele und bis zu zwei Direktstarts in ZOCKO. Hier findest du auch Einstellungen, Free-to-Play und die Suche per App-ID. Das Öffnen einer Shopseite startet keinen Download.\n"
           "- **Steam-Client öffnen** bleibt für Anmeldung, Lizenzen und Steam Input verfügbar. Auf dem Pi 5 fordert ZOCKO die TV-Oberfläche auch bei Shop- und Installationsanfragen an. Einzelne Startdialoge können weiterhin klein erscheinen.\n"
           "- **Controller** · In erkannten Steam-Desktopdialogen View + Menü oder Share + Options 1,2 Sekunden für die Maus halten und loslassen. View + Y oder Share + Dreieck 0,8 Sekunden öffnet die Tastatur. Home oder PS führt zu ZOCKO zurück.\n"
           "- **Einstellungen** · Beim Zurückgehen bleibt die Auswahl nach einer Aktualisierung erhalten. Ein einzelnes Gamepad kann das Menü auch bei abweichenden Gerätekennungen bedienen.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.16/os/README.md#steam-in-der-bibliothek). Getestet mit Chromium, simuliertem Steam und einer virtuellen X11-Sitzung. Der Praxistest auf dem Pi 5 mit echtem Steam-Client steht aus."
           if tag == "v0.12.16" else "")
        + ("\n\n**ZOCKO OS 0.12.15 · Remote Play mit Controller und größere Kopplungsfenster**\n\n"
           "- **PlayStation** · Unter **Remote → PlayStation → Konsole koppeln** bewegt der Stick den Zeiger. A/Kreuz klickt, Y/Dreieck öffnet die Konsole per Doppelklick, View/Share öffnet die Tastatur. L1/R1 wechselt das Feld. Gib für die PS5 die PSN-Konto-ID in Base64 und den achtstelligen Code der Konsole ein. Gib kein PSN-Passwort in Chiaki ein.\n"
           "- **Xbox Remote Play** · Bei erkannter Einrichtung bedienst du die Webseite mit dem Controller. Nach bestätigten Live-Bildern wechselt ZOCKO in den Spielmodus. Halte für den manuellen Wechsel View + Menü oder Share + Options 1,2 Sekunden.\n"
           "- **Gaming-PC** · Gib die Adresse und den Programmnamen über die Bildschirmtastatur ein. Bestätige die Moonlight-PIN am PC in Sunshine. **Home** führt zurück zu ZOCKO.\n"
           "- **4K** · Chiaki und Moonlight vergrößern die Kopplungsfenster auf einem 4K-Hauptbildschirm unter X11 auf das Doppelte. Bereits offene Fenster bitte schließen und neu starten.\n"
           "- **Cloud → Dienste → Stream einstellen → Spielvideo** · Pi 5 und Steam Deck LCD/OLED bevorzugen 720p. Luna versucht die Ersteinrichtung automatisch. Bei Xbox Cloud Gaming und GeForce NOW öffne die Auflösungseinstellungen. ZOCKO wählt 720p in eindeutig erkannten Menüs einmalig. Bei anderen Diensten die Qualität im Dienst einstellen. HDMI bleibt unverändert. 60 FPS sind ein Ziel.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.15/os/README.md#remote-play). Offline mit Chromium, virtuellen Controllern und Chiaki in einer PC-Testumgebung geprüft. Echte Kopplung, Streaming und die Bedienung auf dem Pi 5 stehen zur Praxisprüfung aus."
           if tag == "v0.12.15" else "")
        + ("\n\n**ZOCKO OS 0.12.14 · Luna, Steam und Spiele-Boost auf dem Pi 5**\n\n"
           "- **Luna** · Beim ersten erkannten angemeldeten Start wählt ZOCKO einmalig 720p für das Spielvideo. Die Oberfläche bleibt in ihrer bisherigen Auflösung. 60 FPS sind ein Ziel. Luna und das Spiel bestimmen die tatsächliche Bildrate. Eine spätere manuelle Wahl von 1080p bleibt erhalten.\n"
           "- **Home** holt ZOCKO zurück. Unter **Cloud → Dienste → Stream einstellen → Messwerte & Tests** lassen sich Bildrate und Verzögerung vergleichen. Der Startbildschirm überbrückt den Wechsel ins Vollbild.\n"
           "- **System → Konsole → Spiele-Boost → Cloud-Boost** · Optionaler Vorrang für die Cloud-Sitzung, angepasste V3D-Regelung bei Treiberunterstützung und private temporäre Caches. Die Stickmessung zeigt bei passenden USB-Pads das Geräteintervall und den Endwert des rechten Sticks.\n"
           "- **Steam auf ARM64** · Korrekturen für Startabbrüche und die lokale Verbindung zum WebHelper bei 0x3008. Steam vollständig beenden und nach dem Update erneut öffnen. Die vorhandene Installation bleibt erhalten.\n"
           "- **Retro** · xemu und Xenia Edge sind auf dem Pi im System enthalten. Spielekompatibilität und Geschwindigkeit variieren.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.14/os/README.md#spiele-und-bedienung). 007, Steam und die Grafikleistung auf echter Pi-5-Hardware stehen noch zur Praxisprüfung aus."
           if tag == "v0.12.14" else "")
        + ("\n\n**ZOCKO OS 0.12.13 · Zwei Pro Controller und Cloud-Spiele auf dem Pi 5**\n\n"
           "- **System → Controller & Bluetooth → Pro Controller** · Bei Zweiersets wie GGiking die Pads einzeln koppeln. Gleiche Namen erhalten unter **Spielerplätze** lokale Kürzel. Der Controller-Test zeigt die Browser-Nummer und weist auf gemeinsam genutzte Einstellungen hin. Die Browser-Nummer kann vom Spielerplatz abweichen.\n"
           "- **Websteuerung** · Bei weiteren USB-Controllern mit dem Linux-Treiber xpad erkennt die Tastaturhilfe die obere Aktionstaste.\n"
           "- **Hintergrundarbeit** · Das verdeckte Menü pausiert passive Abfragen. Große, unveränderte Downloadordner werden seltener durchsucht. Lokale Spieleinstallationen laufen unter Linux nach Möglichkeit mit niedrigerer CPU-Priorität.\n"
           "- **Pi 5** · Drücke während einer erkannten Luna- oder Xbox-Partie Home und öffne innerhalb einer Minute **Cloud → Dienste → Stream einstellen → Messwerte & Tests**. Wenn verfügbar, zeigt **Pi 5 · Wartezeiten & GPU** Systemwartezeiten und den V3D-Takt. Die Taktgrenzen bleiben unverändert.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.13/os/README.md#spielerplätze). Die Tests mit simulierten Controllern ersetzen den ausstehenden Praxistest mit den beiden GGiking-Pads und 007 auf einem echten Pi 5 nicht."
           if tag == "v0.12.13" else "")
        + ("\n\n**ZOCKO OS 0.12.12 · Controller und Cloud-Spiele auf dem Pi 5**\n\n"
           "- **Luna und Xbox** · Nach einer Anmeldung im Hauptfenster beendet ZOCKO die Websteuerung beim ersten erkannten Live-Spiel automatisch. Die Erkennung braucht einige Sekunden. Anmeldefenster, Textfelder und Bildschirmtastatur bleiben geschützt. Bei Bedarf alle Tasten loslassen und **R3** drücken.\n"
           "- **Weniger Hintergrundarbeit** · Die Browserhilfe wartet im Spielmodus auf Tasten und Tastaturanfragen, sofern Linux die getrennte Eingabefilterung unterstützt. Ein manueller Wechsel in den Webmodus bleibt möglich.\n"
           "- **Pi 5** · Unter **Cloud → Dienste → Stream einstellen → Messwerte & Tests** siehst du nach zwei Spielmessungen die Last auf allen vier CPU-Kernen. Drücke im Spiel Home und öffne das Menü innerhalb einer Minute.\n"
           "- **System → Controller testen** · Der Wert **Roh** zeigt den Stickausschlag vor der ZOCKO-Totzone. Die Einstellungen externer Spiele bleiben unverändert.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Bedienung und Messwerte](https://github.com/NexoWatt/ZOCKO/blob/v0.12.12/os/README.md#spiele-und-bedienung). Getestet mit Chromium, simulierten Controllern und einer Linux-Testumgebung. Die Reaktionszeit bei 007 auf einem echten Pi 5 bleibt zu messen."
           if tag == "v0.12.12" else "")
        + ("\n\n**ZOCKO OS 0.12.11 · Anmelden, Cloud-Spiele und Steam**\n\n"
           "- **Xbox und Ubisoft** · Anmeldefenster öffnen mit Websteuerung. Wähle das Textfeld mit R1 oder mit linkem Stick und A. Für die Tastatur im Spielmodus **View + Y** oder **Share + Dreieck** 0,8 Sekunden halten und loslassen. **B** schließt die Tastatur. **R3** schaltet von der Websteuerung ins Spiel.\n"
           "- **Luna und Xbox** · Im Profil **Direkt** reagiert der Videopuffer auch auf Standbilder und gehäufte Bildausfälle. Hilfsdienste prüfen im Spiel weniger Eingaben und Fenster. **Cloud → Dienste → Stream einstellen → Messwerte & Tests** zeigt bei erkannten Spielen die Wiedergabe in FPS und den Anteil verworfener Bilder.\n"
           "- **Pi 5** · Nach dem Spiel kannst du bei passendem Bildschirm 1080p oder 720p bei rund 60 Hz testen. Ohne Bestätigung schaltet die HDMI-Ausgabe nach zwölf Sekunden zurück. Der optionale Kurzpuffertest für Luna und Xbox kann Bildaussetzer und Tonversatz verursachen.\n"
           "- **Nintendo 64** · Mupen64Plus-Next kann die Spieldatenbank jetzt trotz schreibgeschützter Karte anlegen. Unter **Retro → Optionen → N64 · Bild und Ton** prüft ZOCKO bei Mario Party 3 auch die Dateigröße und Prüfsumme. Die Spielstände behalten ihren Speicherort. Eigene Zusatzdateien in BIOS/Mupen64plus werden bei Modulstarts nicht geladen.\n"
           "- **Bibliothek → Steam** · Öffne den installierten Client oder starte ein erkanntes Spiel. Bei der Rückkehr prüft ZOCKO die Steam-Spiele erneut. Steam auf ARM64 bleibt experimentell.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** · [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.11/os/README.md#spiele-und-bedienung). "
           "Mit virtuellem Controller, Testformularen und lokalem Videostream geprüft. Die Reaktionszeit auf echten Konsolen bleibt zu messen.\n\n"
           if tag == "v0.12.11" else "")
        + ("\n\n**ZOCKO OS 0.12.10 · Cloud-Steuerung**\n\n"
           "- **Pi 5 und x86-64-PC** · Ohne gespeicherte Auswahl gilt **Direkt**. Eine gespeicherte Wahl bleibt erhalten. Der Videopuffer reagiert schneller auf Schwankungen und wird nach längeren Pausen erneut geprüft.\n"
           "- **Cloud → Dienste → Stream einstellen** · Wähle am Pi 5 mit passendem Bildschirm **1080p testen** für rund 60 Hz. Beende vorher das Spiel. Bestätige das Bild oder warte zwölf Sekunden auf die Rückkehr zur vorherigen Ausgabe.\n"
           "- **Messwerte & Tests** · Bei erkannten Luna- und Xbox-Spielen siehst du je nach Browser die geschätzte Zeit vom Videoempfang bis zur geplanten Anzeige. Sie umfasst nur einen Teil der Reaktionszeit. Die Daten bleiben lokal.\n"
           "- **Luna-Test** · Optionaler Start mit kurzem Videopuffer für stabile Verbindungen am Pi 5. Aussetzer und Tonversatz sind möglich. Schließe das Luna-Fenster nach dem Test und warte Downloads ab.\n"
           "- **USB-Controller** · Die Hilfsdienste verarbeiten im Spielmodus weniger Eingaben. Das Menü pausiert seine Abfrage im Hintergrund. ZOCKO OS gibt Spielen beim Entpacken von Downloads CPU-Vorrang. Auf Android ab Version 11 fordert ZOCKO im aktiven Spielvollbild direkte Stick-Ereignisse an.\n"
           "- **System → Spiele-Boost** · Am Pi 5 reagiert der eingeschaltete CPU-Boost beim Wechsel ins externe Spielfenster direkt auf die Fokuserkennung. Die Temperatur- und Spannungsprüfung bleibt aktiv.\n"
           "- Enthält die Korrekturen von 0.12.9 für Steam auf dem Pi, die Bildschirmtastatur und das 4K-Menü. "
           "[Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.10/os/README.md#spiele-und-bedienung) · **System → Softwareupdate → Beta → Jetzt prüfen**. "
           "Mit lokalen Videostreams und virtuellen Controllern geprüft. Die Reaktionszeit auf echten Konsolen bleibt zu messen.\n\n"
           if tag == "v0.12.10" else "")
        + ("\n\n**ZOCKO OS 0.12.9 · Steam auf dem Pi, Bildschirmtastatur und 4K-Menü**\n\n"
           "- **E-Mail, Passwort und Suche** · Klicke oder tippe ins sichtbare Textfeld, auch wenn dort schon der Cursor steht. "
           "Das funktioniert in normalen Cloud-Fenstern jetzt auch im Spielmodus. Die Tastatur prüft den Fokus im gewählten Dokument und liest keine Feldinhalte.\n"
           "- **Controller** · Für den Mauszeiger halte **View + Menü** oder **Share + Options** 1,2 Sekunden und lasse los. "
           "Klicke mit **A / Kreuz** oder wechsle mit **L1 / R1** zum Feld. **B / Kreis** schließt die Tastatur. **R3** schaltet vom Webmodus zurück ins Spiel. "
           "Für Sonderfelder und den Luna-Kompatibilitätsmodus kannst du im Webmodus **Share / Select** kurz drücken.\n"
           "- **System → Controller & Bluetooth** · Bei WQHD und 4K wachsen Texte, Tasten, Spielerplätze und Kopplungscodes mit dem Menü. Die HDMI-Auflösung bleibt erhalten.\n"
           "- **Steam auf dem Pi 5** · Der Fehler „Ungültiger Eintrag im Steam-Archiv“ wurde mit dem Originalpaket von Valve reproduziert und die Entpackprüfung bestanden. "
           "Unter **System → Spiele → Steam für ARM64** zuerst **Steam herunterladen**, danach **Steam starten** wählen. FEX und Proton sind für die Anmeldung entbehrlich. "
           "Steam bleibt auf dem Pi experimentell. Ein echter Spielstart am Gerät steht aus.\n"
           "- **Weniger Auswahl** · Spielprofile, Steam-Konto und weitere Funktionen findest du unter **System → Spiele → Weitere Optionen**.\n"
           "- **Im Paket enthalten** · Unter **Cloud → Dienste → Stream einstellen** kannst du bei später Steuerung **Direkt** testen. "
           "Spiel speichern, laufende Downloads abwarten und das Cloud-Fenster neu öffnen. Enthält auch die Grafikprofile und den HDMI-Test für geeignete Pi-5-Anzeigen.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** oder [USB-Update](https://nexowatt.github.io/ZOCKO/#usb). "
           "[Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.9/os/README.md#zocko-web). "
           "Mit lokalen Testformularen in Chromium und virtueller X11-Sitzung geprüft. Keine echte Anmeldung bei Microsoft oder Google.\n\n"
           if tag == "v0.12.9" else "")
        + ("\n\n**ZOCKO OS 0.12.8 · Luna und Cloud-Steuerung**\n\n"
           "- **Cloud → Dienste → Stream einstellen** bietet **Direkt** für möglichst wenig Videopuffer bei stabiler Verbindung und **Ruhiges Bild** bei Schwankungen. "
           "Browserstandard bleibt voreingestellt. Speichere nach der Auswahl dein Spiel und starte das Cloud-Fenster neu. "
           "Die Zusatzprofile zeigen bei erkannten WebRTC-Spielen von Luna und Xbox unter anderem Videoformat, Netzlaufzeit (RTT), Pufferzeit und Dekodierzeit, soweit der Browser sie liefert.\n"
           "- **Luna-Browser prüfen** zeigt die lokale Codec-Unterstützung. Bei Browserwarnungen gibt es einen getrennten Kompatibilitätsmodus ohne Erweiterungen. "
           "Eine neue Anmeldung kann erforderlich sein. Die Spielkacheln verwenden die deutsche Luna-Seite.\n"
           "- **System → Grafik & Leistung → HDMI** bietet am Pi 5 mit geeignetem Bildschirm einen befristeten Test mit 1080p bei rund 60 Hz. "
           "Die Netzwerkansicht zeigt die WLAN-Signalqualität und neue Fehler an den aktiven Anschlüssen.\n"
           "- Enthält auch die Verbesserungen aus 0.12.7 für Emulatorgrafik und Cloud-Wechsel. **Home → Aktive Sitzung → Verbindung beenden** schließt das lokale Fenster. "
           "Beim Anbieter kann das Spiel weiterlaufen. Bei einem blockierten Start **Start freigeben** wählen.\n"
           "- **System → Softwareupdate → Beta → Jetzt prüfen** oder [USB-Update](https://nexowatt.github.io/ZOCKO/#usb). "
           "[Bedienung und Grenzen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.8/os/README.md#weiterspielen). "
           "Lokale WebRTC- und Menütests. Echte Cloud-Latenz und HDMI-Wechsel am Pi 5 bleiben vor Ort zu prüfen.\n\n"
           if tag == "v0.12.8" else "")
        + ("\n\n**ZOCKO OS 0.12.7 · Cloud-Spiele wechseln und Emulatorgrafik anpassen**\n\n"
           "- **Home / PS / Guide → Aktive Sitzung → Verbindung beenden** schließt das lokale Spielfenster. Speichere vorher im Spiel. Beim Anbieter kann die Partie weiterlaufen. "
           "Fehlt das Cloud-Fenster, wähle **Start freigeben** oder warte bis zu 15 Sekunden. Ein Hintergrundprozess allein blockiert das nächste Spiel danach nicht mehr. "
           "[Hilfe zum Wechsel](https://github.com/NexoWatt/ZOCKO/blob/v0.12.7/os/README.md#weiterspielen)\n"
           "- **Grafik für dieses Spiel** passt unter anderem Nintendo 64, PSP, PlayStation, Nintendo DS und Dolphin an. Bei geeigneter Hardware startet N64 auf Pi 5 und J3455 mit 640 × 480. "
           "Bei Rucklern zuerst **Leistung** wählen. Die optionale RetroArch-FPS-Anzeige hilft beim Vergleich. "
           "[Grafikprofile](https://github.com/NexoWatt/ZOCKO/blob/v0.12.7/os/menu/GRAPHICS.md)\n"
           "- **Sternwache und Schaltwerk** zeigen bei erhöhter PS1-Auflösung nach dem Start kein abwechselndes Titelbild mehr. "
           "**Grafik & Leistung** zeigt verfügbaren Arbeitsspeicher und die erkannte Bildwiederholrate.\n"
           "- Bestehende A/B-Systeme über **System → Softwareupdate → Beta → Jetzt prüfen** oder per [USB-Update](https://nexowatt.github.io/ZOCKO/#usb) aktualisieren. "
           "Ein neues Systemabbild überschreibt das Ziel.\n"
           "- Fensterwechsel mit lokalem Testdienst und Emulatoren in Testumgebungen geprüft. Echte Cloud-Anmeldungen, Temperatur und Bildrate am Pi 5 und Mini-PC sind noch offen.\n\n"
           if tag == "v0.12.7" else "")
        + ("\n\n**ZOCKO OS 0.12.6 · Weiterspielen, Nintendo 64 und Steam**\n\n"
           "- **Home / PS / Guide** holt ZOCKO nach vorn. Unter **Start → Aktive Sitzung** direkt **Weiterspielen** oder **Spiel beenden** wählen. Jetstrom findest du in der Bibliothek. "
           "Vor dem nächsten Spiel die aktive Partie speichern und das Beenden bestätigen. Bei Streams kann die Partie auf dem anderen Gerät weiterlaufen. "
           "[Bedienung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.6/os/README.md#weiterspielen)\n"
           "- **Retro → Optionen → N64 · Bild und Ton** für den Pi 5 mit sparsamerer Standardauflösung und optionalem Profil **Ton stabilisieren**. "
           "Automatisches Leistungsprofil für Intel Celeron J3455 mit HD Graphics 500. Keine garantierte Bildrate.\n"
           "- **Store → Free-to-Play → Asphalt Legends** bietet Steam und Xbox Cloud. Zugriff und Verfügbarkeit prüft der jeweilige Anbieter. "
           "Das kostenlose Steam-Grundspiel gewährt keinen Xbox-Zugang. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.6/os/README.md#free-to-play)\n"
           "- **In ZOCKO öffnen** auf Steam-Produktseiten führt zur Spielauswahl. Für lokale Spiele den Steam-Client separat einrichten und im Client anmelden. "
           "Der Pi-Client ist experimentell. Ein lokaler Start von Asphalt Legends auf dem Pi ist unbestätigt.\n"
           "- **ZOCKO Web** nutzt Chromium im Vollbild mit TV-Skalierung bis 4K. Neue Adressen verwenden die bestehende Seite im jeweiligen Profil. "
           "Anmeldungen können ein eigenes Fenster erfordern. **↑** oder **F10** öffnet die Leiste mit Zoom. "
           "**R3** schaltet in den Spielmodus. Für die Websteuerung **Share + Options** oder **View + Menü** 1,2 Sekunden halten.\n"
           "- Enthält [0.12.4](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.4). Bestehende A/B-Karten über **System → Softwareupdate → Beta → Jetzt prüfen** "
           "oder per [USB-Update](https://nexowatt.github.io/ZOCKO/#usb) aktualisieren. Nutze dafür einen separaten Stick. "
           "Das Schreiben eines neuen Systemabbilds überschreibt das Ziel.\n"
           "- Vollbild und Seitenwechsel in einer virtuellen Umgebung geprüft. Anmeldungen, Spielstart und Streaming am echten Pi und Steam Deck stehen aus.\n\n"
           if tag == "v0.12.6" else "")
        + ("\n\n**ZOCKO OS 0.12.4 · TV-Ansicht bis 4K und Remote Play**\n\n"
           "- Auf Fernsehern skalieren Dialoge, Beschriftungen und Tasten gemeinsam. Die Update-Meldung auf der Startseite lässt die Spiele frei.\n"
           "- **Bibliothek → Select** öffnet bei löschbaren Spielen die Abfrage mit **Abbrechen** als Vorauswahl. **R3** oder **F1** öffnet das Spielprofil. USB-Spiele bleiben schreibgeschützt.\n"
           "- **Remote → PlayStation oder Gaming-PC** für Kopplung, Zielauswahl, Vollbild und Fortsetzen. Für die erste Kopplung in Chiaki können Maus und Tastatur nötig sein. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.4/os/README.md#remote-play)\n"
           "- **Retro → Systeme** bietet Controller, Ton und Grafik je Spiel für unterstützte Systeme. Dolphin startet das Spiel im Vollbild ohne Nutzungsstatistik. PS2, Xbox und Xbox 360 bleiben auf dem Pi experimentell. Die 4K-Oberfläche erfordert keine 4K-Spielauflösung.\n"
           "- Beim Spielstart aus ZOCKO OS bleibt das RetroArch-Menü auch mit älteren Controllerprofilen geschlossen. "
           "**PS**, **Guide** oder **Home** holt ZOCKO zurück. Alternativ **L1 + R1 + Start** drücken.\n"
           "- ZOCKO überspringt für diese Sitzung automatische RetroArch-Overrides. Eigene Konfigurationsdateien bleiben erhalten. "
           "[Controller und Einstellungen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.4/os/README.md#gamepads-im-emulator)\n"
           "- Enthält [0.12.3](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.3) mit USB-Spielespeicher, Spiele löschen und N64-Bildhilfe. "
           "Bestehende A/B-Karten über **System → Softwareupdate → Beta → Jetzt prüfen** oder [USB-Update](https://nexowatt.github.io/ZOCKO/#usb) aktualisieren. "
           "Für Updates einen anderen Stick als den Spielespeicher verwenden. Ein neues Systemabbild überschreibt das Ziel.\n"
           "- In einer virtuellen ARM64-Umgebung geprüft. Tests mit physischen Controllern am Pi und Steam Deck stehen noch aus.\n\n"
           if tag == "v0.12.4" else "")
        + ("\n\n**ZOCKO OS 0.12.3 · USB-Spielespeicher und Spiele löschen**\n\n"
           "- **System → Speicherplatz → USB-Spielespeicher** öffnet Spiele direkt vom Stick oder einer externen Festplatte. "
           "Eine exFAT- oder FAT32-Partition mit **ROMs/** verwenden. Auf Wunsch beim Start wieder verbinden. "
           "Vor dem Trennen über das Menü auswerfen. [Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.3/os/README.md#usb-spielespeicher)\n"
           "- **Retro → Spieloptionen → N64-Bildhilfe** prüft .z64, .v64, .n64 und einzelne N64-Module in ZIP oder 7z. "
           "Das Testbild zeigt drei Farbbalken. Für den gewählten Titel stehen Bildhilfe und CPU-Test bereit. "
           "Unter **Retro → Downloads → N64-Archive** lassen sich noch nicht zugeordnete Archive hinzufügen.\n"
           "- **System → Speicherplatz → Spiele löschen** zeigt die ausgewählte interne Einzeldatei und passende Downloads vor dem endgültigen Löschen. "
           "Spielstände und externe Originale bleiben erhalten.\n"
           "- Enthält [0.12.2](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.2) mit LAN-Vorrang, Cloud-Fortsetzung und Konsolenprofilen. "
           "Bestehende Karten über **Softwareupdate → Beta → Jetzt prüfen** oder [USB-Update](https://nexowatt.github.io/ZOCKO/#usb) aktualisieren. "
           "Für Updates einen anderen Stick als den Spielespeicher verwenden. Ein neues Systemabbild überschreibt das Ziel.\n"
           "- FAT32 und exFAT wurden in einer virtuellen Maschine geprüft, die N64-Farbbalken mit dem ARM64-Emulator. Tests am physischen Pi und Steam Deck stehen noch aus.\n\n"
           if tag == "v0.12.3" else "")
        + ("\n\n**ZOCKO OS 0.12.2 · PlayStation und Xbox**\n\n"
           "- **System → Netzwerk → LAN-Vorrang** bevorzugt Ethernet vor WLAN, auch am Steam-Deck-Dock. "
           "Optional prüft NetworkManager über GitHub Pages, ob bei verbundenem Kabel das Internet ausfällt. "
           "An externen Bildschirmen nutzt das Deck für unterstützte lokale Spiele im Automatikprofil bis zu 1280 Pixel Breite.\n"
           "- **Zuletzt gespielt** und **Neu & empfohlen** auf der Startseite verbinden lokale Spiele mit erkannten Luna- und Xbox-Titeln. "
           "Unter **Cloud → Meine Cloud** lässt sich Luna einblenden und der lokale Cloud-Verlauf vor einem Kontowechsel leeren. "
           "Den Zugang prüft der Anbieter.\n"
           "- **Cloud → Meine Cloud** zeigt zuletzt erkannte Luna- und Xbox-Spielseiten und verfügbare Videomesswerte. "
           "Bei erneutem Aufruf wird das laufende Cloud-Fenster aktiviert. Fokus-Pause für RetroArch und Dolphin. "
           "Online-Partien können beim Wechsel weiterlaufen.\n"
           "- **System → Spiele → PlayStation und Xbox** zeigt die Einrichtung für die erkannte Hardware. "
           "PS1 mit PCSX ReARMed und PS2 mit Play! sind in beiden OS-Abbildern und den Updates enthalten. "
           "PS2 ist experimentell und startet auf dem Pi automatisch mit einfacher Auflösung.\n"
           "- **Erste Xbox** über xemu nach Einrichtung mit eigenen Systemdateien. Auf dem Pi 5 kannst du xemu und **Xenia Edge für Xbox 360** als experimentelle ARM64-Kerne mit Vulkan einrichten. "
           "Xenia Canary ist für x86-64 mit AVX und Vulkan vorgesehen. "
           "[Voraussetzungen und Ordner](https://github.com/NexoWatt/ZOCKO/blob/v0.12.2/os/README.md#playstation-und-xbox)\n"
           "- **Store und Bibliothek** für PS4 und PS5 sowie **Xbox Store und Cloud** im Konsolenmenü. "
           "Sony lädt Käufe auf deine eigene Konsole. Remote Play überträgt das Spiel. "
           "Ein Store-Kauf liefert keine ROM für lokale Emulatoren.\n"
           "- Die neuen Startwege wurden noch nicht auf echten Pi- und Deck-Geräten bestätigt. "
           "Die Spielekompatibilität hängt vom Titel ab.\n"
           "- Enthält die Änderungen aus [0.12.1](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.1) mit Luna-Vollbild, "
           "Controller-Spielmodus, Spiele-Boost und Heimnetz-Übertragung. "
           "Bestehende Karten über **Softwareupdate → Beta → Jetzt prüfen** oder [USB](https://nexowatt.github.io/ZOCKO/#usb) aktualisieren. "
           "Das große Pi-Abbild mit 40 GiB FAT32 ist nur für die Neuinstallation ab 64 GB und löscht das Ziel.\n\n"
           if tag == "v0.12.2" else "")
        + ("\n\n**ZOCKO 0.12.1 · Grafikprofile, Spiele und Android auf dem Pi 5**\n\n"
           "- **64-GB-Karten für den Pi 5** haben ein eigenes [Abbild mit 40 GiB für Windows und ROMs](https://github.com/NexoWatt/ZOCKO/releases/download/"
           + tag + "/" + slots.large_image(tag[1:]) + "). Nur für eine neue Karte verwenden. Das Schreiben löscht das Ziel. "
           "Das Softwareupdate erhält die Aufteilung deiner vorhandenen Karte. "
           "**System → Speicherplatz** ermöglicht die Übernahme von Spielen in den großen Datenbereich per USB, von ROMs oder aus dem Heimnetz. "
           "[Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.12.1/os/card/README.md)\n"
           "- **Cloud-Spiele** wie Amazon Luna öffnen in ZOCKO OS im Vollbild. F11 wechselt die Ansicht. "
           "Für die Maus Share + Options oder View + Menü 1,2 Sekunden halten und loslassen. R3 wechselt zurück ins Spiel. Guide oder Super + Z führt ins Menü.\n"
           "- **System → Spiele-Boost** auf dem Pi 5 bietet ein optionales CPU-Leistungsprofil mit Temperatur- und Versorgungsprüfung. "
           "LAN- und WLAN-Daten sowie ein optionaler Internettest stehen auch auf dem PC bereit.\n"
           "- **System → Spiele → Spielprofile** wählt die Grafik für unterstützte Spiele beim Start. "
           "Select öffnet die Einstellungen des Titels. Bei unbekannten Steam-Spielen zeigt ZOCKO eine Empfehlung. "
           "[Unterstützte Startoptionen](https://github.com/NexoWatt/ZOCKO/blob/v0.12.1/os/menu/GRAPHICS.md)\n"
           "- Über **Steam-Spiel prüfen** kannst du mit einer App-ID Mindestanforderungen und, soweit verfügbar, "
           "die Steam-Deck-Bewertung von Valve abrufen und auf dem Gerät speichern.\n"
           "- **Lokal spielen** bietet den durchsuchbaren PortMaster-Katalog, 25 ausgewählte LÖVE-Spiele und sechs Linux-Spiele bzw. Laufzeiten. "
           "Der Filter **Mit ZOCKO-Startweg** zeigt die installierbaren Einträge.\n"
           "- **[Android auf dem Pi 5](https://github.com/NexoWatt/ZOCKO/blob/v0.12.1/os/android/README.md)** startet experimentell "
           "von einem eigenen, vorbereiteten Android-USB-Laufwerk. ZOCKO bleibt auf microSD. Ein Android-System ist separat erforderlich. "
           "Gerätetests auf echten Pi-5- und Deck-Systemen stehen noch aus.\n"
           "- Ab 0.11.0 über **System → Softwareupdate → Beta → Jetzt prüfen**, "
           "ab 0.11.5 auch als [USB-Update mit Signatur](https://nexowatt.github.io/ZOCKO/#usb). "
           "Dafür brauchst du nur die beiden Dateien für dein Modell. Ein neuer Downloadversuch läuft bis einschließlich 0.11.13 von vorn.\n\n"
           if tag == "v0.12.1" else "")
        + ("\n\n**ZOCKO 0.12.0 · Lokal spielen**\n\n"
           "- Bibliothek → Lokal spielen bündelt vier Linux-Spiele, fünf ausgewählte PortMaster-Titel und Retro-Emulatoren. "
           "Zusätzliche Spiele und Laufzeiten werden erst nach deiner Bestätigung geladen.\n"
           "- Pi 5 mit Vulkan und [experimentellem Steam für ARM64](https://github.com/NexoWatt/ZOCKO/blob/v0.12.0/os/steam/ARM64.md), "
           "optionalem FEX-Gastsystem und Hinweisen zu Proton. Auf Steam Deck und PC gibt es zusätzlich Wine für eigene portable Windows-Spiele.\n"
           "- Spielprofile zeigen lokale Startwege und Speicherhinweise für 22 Steam-Titel. Unterstützung und Leistung hängen vom Spiel ab. "
           "Die Android-App kann nach Zustimmung installierte Android-Spiele anzeigen. Die OS-Abbilder enthalten kein Android.\n"
           "- **Ab 0.11.0** direkt über System → Softwareupdate → Beta → Jetzt prüfen. "
           "Ab 0.11.5 sind auch [USB-Updates mit Signatur](https://nexowatt.github.io/ZOCKO/#usb) möglich. "
           "Bei älteren Versionen zuerst ausreichend Platz auf der Datenpartition bereitstellen. "
           "Bis einschließlich 0.11.13 startet ein unterbrochener Download beim nächsten Versuch von vorn. "
           "Gerätetests auf echten Pi- und Deck-Systemen stehen aus.\n\n"
           if tag == "v0.12.0" else "")
        + ("\n\n**ZOCKO OS 0.11.16 · Grafik und Spielebibliothek**\n\n"
           "- System → Grafik & Leistung zeigt die erkannten OpenGL- und Vulkan-Treiber, CPU-Last, Temperatur und RAM. "
           "Der 720p-Test misst die 2D-Ausgabe des Menüs.\n"
           "- Bibliothek → Lokal zeigt Spiele mit erkanntem Startweg. Select öffnet das Spielprofil. "
           "Treiber und Emulatoren allein garantieren keine Spielleistung.\n"
           "- Raspberry Pi 5 mit Broadcom Vulkan. Auf dem Steam Deck und x86-64-PCs gibt es zusätzlich "
           "den Filter Installieren für Steam-Titel. Steam auf dem Pi bleibt auf den Kontozugriff beschränkt.\n"
           "- Online unter System → Softwareupdate → Beta → Jetzt prüfen oder über die "
           "[USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) mit Paket und Signatur. "
           "Bis 0.11.14 auf der Datenpartition rund 1 GiB am Pi und 1,2 GiB am PC frei halten. "
           "Gerätetests auf echten Pi- und Deck-Systemen stehen noch aus.\n\n"
           if tag == "v0.11.16" else "")
        + ("\n\n**ZOCKO OS 0.11.15 · Speicherplatz und Systemupdates**\n\n"
           "Bei aktivem System A schreibt das nächste Update auf B, danach wieder auf A. "
           "Unter System → Speicherplatz siehst du das Ziel und die freien MiB. "
           "Der neu installierte Updater kann Pakete bei knappem Platz vorübergehend im Arbeitsspeicher prüfen. "
           "Er entfernt seine Paketkopien und behält höchstens einen fortsetzbaren Download. "
           "Beim Umstieg von 0.11.12 bis 0.11.14 rund 1 GiB auf der Datenpartition frei halten, auch bei USB. "
           "Vor einer Erweiterung Daten sichern und die Stromversorgung angeschlossen lassen. "
           "[Anleitung](https://github.com/NexoWatt/ZOCKO/blob/v0.11.15/os/README.md#update-bei-wenig-speicher)\n\n"
           if tag == "v0.11.15" else "")
        + "Für Erstinstallationen die Images verwenden. OTA-Dateien sind für kompatible A/B-Systeme bestimmt. "
        "Vor dem Schreiben eines Images Daten sichern. Prüfsummen und Signatur in SHA256SUMS und SHA256SUMS.sig.",
        *small)
    rid = release_id()
    require(rid.isdigit(), "Ungültige Entwurfs-ID")
    if large:
        uploaded = [item for item in expected if item[1] < SERIAL_UPLOAD_BYTES]
        check_upload(api("releases/"+rid), tag, sha, uploaded, beta, True)
        for path in large:
            run("gh", "release", "upload", tag, *repo, path)
    check_upload(api("releases/"+rid), tag, sha, expected, beta, True)
    require(target(tag) == sha, "Ziel-Commit hat sich während des Uploads geändert")
    run("gh", "release", "edit", tag, *repo, "--target", sha, "--draft=false",
        "--prerelease" if beta else "--latest")
    check_upload(api("releases/"+rid), tag, sha, expected, beta, False)
    print(f"https://github.com/{REPO}/releases/tag/{tag}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--sign", action="store_true", help="Signaturen und SHA256SUMS lokal erstellen")
    action.add_argument("--publish", action="store_true", help="Geprüften Build auf GitHub veröffentlichen")
    parser.add_argument("--beta", action="store_true", help="Bei --publish eine Vorabversion veröffentlichen")
    args = parser.parse_args()
    if args.beta and not args.publish:
        parser.error("--beta nur zusammen mit --publish verwenden")
    folder = ROOT / "dist"
    if args.publish:
        # Only real publication needs isolated byte-for-byte copies to prevent build races.
        with tempfile.TemporaryDirectory(dir=folder) as work:
            ver, _ = version()
            base, signed = names(ver)
            for name in base + [n+".sig" for n in signed] + [SUMS, SUMS+".sig"]:
                stamp(folder / name)
                shutil.copyfile(folder / name, Path(work) / name)
            tag, files = prepare(Path(work), publishing=True)
            publish(tag, files, args.beta)
    else:
        tag, files = prepare(folder, signing=args.sign)
        print(f"{tag} · {len(files)} Dateien lokal geprüft. Kein Kontakt zu GitHub.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, ET.ParseError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Abbruch: {error}") from None
