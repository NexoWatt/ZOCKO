#!/usr/bin/env python3
"""Build a source retrieval kit from the two actual apk roots and their package cache.

The output includes complete Debian GRUB sources, Alpine packaging trees and a
verified source downloader. Do not execute shell fragments from APKBUILDs.
"""
import argparse
import concurrent.futures
import csv
import hashlib
import io
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import quote, unquote
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
APORTS = "https://gitlab.alpinelinux.org/alpine/aports/-/"
DIST = "https://distfiles.alpinelinux.org/distfiles/v3.25/"
DEBIAN = "https://deb.debian.org/debian/pool/main/g/grub2/"
# Debian trixie 13.8 main/source/Sources.xz, verified against signed InRelease.
GRUB = {
    "grub2_2.12-9+deb13u4.dsc": "157c784912981f24499c917b2a25b6aecb9487065156efbcae97f58798e97f36",
    "grub2_2.12.orig.tar.xz": "f3c97391f7c4eaa677a78e090c7e97e6dc47b16f655f04683ebd37bef7fe0faa",
    "grub2_2.12-9+deb13u4.debian.tar.xz": "14c4765993f73966dad8dddff258824fe9336395fd852934d03a062e71248869",
}
SPDX = "https://codeload.github.com/spdx/license-list-data/tar.gz/refs/tags/v3.26.0"
SPDX_HASH = "71eb720dffab6a8fd7a0d61f38bf6e8b4ce72cf05e6d21e7be34b8a47a16cd62"
REMOTE_SOURCES = {"chiaki", "moonlight-qt", "openssl"}
BUNDLED_SOURCES = REMOTE_SOURCES | {"libqrencode", "libseccomp"}
NOTICES = set("""aom font-alias font-cursor-misc font-misc-misc libarchive libmd libmodplug
libxcvt libxkbcommon rav1e tzdata webrtc-audio-processing-1 xauth xdpyinfo xz fdk-aac
linux-firmware sof-firmware bluez py3-dbus busybox retroarch mednafen mednaffe ppsspp dolphin-emu
intel-gmmlib intel-media-driver libva-intel-driver libva-utils mesa-demos vulkan-tools""".split()) | BUNDLED_SOURCES


def grub_from_apt():
    """Use only the source version and signed APT indices of this Debian build."""
    versions = subprocess.check_output(
        ["dpkg-query", "-W", "-f=${source:Package} ${source:Version}\\n",
         "grub-common", "grub-efi-amd64-bin", "grub-pc-bin"], text=True).splitlines()
    if len(versions) != 3 or len(set(versions)) != 1 or not versions[0].startswith("grub2 "):
        raise ValueError(f"Inconsistent GRUB install: {versions}")
    version = versions[0].split()[1]
    sources = subprocess.check_output(["apt-cache", "showsrc", "--only-source", "grub2"], text=True)
    for stanza in sources.split("\n\n"):
        if not {"Package: grub2", "Version: "+version}.issubset(stanza.splitlines()):
            continue
        directory = re.search(r"^Directory: (pool/(?:updates/)?main/g/grub2)$", stanza, re.M)
        if not directory:
            continue
        base = "debian-security" if "/updates/" in directory[1] else "debian"
        checksums = {name: sha for sha, name in re.findall(
            r"^ ([0-9a-f]{64}) +[0-9]+ (grub2_[A-Za-z0-9+_.~-]+)$", stanza, re.M)}
        if not all(any(token in name for name in checksums) for token in (".dsc", ".orig.tar.", ".debian.tar.")):
            raise ValueError("Incomplete GRUB source index")
        return version, f"https://deb.debian.org/{base}/{directory[1]}/", checksums
    raise ValueError(f"GRUB source package {version} unavailable in APT indices")


def digest(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def obtain(path, url, expected=None, algorithm="sha256", *, limit=None):
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            out = Path(temp)/"download"
            for attempt in range(3):
                try:
                    with urlopen(url, timeout=100) as stream, out.open("wb") as target:
                        if not stream.url.startswith("https://"):
                            raise ValueError(url)
                        for data in iter(lambda: stream.read(1024 * 1024), b""):
                            if limit is not None and target.tell() + len(data) > limit:
                                raise ValueError(f"Source too large: {url}")
                            target.write(data)
                    break
                except OSError:
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
            if expected and digest(out, algorithm) != expected:
                raise ValueError(f"Checksum mismatch: {url}")
            out.rename(path)
    elif limit is not None and path.stat().st_size > limit:
        raise ValueError(f"Cached source too large: {path}")
    elif expected and digest(path, algorithm) != expected:
        raise ValueError(f"Cache mismatch: {path}")
    return path


def tsv(rows):
    out = io.StringIO()
    csv.writer(out, delimiter="\t", lineterminator="\n").writerows(rows)
    return out.getvalue().encode()


def packages(root, repo, arch):
    db = (root/"lib/apk/db/installed").read_text()
    for entry in db.split("\n\n"):
        row = {line[:1]: line[2:] for line in entry.splitlines() if line[:2] in
               {"P:", "V:", "o:", "c:", "L:", "A:", "U:", "S:"}}
        if not row:
            continue
        name, version, origin, revision = (row[k] for k in ("P", "V", "o", "c"))
        if (not re.fullmatch(r"[a-z0-9]{40}", revision)
                or not re.fullmatch(r"[A-Za-z0-9+_.~-]+", name+version+origin)):
            raise ValueError(row)
        apk = name+"-"+version+".apk"
        package, = [repo/section/arch/apk for section in ("main", "community")
                    if (repo/section/arch/apk).is_file()]
        if package.stat().st_size != int(row["S"]):
            raise ValueError(apk)
        section = package.parent.parent.name
        url = APORTS+f"archive/{revision}/aports-{revision}.tar.gz?path="+quote(section+"/"+origin,safe="")
        yield (arch, name, version, row["A"], row["L"], origin, section, revision, row.get("U",""),
               url, digest(package))


def get_recipe(cache, record):
    name, section, revision, url = record
    try:
        path = obtain(cache/(name+"--"+revision+".tar.gz"), url)
    except OSError as exc:
        raise RuntimeError(f"Missing Alpine recipe {section}/{name} at {revision}") from exc
    data = {}
    with tarfile.open(path) as archive:
        for member in archive:
            parts = PurePosixPath(member.name).parts
            if len(parts) < 4 or member.isdir():
                continue
            if (parts[1:3] != (section,name) or ".." in parts or parts[0] == "/"
                    or not (member.isfile() or member.issym())
                    or (member.issym() and "/" in member.linkname)):
                raise ValueError(member.name)
            data["/".join(parts[3:])] = archive.extractfile(member).read()
    recipe = data["APKBUILD"].decode()
    files = re.findall(r'([0-9a-f]{128})[ \t]+([^\s"]+)', recipe)
    if not files:
        raise ValueError("Missing APKBUILD checksums: "+name)
    upstream = []
    for expected, filename in files:
        # Alpine embeds its public signing keys in the pinned recipe. Allow
        # only this exact local name format, never an @ in a download path.
        embedded_key = (section == "main" and name == "alpine-keys" and filename in data
                        and re.fullmatch(r"alpine-devel@lists[.]alpinelinux[.]org-[0-9a-f]{8}[.]rsa[.]pub", filename))
        if not embedded_key and (not re.fullmatch(r"[a-zA-Z0-9_.+~-]+", filename) or filename in (".","..")):
            raise ValueError(filename)
        if filename in data:
            if hashlib.sha512(data[filename]).hexdigest() != expected:
                raise ValueError("Recipe checksum mismatch: "+filename)
        else:
            upstream.append((name, revision, filename, expected, DIST+quote(filename)))
    return path, upstream


def license_files(archive, target, prefix, firmware=False):
    # Read text notices only, with bounded size, no extraction into the filesystem.
    with tarfile.open(archive, "r|*") as source:
        for item in source:
            path = PurePosixPath(item.name)
            if (not item.isfile() or not 0 < item.size <= 1024*1024
                    or path.is_absolute() or ".." in path.parts):
                continue
            if not (re.fullmatch(r"(?:copying|licen[cs]e|copyright|notice|patents|whence)(?:[._-].*)?",
                                 path.name, re.I) or (firmware and "LICENSES" in path.parts)):
                continue
            contents = source.extractfile(item).read()
            if b"\x00" not in contents and not contents.startswith((b"\x7fELF", b"MZ")):
                target[prefix+"/"+path.as_posix()] = contents


def spdx_files(archive, packages, target):
    tags = set()
    for row in packages:
        tags.update(re.findall(r"[A-Za-z0-9_.-]+", row[4]))
    tags -= {"AND", "OR", "WITH", "Public", "Domain", "Public-Domain"}
    included = set()
    with tarfile.open(archive,"r|gz") as source:
        for item in source:
            path = PurePosixPath(item.name)
            if item.isfile() and path.parent.name=="text" and path.stem in tags and path.suffix==".txt":
                target["Lizenzen/SPDX/"+path.name] = source.extractfile(item).read()
                included.add(path.stem)
    target["Lizenzen/SPDX-Herkunft.txt"] = (SPDX+"\nSHA256 "+SPDX_HASH+
        "\nStandardtexte der SPDX License List 3.26.0. Individuelle Copyright-Hinweise findest du in den Projektquellen."
        "\nOhne SPDX-Standardtext: "+", ".join(sorted(tags-included))+"\n").encode()


FETCHER = r'''#!/usr/bin/env python3
"""Download exact source archives only. No package scripts are executed."""
from pathlib import Path
import argparse
import csv
import hashlib
import re
import tempfile
from urllib.parse import quote
from urllib.request import urlopen


def checksum(path):
    h = hashlib.sha512()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('origins', nargs='*', help="Alpine source package name, e.g. linux-rpi")
parser.add_argument('--all', action='store_true', help="fetch all source packages (several GiB)")
parser.add_argument('--check', action='store_true', help="verify existing cache without network")
parser.add_argument('--dest', type=Path, default=Path('distfiles'))
args = parser.parse_args()
if args.all == bool(args.origins):
    parser.error('Choose one or more package names, or --all.')
with (Path(__file__).resolve().parent/'Distfiles.tsv').open(encoding='utf-8') as file:
    rows = list(csv.DictReader(file, delimiter='\t'))
unknown = set(args.origins)-{r['Quellpaket'] for r in rows}
if unknown:
    parser.error('Unknown package names: '+', '.join(sorted(unknown)))
args.dest.mkdir(parents=True, exist_ok=True)
done = set()
for row in rows:
    if not args.all and row['Quellpaket'] not in args.origins:
        continue
    name, expected = row['Datei'], row['SHA512']
    if not name:  # This origin has only sources local to its packaging archive.
        print(row['Quellpaket'], 'see aports/')
        continue
    url = 'https://distfiles.alpinelinux.org/distfiles/v3.25/'+quote(name)
    if (row['URL'] != url or not re.fullmatch(r'[A-Za-z0-9._+~-]+',name)
            or name in ('.','..') or not re.fullmatch(r'[a-f0-9]{128}',expected)):
        raise ValueError(name)
    target = args.dest/name
    if target.is_symlink():
        raise ValueError(target)
    if not target.is_file() and not args.check:
        with tempfile.TemporaryDirectory(dir=args.dest) as temp:
            path = Path(temp)/'download'
            with urlopen(url, timeout=120) as stream, path.open('xb') as output:
                if not stream.url.startswith('https://'):
                    raise ValueError(url)
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    output.write(chunk)
            if checksum(path) != expected:
                raise ValueError('SHA512 mismatch: '+name)
            path.rename(target)
    elif not target.is_file() or checksum(target) != expected:
        raise ValueError('Missing or SHA512 mismatch: '+name)
    done.add(name)
    print('OK',name)
print(len(done),'source files verified.')
'''

GUIDE = """# ZOCKO OS {os_version} · Quellen und Lizenzen

Stand der beiden Staging-Verzeichnisse für PC x86-64 und Raspberry Pi 5.
Der Index enthält auch Pakete, aus denen das Zielabbild nur einzelne Dateien
übernimmt. Einige Treiber werden beim Erstellen des kompakten Abbilds entfernt.
Die Laufzeit und Spiele aus späteren Installationen durch Benutzer gehören
zum jeweiligen Anbieter. Steam und Proton sind keine Dateien dieses Archivs.

Die optionale ZOCKO Graphics Engine basiert auf Mesa 25.0.7. Änderungen,
Bauanleitung und Lizenzhinweise liegen unter ZOCKO/os/zge. Das zugehörige
ARM64-Binärarchiv liegt im verlinkten Git-Quellstand unter os/zge.

Die ZOCKO Game Engine 1.1 verwendet je nach Abbild die Linux-Releasevorlage
für x86-64 oder ARM64 von Godot 4.8-stable mit angepasstem ELF-Laderpfad.
Unter ZOCKO/os/zge/game liegen der gemeinsame Regler, das Bauskript mit
Downloadquelle und Prüfsummen sowie die Lizenzhinweise in Godot.txt. Der Quellstand der Godot-Vorlage ist
https://github.com/godotengine/godot/tree/4.8-stable.

Das Pi-System enthält das Installationspaket für Kipu & Taro. Die PC-Fassung
lädt es nach Bestätigung im Store. Das eigenständige Spiel gehört nicht zum
Quellarchiv von ZOCKO OS. Im Spielpaket stehen die Nutzungsbedingungen in
RECHTE.md und die Lizenztexte der Drittkomponenten im Ordner Hinweise.

Für den Start von Kipu & Taro 1.7.0 auf x86-64-Prozessoren ohne AVX liefert
das PC-System die Bibliothek /usr/lib/zocko/kipu/skia-0.1.77.node mit.
ZOCKO/os/pc/kipu_canvas.py enthält die Bezugsadresse und die Prüfsumme
des unveränderten npm-Pakets. Die zugehörigen Lizenzhinweise stehen unter
ZOCKO/os/pc/kipu-canvas-NOTICE.txt und im System unter
/usr/share/licenses/kipu-canvas/NOTICE.txt.

## Inhalt und Grenzen

* RetroArch/Libretro-Quellen.zip enthält die geprüften Quellarchive von
  PCSX ReARMed, a5200, Gearcoleco und DOSBox Pure, die Bauanleitung und
  den PS1-Test. NOTICE.md nennt die Lizenzhinweise und den Play!-Quellstand.

* Pakete.tsv verknüpft {package_count} Paketdatensätze mit Ziel, Version,
  Lizenzangabe, vollständiger aports-Revision, URL des Paketrezepts und
  SHA-256 der verwendeten Alpine-Paketdatei.
* aports/ enthält {recipe_count} vollständige, auf die Revision festgelegte
  Paketverzeichnisse aus Alpine v3.25 als tar.gz mit APKBUILD, Konfiguration
  und Patches. Die Archive stammen vom offiziellen GitLab der Distribution.
  Die enthaltenen lokalen Quelldateien mit SHA-512 wurden gegen APKBUILD geprüft.
* Distfiles.tsv nennt die externen Quelldateien mit SHA-512 aus APKBUILD und
  der passenden Fundstelle beim Alpine-Quellenarchiv. Für rein lokale Pakete
  sind Datei, Prüfsumme und URL leer. Alle {count} verschiedenen externen Dateien
  waren bei der Erstellung im Index des Alpine-Mirrors verzeichnet.
  Archivierte Quellpakete können Firmware enthalten, die Hersteller nur als
  Binärdatei veröffentlichen.
* distfiles/ enthält die geprüften Originalarchive von Chiaki, Moonlight Qt
  mit den im Rezept genannten Unterprojekten und der verwendeten OpenSSL-Version.
  Für Premium liegen die Originalarchive von libqrencode und libseccomp bei.
  Die dazugehörigen Build-Rezepte und Patches stehen unter aports/.
  Für Chiaki 2.2.0 gilt laut Originaldatei Lizenzen/chiaki/chiaki/COPYING
  die GNU AGPL Version 3 mit zusätzlicher OpenSSL-Erlaubnis. Der Eintrag
  in Pakete.tsv gibt die abweichenden Metadaten von Alpine unverändert wieder.
  Der Kopplungshelfer verwendet die Registrierungsfunktionen aus diesem
  Originalarchiv. Bauanleitung, Quelltext und der Qt-Stil für Remote Play
  stehen unter ZOCKO/os/ps-pair/. Die Originaltexte zu Moonlight stehen
  unter Lizenzen/moonlight-qt/.
* Lizenzen/ enthält SPDX-Standardtexte sowie konkrete Hinweise aus ausgewählten
  Projekten, darunter Linux-Firmware einschließlich WHENCE und LICENSES,
  zusätzliche Raspberry-Pi-Firmware und Emulatoren. Geprüfte-Archive.tsv nennt
  die dafür vollständig geladenen und per SHA-512 kontrollierten Originalarchive.
  Die individuellen Kopierhinweise sämtlicher Projekte stehen in ihren Quellen.
* Debian/ enthält die vollständigen GRUB-Quellen samt Debian-Patches für
  grub2 {grub_version} mit signierter dsc-Datei und Debian-Lizenzhinweisen.
  SHA-256-Werte stammen aus dem signierten Debian-Quellpaketindex.
  Die drei angepassten BIOS-Texte stehen in ZOCKO/os/pc/brand-bios.py.
* ZOCKO/ enthält die Skripte und Änderungen für die Erstellung des Systems.
  Der zugehörige vollständige ZOCKO-Quellstand ist auf
  https://github.com/NexoWatt/ZOCKO/tree/v{os_version} vorgesehen.
  Für den Systembau gelten die Anweisungen in ZOCKO/os/README.md.
* RetroArch/Xbox-aarch64/ enthält die Quellen für die mitgelieferten Pi-Kerne
  xemu und Xenia Edge. Herkunft.tsv nennt die Originaladressen, die SHA-256-Werte
  vor und nach dem Verpacken und die Zuordnung zur geprüften Kernbibliothek.
  Siehe ZOCKO/os/extra-cores/NOTICE.md für die Bauanleitung und Grenzen der Zuordnung.

Dieses Begleitpaket enthält einen Abrufweg für die externen Quellen. Der
vollständige externe Bestand liegt auf dem Alpine-Mirror. Die Verfügbarkeit
kann sich ändern. Sichere die benötigten vollständigen Quellen und individuellen
Lizenzhinweise vor einer Weitergabe selbst. Dieser Index ersetzt keine Prüfung
der konkreten Weitergabebedingungen.

## Quellen prüfen und abrufen

Entpacke das ZIP in einen leeren Ordner. Prüfe den Hash des ZIP zunächst anhand
einer vertrauenswürdigen Referenz. Führe dann im entpackten Ordner aus.

```sh
sha256sum -c SHA256SUMS
python3 abrufen.py --check chiaki moonlight-qt openssl
python3 abrufen.py busybox libretro-fceumm
python3 abrufen.py --check busybox libretro-fceumm
```

Der vollständige Download benötigt mehrere GiB Platz und eine Internetverbindung.

```sh
python3 abrufen.py --all
python3 abrufen.py --check --all
```

Das Hilfsprogramm schreibt nach distfiles/ und führt keine heruntergeladenen
Skripte aus. Bei einer fehlenden Datei findest du die ursprüngliche Bezugsquelle
im APKBUILD des jeweiligen Paketverzeichnisses. Verwende nur Dateien, die mit
der angegebenen Prüfsumme übereinstimmen. Zum Übersetzen eines Alpine-Pakets
entpackst du das zugehörige aports-Archiv auf einem getrennten Alpine-Builder
für die angegebene Architektur. Verwende die geprüften Quellen als SRCDEST
mit den Werkzeugen der Distribution und kontrolliere das Rezept vorher.
Wie bei jedem Neuaufbau können Werkzeugversionen, externe Abhängigkeiten und
Zeitstempel zu abweichenden Binärdateien führen.
"""

def build(args):
    import slots
    cache = args.cache
    cache.mkdir(parents=True, exist_ok=True)
    entries = {"abrufen.py": FETCHER.encode()}
    # GPL sources for the exact libretro builds and signed Debian package references.
    runtime = args.pc.parent / "retro-runtime/notices"
    for arch in ("x86_64", "aarch64"):
        if not (runtime / arch).is_dir():
            raise ValueError("Fehlende Quellennachweise für RetroArch " + arch)
        for file in sorted((runtime / arch).rglob("*")):
            if file.is_file() and not file.is_symlink():
                entries["RetroArch/" + file.relative_to(runtime).as_posix()] = file.read_bytes()
    entries["RetroArch/Libretro-Quellen.zip"] = (args.pc.parent / "retro-archive/Quellen.zip").read_bytes()
    sys.path.insert(0, str(HERE / "extra-cores"))
    import xbox_sources
    entries.update(xbox_sources.source_entries(args.pi / "opt/zocko-retro/cores", cache / "xbox", obtain))
    records = sorted([*packages(args.pc,args.repo,"x86_64"), *packages(args.pi,args.repo,"aarch64")])
    by_source = sorted({(row[5],row[6],row[7],row[9]) for row in records})
    if len(records) < 700 or len(by_source) < 250:
        raise ValueError("Incomplete package database")
    print(len(records), "packages,", len(by_source), "source revisions", flush=True)
    entries["Pakete.tsv"] = tsv([("Ziel","Paket","Version","Architektur","Lizenz","Quellpaket","Bereich",
                                  "Revision","Projekt","Rezeptarchiv","Paket-SHA256"), *records])
    header = ("Quellpaket","Revision","Datei","SHA512","URL")
    rows = []
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        for record, (archive, files) in zip(by_source, pool.map(lambda row:get_recipe(cache,row),by_source)):
            entries["aports/"+archive.name] = archive.read_bytes()
            rows.extend(files or [(record[0],record[2],"","","")])
    index = obtain(cache/"distfiles", DIST).read_text()
    listed = {unquote(name) for name in re.findall(r'href="([^"]+)"',index)}
    names = {row[2] for row in rows if row[2]}
    if not names.issubset(listed):
        raise ValueError("Not listed at Alpine: "+str(names-listed))
    entries["Distfiles.tsv"] = tsv([header,*sorted(rows)])
    print(len(names), "distinct upstream files in Alpine index",flush=True)
    grub = [("Datei","SHA256","URL")]
    version, base, sources = grub_from_apt() if args.debian_apt else ("2.12-9+deb13u4", DEBIAN, GRUB)
    for name,checksum in sources.items():
        entries["Debian/"+name] = obtain(cache/name,base+name,checksum).read_bytes()
        grub.append((name,checksum,base+name))
    entries["Debian/Quellen.tsv"] = tsv(grub)
    entries["Debian/copyright"] = args.grub.read_bytes()
    spdx_files(obtain(cache/"spdx.tgz", SPDX, SPDX_HASH), records, entries)
    checked = []
    for row in sorted(rows):
        origin, _, name, expected, url = row
        if not name or (origin not in NOTICES and not (origin.startswith("libretro-") and origin!="libretro-database")):
            continue
        path = obtain(cache/"upstream"/name,url,expected,"sha512")
        if origin in BUNDLED_SOURCES:
            entries["distfiles/"+name] = path.read_bytes()
        if name.startswith("linux-firmware-") and (cache/"fw-notices.zip").exists() and digest(
                cache/"fw-notices.zip") == "5eb0e9950d1112b70c9ec8dc140661def935d11325bd96167b4f1efe4a2fc9eb":
            with ZipFile(cache/"fw-notices.zip") as notices:
                for file in notices.namelist():
                    entries[file] = notices.read(file)
        else:
            license_files(path, entries, "Lizenzen/"+origin, origin=="linux-firmware")
        checked.append(row)
    if not any("/WHENCE" in name for name in entries) or not any("/LICENSES/" in name for name in entries):
        raise ValueError("Missing Linux firmware license files")
    if not any(name.startswith("Lizenzen/sof-firmware/") and PurePosixPath(name).name.lower().startswith("licence.")
               for name in entries):
        raise ValueError("Missing Sound Open Firmware license files")
    if (not REMOTE_SOURCES.issubset({row[0] for row in checked})
            or b"Additional permission under GNU AGPL version 3 section 7" not in
            entries.get("Lizenzen/chiaki/chiaki/COPYING", b"")
            or not any(name.startswith("Lizenzen/moonlight-qt/moonlight-qt-") and name.endswith("/LICENSE")
                       for name in entries)):
        raise ValueError("Check Remote Play sources and license notices")
    entries["Geprüfte-Archive.tsv"] = tsv([header,*checked])
    for name in ["LICENSE","design/remote.js","design/mark.svg","design/type.svg","linux/update-public.pem","build.py","linux/launcher.py","linux/pcsetup.py",
                 "nativecores/probe_n64.py","nativecores/cores.json","linux/winegames.py","linux/heroicgames.py","linux/catalog.json","linux/console/session.py",
                 "linux/console/openbox.xml","linux/secureupdate.py","main.js","game.js","updates.js"]:
        entries["ZOCKO/"+name] = (HERE.parent/name).read_bytes()
    for path in sorted(HERE.rglob("*")):
        if path.name.casefold() in {"zocko-store.json", "zocko-party.json", "premium.json", "zocko-premium.json"}:
            continue
        if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts and path.suffix not in (
                ".p12", ".pem", ".key", ".img", ".xz", ".zst", ".pyc") and not path.name.startswith("."):
            entries["ZOCKO/os/"+path.relative_to(HERE).as_posix()] = path.read_bytes()
    entries["LIESMICH.md"] = GUIDE.format(os_version=slots.VERSION,grub_version=version,count=len(names),package_count=len(records),
                                          recipe_count=len(by_source)).encode()
    entries["SHA256SUMS"] = "".join(hashlib.sha256(data).hexdigest()+"  "+name+"\n"
                                     for name,data in sorted(entries.items())).encode()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        target = Path(tmp)/"source.zip"
        with ZipFile(target, "w") as archive:
            for name,data in sorted(entries.items()):
                if ".." in PurePosixPath(name).parts or "\\" in name or name.startswith("/"):
                    raise ValueError(name)
                archive.writestr(ZipInfo(name),data,compress_type=ZIP_DEFLATED)
        with ZipFile(target) as archive:
            if archive.testzip() is not None:
                raise ValueError("Invalid source ZIP")
        target.replace(args.output)
    print(args.output,len(entries),"members,",len(checked),"verified upstream archives,",digest(args.output))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pc", type=Path, required=True, help="x86_64 apk staging root")
    parser.add_argument("--pi", type=Path, required=True, help="aarch64 apk staging root")
    parser.add_argument("--repo", type=Path, required=True, help="packages.py cache/repo")
    parser.add_argument("--cache", type=Path, required=True, help="local source archive cache")
    parser.add_argument("--grub", type=Path, default=Path("/usr/share/doc/grub-common/copyright"))
    parser.add_argument("--debian-apt", action="store_true", help="match installed GRUB to verified Debian source indices")
    parser.add_argument("--output", type=Path, default=HERE.parent/"dist/ZOCKO-OS-Quellen.zip")
    build(parser.parse_args())
