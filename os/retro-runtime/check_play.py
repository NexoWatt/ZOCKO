"""Render both ZOCKO PS2 demos with the pinned Linux Play! core, without an X server."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

import build

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE.parent / "extra-cores"), str(REPO)]
import zocko_cores as cores
from retro import ps2game, ps2ziel


def check(runtime, arch, sysroot, zink, work):
    core = runtime / "cores/play_libretro.so"
    if not cores.verified(core, cores.PINS["play"][arch]):
        raise ValueError(f"Unverified Play! binary: {core}")
    _, host, loader = build.PLATFORMS[arch]
    lib = runtime / "lib"
    probe = work / "probe"
    native = arch == platform.machine()
    if not sysroot and (not native or zink):
        raise ValueError("Cross builds and Zink tests require --sysroot")
    compiler = ["cc"] if not sysroot else [
        "clang-19", "--target=" + host, f"--sysroot={sysroot}",
        f"--gcc-install-dir={sysroot}/usr/lib/gcc/{host}/14", "-fuse-ld=lld-19"]
    subprocess.run([*compiler, "-I", REPO / "android/native", HERE / "probe_play.c",
                    "-o", probe, "-ldl", "-lEGL", "-lGL"], check=True)
    env = dict(HOME=str(work), EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1",
               LIBGL_DRIVERS_PATH=str(lib / "dri"), PATH=os.environ["PATH"], LP_NUM_THREADS="2",
               __EGL_VENDOR_LIBRARY_FILENAMES=str(runtime / "50_mesa.json"))
    if zink:
        # Use the test host's matching software Vulkan driver instead of the Pi GPU.
        manifest = sysroot / "usr/share/vulkan/icd.d/lvp_icd.json"
        data = json.loads(manifest.read_text())
        data["ICD"]["library_path"] = str(sysroot / "usr/lib" / host / "libvulkan_lvp.so")
        test_icd = work / manifest.name
        test_icd.write_text(json.dumps(data))
        env.update(VK_DRIVER_FILES=str(test_icd), MESA_LOADER_DRIVER_OVERRIDE="zink")
    prefix = [] if native else ["qemu-" + arch, "-L", sysroot]
    for title in (ps2game.game(), ps2ziel.game()):
        name, payload = next(iter(title["files"].items()))
        game = work / name
        game.write_bytes(payload)
        subprocess.run([*prefix, lib / loader, "--inhibit-cache", "--library-path", lib, probe,
                        core, game], cwd=work, env=env, timeout=240, check=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runtime", type=Path, help="Staged /opt/zocko-retro directory")
    cli.add_argument("--arch", choices=build.PLATFORMS, default=platform.machine())
    cli.add_argument("--sysroot", type=Path)
    cli.add_argument("--zink", action="store_true", help="Test the Pi graphics path with Lavapipe")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(args.runtime.resolve(), args.arch, args.sysroot and args.sysroot.resolve(), args.zink, Path(tmp))
