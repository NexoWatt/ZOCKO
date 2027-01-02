"""Bind a publication to the signed-off repository state. Never write tags here."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import publish

PLAN = "release-plan.json"
CHANNELS = ("Beta", "Stabil")
MODES = ("Probelauf", "Schluesseltest", *CHANNELS)
MANIFEST = "android/AndroidManifest.xml"
NS = "{http://schemas.android.com/apk/res/android}"
# Only current package identifiers. Do not edit historical tests, bootstrap
# archives, docs/ fallback URLs or signing fingerprints.
SOURCES = """Makefile android/AndroidManifest.xml android/src/org/zocko/launcher/MainActivity.java
linux/launcher.py main.js os/KARTE.txt os/build.sh os/card/prepare.py os/menu/system.js os/slots.py os/README.md
packaging-tools/build_deb.py packaging-tools/linux_zip.py packaging-tools/release.py
packaging-tools/sd_pack.py packaging-tools/zip_start.py updates.js SPIELE.md""".split()


def number(version):
    if not isinstance(version, str) or not re.fullmatch(publish.VERSION, version):
        raise ValueError("Versionsnummer im Format 0.11.1 ohne v angeben.")
    return tuple(map(int, version.split(".")))


def stage(root, version, channel, current):
    previous, code = current
    if number(version) <= number(previous) or channel not in CHANNELS or not 0 < int(code) < 2100000000:
        raise ValueError("Höhere Versionsnummer und gültiger Kanal erforderlich.")
    updated = {}
    new_code = str(int(code) + 1)
    for name in SOURCES:
        path = root / name
        source = path.read_text("utf-8")
        if previous not in source:
            raise ValueError("Veraltete Versionsangabe in " + name)
        source = source.replace(previous, version)
        if name == MANIFEST:
            marker = f'android:versionCode="{code}"'
            if source.count(marker) != 1:
                raise ValueError("Android-Versionscode fehlt.")
            source = source.replace(marker, f'android:versionCode="{new_code}"')
        updated[path] = source
    for name in ["README.md", "LIESMICH.txt", "linux/README.md"]:
        path = root / name
        source = path.read_text("utf-8")
        for marker in ["ZOCKO-" + previous, "ZOCKO-SD-" + previous, "zocko_" + previous, "ZOCKO " + previous + "   /"]:
            source = source.replace(marker, marker.replace(previous, version))
        updated[path] = source
    plan = {"version": version, "androidCode": int(new_code), "channel": channel}
    updated[root / PLAN] = json.dumps(plan, indent=2) + "\n"
    for path, text in updated.items():
        path.write_text(text, "utf-8")
    print(f"GALAXIO OS {version} · {channel} · Android {new_code}. Änderungen vor dem Commit prüfen.")


def choose(event, manual, plan, current):
    version, code = current
    number(version)
    if not 0 < int(code) <= 2100000000:
        raise ValueError("Android-Versionscode ungültig.")
    if event == "workflow_dispatch" and manual in MODES:
        return manual
    if event == "push" and not manual and isinstance(plan, dict):
        channel = plan.get("channel")
        if channel in CHANNELS and plan == dict(version=version, androidCode=int(code), channel=channel):
            return channel
    raise ValueError("Freigabeplan, Android-Version und Kanal stimmen nicht überein.")


def preflight(version, code):
    # A release across both channels must advance the app code as well as the version.
    tags = publish.run("gh", "api", "--hostname", "github.com", "--paginate",
                       f"repos/{publish.REPO}/releases", "--jq", ".[].tag_name").splitlines()
    tags = [t for t in tags if re.fullmatch("v" + publish.VERSION, t)]
    if not tags:
        raise ValueError("Referenzversion fehlt.")
    prior = max(tags, key=lambda tag: number(tag[1:]))
    if number(version) <= number(prior[1:]):
        raise ValueError(f"{prior} ist bereits vergeben. Für einen Test Probelauf wählen.")
    xml = publish.run("gh", "api", "--hostname", "github.com",
                      "-H", "Accept: application/vnd.github.raw+json",
                      f"repos/{publish.REPO}/contents/{MANIFEST}?ref={prior}")
    previous = ET.fromstring(xml)
    if previous.get(NS+"versionName") != prior[1:] or int(previous.attrib[NS+"versionCode"]) >= int(code):
        raise ValueError("Der Android-Versionscode muss gegenüber dem letzten Release steigen.")
    refs = publish.api(f"git/matching-refs/tags/v{version}")
    if any(x["ref"] == f"refs/tags/v{version}" for x in refs):
        raise ValueError("Tag bereits vorhanden.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", metavar="VERSION")
    parser.add_argument("--channel", choices=CHANNELS)
    args = parser.parse_args()
    current = publish.version()
    if args.prepare and args.channel:
        stage(publish.ROOT, args.prepare, args.channel, current)
        return
    if args.prepare or args.channel:
        parser.error("--prepare VERSION und --channel Beta oder Stabil gemeinsam angeben.")
    if (publish.REPO not in publish.REPOSITORIES or os.getenv("GITHUB_REPOSITORY_ID") != publish.REPOSITORY_ID
            or os.getenv("GITHUB_REPOSITORY") != publish.REPO or os.getenv("GITHUB_REF") != "refs/heads/main"
            or os.environ["GITHUB_SHA"] != publish.run("git", "rev-parse", "HEAD")
            or publish.api("commits/main")["sha"] != os.environ["GITHUB_SHA"]):
        raise ValueError("Nur der aktuelle GALAXIO-Hauptzweig darf fortfahren.")
    event = os.environ["GITHUB_EVENT_NAME"]
    plan = json.loads((publish.ROOT / PLAN).read_text("utf-8")) if event == "push" else None
    mode = choose(event, os.getenv("MANUAL", ""), plan, current)
    if mode in CHANNELS:
        preflight(*current)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        print("mode=" + mode, file=output)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as note:
        print(f"## {mode} · GALAXIO OS {current[0]} · Android {current[1]}\n", file=note)
        print(f"Geprüfter Hauptzweig · [{os.environ['GITHUB_SHA'][:10]}]"
              f"(https://github.com/{publish.REPO}/commit/{os.environ['GITHUB_SHA']})", file=note)
        print("Nur bei Beta und Stabil folgt nach der persönlichen Freigabe eine Veröffentlichung.", file=note)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Abbruch: {error}")
