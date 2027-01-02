"""Per-window Chromium settings for Pi 5 V3D and compact Intel and AMD PCs."""
import os
from pathlib import Path
import secrets
import shutil
import stat
import time

import boost
import cloud_boost
import hardware


DRM = Path("/sys/class/drm")
RENDER = Path("/dev/dri")
RUN = Path("/run")
MOUNTS = Path("/proc/self/mountinfo")
MEMINFO = Path("/proc/meminfo")


def _private(path):
    info = path.lstat()
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077)


def cache_flags(flags, *, pc=False):
    """Keep only disposable browser cache in private tmpfs. Never move a login."""
    # Compact PCs have a separate, reversible browser setting. It does not change
    # the system-wide CPU policy or depend on the Pi's boost files.
    if not pc and not (boost.ENABLED.is_file() and cloud_boost.ENABLED.is_file()):
        return []
    if any(arg.partition("=")[0] in ("--disk-cache-dir", "--disk-cache-size",
                                     "--disable-cache", "--type") for arg in flags):
        return []
    import stream_session
    dirs = [s for s in flags if s.partition("=")[0] == "--user-data-dir"]
    profile = next((name for name in stream_session.PROVIDERS if name != "luna-compat"
                    and dirs == ["--user-data-dir=" + str(cloud_boost.PROFILES/("zocko-" + name))]), None)
    if not profile or os.geteuid() != cloud_boost.USER:
        return []

    try:
        runtime = RUN / "user/1000"
        if not _private(runtime) or (pc and not _scratch_mount(runtime)):
            return []
        with MOUNTS.open() as mounts:
            if not any(row.split()[4] == str(RUN) and " - tmpfs " in row for row in mounts):
                return []
        if RUN.stat().st_dev != runtime.stat().st_dev or shutil.disk_usage(runtime).free < 256*1024**2:
            return []
        kb = next((line.split()[1:] for line in MEMINFO.read_text().splitlines()
                   if line.startswith("MemAvailable:")), [])
        if len(kb) != 2 or kb[1] != "kB" or not kb[0].isdigit() or int(kb[0]) < 2*1024**2:
            return []
        size = 32 if int(kb[0]) >= 4*1024**2 else 16
        folder = runtime/("zocko-cache-" + profile)
        folder.mkdir(mode=0o700, exist_ok=True)
        if _private(folder) and folder.stat().st_dev == RUN.stat().st_dev:
            return ["--disk-cache-dir=" + str(folder), "--disk-cache-size=" + str(size*1024**2)]
    except (OSError, ValueError, IndexError):
        pass
    return []


def mesa_environment(argv):
    """Keep transient V3D shaders off the SD card. Keep normal PC shader caches."""
    if (os.uname().machine != "aarch64" or not argv or argv[0] not in ("/usr/bin/chromium", "/usr/bin/chromium-browser")
            or len(argv) < 6 or argv[-2] != "--" or not argv[-1].startswith("https://")
            or any(key.startswith(("MESA_SHADER_CACHE_", "MESA_DISK_CACHE_"))
                   for key in os.environ)):
        return None
    flags = argv[1:-2]
    cached = [s for s in flags if s.partition("=")[0] in ("--disk-cache-dir", "--disk-cache-size")]
    if len(cached) != 2 or "--disk-cache-size=33554432" not in cached:
        return None
    # Re-check all launch, driver, memory and tmpfs guards immediately before
    # spawning Chromium. Do not trust a --disk-cache-dir path supplied alone.
    original = [arg for arg in argv[:-2] if arg not in cached] + argv[-2:]
    if tune(original) != list(argv):
        return None
    if not cached[0].startswith("--disk-cache-dir="):
        return None
    root = Path(cached[0].partition("=")[2])
    target = root.with_name(root.name.replace("zocko-cache-", "zocko-shaders-", 1))
    try:
        target.mkdir(mode=0o700, exist_ok=True)
        if _private(target) and target.stat().st_dev == RUN.stat().st_dev:
            return dict(os.environ, MESA_SHADER_CACHE_DIR=str(target), MESA_SHADER_CACHE_MAX_SIZE="16M")
    except OSError:
        pass
    return None


def _scratch_mount(runtime):
    """Only our original /run tmpfs, never a mount under the cache tree."""
    if (os.geteuid() != cloud_boost.USER or not _private(runtime)
            or runtime.resolve(strict=True) != runtime or runtime.stat().st_dev != RUN.stat().st_dev):
        return False
    valid = False
    with MOUNTS.open() as mounts:
        for line in mounts:
            path = line.split()[4]
            if path == str(RUN):
                valid = " - tmpfs " in line
            elif path == str(runtime) or path.startswith(str(runtime) + "/zocko-"):
                return False
    return valid


class _Scratch:
    """One private, non-reused directory per cache and Popen. No profile data."""

    def __init__(self, runtime):
        self.runtime = runtime
        self.dirs = []
        self.proc = None

    def create(self, root):
        flags = os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW
        parent = os.open(root, flags)
        try:
            info = os.fstat(parent)
            if (info.st_uid != os.geteuid() or info.st_mode & 0o077
                    or info.st_dev != RUN.stat().st_dev or not os.path.samestat(info, root.lstat())):
                raise PermissionError
            name = "session-" + secrets.token_hex(16)
            os.mkdir(name, mode=0o700, dir_fd=parent)
            # Keep the original inode pinned, even if a directory is
            # removed and another one is created under the same name.
            child = os.open(name, flags, dir_fd=parent)
            self.dirs.append((parent, name, child))
            return str(root / name)
        except BaseException:
            os.close(parent)
            raise

    def close(self):
        try:
            if self.proc is not None:
                import game_sessions
                if self.proc.poll() is None:
                    return
                # The launcher's waiter has reaped the browser. Give short-
                # lived renderers time to finish without blocking the menu.
                for delay in (0, .1, .4, 1, 2):
                    if delay:
                        time.sleep(delay)
                    if not game_sessions.session_busy(self.proc.pid):
                        break
                else:
                    return
            if not _scratch_mount(self.runtime):
                return
            for parent, name, original in self.dirs:
                try:
                    current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                    if (stat.S_ISDIR(current.st_mode) and not current.st_mode & 0o077
                            and current.st_uid == os.geteuid() and os.path.samestat(os.fstat(original), current)):
                        shutil.rmtree(name, dir_fd=parent)
                except OSError:
                    pass
        except (IndexError, OSError, RuntimeError):
            pass
        finally:
            for parent, _, child in self.dirs:
                os.close(child)
                os.close(parent)
            self.dirs.clear()


def private_caches(argv, env, resources):
    """Scope verified tmpfs flags to this launch. Never delete existing entries."""
    import stream_session
    if (not shutil.rmtree.avoids_symlink_attacks or len(argv) < 6
            or argv[0] not in ("/usr/bin/chromium", "/usr/bin/chromium-browser")
            or argv[-2] != "--" or not argv[-1].startswith("https://")
            or "--disable-background-mode" not in argv[1:-2]):
        return argv, env, None
    profile = stream_session._profile(argv, require_class=True)
    if not profile:
        return argv, env, None
    name = profile.name.removeprefix("zocko-")
    runtime = RUN / "user/1000"
    disk = runtime / ("zocko-cache-" + name)
    shaders = runtime / ("zocko-shaders-" + name)
    dirs = [s for s in argv[1:-2] if s.partition("=")[0] == "--disk-cache-dir"]
    if dirs != ["--disk-cache-dir=" + str(disk)]:
        return argv, env, None
    scratch = _Scratch(runtime)
    try:
        if not _scratch_mount(runtime):
            return argv, env, None
        args = list(argv)
        args[args.index(dirs[0])] = "--disk-cache-dir=" + scratch.create(disk)
        if env and env.get("MESA_SHADER_CACHE_DIR") == str(shaders):
            env = dict(env, MESA_SHADER_CACHE_DIR=scratch.create(shaders))
        resources.callback(scratch.close)
        return args, env, scratch
    except (OSError, IndexError, RuntimeError):
        scratch.close()
        return argv, env, None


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
    pc = False
    render = None
    if not _v3d_available():
        # A browser with the wrong profile, an external launcher or a second
        # GPU must never inherit PC decoder/compositor options.
        import stream_session
        profile = stream_session._profile(args, require_class=True)
        if (profile is None or profile.name == "zocko-luna-compat" or
                os.geteuid() != cloud_boost.USER or os.uname().machine != "x86_64" or
                any(os.getenv(key) for key in ("DRI_PRIME", "LIBVA_DRIVER_NAME", "LIBVA_DRIVERS_PATH")) or
                any(s.partition("=")[0] in ("--guest", "--incognito", "--disable-extensions") for s in flags)):
            return args
        pc = True
        if hardware.intel_compact():
            render = hardware.intel_render()
        else:
            _, render = hardware.compact_adapter()
            if not render:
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
    wanted = []
    if not pc or render:
        wanted.extend(("DefaultEnableGpuRasterization", "SharedImageStubHighPriority"))
    if (render and "AcceleratedVideoDecodeLinuxGL" not in selected and
            not any(s.partition("=")[0] in ("--disable-accelerated-video-decode",
                                            "--disable-accelerated-video-decode-for-webrtc")
                    for s in flags) and hardware.va_h264(render, background=True)):
        # Leave Chromium's codec selection, sandbox, GPU blocklist and
        # driver workarounds intact. A successful probe is not a live FPS test.
        wanted.append("AcceleratedVideoDecodeLinuxGL")
    extra = [name for name in wanted if name not in selected]
    if extra:
        if enabled:
            i = flags.index(enabled[0])
            existing = enabled[0].partition("=")[2].rstrip(",")
            flags[i] = "--enable-features=" + ",".join(filter(None, [existing, *extra]))
        else:
            flags.append("--enable-features=" + ",".join(extra))

    # Chromium checks scanout support before allocating compositor tiles.
    # Zero-copy covers tiles rasterized on the CPU with GPU compositing.
    if not pc or render:
        for switch in ("--enable-gpu-memory-buffer-compositor-resources", "--enable-zero-copy"):
            if switch not in flags:
                flags.append(switch)
    return [args[0], *flags, *cache_flags(flags, pc=pc), *args[-2:]]
