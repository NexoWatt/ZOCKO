#!/usr/bin/python3 -I
"""Signed desktop updates. No URLs, commands or local paths accepted from the UI.

The DEB installs a separate root-owned copy of this module as a Polkit helper.
It accepts a DEB stream on stdin. All validation is repeated on a private copy
after authentication, so no unprivileged user can swap files before installation.
"""
import base64
import json
from http.client import HTTPSConnection, HTTPException
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from zipfile import ZipFile, BadZipFile

PROJECTS = ("NexoWatt/GALAXIO", "NexoWatt/ZOCKO")
KEY = Path(__file__).with_name("update-public.pem")
DEB_KEY = Path("/usr/share/zocko/linux/update-public.pem")
LIMIT = {"DEB": 256 << 20, "ZIP": 1024 << 20}
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"
CDN = {"release-assets.githubusercontent.com", "objects.githubusercontent.com",
       "github-releases.githubusercontent.com"}


class UpdateError(Exception):
    """Only these messages are shown to the user."""


class RepositoryRateLimit(HTTPException):
    pass


def release_project():
    """Only a missing new repository permits probing the legacy name."""
    for project in PROJECTS:
        connection = HTTPSConnection("api.github.com", timeout=5)
        try:
            connection.request("GET", "/repos/" + project, headers={
                "User-Agent": "GALAXIO", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            })
            with connection.getresponse() as response:
                if project == PROJECTS[0] and response.status == 404:
                    continue
                if response.status in (403, 429):
                    raise RepositoryRateLimit
                if response.status != 200:
                    raise HTTPException
                raw = response.read(128 * 1024 + 1)
                if len(raw) > 128 * 1024:
                    raise ValueError
                data = json.loads(raw.decode("utf-8"))
                if (not isinstance(data, dict) or data.get("id") != 1512853468
                        or data.get("full_name") != project or not isinstance(data.get("owner"), dict)
                        or data["owner"].get("id") != 237103456):
                    raise ValueError
                return project
        finally:
            connection.close()
    raise HTTPException


def copy_limited(source, target, maximum, deadline, report=None):
    total = 0
    with target.open("xb") as out:
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError
            chunk = source.read(min(256 << 10, maximum + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > maximum:
                raise UpdateError("Das Update überschreitet die zulässige Größe.")
            out.write(chunk)
            if report:
                report(f"Download läuft · {total // (1 << 20)} MiB geladen")
    if not total:
        raise UpdateError("Der Download ist leer.")
    return total


def fetch(url, target, maximum, deadline, report=None):
    """Only GitHub and its HTTPS release CDN. No credentials or proxy settings."""
    for hop in range(4):
        dest = urlsplit(url)
        if (dest.scheme != "https" or dest.fragment or not dest.path.startswith("/")
                or dest.netloc not in (CDN if hop else {"github.com"})):
            raise UpdateError("Unzulässiges Downloadziel. Update abgebrochen.")
        connection = HTTPSConnection(dest.netloc, timeout=20)
        try:
            path = dest.path + ("?" + dest.query if dest.query else "")
            connection.request("GET", path, headers={"User-Agent": "GALAXIO"})
            with connection.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    url = response.getheader("Location", "")
                    continue
                if response.status != 200:
                    raise HTTPException
                length = response.getheader("Content-Length")
                if length is not None and not 0 < int(length) <= maximum:
                    raise UpdateError("Die Paketgröße ist ungültig.")
                size = copy_limited(response, target, maximum, deadline, report)
                if length is not None and size != int(length):
                    raise HTTPException
                return
        finally:
            connection.close()
    raise HTTPException


def verify(package, signature, key):
    if not Path("/usr/bin/openssl").is_file() or not key.is_file():
        raise UpdateError("Für Updates werden OpenSSL und der Prüfschlüssel von GALAXIO OS benötigt.")
    result = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-verify", str(key),
                             "-signature", str(signature), str(package)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=120)
    if result.returncode:
        raise UpdateError("Die Signatur ist ungültig. Das Update wurde verworfen.")


def deb_identity(package, version):
    info = subprocess.check_output(["/usr/bin/dpkg-deb", "--show",
                                    "--showformat=${Package} ${Version} ${Architecture}", str(package)],
                                   text=True, timeout=20, stderr=subprocess.DEVNULL)
    if info != f"zocko {version} all":
        raise UpdateError("Das Debian-Paket passt nicht zur angebotenen Version.")


def zip_identity(package, version):
    try:
        with ZipFile(package) as archive:
            names = archive.namelist()
            if (len(names) != len(set(names)) or "__main__.py" not in names or
                    archive.getinfo("linux/launcher.py").file_size > (2 << 20)):
                raise ValueError
            data = archive.read("linux/launcher.py").decode("utf-8")
            if re.findall(r'^VERSION\s*=\s*"([^"]+)"\s*$', data, re.M) != [version]:
                raise ValueError
    except (ValueError, KeyError, BadZipFile) as exc:
        raise UpdateError("Das ZIP-Paket passt nicht zur angebotenen Version.") from exc


def install(kind, version, url, report):
    if kind not in LIMIT or not re.fullmatch(VERSION, version):
        raise UpdateError("Ungültiges Update.")
    name = f"zocko_{version}_all.deb" if kind == "DEB" else f"ZOCKO-{version}.zip"
    sources = {f"https://github.com/{project}/releases/download/{tag}/{name}": project
               for project in PROJECTS for tag in (version, "v"+version)}
    if url not in sources or sources[url] != release_project():
        raise UpdateError("Ungültige Paketadresse.")
    deadline = time.monotonic() + 1200
    with tempfile.TemporaryDirectory(prefix="zocko-update-") as work:
        package, signature = Path(work) / name, Path(work) / "signature"
        fetch(url+".sig", signature, 1024, deadline)
        fetch(url, package, LIMIT[kind], deadline, report)
        report("GALAXIO OS prüft die Signatur und die Paketversion …")
        verify(package, signature, KEY)
        if kind == "DEB":
            deb_identity(package, version)
            if not Path("/usr/bin/pkexec").is_file():
                raise UpdateError("Für die grafische Freigabe fehlt pkexec.")
            report("Bestätige die Installation im Systemdialog.")
            argv = ["/usr/bin/pkexec", "--disable-internal-agent", "/usr/lib/zocko/update-deb",
                    version, base64.b64encode(signature.read_bytes()).decode("ascii")]
            with package.open("rb") as stream:
                # The package manager must finish even if its authentication
                # or post-install scripts take longer than expected.
                rc = subprocess.run(argv, stdin=stream, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL).returncode
            if rc:
                raise UpdateError("Installation abgebrochen oder fehlgeschlagen. Prüfe die Paketverwaltung und die Freigabe.")
        else:
            zip_identity(package, version)
            report("GALAXIO OS wird im Benutzerkonto aktualisiert …")
            result = subprocess.run([sys.executable, "-I", str(package)], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if result.returncode:
                raise UpdateError("Installation fehlgeschlagen. Prüfe Schreibrechte und Speicherplatz.")


def privileged(version, signature_text):
    if os.getuid() != 0 or os.geteuid() != 0 or not re.fullmatch(VERSION, version):
        raise ValueError
    if len(signature_text) > 1400:
        raise ValueError
    # Ignore all inherited paths and avoid using user-controlled directories.
    os.environ.clear()
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LC_ALL="C", DEBIAN_FRONTEND="noninteractive")
    os.chdir("/")
    with tempfile.TemporaryDirectory(prefix="zocko-deb-", dir="/var/tmp") as tmp:
        package, sig = Path(tmp) / "update.deb", Path(tmp) / "signature"
        sig.write_bytes(base64.b64decode(signature_text, validate=True))
        copy_limited(sys.stdin.buffer, package, LIMIT["DEB"], time.monotonic()+120)
        verify(package, sig, DEB_KEY)
        deb_identity(package, version)
        current = subprocess.check_output(["/usr/bin/dpkg-query", "-W", "-f=${Version}", "zocko"],
                                          text=True, timeout=10)
        subprocess.run(["/usr/bin/dpkg", "--compare-versions", version, "gt", current], check=True)
        subprocess.run(["/usr/bin/apt-get", "--no-remove", "--no-install-recommends", "-y",
                        "install", str(package)], stdin=subprocess.DEVNULL, check=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(1)
    try:
        privileged(*sys.argv[1:])
    except (OSError, ValueError, UpdateError, subprocess.SubprocessError):
        sys.exit(1)
