"""Use the Pi 5's V3D compositor for ZOCKO's isolated streaming window."""
import os
from pathlib import Path

import boost


DRM = Path("/sys/class/drm")
RENDER = Path("/dev/dri")


def _v3d_available():
    # Check the render node as the kiosk user. Avoid opening a GL context or
    # waiting on external commands before every stream launch.
    if os.uname().machine != "aarch64" or not boost.pi5():
        return False
    for node in DRM.glob("renderD[0-9]*"):
        driver = boost.read(node / "device/uevent").splitlines()
        if "DRIVER=v3d" in driver and os.access(RENDER / node.name, os.R_OK | os.W_OK):
            return True
    return False


def tune(argv):
    """Return a new argv. Preserve the browser's GPU checks, VSync and codecs."""
    args = list(argv)
    if (len(args) < 4 or args[0] not in ("/usr/bin/chromium", "/usr/bin/chromium-browser")
            or args[-2] != "--" or not args[-1].startswith("https://")):
        return args
    flags = args[1:-2]
    if ("--" in flags or [s for s in flags if s.startswith("--class=")] != ["--class=ZockoStream"]
            or [s for s in flags if s.startswith("--ozone-platform=")] != ["--ozone-platform=x11"]):
        return args
    if any(os.getenv(key) for key in ("LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE",
                                      "CHROMIUM_USER_FLAGS")):
        return args
    if any(s.partition("=")[0] in ("--disable-gpu", "--disable-gpu-compositing",
                                   "--disable-gpu-rasterization", "--disable-zero-copy",
                                   "--disable-gpu-memory-buffer-compositor-resources",
                                   "--use-gl", "--use-angle") for s in flags):
        return args
    if not _v3d_available():
        return args

    # Chromium 159 on Alpine. DefaultEnableGpuRasterization still consults
    # Chromium's GPU blocklist. The force-rasterization switch bypasses it.
    # SharedImageStubHighPriority prioritizes shared frames inside the GPU
    # scheduler without changing the CPU governor or process priorities.
    enabled = [s for s in flags if s.startswith("--enable-features=")]
    if len(enabled) > 1:
        return args
    selected = {name.strip().lstrip("*").split("<")[0].split(":")[0]
                for s in flags if s.startswith(("--enable-features=", "--disable-features="))
                for name in s.partition("=")[2].split(",")}
    extra = [name for name in ("DefaultEnableGpuRasterization", "SharedImageStubHighPriority")
             if name not in selected]
    if extra:
        if enabled:
            i = flags.index(enabled[0])
            existing = enabled[0].partition("=")[2].rstrip(",")
            flags[i] = "--enable-features=" + ",".join(filter(None, [existing, *extra]))
        else:
            flags.append("--enable-features=" + ",".join(extra))

    # Chromium checks scanout support before allocating compositor tiles.
    # Zero-copy covers tiles rasterized on the CPU with GPU compositing.
    for switch in ("--enable-gpu-memory-buffer-compositor-resources", "--enable-zero-copy"):
        if switch not in flags:
            flags.append(switch)
    return [args[0], *flags, *args[-2:]]
