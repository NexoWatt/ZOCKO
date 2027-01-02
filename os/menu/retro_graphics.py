"""Rendering choices for the specific libretro builds shipped with ZOCKO OS."""
import os
from pathlib import Path
import re
import tempfile

N64 = "mupen64plus_next"
# The names on disk come from retro_get_system_info, not our catalogue.
LIBRARIES = {
    "pcsx_rearmed": "PCSX-ReARMed", "flycast": "Flycast",
    "desmume": "DeSmuME", "melonds": "melonDS", "bsnes": "bsnes",
}
CORES = (*LIBRARIES, N64)
XBOX = ("xemu", "xenia_edge")
RETRO = (*CORES, "retroarch", "play", *XBOX)
N64_SIZES = ("320x240", "640x480", "960x720")
FLYCAST_SIZES = ("640x480", "800x600", "960x720")


def identify(program, core):
    if program == "retroarch":
        for name in (N64, "bsnes", "melonds", "desmume"):
            if core == f"/usr/lib/libretro/{name}_libretro.so":
                return name
    if program == "zocko-retro":
        for name in (N64, "pcsx_rearmed", "play", *XBOX):
            if core == f"/opt/zocko-retro/cores/{name}_libretro.so":
                if name in XBOX and os.uname().machine != "aarch64":
                    return "retroarch"
                return name
        if re.fullmatch(r"/home/zocko/\.local/share/zocko/retro/(aarch64|x86_64)/[0-9a-f]{64}/flycast_libretro\.so", core):
            return "flycast"
    return "retroarch"


def describe(core, level, *, native_pc=False, packed=False, pi=False):
    if core == N64:
        if native_pc:
            return "N64 · Standard", "Die vorhandenen N64-Einstellungen bleiben erhalten."
        size = N64_SIZES[level].replace("x", " × ")
        hint = "Bei Tonaussetzern „N64 · Bild und Ton → Ton stabilisieren“ wählen." if pi else "Bei Tonaussetzern „Leistung“ wählen."
        return f"N64 · {size} · 4:3", hint
    if core == "pcsx_rearmed":
        # Old external PS-X EXEs can share a drawing region across pages.
        # The enhanced renderer then displays a stale page every other frame.
        upscale = level == 2 or (level == 1 and not packed)
        return ("PS1 · 2× bei geeigneten Spielen" if upscale else "PS1 · Standard",
                "GALAXIO erhöht die Auflösung externer EXE-Dateien nicht. Bei Bildfehlern „Leistung“ wählen.")
    if core == "flycast":
        size = FLYCAST_SIZES[level].replace("x", " × ")
        return f"Dreamcast / NAOMI / Atomiswave · {size}", "Originaltempo ohne automatisches Überspringen von Bildern."
    if core == "desmume":
        size = "512 × 384" if level == 2 else "256 × 192"
        return f"Nintendo DS · {size}", "Die Anordnung der beiden DS-Bildschirme bleibt erhalten."
    if core == "melonds":
        return ("Nintendo DS · separater Renderthread" if level else "Nintendo DS · Standard",
                "Die interne Auflösung bleibt unverändert.")
    if core == "bsnes":
        return ("SNES · Mode 7 in 2×" if level == 2 else "SNES · scharfe Pixel",
                "Die höhere Auflösung wirkt nur in Mode-7-Szenen.")


def options(core, level, key, path):
    if core == "pcsx_rearmed":
        if not level or (Path(path).suffix.lower() == ".exe" and (level < 2 or key not in ("pack:sternwache", "pack:schaltwerk"))):
            return {}
        return {"pcsx_rearmed_neon_enhancement_enable": "enabled",
                "pcsx_rearmed_neon_enhancement_no_main": "disabled",
                "pcsx_rearmed_frameskip_type": "disabled"}
    if core == "flycast":
        return {"reicast_internal_resolution": FLYCAST_SIZES[level],
                "reicast_anisotropic_filtering": ("off", "2", "4")[level],
                "reicast_threaded_rendering": "enabled", "reicast_frame_skipping": "disabled",
                "reicast_auto_skip_frame": "disabled"}
    if core == "desmume":
        return {"desmume_num_cores": "2", "desmume_frameskip": "0",
                "desmume_internal_resolution": "512x384" if level == 2 else "256x192"}
    if core == "melonds" and level:
        return {"melonds_threaded_renderer": "enabled"}
    if core == "bsnes" and level == 2:
        return {"bsnes_mode7_scale": "2x", "bsnes_mode7_supersample": "OFF"}
    return {}


def _existing(library, read):
    """Preserve unrelated core options. Leave custom layouts entirely alone."""
    root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "retroarch"

    def load(file):
        try:
            return read(file, 512 * 1024).decode("utf-8-sig")
        except FileNotFoundError:
            return None

    cfg = load(root / "retroarch.cfg") or ""
    if re.search(r"^\s*(?:#include|core_options_path\s*=|rgui_config_directory\s*=)", cfg, re.M):
        return None
    if not re.search(r'^\s*global_core_options\s*=\s*"?(?:true|1)\b', cfg, re.M | re.I):
        text = load(root / "config" / library / (library + ".opt"))
        if text is not None:
            return text
    return load(root / "retroarch-core-options.cfg") or ""


def session_file(core, values, runtime, session, read):
    """RetroArch writes its options on exit even with config_save_on_exit off."""
    if not values or session is None:
        return None
    try:
        text = _existing(LIBRARIES[core], read)
        if text is None or re.search(r"^\s*#include", text, re.M):
            return None
        keep = [line for line in text.splitlines() if line.partition("=")[0].strip() not in values]
        keep.extend(f'{name} = "{value}"' for name, value in values.items())
        private = session.enter_context(tempfile.TemporaryDirectory(prefix="zocko-core-", dir=runtime))
        target = Path(private) / "graphics.opt"
        target.write_text("\n".join(keep) + "\n")
        return str(target)
    except (OSError, ValueError, RuntimeError):
        return None
