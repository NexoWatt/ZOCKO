"""Restore pinned dependencies only. Never run scripts or application code from a release."""
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import publish

ROOT = Path(__file__).resolve().parents[1]
# This is a fixed dependency snapshot. Do not change it during version bumps.
BASE = "https://github.com/NexoWatt/ZOCKO/releases/download/v0.11.0/"
APK = "ZOCKO-0.11.0.apk"
PINS = {
    APK: "8f6acd8b90fe1f85479ce47e01e959c5c48de24ebe01f8d6cd07f11fe0ebc1c8",
    publish.CORES: "2a154ca9348e83783a758744856d426492ba997e5a87399c4d272a6f1be66147",
    publish.ANDROID_SRC: "de7b8feb3742d59df5657a3427e485a139a23e9d0dcc1a5cf5a80c8532a42ed2",
    publish.OS_SRC: "a54fa7ab34487c53da857ac72e6d0c9d601c593b8d473e5eafdf0a5934e84dff",
}


def snapshot(directory, name):
    limit = (256 if name == APK else 32) << 20
    path = directory / name
    if not path.exists():
        subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                        "--retry", "4", "--max-time", "300", "--max-filesize", str(limit),
                        "-o", str(path), BASE + name], check=True)
    if path.stat().st_size > limit or publish.file_digest(path) != PINS[name]:
        raise ValueError(f"Unexpected input archive: {name}")
    return path


def copy(archive, name, target, expected=None, limit=16 << 20):
    if (PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts or "\\" in name
            or archive.getinfo(name).file_size > limit):
        raise ValueError(name)
    data = archive.read(name)
    if expected and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Pin differs for {name}. Update the snapshot and pins together.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as file:
        file.write(data)


def winlator(source, dest):
    # The signing runner trusts the file list and hashes from the checkout only.
    with ZipFile(source) as archive:
        for name, sha in json.loads((ROOT / "windows64/sources.json").read_text()).items():
            copy(archive, "winlator/" + name, dest / "winlator" / name, sha)


def apps(directory):
    with ZipFile(snapshot(directory, publish.CORES)) as archive:
        for key, spec in json.loads((ROOT / "nativecores/cores.json").read_text()).items():
            for name, sha in ((key + ".zip", spec["archive_sha256"]), (spec["source"], spec["source_sha256"])):
                copy(archive, name, directory / "cores" / name, sha)
    winlator(snapshot(directory, publish.ANDROID_SRC), directory / "win64")


def runtime(directory, destination, arch):
    # This digest is pinned to the published, signed SHA256SUMS. CI needs no
    # mutable R2 image and no HTTP byte-range service. Extract only the fixed
    # runtime payload. Rebuild the app, its adapters and Winlator from source.
    with ZipFile(snapshot(directory, APK)) as apk:
        if arch == "runtime64":
            assets = destination / "assets/win64"
            libs = destination / "lib/arm64-v8a"
            if (apk.read("assets/win64/libmap.json") != (ROOT / "windows64/libmap.json").read_bytes()
                    or apk.read("assets/win64/SOURCES.txt") != (ROOT / "windows64/SOURCES.txt").read_bytes()):
                raise ValueError("Update the Win64 runtime pin and source specifications together")
            count = len(set(json.loads((ROOT / "windows64/libmap.json").read_text()).values()))
            for name in ["libbox64.so"] + [f"libzwin{i:03}.so" for i in range(count)]:
                copy(apk, "lib/arm64-v8a/" + name, libs / name, limit=32 << 20)
            for name in ("alsa.conf", "libs.txt", "wine.zip", "prefix.zip"):
                copy(apk, "assets/win64/" + name, assets / name, limit=128 << 20)
        else:
            if apk.read("assets/windows/licenses/SOURCES.txt") != (ROOT / "windows/SOURCES.txt").read_bytes():
                raise ValueError("Update the Win32 runtime pin and source specifications together")
            for name in ("boxedwine.js", "boxedwine.wasm", "boxedwine.css", "boxedwine-shell.js", "fsfs.js"):
                copy(apk, "assets/windows/" + name, destination / name)
            for label in ("AsmJit", "Boxedwine", "Emscripten", "SDL", "SIMDe", "SoftFloat", "libudfread", "zlib"):
                name = "licenses/" + label + ".txt"
                copy(apk, "assets/windows/" + name, destination / name)
            copy(apk, "assets/windows/wine.zip", destination / "wine.zip", limit=96 << 20)
    print(f"{arch} restored from verified {APK}")


def extra_recipes(directory, recipes, supplied=()):
    with ZipFile(recipes) as archive:
        for name in archive.namelist():
            if not re.fullmatch(r"[a-zA-Z0-9._+~-]+--[0-9a-f]{40}\.tar\.gz", name):
                raise ValueError("Invalid Alpine recipe path")
            if name not in supplied:
                copy(archive, name, directory / "sources" / name)


def system(directory):
    # Extra build recipes for the new console packages, pinned by Alpine's
    # source revisions. No APKBUILD script is executed or imported.
    recipes = ROOT / "packaging-tools/alpine-recipes.zip"
    if publish.file_digest(recipes) != "6737e46f384bc628bd4751dc65dcdd6a6ce89f59a065865e84afb86261cec953":
        raise ValueError("Unexpected Alpine recipes")
    extra_recipes(directory, recipes)
    # Original Alpine aports archives for Chiaki, Moonlight, Qt/SDL and the
    # optional PC video decoders. No executables or credentials in this cache.
    encoded = (ROOT / "packaging-tools/alpine-remote.b64").read_bytes()
    remote = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(remote).hexdigest() != "e56541511cd1cc5c6a2fd19f870461f5c7c27d64bdc81fce2de8deb1181c73fb":
        raise ValueError("Unexpected Alpine Remote Play recipes")
    extra_recipes(directory, io.BytesIO(remote))
    # Repacked text files from github.com/alpinelinux/aports, unchanged at
    # community/mesa-demos 6bd45b53fb316dc01bda59f5feaf1e127eb64f22 and
    # main/vulkan-tools 9a5ab7effde3f07f7f335db1e674f1bca7d07e11.
    # Only the matching revisions from the signed APK index use this cache.
    encoded = (ROOT / "packaging-tools/alpine-graphics.b64").read_bytes()
    graphics = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(graphics).hexdigest() != "9c34f5ee3cec0fcbd74b04a7ab253e20ac505a6a68bbc484fc72ee7f794438c7":
        raise ValueError("Unexpected Alpine graphics recipes")
    extra_recipes(directory, io.BytesIO(graphics))
    # BlueZ activates NetworkManager's Bluetooth plugin (libmm-glib).
    # Preserve the original Alpine recipes for modemmanager and py3-dbus.
    encoded = (ROOT / "packaging-tools/alpine-bluetooth.b64").read_bytes()
    bluetooth = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(bluetooth).hexdigest() != "8514a56c451f3bbb05ece5d10d2ffcfa5689639dbc0a058e142a69deb3beb7d8":
        raise ValueError("Unexpected Alpine Bluetooth recipes")
    extra_recipes(directory, io.BytesIO(bluetooth))
    # The OS return bar adds one source recipe. Preserve Alpine's original
    # main/py3-gobject3 archive as text so CI does not depend on GitLab access.
    # os/sources.py selects it only for this exact signed APK index revision.
    revision = "6497aa90f4ab609a8d7f3b6ea8ab81718975b3c6"
    encoded = (ROOT / "packaging-tools/alpine-py3-gobject3.b64").read_bytes()
    recipe = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(recipe).hexdigest() != "a3fa6bdf5b9aa54749a819c4008156734d4c2244def60dba829c6ed420fabcb8":
        raise ValueError("Unexpected Alpine py3-gobject3 recipe")
    with (directory / "sources" / f"py3-gobject3--{revision}.tar.gz").open("xb") as file:
        file.write(recipe)
    # Use exact revision-specific recipe archives where available. os/sources.py
    # retrieves new revisions from Alpine and recomputes the kit from actual APKs.
    base_recipes = set()
    with ZipFile(snapshot(directory, publish.OS_SRC)) as archive:
        for name in archive.namelist():
            if re.fullmatch(r"aports/[a-zA-Z0-9._+~-]+--[0-9a-f]{40}\.tar\.gz", name):
                recipe = PurePosixPath(name).name
                copy(archive, name, directory / "sources" / recipe)
                base_recipes.add(recipe)
    # Repacked text files from github.com/alpinelinux/aports, unchanged at
    # main/apk-tools 1ab06b81452f9ddca1beed16552c2244afe2fac1 and
    # main/alpine-keys b9f23becced4d7b3ccc0fa0f28530243ccd314a0.
    # Only the matching revisions from the signed APK index use this cache.
    encoded = (ROOT / "packaging-tools/alpine-games.b64").read_bytes()
    games = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(games).hexdigest() != "7dcc22c85a2042828fcc9d10b092b5cca2077decc89068287bd66806ecdcc2a4":
        raise ValueError("Unexpected Alpine games recipes")
    # The pinned base already carries some of these exact source revisions.
    # Prefer those original archives. Never overwrite or trust a file found
    # on disk merely because the name happens to match.
    extra_recipes(directory, io.BytesIO(games), supplied=base_recipes)
    # ARM64 Flatpak uses community/onetbb at Alpine revision
    # 5d916651b9d6cc8d0866cafd8cf0c3722e6af4a9. Repacked from
    # github.com/alpinelinux/aports, preserving APKBUILD and all four local
    # files. get_recipe validates their SHA-512 entries against the recipe.
    encoded = (ROOT / "packaging-tools/alpine-onetbb.b64").read_bytes()
    onetbb = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(onetbb).hexdigest() != "78a252a074ecc831f4c99388e0c5fb2560aab4ec6607b563b153969949721305":
        raise ValueError("Unexpected Alpine oneTBB recipe")
    extra_recipes(directory, io.BytesIO(onetbb), supplied=base_recipes)
    # Reuse the exact main/iw aports archive from ZOCKO-OS-Quellen.zip
    # v0.12.1, SHA-256 93b54ab29df292a7878903f8abab2b8bc9c097ed74e90090f6ee0a7481193ebd.
    # A different revision in the signed APK index still requires a new source.
    encoded = (ROOT / "packaging-tools/alpine-iw.b64").read_bytes()
    wireless = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(wireless).hexdigest() != "fc28ae9c17c3f18b5b16a9ec9f5cf7148943f2f2cba81e49c8819c95401cba47":
        raise ValueError("Unexpected Alpine iw recipe")
    extra_recipes(directory, io.BytesIO(wireless), supplied=base_recipes)
    # Original Alpine GitLab aports archives for the two Premium dependencies.
    # As with iw, only an exact match to the signed package revision is used.
    encoded = (ROOT / "packaging-tools/alpine-premium.b64").read_bytes()
    premium = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(premium).hexdigest() != "2ac3f601fa01b9093020e4fb2ca4b0820e8f9c48906a207486c28d7d9c1eef77":
        raise ValueError("Unexpected Alpine Premium recipes")
    extra_recipes(directory, io.BytesIO(premium), supplied=base_recipes)
    # Upstream Alpine aports archive for main/musl 1.2.6-r9. Keep the
    # original bytes for this revision only. Newer APK revisions still
    # require their own source recipe, as checked by os/sources.py.
    revision = "f38c79623bcab99467ca6e99bc76a85f6bdd0ba7"
    encoded = (ROOT / "packaging-tools/alpine-musl.b64").read_bytes()
    musl = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(musl).hexdigest() != "8db686039f787c37f0d2a0871aeb483b3d6d5d9c6a032f3ab7d82dff737277c1":
        raise ValueError("Unexpected Alpine musl recipe")
    recipe = f"musl--{revision}.tar.gz"
    if recipe not in base_recipes:
        with (directory / "sources" / recipe).open("xb") as file:
            file.write(musl)

    # Unchanged main/sqlite 3.54.1-r2 recipe and all three patches from
    # github.com/alpinelinux/aports, tree d46a89fb03bc88307967898add60e9038c011411.
    # Only for the exact revision in the signed index. os/sources.py checks
    # all local SHA-512 entries against APKBUILD without executing it.
    revision = "eb623da36d9671a3ad661a25d452ce217787c614"
    encoded = (ROOT / "packaging-tools/alpine-sqlite.b64").read_bytes()
    sqlite = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(sqlite).hexdigest() != "25511b246c9f8ba8b10e68d006147aaf9b7fe85062daa50dbceb58754456deba":
        raise ValueError("Unexpected Alpine sqlite recipe")
    recipe = f"sqlite--{revision}.tar.gz"
    if recipe not in base_recipes:
        with (directory / "sources" / recipe).open("xb") as file:
            file.write(sqlite)
    # Repacked, unchanged APKBUILDs from github.com/alpinelinux/aports.
    # GitLab's archive endpoint can return HTTP 418. Only prime these exact
    # revisions. os/sources.py checks the upstream SHA-512 and extracts notices.
    # SOF 2026.09.2-r0, blob 0b3292e7e874831e3893e797bca41864d02c4080.
    pinned_recipe(directory / "sources", "sof-firmware", "551996b7e20b4e802af09b6a38f23097d5556a24",
                  "b8ce7a96ae8436302788b2eb09de1ff7e1a3c283019de991343da096215edbff")
    # community/libva-utils 2.24.0-r0, blob 4c7b59659ac0713698857d536e05e200e7560c6e.
    pinned_recipe(directory / "sources", "libva-utils", "eae0c5eddcb26fa25049881c0e2a22286d384889",
                  "44ddaba0b1b10d100d463d850166715454dfebc78804edf189f68ec9fb49dda1")


def pinned_recipe(folder, name, revision, expected):
    encoded = (ROOT / f"packaging-tools/alpine-{name}.b64").read_bytes()
    data = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected Alpine {name} recipe")
    path = folder / f"{name}--{revision}.tar.gz"
    if not path.exists():
        with path.open("xb") as file:
            file.write(data)


def refresh():
    ver = publish.version()[0]
    apk = ROOT / "dist" / f"ZOCKO-{ver}.apk"
    source = ROOT / "dist" / publish.ANDROID_SRC
    for path in (apk, source):
        publish.stamp(path)
    with tempfile.TemporaryDirectory() as cache:
        winlator(source, Path(cache))
        subprocess.run([sys.executable, "-B", str(ROOT / "android/runtime_sources.py"),
                        str(apk), str(source), "--cache", cache], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["refresh-android"]:
        refresh()
    elif len(sys.argv) == 4 and sys.argv[1] in ("runtime32", "runtime64"):
        runtime(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[1])
    else:
        {"apps": apps, "os": system}[sys.argv[1]](Path(sys.argv[2]))
