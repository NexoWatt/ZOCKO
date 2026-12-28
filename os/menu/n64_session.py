"""Private Mupen64Plus-Next settings for a single local game launch."""
from pathlib import Path
import re
import tempfile

from retro_graphics import N64_SIZES

CORE = "mupen64plus_next"
DIAGNOSTICS = ("video", "cpu")
PI_MODES = ("smooth", "quality")
MODES = ("auto", *PI_MODES, *DIAGNOSTICS)
PI = "/opt/zocko-retro/cores/mupen64plus_next_libretro.so"


def options(mode):
    if mode not in (*MODES, "detail"):
        raise ValueError("Unbekannter N64-Startmodus.")
    # Keep the cartridge's own timing and framebuffer effects in all modes.
    # The optional worker is Mupen's renderer, never a second RetroArch queue.
    values = {
        "rdp-plugin": "gliden64", "rsp-plugin": "hle",
        "cpucore": "cached_interpreter" if mode == "cpu" else "dynamic_recompiler",
        "ThreadedRenderer": "True" if mode == "smooth" else "False", "Framerate": "Original",
        "aspect": "4:3", "43screensize": N64_SIZES[{"quality": 1, "detail": 2}.get(mode, 0)],
        "EnableNativeResFactor": "0", "MultiSampling": "0", "FXAA": "0", "EnableFBEmulation": "True",
        "EnableCopyColorToRDRAM": "Sync" if mode in DIAGNOSTICS else "Async", "EnableCopyDepthToRDRAM": "Software",
        "GLideN64IniBehaviour": "late",
    }
    return "".join(f'mupen64plus-{name} = "{value}"\n' for name, value in values.items())


def config(mode, path, pi):
    driver = 'video_context_driver = "egl_x"\n' if pi else ""
    isolate = ('game_specific_options = "false"\nauto_overrides_enable = "false"\n'
               'savestate_auto_load = "false"\n' if mode in DIAGNOSTICS else "")
    # An extra ~16 ms on top of RetroArch's usual 64 ms cushions short stalls
    # at the cost of latency. Only apply it on explicit per-game opt-in.
    audio = ('audio_sync = "true"\naudio_rate_control = "true"\n'
             'audio_latency = "80"\naudio_resampler_quality = "2"\n'
             if pi and mode == "smooth" else "")
    return (driver + isolate + audio + 'video_driver = "gl"\nvideo_threaded = "false"\n'
            'video_force_aspect = "true"\nvideo_smooth = "false"\n'
            'video_scale_integer = "false"\nvideo_shader_enable = "false"\n'
            f'core_options_path = "{path}"\nglobal_core_options = "true"\nconfig_save_on_exit = "false"\n')


def command(argv, mode, session, *, game_id=None):
    import game_graphics
    import n64_file
    args = list(argv)
    if len(args) < 4 or args[-3] != "-L" or Path(args[-2]).name != CORE + "_libretro.so":
        raise ValueError("Für die N64-Bildhilfe bitte Mupen64Plus-Next auswählen.")
    probe = mode == "probe"
    pi = str(args[-2]) == PI
    if not probe and mode not in MODES:
        raise ValueError("Unbekannter N64-Startmodus.")
    if not pi and mode in PI_MODES:
        raise ValueError("Dieses N64-Profil benötigt den Pi-Spielkern von ZOCKO.")
    if not probe:
        args[-1] = str(session.enter_context(n64_file.prepare(Path(args[-1]))))
    if mode == "auto":
        # Probe once, here, after the cartridge has passed validation. A manual
        # N64 rescue mode always overrides the general per-game profile.
        key = game_graphics._key(game_id)
        try:
            choice = game_graphics._mode(key) if key else "auto"
            if choice == "off":
                if not pi:
                    return args
                # Only the GLES3 context is required for the packaged Pi frontend.
                driver = game_graphics._fragment('video_context_driver = "egl_x"\nvideo_driver = "gl"\n')
                return game_graphics._append_retroarch(args, driver)
            if choice == "auto":
                if not key and not pi:
                    return args
                if key:
                    profile = game_graphics._profile(key, CORE, choice)
                    if profile["nativePC"] and not pi:
                        return args
                    choice = profile["effective"]
            mode = {"balanced": "quality", "quality": "detail"}.get(choice, "auto")
        except (OSError, ValueError, RuntimeError):
            if not pi:
                return args
            mode = "auto"  # Conservative 320×240 if hardware/profile reads fail.
    private = Path(session.enter_context(tempfile.TemporaryDirectory(prefix="zocko-n64-", dir=game_graphics._runtime())))
    if not re.fullmatch(r"/[A-Za-z0-9._/-]+", str(private)):
        raise ValueError("N64-Einstellungen können hier nicht angelegt werden.")
    if probe:
        # Keep test saves and screenshots out of the user's real game folder.
        from probe_n64 import cartridge
        fixture = private / "ZOCKO-Testbild.z64"
        fixture.write_bytes(cartridge())
        args[-1] = str(fixture)
        args[-3:-3] = ["--max-frames", "300"]
        mode = "video"
    opt, cfg = private / "game.opt", private / "session.cfg"
    opt.write_text(options(mode))
    text = config(mode, opt, pi)
    if probe:
        text += (f'savefile_directory = "{private}"\nsavestate_directory = "{private}"\n'
                 'history_list_enable = "false"\naudio_enable = "false"\n')
    cfg.write_text(text)
    return game_graphics._append_retroarch(args, str(cfg))
