"""Opt-in PC smoke check. Fetch as a user, run offline in Xvfb with the image's musl libraries."""
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys

import native_games
import zocko_games
import zocko_os

ARCH = "x86_64"


def check(command, env, root, label, play=False, timeout=12):
    with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            out, err = child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            child.kill()
            out, err = child.communicate()
            if play and b"Kipu & Taro" in out and (b"3D Auto" in out or b"3D 720p" in out):
                print(label, "reached 3D startup and stayed alive")
                return True
        if not play and child.returncode == 0:
            print(label, "runtime OK")
            return True
        # No game output, paths, source excerpts or command lines in the logs.
        missing = sorted(set(re.findall(rb"Error loading shared library (lib[a-zA-Z0-9._+-]{1,60}):", err)))
        flags = [token for token in ("Error relocating", "Cannot find module", "SDL", "OpenGL",
                                     "EGL", "GLES", "ICU", "canvas", "koffi", "ENOENT",
                                     "permission denied", "not found", "X11", "Skia", "failed to load",
                                     "dirname", "Usage:", "bad option", "cd:", "PulseAudio",
                                     "ALSA", "audio device", "no available video device", "XDG_RUNTIME",
                                     "Illegal instruction", "SIGILL", "signal 4", "signal 11", "signal 6",
                                     "FATAL ERROR", "V8", "Cannot allocate memory", "thread", "unsupported")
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


def cpu_test(qemu, root, baseline, env):
    # The guest CPU must execute Node itself. An emulated /bin/sh can hand
    # same-architecture child binaries back to the host's native loader.
    for model in ("Goldmont", "Denverton", "Nehalem"):
        prefix = [qemu, "-cpu", model]
        result = subprocess.run([*prefix, "/bin/busybox", "true"], capture_output=True, timeout=8)
        if result.returncode == 0:
            break
    else:
        sys.exit("No compatible CPU model")
    print("QEMU x86 CPU model", model)
    node = root / "run/musl/node"
    skia = root / "game/node_modules/@napi-rs/canvas-linux-x64-musl/skia.linux-x64-musl.node"
    koffi = root / "game/node_modules/koffi/build/koffi/musl_x64/koffi.node"
    common = dict(LD_LIBRARY_PATH=str(root / "run/musl/lib"), NAPI_RS_NATIVE_LIBRARY_PATH=str(skia),
                  LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2", SDL_AUDIO_DRIVER="dummy", SDL_AUDIODRIVER="dummy")
    original = dict(baseline, **common, XDG_CACHE_HOME="/home/zocko/.cache/original")
    updated = dict(env, **common, XDG_CACHE_HOME="/home/zocko/.cache/updated")
    command = [*prefix, node, root / "game/main.cjs"]
    info = check([*command, "--info"], original, root, "No AVX --info", timeout=35)
    if not info:
        check([*prefix, node, "--version"], original, root, "No AVX Node")
        check([*prefix, node, "--jitless", root / "game/main.cjs", "--info"], original,
              root, "No AVX --info without JIT", timeout=35)
        return False
    for name, module in (("Koffi", koffi), ("Skia", skia)):
        code = "const m=require(process.argv[1]);"
        if name == "Skia":
            code += "if(m.CanvasElement){new m.CanvasElement(32,32)}"
        check([*prefix, node, "-e", code, module], updated, root, "No AVX " + name, timeout=30)
    check(command, original, root, "No AVX original", play=True, timeout=60)
    compat = qemu.parent / "skia-0.1.77.node"
    if not compat.exists():
        return check(command, updated, root, "No AVX EGL", play=True, timeout=60)
    updated["NAPI_RS_NATIVE_LIBRARY_PATH"] = str(compat)
    canvas = root / "game/node_modules/@napi-rs/canvas"
    # Probe the exact JS API through Kipu's installed, unmodified module.
    code = "const m=require(process.argv[1]);const c=m.createCanvas(40,40);const ctx=c.getContext('2d');ctx.fillRect(0,0,20,20);if(ctx.getImageData(0,0,1,1).data[3]!==255)process.exit(5);"
    if not check([*prefix, node, "-e", code, canvas], updated, root, "No AVX Canvas 0.1.77 drawing", timeout=40):
        return False
    check([node, root / "game/main.cjs"], updated, root, "Host with compatible Canvas", play=True)
    return check(command, updated, root, "No AVX with compatible Canvas", play=True, timeout=90)


def candidate(target):
    import base64
    import hashlib
    import io
    import json
    import tarfile
    from urllib.request import urlopen
    name = "canvas-linux-x64-musl"
    version = "0.1.77"
    url = f"https://registry.npmjs.org/@napi-rs/{name}"
    with urlopen(f"{url}/{version}", timeout=30) as resp:
        pkg = json.load(resp)
    assert pkg["license"] == "MIT" and pkg["name"] == "@napi-rs/" + name and pkg["version"] == version
    with urlopen(f"{url}/-/{name}-{version}.tgz", timeout=50) as resp:
        raw = resp.read(32*1024**2)
    sri = "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()
    if sri != pkg["dist"]["integrity"]:
        sys.exit("npm integrity mismatch")
    print("OSS package", name, version, "license", pkg["license"], "gitHead", pkg.get("gitHead"),
          "bytes", len(raw), "sha256", hashlib.sha256(raw).hexdigest(), "SRI", sri)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tgz:
        for member in tgz:
            print("OSS member", member.name, member.size)
            if member.name == "package/skia.linux-x64-musl.node" and member.isreg() and member.size < 60*1024**2:
                data = tgz.extractfile(member).read()
                print("Skia 0.1.77 sha256", hashlib.sha256(data).hexdigest())
                target.write_bytes(data)
    if not target.is_file():
        sys.exit("Missing Skia")


def mounted():
    home = Path("/home/zocko")
    os.chdir(home)
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.environ.update(HOME=str(home), USER="zocko", LOGNAME="zocko", LANG="de_DE.UTF-8",
                      XDG_CURRENT_DESKTOP="ZOCKO", XDG_SESSION_TYPE="x11", ZOCKO_SESSION="1",
                      XDG_CONFIG_HOME=str(home / ".config"), XDG_CACHE_HOME=str(home / ".cache"),
                      XDG_DATA_HOME=str(home / ".local/share"), XDG_RUNTIME_DIR="/run/user/1000",
                      XAUTHORITY="/run/user/1000/Xauthority", TZ="Europe/Berlin")
    native_games.STORE = home / ".local/share/zocko-native"
    root = native_games.STORE / ARCH / "kipu"
    if not zocko_games.valid(root, ARCH, 62):
        sys.exit("Invalid installed title")
    argv = native_games._argv(native_games.KIPU, root)
    env = zocko_os._pairing_environment(argv)
    baseline = dict(os.environ, SDL_APP_ID="ZockoKipu", SDL_VIDEO_X11_WMCLASS="ZockoKipu")
    for label, probe in (("Xauth", ["xdpyinfo"]), ("dirname", ["dirname", "--", argv[0]]),
                         ("uname", ["uname", "-m"]), ("shell cd", ["/bin/sh", "-ec", 'cd -P -- "$(dirname -- "$0")" && test -x run/musl/node', argv[0]])):
        p = subprocess.run(probe, env=baseline, capture_output=True, timeout=5)
        print(label, "status", p.returncode,
              "correct path" if p.stdout.strip() == bytes(root) else "", flush=True)
    libs = root / "run/musl/lib"
    node = root / "run/musl/node"
    check(["/lib/ld-musl-x86_64.so.1", "--list", node],
          dict(baseline, LD_LIBRARY_PATH=str(libs)), home, "musl dependencies")
    info = check([*argv, "--info"], baseline, home, "Original shell from HOME")
    qemu = home / "qa/qemu-x86_64-static"
    if qemu.exists():
        return cpu_test(qemu, root, baseline, env)
    if info:
        check(argv, baseline, home, "Original shell", play=True)
        if check(argv, env, home, "PC shell with EGL", play=True):
            return True
        if check(argv, dict(env, SDL_AUDIO_DRIVER="dummy", SDL_AUDIODRIVER="dummy"),
                 home, "PC shell no audio", play=True):
            print("Check audio path")
    if check([*argv, "--info"], env, root, "Shell from game folder"):
        if check(argv, env, root, "PC shell from game folder", play=True):
            return True
    print("Checking direct interpreter path")
    skia = root / "game/node_modules/@napi-rs/canvas-linux-x64-musl/skia.linux-x64-musl.node"
    direct = dict(env, LD_LIBRARY_PATH=str(libs), NAPI_RS_NATIVE_LIBRARY_PATH=str(skia))
    command = [node, root / "game/main.cjs"]
    if check([*command, "--info"], direct, root, "Direct --info"):
        return check(command, direct, root, "Direct Node with EGL", play=True)
    return False


def prepare(work, image):
    for p in (image / "etc/busybox-paths.d/busybox").read_text().splitlines():
        path = image / p.lstrip("/")
        if not path.is_symlink() and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to("/bin/busybox")
    for name in ("tmp", "run/user/1000", "proc", "dev", "home/zocko"):
        (image / name).mkdir(parents=True, exist_ok=True)
    for name in (".local/share/zocko-native", ".cache", ".config", "qa", "runtime"):
        (work / name).mkdir(parents=True, mode=0o700, exist_ok=True)
    (work / ARCH).rename(work / ".local/share/zocko-native" / ARCH)
    if os.environ.get("CHECK_KIPU_CPU") == "1":
        qemu = shutil.which("qemu-x86_64-static")
        if not qemu:
            sys.exit("Install qemu-user-static first")
        shutil.copy(qemu, work / "qa/qemu-x86_64-static")
        candidate(work / "qa/skia-0.1.77.node")
    for module in ("check_kipu_pc", "zocko_os", "native_games", "zocko_games", "studio_games",
                   "kardyron", "downloads", "usb_games", "aschorbit", "game_package"):
        shutil.copyfile(Path(__file__).with_name(module + ".py"), work / "qa" / (module + ".py"))


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("Requires unprivileged user")
    if sys.argv[1:] == ["mounted"]:
        sys.exit(0 if mounted() else 1)
    if len(sys.argv) not in (3, 4):
        sys.exit("Use an unprivileged user: fetch WORK or run WORK ALPINE_ROOT")
    work = Path(sys.argv[2]).resolve(strict=True)
    root = work / ARCH / "kipu"
    if sys.argv[1] == "fetch" and len(sys.argv) == 3:
        root.mkdir(parents=True, mode=0o700)
        zocko_games.install(work, root, ARCH, lambda: None, lambda *_: None, download=True)
        print("Verified package", zocko_games.VERSION, ARCH)
    elif sys.argv[1] == "run" and len(sys.argv) == 4:
        sys.exit(0 if run(work, root, Path(sys.argv[3]).resolve(strict=True)) else 1)
    elif sys.argv[1] == "prepare" and len(sys.argv) == 4:
        prepare(work, Path(sys.argv[3]).resolve(strict=True))
    else:
        sys.exit("Expected fetch WORK or run WORK ALPINE_ROOT")
