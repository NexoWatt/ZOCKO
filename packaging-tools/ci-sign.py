"""Sign only the 12 packages from a separate build job, without release credentials."""
import argparse
import base64
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

# Also work under python -I. Never add dist/ or any unpacked package to the path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish

CERT = "4fe3c2c29ab18386ae959e61b7c50baff637a6898fec5d9d5cf3ca3ede6118f8"
ROOT = publish.ROOT
DIST = ROOT / "dist"
TOOLS = ROOT / "packaging-tools"
ARCHIVE = "ZOCKO_SIGNING_ZIP_B64"
PASSWORD = "ZOCKO_SIGNING_PASSWORD"


def run(*args, **extra):
    """No passwords on the command line and no raw tool output in Actions logs."""
    env = {key: os.environ[key] for key in ("HOME", "PATH", "JAVA_HOME", "ANDROID_HOME",
                                            "ANDROID_SDK_ROOT", "BUILD_TOOLS_VERSION") if key in os.environ}
    return subprocess.check_output(args, cwd=ROOT, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                   env=dict(env, LC_ALL="C.UTF-8", **extra))


def inputs():
    version, code = publish.version()
    names, _ = publish.names(version)
    if DIST.is_symlink() or set(p.name for p in DIST.iterdir()) != set(names):
        raise ValueError("Unexpected dist directory")
    for name in names:
        publish.stamp(DIST / name)
        if (DIST / name).stat().st_nlink != 1:
            raise ValueError("Linked package")
    return version, code


def unpack(work, encoded, password):
    if not encoded or len(encoded) > 65536 or not password or len(password) > 1024:
        raise ValueError("Missing or oversized secret")
    password = password.rstrip("\r\n")
    if not password or "\n" in password or "\r" in password:
        raise ValueError("Expected one line")
    data = base64.b64decode(encoded.strip(), validate=True)
    with ZipFile(io.BytesIO(data)) as archive:
        # Never extract paths or trust any public key or fingerprint inside this backup.
        for name in ("update.encrypted.pem", "zocko.p12"):
            if archive.namelist().count(name) != 1 or not 0 < archive.getinfo(name).file_size <= 32768:
                raise ValueError("Bad backup")
            (work / name).write_bytes(archive.read(name))
    (work / "password").write_bytes(password.encode("ascii") + b"\n")


def validate(work):
    password = work / "password"
    options = ["-storetype", "PKCS12", "-keystore", work / "zocko.p12",
               "-alias", "zocko", "-storepass:file", password]
    certificate = run("keytool", "-exportcert", *options)
    if hashlib.sha256(certificate).hexdigest() != CERT:
        raise ValueError("Wrong APK certificate")
    # Exporting a public certificate alone does not demonstrate access to the private key.
    run("keytool", "-certreq", *options)
    pem = ["-in", work / "update.encrypted.pem", "-passin", "file:" + str(password)]
    run("openssl", "pkey", *pem, "-check", "-noout")
    if run("openssl", "pkey", *pem, "-pubout", "-outform", "DER") != run(
            "openssl", "pkey", "-pubin", "-in", publish.PUBLIC, "-outform", "DER"):
        raise ValueError("Wrong update key")


def resign_android(work, apk):
    with tempfile.TemporaryDirectory(dir=DIST) as temp:
        signed = Path(temp) / apk.name
        signer = publish.android_tool("apksigner")
        run(signer, "sign", "--ks", work / "zocko.p12", "--ks-key-alias", "zocko",
            "--ks-pass", "file:" + str(work / "password"), "--v4-signing-enabled", "false",
            "--out", signed, apk)
        run(publish.android_tool("zipalign"), "-c", "-P", "16", "4", signed)
        run(signer, "verify", signed)
        signed.replace(apk)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--check-build", action="store_true", help="Check all input packages before secrets")
    options.add_argument("--check-keys", action="store_true", help="Check both signing identities only")
    args = parser.parse_args()
    os.umask(0o077)
    encoded = os.environ.pop(ARCHIVE, "")
    password = os.environ.pop(PASSWORD, "")
    if args.check_build:
        if encoded or password:
            raise ValueError("Build check must run without secrets")
        version, code = inputs()
        os.environ.pop("ZOCKO_RELEASE_CERT_SHA256", None)
        publish.check_packages(DIST, version, code, releasing=False)
        print("Alle zwölf Eingabedateien geprüft.")
        return

    if not args.check_keys:
        version, _ = inputs()
    print("Prüfe Freigabeschlüssel für Android, Linux und ZOCKO OS.", flush=True)
    # Private files are never created in the checkout, runner workspace or artifact directory.
    ram = Path("/dev/shm")
    temporary = ram if ram.is_dir() and os.access(ram, os.W_OK) else Path("/tmp")
    with tempfile.TemporaryDirectory(dir=temporary) as tmp:
        work = Path(tmp)
        if work.resolve().is_relative_to(ROOT):
            raise ValueError("Unsafe temporary directory")
        unpack(work, encoded, password)
        del encoded, password
        validate(work)
        if args.check_keys:
            print("Beide Schlüssel passen zu den veröffentlichten Identitäten.")
            return
        print("Signiere Android und aktualisiere das Android-Quellenarchiv.", flush=True)
        resign_android(work, DIST / f"ZOCKO-{version}.apk")
        (work / "zocko.p12").unlink()
        run("bash", TOOLS / "ci-build.sh", "refresh-android")
        print("Prüfe Pakete und signiere ZOCKO-Updates und Prüfsummen.", flush=True)
        key = work / "update.key"
        run("openssl", "pkey", "-in", work / "update.encrypted.pem", "-passin",
            "file:" + str(work / "password"), "-out", key)
        (work / "password").unlink()
        (work / "update.encrypted.pem").unlink()
        run(sys.executable, "-B", TOOLS / "publish.py", "--sign",
            ZOCKO_UPDATE_KEY=str(key), ZOCKO_RELEASE_CERT_SHA256=CERT)
    print("22 geprüfte Dateien für die Freigabe bereit.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # A failed parser or tool may have included sensitive material in the exception.
        raise SystemExit("Freigabe abgebrochen. Prüfe den letzten Arbeitsschritt, die beiden "
                         "Signatur-Secrets und den vorherigen Pakettest.") from None
