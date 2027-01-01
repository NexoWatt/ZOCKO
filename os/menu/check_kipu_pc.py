"""Opt-in PC smoke check. Fetch as a user, run offline in Xvfb with the image's musl libraries."""
import os
from pathlib import Path
import re
import subprocess
import sys

import native_games
import zocko_games
import zocko_os

ARCH = "x86_64"


def check(command, env, root, label, play=False):
    with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            out, err = child.communicate(timeout=18)
        except subprocess.TimeoutExpired:
            child.kill()
            out, err = child.communicate()
            if play and b"Kipu & Taro" in out and b"3D Auto" in out:
                print(label, "reached 3D startup and stayed alive")
                return True
        if not play and child.returncode == 0:
            print(label, "runtime OK")
            return True
        # No game output, paths, source excerpts or command lines in the logs.
        missing = sorted(set(re.findall(rb"Error loading shared library (lib[a-zA-Z0-9._+-]{1,60}):", err)))
        flags = [token for token in ("Error relocating", "Cannot find module", "SDL", "OpenGL",
                                     "EGL", "GLES", "ICU", "canvas", "koffi", "ENOENT",
                                     "permission denied", "not found", "X11", "Skia", "failed to load")
                 if token.lower().encode() in err.lower()]
        print(label, "exit", child.returncode, "missing", missing, "indicators", flags)
        return False


def run(work, root, image):
    if not zocko_games.valid(root, ARCH, 62) or not os.environ.get("DISPLAY"):
        raise SystemExit("Package validation or display missing")
    os.environ.update(HOME=str(work), XDG_SESSION_TYPE="x11", XDG_RUNTIME_DIR=str(work))
    native_games.STORE = work
    env = zocko_os._pairing_environment(native_games._argv(native_games.KIPU, root))
    # Invoke the pinned Node runtime with the release image loader, not the host's glibc.
    libs = f"{root}/run/musl/lib:{image}/lib:{image}/usr/lib"
    env.update(LD_LIBRARY_PATH=libs, LIBGL_DRIVERS_PATH=str(image / "usr/lib/dri"),
               LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2",
               SDL_AUDIO_DRIVER="dummy", SDL_AUDIODRIVER="dummy",
               NAPI_RS_NATIVE_LIBRARY_PATH=str(root / "game/node_modules/@napi-rs"
                                              "/canvas-linux-x64-musl/skia.linux-x64-musl.node"))
    for data in image.glob("usr/share/icu/*/icudt*.dat"):
        env["ICU_DATA"] = str(data.parent)
    if (image / "usr/share/glvnd/egl_vendor.d").is_dir():
        env["__EGL_VENDOR_LIBRARY_DIRS"] = str(image / "usr/share/glvnd/egl_vendor.d")
    command = [image / "lib/ld-musl-x86_64.so.1", "--library-path", libs,
               root / "run/musl/node", root / "game/main.cjs"]
    if not check([*command, "--info"], env, root, "Kipu"):
        return False
    baseline = env.copy()
    for key in ("SDL_OPENGL_ES_DRIVER", "SDL_VIDEO_FORCE_EGL", "SDL_VIDEO_X11_FORCE_EGL",
                "SDL_VIDEODRIVER", "SDL_VIDEO_DRIVER", "DISABLE_SYSTEM_FONTS_LOAD"):
        baseline.pop(key, None)
    check(command, baseline, root, "Default X11", play=True)
    return check(command, env, root, "ZOCKO PC", play=True)


if __name__ == "__main__":
    if os.geteuid() == 0 or len(sys.argv) not in (3, 4):
        sys.exit("Use an unprivileged user: fetch WORK or run WORK ALPINE_ROOT")
    work = Path(sys.argv[2]).resolve(strict=True)
    root = work / ARCH / "kipu"
    if sys.argv[1] == "fetch" and len(sys.argv) == 3:
        root.mkdir(parents=True, mode=0o700)
        zocko_games.install(work, root, ARCH, lambda: None, lambda *_: None, download=True)
        print("Verified package", zocko_games.VERSION, ARCH)
    elif sys.argv[1] == "run" and len(sys.argv) == 4:
        sys.exit(0 if run(work, root, Path(sys.argv[3]).resolve(strict=True)) else 1)
    else:
        sys.exit("Expected fetch WORK or run WORK ALPINE_ROOT")
