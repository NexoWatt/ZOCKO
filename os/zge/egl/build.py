"""Cross-build the ZGE EGL presenters in the Pi image builder, never on a console."""
from pathlib import Path
import stat
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
VARIANTS = {
    # SDL opens the presenter by an absolute path, separate from the musl EGL.
    "sdl/libzge-egl.so": "/usr/lib/libEGL.so.1",
    # Godot and RetroArch use the private glibc loader. Keep its EGL explicit.
    "glibc/libEGL.so.1": "/opt/zocko-retro/lib/libEGL.so.1",
}


def compile_one(folder, backend, *, cc=None):
    """DT_NEEDED exposes unmodified EGL symbols, even to dlsym(handle, ...)."""
    compiler = cc or ["clang-19", "--target=aarch64-linux-gnu", "-fuse-ld=lld-19"]
    common = [*compiler, "-fPIC", "-shared", "-nostdlib", "-ffreestanding",
              "-Wall", "-Wextra", "-Werror", "-Wl,--build-id=none,-z,now,-z,relro,-z,noexecstack"]
    stub = folder / "dependency.so"
    # This empty link-time stub determines only the NEEDED name. It never ships.
    subprocess.run([*common, "-Wl,-soname," + backend, "-x", "c", "/dev/null",
                    "-o", stub], check=True)
    lib = folder / "presenter.so"
    subprocess.run([*common, "-O2", "-fvisibility=hidden", "-Wl,-s",
                    '-DZGE_BACKEND="' + backend + '"', HERE / "present.c",
                    "-Wl,--no-as-needed", stub, "-o", lib], check=True)
    return lib.read_bytes()


def contents():
    with tempfile.TemporaryDirectory() as work:
        for path, backend in VARIANTS.items():
            data = compile_one(Path(work), backend)
            if data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\x00' or backend.encode() + b'\0' not in data:
                raise ValueError(f'Invalid Pi EGL image for {path}')
            yield Path("zge-egl") / path, data


def stage(target):
    for relative, data in contents():
        path = target / relative
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        with path.open('xb') as f:
            f.write(data)
        path.chmod(0o644)


def verify(target):
    for relative, data in contents():
        path = target / relative
        if (path.resolve(strict=True) != path.absolute() or not path.is_file()
                or stat.S_IMODE(path.stat().st_mode) != 0o644 or data != path.read_bytes()):
            raise ValueError(f'Pi EGL verification failed for {path}')
