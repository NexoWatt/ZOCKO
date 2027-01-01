"""Include a CPU-compatible, unmodified npm Canvas binary only on x86-64.

The musl build started requiring AVX in 0.1.78 (Brooooooklyn/canvas#1117).
No npm scripts run and no game files are fetched or patched by this step.
"""
import hashlib
import http.client
import io
from pathlib import Path
import subprocess
import tarfile
import time

import zocko_games

REGISTRY = "registry.npmjs.org"
ARCHIVE = "/@napi-rs/canvas-linux-x64-musl/-/canvas-linux-x64-musl-0.1.77.tgz"
ARCHIVE_SIZE = 13293999
ARCHIVE_SHA256 = "ec60e2657a92d0c58e1ed0a6466e0a28be95147194485b6212099d149bab5caa"
MEMBER = "package/skia.linux-x64-musl.node"
NOTICE = Path(__file__).with_name("kipu-canvas-NOTICE.txt")
NOTICE_PATH = "usr/share/licenses/kipu-canvas/NOTICE.txt"


def fetch():
    for attempt in range(3):
        conn = http.client.HTTPSConnection(REGISTRY, timeout=60)
        try:
            conn.request("GET", ARCHIVE, headers={"Accept-Encoding": "identity", "Connection": "close"})
            with conn.getresponse() as resp:
                if resp.status != 200:
                    raise OSError(f"Canvas download failed (HTTP {resp.status})")
                return resp.read(ARCHIVE_SIZE + 1)
        except (OSError, http.client.HTTPException):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
        finally:
            conn.close()


def unpack(raw):
    if len(raw) != ARCHIVE_SIZE or hashlib.sha256(raw).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Invalid Canvas package")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tgz:
        member, = [entry for entry in tgz if entry.name == MEMBER]
        if not member.isreg() or member.size != zocko_games.PC_CANVAS_SIZE:
            raise ValueError("Invalid Canvas member")
        data = tgz.extractfile(member).read()
    if hashlib.sha256(data).hexdigest() != zocko_games.PC_CANVAS_SHA256:
        raise ValueError("Invalid Canvas binary")
    return data


def paths(root):
    return root / zocko_games.PC_CANVAS.relative_to("/"), root / NOTICE_PATH


def stage(root):
    if root.name != "x86_64":
        return
    for target, data in zip(paths(root), (unpack(fetch()), NOTICE.read_bytes())):
        if target.resolve() != target.absolute():
            raise ValueError("Unexpected Canvas directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
        target.chmod(0o444)


def verify(root, squashfs):
    if root.name != "x86_64":
        if any(path.exists() or path.is_symlink() for path in paths(root)):
            raise ValueError("Unexpected x86 Canvas library")
        return
    for path, digest in zip(paths(root), (zocko_games.PC_CANVAS_SHA256, hashlib.sha256(NOTICE.read_bytes()).hexdigest())):
        if (path.resolve(strict=True) != path.absolute() or not path.is_file()
                or path.stat().st_mode & 0o7777 != 0o444 or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError("Invalid staged Canvas file")
        payload = subprocess.check_output(["unsquashfs", "-processors", "1", "-no-wildcards", "-cat",
                                           str(squashfs), path.relative_to(root).as_posix()])
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError("Invalid Canvas file in SquashFS")
