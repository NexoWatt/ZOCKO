"""Install and check the Pi 5 host tools only. Android itself lives on /data."""
from pathlib import Path


IMAGES = "usr/share/waydroid-extra/images"
POLICY = "usr/share/dbus-1/system.d/id.waydro.Container.conf"
FIREWALL = "usr/lib/zocko/waydroid.nft"
AUTOSTART = ("etc/xdg/autostart/waydroid-session.desktop",
             "usr/share/dbus-1/system-services/id.waydro.Container.service")

# The root service provisions verified images locally. Never expose the
# separate D-Bus initializer or auto-activate the container via a bus query.
BUS_POLICY = """<busconfig>
    <policy context="default">
        <deny send_destination="id.waydro.Container" send_path="/Initializer"/>
    </policy>
    <policy user="root">
        <allow own="id.waydro.Container"/>
        <allow send_destination="id.waydro.Container" send_path="/ContainerManager"/>
    </policy>
    <policy user="zocko">
        <allow send_destination="id.waydro.Container" send_path="/ContainerManager"/>
    </policy>
</busconfig>
"""

# waydroid-net.sh accepts forwarded traffic in its own table. Apply this
# independent table atomically before starting the container, including on
# subsequent launches. Do not change unrelated host or network rules.
RULES = """add table inet zocko_android
delete table inet zocko_android
table inet zocko_android {
    chain forward {
        type filter hook forward priority -5; policy accept;
        oifname "waydroid0" tcp dport 5555 drop
        oifname "waydroid0" ct state established,related accept
        oifname "waydroid0" drop
    }
}
"""

CONFIG = {
    POLICY: BUS_POLICY,
    FIREWALL: RULES,
    "etc/NetworkManager/conf.d/90-zocko-waydroid.conf":
        "[device-zocko-waydroid]\nmatch-device=interface-name:waydroid0\nmanaged=0\n",
}


def install(root):
    """Run in the unprivileged package tree, never during boot."""
    if root.name != "aarch64" or not (root / "usr/bin/waydroid").is_file():
        raise ValueError("Expected Pi 5 package tree with Waydroid")
    for path in AUTOSTART:
        (root / path).unlink(missing_ok=True)
    for path, text in CONFIG.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            raise ValueError(path)
        target.write_text(text)
        target.chmod(0o644)
    # /var is tmpfs. The launcher binds persistent data only on demand.
    # Waydroid recognizes this exact pathname as preinstalled (offline).
    link = root / IMAGES
    link.parent.mkdir(parents=True, exist_ok=True)
    if not link.is_symlink():
        link.symlink_to("/var/lib/waydroid/images")
    if link.readlink() != Path("/var/lib/waydroid/images"):
        raise ValueError("Unexpected Waydroid image location")


def verify(root):
    if root.name != "aarch64":
        if (root / "usr/bin/waydroid").exists() or (root / IMAGES).is_symlink() or (root / FIREWALL).exists():
            raise ValueError("Unexpected Waydroid host on PC")
        return
    if (root / IMAGES).readlink() != Path("/var/lib/waydroid/images"):
        raise ValueError("Offline Waydroid image path missing")
    for path in (*AUTOSTART, "var/lib/waydroid", "data/waydroid", "etc/waydroid-extra/images", "usr/bin/adb"):
        if (root / path).is_symlink() or (root / path).exists():
            raise ValueError(f"Unexpected Android payload or startup path: {path}")
    for path, text in CONFIG.items():
        target = root / path
        if target.is_symlink() or target.read_text() != text or target.stat().st_mode & 0o022:
            raise ValueError(f"Incorrect Android configuration: {path}")
    for path in ("bin/mount", "bin/umount", "usr/bin/waydroid", "usr/bin/weston", "usr/bin/lxc-info", "usr/bin/lxc-start",
                 "usr/bin/lxc-stop", "usr/bin/lxc-attach", "usr/bin/getent", "usr/bin/dbus-send",
                 "usr/bin/gdbus", "usr/sbin/dnsmasq", "usr/sbin/iptables", "usr/sbin/nft",
                 "sbin/modprobe", "sbin/ip", "usr/lib/waydroid/data/scripts/waydroid-net.sh"):
        tool = root / path
        # Stage creates absolute BusyBox links for the target system.
        if path in ("bin/mount", "bin/umount") and tool.is_symlink() and tool.readlink() == Path("/bin/busybox"):
            tool = root / "bin/busybox"
        if not tool.is_file() or not tool.stat().st_mode & 0o111:
            raise ValueError(f"Missing Android host tool: {path}")
    for pattern in ("usr/lib/weston/kiosk-shell.so", "usr/lib/libweston-*/x11-backend.so",
                    "usr/lib/libweston-*/gl-renderer.so", "usr/lib/python*/site-packages/gbinder.*.so"):
        if not any(path.is_file() for path in root.glob(pattern)):
            raise ValueError(f"Missing Android host library: {pattern}")
    tools = root / "usr/lib/waydroid/tools"
    defaults = (tools / "config/__init__.py").read_text()
    if (f'"/{IMAGES}"' not in defaults or '"auto_adb": "False"' not in defaults or
            'ro.adb.secure=1' not in (tools / "helpers/lxc.py").read_text() or
            'lxc.net.0.link = waydroid0' not in (tools.parent / "data/configs/config_3").read_text()):
        raise ValueError("Review Waydroid defaults before shipping")
    verify_kernel(root)


def verify_kernel(root):
    kernel, = (root / "lib/modules").glob("*-rpi")
    flags = set((root / "boot" / ("config-" + kernel.name)).read_text().splitlines())
    for key in ("ARM64_4K_PAGES", "ANDROID_BINDER_IPC", "ANDROID_BINDERFS", "MEMFD_CREATE",
                "CGROUPS", "NAMESPACES", "USER_NS", "NET_NS", "SECCOMP_FILTER", "EXT4_FS_POSIX_ACL",
                "BLK_DEV_LOOP", "NF_TABLES_INET"):
        if f"CONFIG_{key}=y" not in flags:
            raise ValueError(f"Missing Pi kernel feature: {key}")
    modules = {Path(line.partition(":")[0]).name.split(".ko")[0] for line in
               (kernel / "modules.dep").read_text().splitlines() if (kernel / line.partition(":")[0]).is_file()}
    for key, module in (("VETH", "veth"), ("BRIDGE", "bridge"), ("OVERLAY_FS", "overlay"), ("FUSE_FS", "fuse"),
                        ("NF_TABLES", "nf_tables"), ("NFT_CT", "nft_ct"), ("NFT_MASQ", "nft_masq"),
                        ("NF_NAT", "nf_nat"), ("NF_CONNTRACK", "nf_conntrack")):
        if f"CONFIG_{key}=y" not in flags and module not in modules:
            raise ValueError(f"Missing Pi kernel module: {module}")
