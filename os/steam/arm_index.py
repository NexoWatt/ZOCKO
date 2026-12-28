"""Project the signed Debian trixie index used by retro-runtime into download pins."""
import json
import lzma
from pathlib import Path
import re
import sys


# These are extracted as files only. No package hooks, daemons or APT on ZOCKO.
REQUIRED = {"bash", "dash", "coreutils", "libc6", "libstdc++6", "libgl1", "libgl1-mesa-dri",
            "mesa-vulkan-drivers", "libvulkan1", "bubblewrap", "dbus-daemon", "squashfs-tools"}
SEEDS = """
bash dash coreutils grep sed gawk findutils gzip bzip2 tar xz-utils file libmagic-mgc
hostname procps util-linux mount debianutils diffutils python3 python3-minimal python3.13
python3.13-minimal libpython3.13-stdlib libpython3.13-minimal bubblewrap squashfs-tools
dbus-bin dbus-daemon dbus-session-bus-common dbus-system-bus-common xdg-utils x11-utils
libgtk-3-0t64 libgtk2.0-0t64 libgtk-3-common libnss3 libnspr4 libcurl4t64 libcurl3t64-gnutls
libx11-6 libx11-xcb1 libxss1 libxtst6 libxrandr2 libxinerama1 libxxf86vm1 libxkbcommon0
libxcomposite1 libxdamage1 libxcb-dri3-0 libxcb-present0 libxfixes3 libxext6 libxi6 libxcursor1
libasound2t64 libasound2-data libasound2-plugins libpulse0 libopenal1 libopenal-data
libibus-1.0-5 libva2 libva-drm2 libva-x11-2 libvpx9 libsdl2-2.0-0 libsdl2-mixer-2.0-0
libgl1 libgl1-mesa-dri libglx-mesa0 libegl1 libegl-mesa0 libgles2 mesa-vulkan-drivers
libvulkan1 libgbm1 libdrm2 libudev1 libc6 libstdc++6 zlib1g libbz2-1.0 libsecret-1-0
libpipewire-0.3-0t64 libnm0 libssh2-1t64
libcups2t64 libdbus-glib-1-2 libnotify4 libgssapi-krb5-2 libunwind8 libcap2 libarchive13t64
fontconfig fontconfig-config fonts-dejavu-core libglib2.0-bin gsettings-desktop-schemas
""".split()


def records(stream):
    row = {}
    for line in stream:
        if line == '\n':
            if row:
                yield row
            row = {}
            continue
        key, _, value = line.partition(': ')
        if key in {'Package', 'Architecture', 'SHA256', 'Filename', 'Size', 'Depends', 'Pre-Depends'}:
            row[key] = value.strip()
    if row:
        yield row


def project(stream, seeds=SEEDS):
    packages = {r["Package"]: r for r in records(stream) if r["Architecture"] in ("arm64", "all")}
    todo = set(seeds)
    result = {}
    while todo:
        name = todo.pop()
        if name in result:
            continue
        if name not in packages:
            if name in REQUIRED:
                raise ValueError(f'Missing required Steam package: {name}')
            print(f'Optional Steam package unavailable: {name}', file=sys.stderr)
            continue
        row = packages[name]
        path, digest, size = row['Filename'], row['SHA256'], int(row['Size'])
        if not (re.fullmatch(r'pool/main/(?:[a-z0-9+./_~:-]|%3a)+\.deb', path, re.I) and '..' not in path
                and re.fullmatch('[a-f0-9]{64}', digest) and 0 < size <= 256 * 1024**2):
            raise ValueError(f'Invalid Debian download metadata for {name}')
        result[name] = (path, digest, size)
        # Shared-object closure. Skip OS configuration packages and virtual services.
        for key in ('Depends', 'Pre-Depends'):
            for group in row.get(key, '').split(','):
                for dep in group.split('|'):
                    pkg = dep.strip().split(' ')[0].partition(':')[0]
                    if pkg in packages:
                        if pkg.startswith(('lib', 'mesa-', 'zlib')):
                            todo.add(pkg)
                        break
    return result


if __name__ == "__main__":
    index, root = map(Path, sys.argv[1:])
    assert root.name == 'aarch64' and (root / 'usr/bin/bwrap').is_file()
    with lzma.open(index, 'rt') as stream:
        pins = project(stream)
    dest = root / 'usr/share/zocko/arm-runtime.json'
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(pins, sort_keys=True))
    print('Steam ARM64:', len(pins), 'Debian package pins')
