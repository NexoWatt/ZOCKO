"""Reject an incomplete published image. A mapping alone is not an installed emulator."""
import json
from pathlib import Path
import zocko_cores as z


def verify_profiles(root):
    base = root / "usr/share/zocko/linux"
    data = json.loads((base / "catalog.json").read_text())
    rows = {s["id"]: s for s in data["systems"]}
    assert len(rows) == len(data["systems"]) == 58
    # Xbox runtimes are provisioned independently of the 56 retro profiles.
    assert {"xbox", "xbox360"} <= rows.keys()
    rows = {k: v for k, v in rows.items() if k not in ("xbox", "xbox360")}
    assert (base / "provenance.json").read_bytes() == (z.BASE / "provenance.json").read_bytes()
    assert (base / "zocko_cores.py").read_bytes() == (z.BASE / "zocko_cores.py").read_bytes()
    for path in ("usr/local/bin/zocko-retro", "opt/zocko-retro/retroarch", "usr/bin/retroarch",
                 "usr/bin/mednafen", "usr/bin/PPSSPPQt", "usr/bin/dolphin-emu"):
        assert (root / path).stat().st_mode & 0o111, path
    extra = root / z.BUNDLED.relative_to("/")
    manifest = z.bundled_specs(extra)
    pi = root.name == "aarch64"
    assert set(manifest) == (z.PUBLIC | set(z.XBOX_PINS) if pi else z.PUBLIC - {"mupen64plus_next"})
    for key, spec in z.XBOX_PINS.items():
        assert (extra / z.filename(key)).exists() == pi
        license_file = Path("licenses") / spec["license"]
        assert (extra.parent / license_file).read_bytes() == (z.BASE / license_file).read_bytes()
        if pi:
            assert z.verified(extra / z.filename(key), spec), key
            assert manifest[key] == {k:spec[k] for k in ("size", "so_sha256")}
            assert f'"$root/cores/{z.filename(key)}"' in (root / "usr/local/bin/zocko-retro").read_text()
            for lib in spec["needed"]:
                assert (extra.parent / "lib" / lib).is_file(), lib
    if pi:
        assert (extra.parent / "retroarch-gles3").stat().st_mode & 0o111
        for item in ("broadcom_icd.json", "lib/libvulkan_broadcom.so", "lib/libvulkan.so.1",
                     "lib/dri/zink_dri.so"):
            assert (extra.parent / item).is_file(), item
        assert 'video_driver = "vulkan"' in (extra.parent / "xbox-vulkan.cfg").read_text()
    assert (extra.parent / "licenses/Play.txt").read_bytes() == (z.BASE / "licenses/Play.txt").read_bytes()
    assert 'video_driver = "glcore"' in (extra.parent / "play.cfg").read_text()
    assert z.verified(extra / z.filename("play"), z.PINS["play"][root.name])
    assert "play" in rows["ps2"]["cores"] and "pcsx_rearmed" in rows["psx"]["cores"]
    for key, spec in manifest.items():
        assert z.verified(extra / z.filename(key), spec), key
    stock = {p.name.removesuffix("_libretro.so") for p in (root / "usr/lib/libretro").glob("*_libretro.so")}
    assert ("mupen64plus_next" in stock) == (not pi)
    standalone = {"gc":"dolphin", "wii":"dolphin", "psp":"ppsspp",
                  **dict.fromkeys(("megadrive", "sms", "gamegear", "saturn", "pce", "pcecd", "pcfx"), "mednafen")}
    active = {"sg1000", "chip8", "schip"}
    for key, item in rows.items():
        if standalone.get(key) in item["emulators"]:
            active.add(key)
        if "retroarch" in item["emulators"] and (stock | set(manifest)).intersection(item["cores"]):
            active.add(key)
    remaining = set(rows) - active
    assert len(active) == 40 and remaining == {k for k, v in z.SYSTEMS.items() if v not in z.PUBLIC}, remaining
    for key in remaining:
        assert z.SYSTEMS[key] in rows[key]["cores"] and "retroarch" in rows[key]["emulators"]
    print(root.name, "40 retro profiles installed, 16 via 12 user-supplied cores.",
          "2 bundled Xbox cores." if pi else "2 optional Xbox profiles.")
