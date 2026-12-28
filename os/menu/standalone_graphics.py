"""Launch-local graphics options for ZOCKO OS Dolphin 2606a and PPSSPPQt 1.19.3."""
import os
from pathlib import Path


def _dolphin(args, scale, level):
    if args[-2] not in ("-e", "--exec"):
        return args
    # Dolphin's ShaderCache queues previously seen pipelines at startup.
    # Finish those before gameplay instead of competing with the first frames.
    # This cannot precompile effects encountered for the first time.
    options = [
        f"GFX.Settings.InternalResolution={scale}",
        "GFX.Settings.MSAA=1",
        "GFX.Settings.SSAA=False",
        "GFX.Settings.WaitForShadersBeforeStarting=True",
    ]
    if level:
        # VideoConfig.h: Force2x = 1, Force4x = 2. At 1x performance leave
        # the game's sampler alone. Never force bilinear filtering on sprites.
        options.append(f"GFX.Enhancements.MaxAnisotropy={level}")
    # Keep explicit command-line overrides and avoid duplicate -C entries.
    existing = {arg.removeprefix("--config=").partition("=")[0] for arg in args[1:-2]}
    flags = [part for option in options if option.partition("=")[0] not in existing
             for part in ("-C", option)]
    return [args[0], *flags, *args[1:]]


def _cpu_flag(text):
    # NativeApp.cpp: each CPU flag disables config saves. --appendconfig
    # immediately calls Save(), so the matching flag must precede it.
    in_cpu = False
    current = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            in_cpu = line.partition("]")[0].lower() == "[cpu"
        elif in_cpu:
            name, _, value = line.partition("=")
            if name.strip().lower() == "cpucore":
                if current is not None:
                    return None  # An ambiguous config must not change CPU mode.
                current = value.strip()
    if current is None:
        return "-j"  # PPSSPP's default on the two supported 64-bit OS builds.
    return {"0": "-i", "1": "-j", "2": "-r", "3": "-J"}.get(current)


def _ppsspp(args, scale, level, read, fragment):
    # Our PPSSPPQt recipe consists of the executable and a single game.
    # Never stack configs or CPU flags supplied by another launcher.
    if len(args) != 2:
        return args
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        text = read(config / "ppsspp/PSP/SYSTEM/ppsspp.ini", 1024**2).decode("utf-8-sig")
    except FileNotFoundError:
        text = ""
    flag = _cpu_flag(text)
    if not flag:
        return args
    # PPSSPP's anisotropy selector uses indices for Off, 2x, 4x, 8x, 16x.
    # Filter oblique surfaces on the GPU. Keep CPU texture upscaling off.
    path = fragment(f"[Graphics]\nInternalResolution = {scale}\n"
                    f"AnisotropyLevel = {(0, 2, 3)[level]}\nTexScalingLevel = 1\n", ".ini")
    return [args[0], flag, "--appendconfig=" + path, "--fullscreen", args[1]]


def prepare(args, profile, read, fragment):
    """Keep the per-title profile, input arguments and original save paths."""
    if len(args) < 2 or not Path(args[-1]).is_absolute() or profile["mode"] == "off":
        return args
    target, scale, level = profile["backend"], profile["scale"], profile["level"]
    if target == "dolphin" and Path(args[0]).name == "dolphin-emu":
        return _dolphin(args, scale, level)
    if target == "ppsspp" and Path(args[0]).name == "PPSSPPQt":
        return _ppsspp(args, scale, level, read, fragment)
    return args
