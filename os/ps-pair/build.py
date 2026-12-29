"""Cross-build the two OS-only additions from verified Alpine inputs."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sources import obtain, DIST

VERSION = "chiaki-2.2.0-src.tar.gz"
SHA512 = ("1d9c02911073776047c472043526f27ab53d5a517e4646b8d2c910401dffd20a"
          "5aaebe5737c9cb399665e2334e1a75b2528c3d03a200dc88423141f96127897e")
UNITS = "session regist thread sock base64 http log rpcrypt random stoppipe time".split()


def headers(cache, arch, work):
    # packages.py selected the dev packages from the SAME signed target indices.
    # Do not install them or their scripts into the target image.
    packages = (cache / ("ps-headers-" + arch)).read_text().splitlines()
    if len(packages) != 4:
        raise ValueError("Missing build inputs")
    for rel in packages:
        path = (cache / "repo" / rel).resolve(strict=True)
        path.relative_to(cache / "repo")
        sp.run([cache / "apk.static", "--keys-dir", cache / "keys", "verify", path], check=True)
        # APK v2 has concatenated tar streams. Extract only files used at build time.
        with tarfile.open(path, "r:gz", ignore_zeros=True) as archive:
            for item in archive:
                if item.isfile() and (item.name.startswith("usr/include/") or
                                      item.name in ("usr/lib/Scrt1.o", "usr/lib/qt5/bin/moc")):
                    archive.extract(item, work, filter="data")


def smoke(root, work, dest, emulator):
    """Check the target loader, profile format and style with an isolated home."""
    cmd = [*emulator, root / "lib" / ("ld-musl-" + root.name + ".so.1"),
           "--library-path", root / "usr/lib"]
    home = work / "test-home"
    home.mkdir(mode=0o700)
    env = dict(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), XDG_RUNTIME_DIR=str(home),
               QT_QPA_PLATFORM="offscreen", QT_STYLE_OVERRIDE="Zocko", QT_DEBUG_PLUGINS="1",
               QT_PLUGIN_PATH=str(dest) + ":" + str(root / "usr/lib/qt5/plugins"))
    def call(args, body=b"", code=0):
        proc = sp.run(cmd + args, cwd=work, input=body, timeout=30, env=env, capture_output=True)
        if proc.returncode != code:
            raise RuntimeError(f"Unexpected exit {proc.returncode} for {args[0]}")
        return proc

    # No real registration attempt. Valid inputs only reach the test executable.
    call([dest / "zocko-ps-pair"], b"", 2)
    for model, want in ((b"PS5", b"Wohnzimmer"), (b"PS4", b"PS4"), (b"PS5", b"Wohnzimmer")):
        result = call([work / "test-pair"], model + b"\n192.168.10.8\nAQIDBAUGBwg=\n00123456\n")
        if result.stdout != want + b"\n":
            raise ValueError("Unexpected console name")
    profile = home / ".config/Chiaki/Chiaki.conf"
    if profile.stat().st_mode & 0o077 or any(x in profile.read_bytes() for x in (b"00123456", b"AQIDBAUGBwg=")):
        raise ValueError("Unexpected profile contents or permissions")
    result = call([root / "usr/bin/chiaki", "list"])
    if sorted(result.stdout.splitlines()) != [b"Host: PS4 ", b"Host: Wohnzimmer "]:
        raise ValueError("Incompatible Remote Play profile")
    if not any(b"loaded library" in ln and b"/styles/libzocko.so" in ln for ln in result.stderr.splitlines()):
        raise ValueError("The Remote Play style was not loaded")
    print(root.name, "Remote Play helper, simulated pairing, native profile and Qt style OK")


def build(cache, arch, work, test=False):
    if arch not in ("x86_64", "aarch64"):
        raise ValueError(arch)
    root = cache / arch
    headers(cache, arch, work)
    source = obtain(cache / VERSION, DIST + VERSION, SHA512, "sha512")
    with tarfile.open(source) as tar:
        for member in tar:
            if member.isfile() and member.name.startswith("chiaki/lib/"):
                tar.extract(member, work, filter="data")
    base = work / "chiaki/lib"
    inc = work / "usr/include"
    qt = inc / "qt5"
    cxx, = (inc / "c++").iterdir()
    system = root / "usr/lib"
    dest = system / "zocko/remote"
    (dest / "styles").mkdir(parents=True, exist_ok=True)
    target = arch + "-alpine-linux-musl"
    loader = "ld-musl-" + arch + ".so.1"
    common = ["clang-19", "--target=" + target, "--sysroot=" + str(work),
              "-fPIC", "-O2", "-fstack-protector-strong", "-ffunction-sections",
              "-fdata-sections", "-I", base / "include"]
    cpp = common + ["-std=c++17", "-nostdinc++", "-isystem", cxx, "-isystem", cxx / target,
                    "-I", qt, "-I", qt / "QtCore", "-I", qt / "QtWidgets", "-I", qt / "QtGui",
                    "-I", work, "-DQT_NO_DEBUG"]
    # No host libraries, no system-wide plugin path and no changes to the client.
    link = ["ld.lld-19", "--gc-sections", "--as-needed", "-z", "relro", "-z", "now", "-z", "defs",
            "-L", system, "-L", root / "lib"]
    libs = ["-l:libQt5Core.so.5", "-l:libstdc++.so.6", "-l:libgcc_s.so.1", "-l:libc.musl-" + arch + ".so.1"]
    def run(*cmd):
        sp.run(cmd, check=True, cwd=work)

    run(*common, "-std=gnu11", "-c", *(base / "src" / (f+".c") for f in UNITS))
    run(*cpp, "-c", HERE / "pair.cpp")
    run(*link, "-pie", "--dynamic-linker", "/lib/" + loader, "-o", dest / "zocko-ps-pair",
        work / "usr/lib/Scrt1.o", "pair.o", *(f + ".o" for f in UNITS), "-l:libcrypto.so.3", *libs)
    # The host is x86-64. Generate Qt metadata once, then reuse it for the Pi.
    meta = cache / "style.moc"
    if arch == "x86_64":
        run(root / "lib" / loader, "--library-path", system, work / "usr/lib/qt5/bin/moc",
            HERE / "style.cpp", "-o", meta)
    (work / "style.moc").write_bytes(meta.read_bytes())
    run(*cpp, "-c", HERE / "style.cpp")
    run(*link, "-shared", "-o", dest / "styles/libzocko.so", "style.o",
        "-l:libQt5Widgets.so.5", "-l:libQt5Gui.so.5", *libs)

    if test:
        run(*cpp, "-c", HERE / "test_registration.cpp")
        run(*link, "-pie", "--dynamic-linker", "/lib/" + loader, "-o", work / "test-pair",
            work / "usr/lib/Scrt1.o", "pair.o", "log.o", "test_registration.o", "-l:libcrypto.so.3", *libs)
        emulator = []
        if arch == "aarch64":
            qemu = shutil.which("qemu-aarch64")
            if not qemu:
                raise RuntimeError("Install qemu-aarch64 for the optional ARM64 test")
            emulator.append(qemu)
        smoke(root, work, dest, emulator)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        build(Path(sys.argv[1]).resolve(), sys.argv[2], Path(temp), test=sys.argv[3:] == ['--test'])
