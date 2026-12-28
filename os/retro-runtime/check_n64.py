#!/usr/bin/env python3
"""Check the staged Pi frontend, not just the core. Requires an X display and Pillow."""
from array import array
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "menu"))
from nativecores.probe_n64 import cartridge
from n64_session import system_config


def check(root, work):
    runtime = root / "opt/zocko-retro"
    lib = runtime / "lib"
    core = runtime / "cores/mupen64plus_next_libretro.so"
    env = dict(os.environ, HOME=str(work), XDG_CONFIG_HOME=str(work / ".config"),
               LIBGL_DRIVERS_PATH=str(lib / "dri"), LIBGL_ALWAYS_SOFTWARE="1",
               __EGL_VENDOR_LIBRARY_FILENAMES=str(runtime / "50_mesa.json"),
               LP_NUM_THREADS="2", MESA_SHADER_CACHE_DISABLE="true")
    for key in ("LD_PRELOAD", "LD_AUDIT", "LD_LIBRARY_PATH"):
        env.pop(key, None)
    emulation = [] if platform.machine() == "aarch64" else ["qemu-aarch64"]
    config = work / "test.cfg"
    (work / "bios").mkdir()
    base = (root / "usr/share/zocko/retroarch.cfg").read_text()
    config.write_text(base.replace("/media/zocko/BIOS", str(work / "bios")) +
                      '\naudio_enable = "false"\nvideo_vsync = "false"\n')
    # Keep ZOCKO's own code and graphics. Only the two header CRCs select
    # a known 16K EEPROM profile in the core's built-in cartridge database.
    sample = cartridge()
    sample[0x10:0x18] = bytes.fromhex("7C3829D9 6E8247CE")
    for suffix, code in (("z64", "B"), ("v64", "H"), ("n64", "I")):
        private = work / ("session-" + suffix)
        private.mkdir(mode=0o700)
        session = private / "session.cfg"
        session.write_text(system_config(private, pi=True))
        image = array(code, sample)
        if code != "B":
            image.byteswap()
        game = work / ("Color Bars." + suffix)
        game.write_bytes(image.tobytes())
        screenshot = work / (suffix + ".png")
        command = [*emulation, lib / "ld-linux-aarch64.so.1", "--inhibit-cache",
                   "--library-path", lib, runtime / "retroarch-gles3", "--verbose",
                   "-c", config, "--appendconfig", session, "--max-frames", "4", "--max-frames-ss",
                   "--max-frames-ss-path", screenshot, "-L", core, game]
        result = subprocess.run(command, cwd=work, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=180)
        if result.returncode or not screenshot.exists():
            raise RuntimeError(result.stdout)
        database = private / "Mupen64plus/mupen64plus.ini"
        if not database.is_file() or "Goodname: Mario Party 3 (U)" not in result.stdout:
            raise RuntimeError(f"N64 .{suffix}: private cartridge database lookup failed\n{result.stdout}")
        with Image.open(screenshot) as frame:
            rgb = frame.convert("RGB")
            colors = [rgb.getpixel((frame.width // 2, frame.height * row // 6)) for row in (1, 3, 5)]
        if any(c[channel] <= max(c[(channel+1) % 3], c[(channel+2) % 3]) + 25
               for c, channel in zip(colors, (1, 2, 0))):
            raise RuntimeError(f"Unexpected {suffix} test pattern: {colors}")
        print(f"N64 .{suffix}: three color bands {colors}", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as work:
        check(Path(sys.argv[1]).resolve(), Path(work))
