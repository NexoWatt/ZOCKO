"""Install the Deck-specific hooks in the x86-64 system image."""
import pathlib
import sys

source = pathlib.Path(__file__).parent
root = pathlib.Path(sys.argv[1]).resolve()
assert root.name == 'x86_64' and root != pathlib.Path("/")
for binary in ('flatpak', 'xrandr', 'xinput', 'bwrap', 'xdg-dbus-proxy'):
    if not (root / 'usr/bin' / binary).is_file():
        raise SystemExit(f'Steam-Unterstützung erfordert {binary}')
for name in ['deck-setup', 'deck-display']:
    dest = root / 'usr/lib/zocko' / name
    dest.write_bytes((source / name).read_bytes())
    dest.chmod(0o755)
# There is no systemd-logind to grant the uaccess ACLs from steam-devices.
# Limit extra access to the console input group and Valve controllers.
for dest, contents in {
    'etc/udev/rules.d/79-zocko-steam.rules': '''KERNEL=="uinput", SUBSYSTEM=="misc", GROUP="input", MODE="0660"
KERNEL=="hidraw*", ATTRS{idVendor}=="28de", GROUP="input", MODE="0660"
SUBSYSTEM=="hidraw", KERNELS=="000[356]:28DE:*", GROUP="input", MODE="0660"
SUBSYSTEM=="input", ATTRS{id/vendor}=="28de", GROUP="input", MODE="0660"
''',
    'etc/xdg/xdg-desktop-portal/zocko-portals.conf': '''[preferred]
default=gtk
''',
}.items():
    path = root / dest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents)
