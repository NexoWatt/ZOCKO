"""Prüft die ZOCKO-Pakete lokal. Nur --publish kontaktiert GitHub."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).resolve().parents[1]
REPO = "NexoWatt/ZOCKO"
TEST_CERT = "c25cac48b92e8dba4b115c194910a0750c0fabd68ce4c3cdad807babc014565a"
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"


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


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_zip(z, prefix=""):
    names = z.namelist()
    require(len(names) == len(set(names)), "Doppelter ZIP-Eintrag")
    sums = prefix + "SHA256SUMS"
    expected = []
    for name in names:
        require(name.startswith(prefix) and not name.startswith("/") and ".." not in name.split("/"),
                "Ungültiger ZIP-Pfad")
        if not name.endswith("/") and name != sums:
            expected.append(f"{digest(z.read(name))}  {name[len(prefix):]}")
    require(expected and sorted(expected) == sorted(z.read(sums).decode("ascii").splitlines()),
            f"Prüfsummen fehlerhaft in {z.filename}")


def prepare(folder, publishing=False):
    manifest = ET.parse(ROOT / "android/AndroidManifest.xml").getroot()
    ns = "{http://schemas.android.com/apk/res/android}"
    ver, code = manifest.attrib[ns+"versionName"], manifest.attrib[ns+"versionCode"]
    require(re.fullmatch(VERSION, ver) and code.isdigit(), "Ungültige Versionsnummer")
    linux = (ROOT / "linux/launcher.py").read_text(encoding="utf-8")
    require(f"const current='{ver}';" in (ROOT / "updates.js").read_text(encoding="utf-8"),
            "Update-Ansicht und Android-Version weichen voneinander ab")
    require(re.search(r'^VERSION\s*=\s*"' + re.escape(ver) + r'"\s*$', linux, re.M),
            "Linux- und Android-Version weichen voneinander ab")
    apk, bundle = f"ZOCKO-{ver}.apk", f"ZOCKO-{ver}.zip"
    deb, sd = f"zocko_{ver}_all.deb", f"ZOCKO-SD-{ver}.zip"
    # Work on private copies so a parallel build cannot replace checked uploads.
    files = [folder / n for n in (apk, bundle, deb, sd)]
    for dest in files:
        src = ROOT / "dist" / dest.name
        require(src.is_file() and not src.is_symlink() and src.stat().st_size, f"Fehlt oder ungültig: {src}")
        shutil.copyfile(src, dest)

    certs = run(android_tool("apksigner"), "verify", "--print-certs", folder / apk)
    expected = os.getenv("ZOCKO_RELEASE_CERT_SHA256", "")
    actual = re.findall(r"^Signer #\d+ certificate SHA-256 digest: (\S+)", certs, re.M)
    require(len(actual) == 1, "Genau ein Signaturzertifikat erforderlich.")
    if publishing or expected:
        require(re.fullmatch("[0-9a-f]{64}", expected), "ZOCKO_RELEASE_CERT_SHA256 fehlt oder ist ungültig.")
        require(actual == [expected], "Die APK hat nicht das erwartete Signaturzertifikat.")
        require(expected != TEST_CERT and "CN=ZOCKO Local Test" not in certs,
                "Testzertifikate sind für die Veröffentlichung gesperrt.")
    else:
        print("Nur lokaler Test. APK-Signatur gültig, kein Freigabezertifikat vorgegeben.")
    info = run(android_tool("aapt2"), "dump", "badging", folder / apk)
    require(info.startswith(f"package: name='org.zocko.launcher' versionCode='{code}' versionName='{ver}'"),
            "APK-Paket oder Android-Version abweichend")
    fields = run("dpkg-deb", "--show", "--showformat=${Package} ${Version} ${Architecture}", folder / deb)
    require(fields == f"zocko {ver} all", "Falsches Debian-Paket oder falsche Version")
    with ZipFile(folder / sd) as z:
        check_zip(z, "ZOCKO/")
    with ZipFile(folder / bundle) as z, ZipFile(folder / apk) as app:
        check_zip(z)
        for name in (apk, deb, sd):
            require(z.read(name) == (folder / name).read_bytes(), f"Abweichung im Gesamtpaket: {name}")
        require(z.read("web/starter.zip") == app.read("assets/starter.zip") == z.read(sd),
                "SD-Pakete weichen voneinander ab")
        require(z.read("web/index.html") == z.read("android/assets/index.html") == app.read("assets/index.html"),
                "Oberflächen weichen voneinander ab")
        require(z.read("linux/catalog.json") == z.read("android/assets/catalog.json") == app.read("assets/catalog.json"),
                "Systemkataloge weichen voneinander ab")
        require(z.read("__main__.py") == z.read("packaging-tools/zip_start.py"), "ZIP-Starter weicht ab")
        generated = {"web/index.html", "android/assets/index.html", "web/starter.zip", "android/assets/catalog.json"}
        sources = set(z.namelist()) - generated - {apk, deb, sd, "__main__.py", "SHA256SUMS"}
        tracked = set(run("git", "ls-files", "-z", "--others", "--cached", "--exclude-standard").split("\0"))
        require(sources <= tracked and "android/AndroidManifest.xml" in sources, "Unerwartete ZIP-Quellen")
        for name in sources:
            require(z.read(name) == (ROOT / name).read_bytes(), f"Veraltete ZIP-Quelle: {name}")
    checksum = folder / "SHA256SUMS"
    checksum.write_text("".join(f"{digest(p.read_bytes())}  {p.name}\n" for p in files), encoding="ascii")
    print(checksum.read_text(encoding="ascii"), end="")
    return "v"+ver, files+[checksum]


def api(path):
    return json.loads(run("gh", "api", "--hostname", "github.com", f"repos/{REPO}/{path}"))


def target(tag):
    refs = api(f"git/matching-refs/tags/{tag}")
    ref = f"tags/{tag}" if any(t["ref"] == f"refs/tags/{tag}" for t in refs) else "heads/main"
    commit = api(f"commits/{ref}")
    require(re.fullmatch("[a-f0-9]{40}", commit["sha"]) and
            commit["commit"]["tree"]["sha"] == run("git", "rev-parse", "HEAD^{tree}"),
            f"Dateibaum von {ref} weicht von HEAD ab")
    return commit["sha"]


def publish(tag, files):
    require(not run("git", "status", "--porcelain"), "Bitte im sauberen Git-Arbeitsbaum veröffentlichen.")
    sha = target(tag)
    repo = ["--repo", "github.com/"+REPO]
    stable = run("gh", "api", "--hostname", "github.com", "--paginate", f"repos/{REPO}/releases",
                   "--jq", '.[] | select(.draft == false and .prerelease == false) | .tag_name')
    for prior in stable.splitlines():
        if re.fullmatch("v?"+VERSION, prior):
            require(tuple(map(int, prior.lstrip("v").split("."))) < tuple(map(int, tag[1:].split("."))),
                    f"Bereits eine gleiche oder neuere Veröffentlichung vorhanden: {prior}")
    def release_id():
        return run("gh", "api", "--hostname", "github.com", "--paginate", f"repos/{REPO}/releases",
                   "--jq", f'.[] | select(.tag_name == "{tag}") | .id')

    require(not release_id(), "Für diesen Tag existiert bereits ein Release oder Entwurf.")
    run("gh", "release", "create", tag, *repo, "--target", sha, "--draft", "--title", "ZOCKO "+tag,
        "--notes", "Android, Linux, SD-Karte und Gesamtpaket. Prüfsummen in SHA256SUMS.", *files)
    rid = release_id()
    require(rid.isdigit(), "Ungültige Entwurfs-ID")
    draft = api("releases/"+rid)
    require(draft["draft"] and not draft["prerelease"] and draft["tag_name"] == tag
            and draft["target_commitish"] == sha, "Unerwarteter Entwurf oder Ziel-Commit")
    uploaded = [(a["name"], a["size"], a["digest"]) for a in draft["assets"] if a["state"] == "uploaded"]
    expected = [(p.name, p.stat().st_size, "sha256:"+digest(p.read_bytes())) for p in files]
    require(len(draft["assets"]) == len(files) and sorted(uploaded) == sorted(expected),
            "Entwurf unvollständig oder Prüfsummen falsch")
    require(target(tag) == sha, "Ziel-Commit hat sich während des Uploads geändert")
    run("gh", "release", "edit", tag, *repo, "--target", sha, "--draft=false", "--latest")
    print(f"https://github.com/{REPO}/releases/tag/{tag}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--publish", action="store_true", help="Geprüften Build auf GitHub veröffentlichen")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tag, files = prepare(Path(work), publishing=args.publish)
        if args.publish:
            publish(tag, files)
        else:
            print(f"{tag} lokal geprüft. Kein Kontakt zu GitHub.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, ET.ParseError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Abbruch: {error}") from None
