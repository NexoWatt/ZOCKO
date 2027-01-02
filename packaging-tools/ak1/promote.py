"""One fixed installer release. Never issue, move or replace a tag or an existing file."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))
import publish

REPOSITORIES = ("NexoWatt/ZOCKO", "NexoWatt/GALAXIO")
REPO = os.environ.get("GITHUB_REPOSITORY", REPOSITORIES[0])
REPOSITORY_ID = "1512853468"
TAG = "v0.12.53"
COMMIT = "45dc7d52516004571b9c122eaf820ff93c073e3c"
RELEASE = 507728657
# Canonical list of the 22 original assets (name, id, byte size and GitHub digest).
BASE = "1ba1cafe8fd4ef73301ab212efaa0baa55a9f3c6ff7ac25e1216e74c24304b70"
NAME = "ZOCKO-OS-0.12.53-PC-AK1-Installer-r4.iso"
DIST = publish.ROOT / "dist"
ISO = DIST / NAME
SIG = DIST / (NAME + ".sig")
PUBLIC_HASH = "96de2e687062d7aacedac1304ebc124e7eeb49e5dc0597fa38814e317789f96d"


def require(condition):
    if not condition:
        raise ValueError("AK1 release verification failed")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(signed=False):
    plan = json.loads((HERE / "release.json").read_text())
    require(set(plan) == {"tag", "file", "bytes", "sha256"})
    require(plan["tag"] == TAG and plan["file"] == NAME)
    require(not DIST.is_symlink() and set(DIST.iterdir()) == ({ISO, SIG} if signed else {ISO}))
    for p in ([ISO, SIG] if signed else [ISO]):
        publish.stamp(p)
        require(p.stat().st_nlink == 1)
    require(digest(publish.PUBLIC) == PUBLIC_HASH)
    require(ISO.stat().st_size == plan["bytes"] and digest(ISO) == plan["sha256"])
    if signed:
        publish.verify(ISO, SIG)
    return plan["sha256"]


def sign():
    os.umask(0o077)
    encoded = os.environ.pop("ZOCKO_SIGNING_ZIP_B64", "")
    password = os.environ.pop("ZOCKO_SIGNING_PASSWORD", "")
    check()
    signer = runpy.run_path(str(TOOLS / "ci-sign.py"))
    with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
        work = Path(directory)
        require(not work.resolve().is_relative_to(publish.ROOT))
        signer["unpack"](work, encoded, password)
        del encoded, password
        signer["validate"](work)
        (work / "zocko.p12").unlink()
        signer["run"]("openssl", "dgst", "-sha256", "-sign", work / "update.encrypted.pem",
                      "-passin", "file:" + str(work / "password"), "-out", SIG, ISO)
    check(signed=True)


def inventory(release):
    require(release["id"] == RELEASE and release["tag_name"] == TAG)
    require(release["target_commitish"] == COMMIT and release["prerelease"] is True)
    require(release["draft"] is False and release["immutable"] is False)
    paths = {}
    original = []
    for asset in release["assets"]:
        name = asset["name"]
        require(name not in paths and asset["state"] == "uploaded")
        require(asset["browser_download_url"] == f"https://github.com/{REPO}/releases/download/{TAG}/{name}")
        paths[name] = (asset["size"], asset["digest"])
        if name not in (NAME, NAME + ".sig"):
            original.append([name, asset["id"], asset["size"], asset["digest"]])
    baseline = json.dumps(sorted(original), separators=(",", ":")).encode()
    require(len(original) == 22 and hashlib.sha256(baseline).hexdigest() == BASE)
    return paths


def api(endpoint):
    return json.loads(sp.check_output(["gh", "api", f"repos/{REPO}/{endpoint}"]))


def send_asset(path):
    """Send a known-size body over HTTPS without passing the token in argv."""
    require(path in (ISO, SIG))
    token = os.environ["GH_TOKEN"]
    require(token and not any(c.isspace() for c in token))
    url = f"https://uploads.github.com/repos/{REPO}/releases/{RELEASE}/assets?name={path.name}"
    result = sp.run([
        "curl", "-q", "--http1.1", "--proto", "=https", "--silent", "--show-error",
        "--connect-timeout", "25", "--max-time", "780", "--speed-limit", "32768",
        "--speed-time", "90", "--request", "POST", "--header", "@-",
        "--header", "Content-Type: application/octet-stream", "--header", "Expect:",
        "--upload-file", str(path), "--output", os.devnull, "--write-out", "%{http_code}", url,
    ], input=f"Authorization: Bearer {token}\n", text=True, stdout=sp.PIPE,
       env={"PATH": os.environ["PATH"]})
    code = int(result.stdout or "0")
    print(f"{path.name} · HTTP {code}, curl {result.returncode}", flush=True)
    return result.returncode, code


def ensure_asset(path, expected):
    def present():
        current = inventory(api(f"releases/{RELEASE}"))
        for name, pair in expected.items():
            require(name not in current or current[name] == pair)
        if path == ISO:
            require(SIG.name in current)
        return path.name in current

    # A timeout can occur after GitHub has committed a file. Reconcile
    # before *any* new POST and never replace a file of the same name.
    for attempt in range(1, 5):
        if present():
            return
        print(f"Upload {path.name} · Versuch {attempt}/4", flush=True)
        error, status = send_asset(path)
        for delay in (1, 3, 6, 12):
            time.sleep(delay)
            if present():
                return
        transient = (status in (408, 429, 500, 502, 503, 504) or
                     (status == 0 and error in (5, 6, 7, 18, 28, 35, 52, 55, 56, 92)))
        if not transient or attempt == 4:
            raise RuntimeError(f"Upload nicht bestätigt: {path.name}, HTTP {status}, curl {error}")
        time.sleep(10 * 2**(attempt-1))


def upload():
    iso_hash = check(signed=True)
    require(api(f"git/ref/tags/{TAG}")["object"]["sha"] == COMMIT)
    files = [(SIG, digest(SIG)), (ISO, iso_hash)]
    expected = {p.name: (p.stat().st_size, "sha256:" + h) for p, h in files}
    for path, _ in files:
        ensure_asset(path, expected)
    current = inventory(api(f"releases/{RELEASE}"))
    require(len(current) == 24 and all(current.get(k) == v for k, v in expected.items()))
    with tempfile.TemporaryDirectory() as tmp:
        for path, h in files:
            url = f"https://github.com/{REPO}/releases/download/{TAG}/{path.name}"
            target = Path(tmp) / path.name
            sp.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "--retry", "4", "--retry-all-errors", "--max-time", "900", "-o", target, url],
                   check=True, env={"PATH": os.environ["PATH"]})
            require(digest(target) == h)
            print(url)
        publish.verify(Path(tmp) / NAME, Path(tmp) / SIG.name)


def main():
    if sys.argv[1:] == ["check"]:
        print("AK1 ISO SHA256", check())
        return
    require(REPO in REPOSITORIES and os.getenv("GITHUB_REPOSITORY_ID") == REPOSITORY_ID)
    require(os.getenv("GITHUB_REPOSITORY") == REPO and os.getenv("GITHUB_REF") == "refs/heads/main")
    require(os.getenv("GITHUB_EVENT_NAME") in ("push", "workflow_dispatch"))
    if sys.argv[1:] == ["sign"]:
        try:
            sign()
        except Exception:
            raise SystemExit("AK1-Signatur abgebrochen. Prüfsumme und Freigabe prüfen.") from None
    elif sys.argv[1:] == ["publish"]:
        upload()
    else:
        raise SystemExit("Expected check, sign or publish")


if __name__ == "__main__":
    main()
