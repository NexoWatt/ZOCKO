"""Read-only check of the actual Godot runtime and the packaged X11 libraries."""
from pathlib import Path
import argparse
import json
import os
import re
import subprocess as sp

TARGETS = {"aarch64": (183, "ld-linux-aarch64.so.1", ("v3d",)),
           "x86_64": (62, "ld-linux-x86-64.so.2", ("iris", "radeonsi"))}
X11 = ("libXcursor.so.1", "libXi.so.6", "libXfixes.so.3")
# Godot and GLVND load several of these on demand, outside the game's DT_NEEDED list.
DIRECT = X11 + ("libX11.so.6", "libXext.so.6", "libXrender.so.1", "libXrandr.so.2",
                "libXinerama.so.1", "libxkbcommon.so.0", "libpulse.so.0", "libudev.so.1",
                "libfontconfig.so.1", "libGL.so.1", "libGLX_mesa.so.0",
                "libEGL.so.1", "libEGL_mesa.so.0", "libGLESv2.so.2")


def needed(program):
    dynamic = sp.check_output(["readelf", "-d", program], text=True, env=dict(os.environ, LC_ALL="C"))
    return re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic), re.findall(r"\(SONAME\).*?\[(.*?)\]", dynamic)


def audit(runtime, arch, squashfs=None, runner=None):
    machine, loader, drivers = TARGETS[arch]
    runtime = runtime.resolve(strict=True)
    lib = runtime / "lib"
    if (lib.resolve(strict=True) != lib or os.readlink(runtime / "ld-app") != "lib/" + loader
            or not os.access(runtime / "ld-app", os.X_OK)):
        raise ValueError(f"{arch} Godot loader mismatch")
    if json.loads((runtime / "50_mesa.json").read_text())["ICD"]["library_path"] != "libEGL_mesa.so.0":
        raise ValueError("Invalid EGL vendor library")
    known = set()
    todo = set(DIRECT) | {loader, "libc.so.6", "libm.so.6"}
    todo.update(f"dri/{driver}_dri.so" for driver in drivers)
    if runner is not None:
        # The pinned template uses the system's private glibc tree rather
        # than the host toolchain. Never execute it to discover dependencies.
        deps, _ = needed(runner)
        if not deps or not set(deps) <= {loader, "libc.so.6", "libm.so.6"}:
            raise ValueError(f"{arch} unexpected Godot dependencies: {deps}")
    while todo:
        name = todo.pop()
        if name in known:
            continue
        path = (lib / name).resolve(strict=True)
        path.relative_to(lib)
        with path.open("rb") as stream:
            header = stream.read(20)
        if (header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != machine
                or int.from_bytes(header[16:18], "little") != 3):
            raise ValueError(f"Wrong ELF target or type for {name}")
        deps, sonames = needed(path)
        if not name.startswith("dri/") and sonames != [name]:
            raise ValueError(f"Wrong SONAME for {name}: {sonames}")
        for dep in deps:
            if not re.fullmatch(r"[a-zA-Z0-9_+.][-a-zA-Z0-9_+.]*", dep) or "musl" in dep:
                raise ValueError(f"{name} requires an incompatible dependency: {dep}")
            todo.add(dep)
        known.add(name)
    if squashfs:
        # The old image had the Alpine counterparts only. Check the exact bytes
        # under /opt, even if the build tree contains other copies under /usr.
        for name in X11:
            packed = sp.check_output(["unsquashfs", "-processors", "1", "-no-wildcards", "-cat",
                                      squashfs, "opt/zocko-retro/lib/" + name])
            if not packed or packed != (lib / name).read_bytes():
                raise ValueError(f"Image and runtime disagree on {name}")
    print(f"{arch} Godot runtime OK. {len(known)} ELF libraries verified, including {', '.join(drivers)} and X11."
          + (" All three X11 files match the SquashFS image." if squashfs else ""), flush=True)
    return known


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runtime", type=Path)
    cli.add_argument("arch", choices=TARGETS)
    cli.add_argument("--squashfs", type=Path)
    cli.add_argument("--runner", type=Path)
    args = cli.parse_args()
    audit(args.runtime, args.arch, args.squashfs, args.runner)
