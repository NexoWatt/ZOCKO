"""Verify the assembled target tree, including PC compaction and Pi modules."""
from configparser import ConfigParser
from pathlib import Path
from xml.etree import ElementTree


def verify_bluetooth(root):
    def require(path):
        if not (root / path).is_file():
            raise ValueError(f"{root.name}: missing Bluetooth dependency {path}")
        return root / path

    def match(pattern):
        if not any(path.is_file() for path in root.glob(pattern)):
            raise ValueError(f"{root.name}: no Bluetooth dependency matching {pattern}")

    for path in ("usr/lib/bluetooth/bluetoothd", "usr/bin/bluetoothctl", "usr/lib/zocko/bluetooth"):
        if not require(path).stat().st_mode & 0o111:
            raise ValueError(f"{path} not executable")
    if "::respawn:/usr/lib/zocko/bluetooth" not in require("etc/inittab").read_text().splitlines():
        raise ValueError("Bluetooth service missing from BusyBox init")
    # Alpine links the sixaxis, input (Classic + LE) and policy plugins into
    # bluetoothd. Do not silently drop cable pairing if the build flags change.
    daemon = require("usr/lib/bluetooth/bluetoothd").read_bytes()
    for plugin in (b"plugins/sixaxis.c", b"profiles/input/manager.c",
                   b"profiles/input/hog.c", b"plugins/policy.c"):
        if plugin not in daemon:
            raise ValueError(f"Missing built-in BlueZ plugin: {plugin!r}")
    for name, options in {
        "main": {"General": {"AlwaysPairable": "false", "PairableTimeout": "60",
                             "DiscoverableTimeout": "60", "JustWorksRepairing": "never"},
                 "Policy": {"AutoEnable": "true"}},
        "input": {"General": {"UserspaceHID": "true", "ClassicBondedOnly": "true",
                              "LEAutoSecurity": "true"}},
    }.items():
        config = ConfigParser()
        config.read(require(f"etc/bluetooth/{name}.conf"))
        for section, properties in options.items():
            if any(config.get(section, option) != value for option, value in properties.items()):
                raise ValueError(f"Check Bluetooth {name}.conf [{section}]")

    # The unprivileged kiosk uses the distribution's system-bus policy.
    policy = ElementTree.parse(require("usr/share/dbus-1/system.d/bluetooth.conf"))
    if (policy.find('./policy[@context="default"]/allow[@send_destination="org.bluez"]') is None or
            policy.find('./policy[@user="root"]/allow[@send_interface="org.bluez.Agent1"]') is None):
        raise ValueError("Check ZOCKO to BlueZ access and Agent1 callbacks")
    packages, = (root / "usr/lib").glob("python3.*/site-packages")
    for name in ("dbus/service.py", "dbus/mainloop/glib.py", "_dbus_bindings.*.so",
                 "_dbus_glib_bindings.*.so", "gi/_gi.*.so", "gi/overrides/GLib.py"):
        match(str(packages.relative_to(root) / name))
    require("usr/lib/girepository-1.0/GLib-2.0.typelib")

    kernel, = (root / "lib/modules").glob("*-*-*")
    modules = {Path(path).stem for path in (kernel / "modules.builtin").read_text().splitlines()}
    for line in (kernel / "modules.dep").read_text().splitlines():
        path, deps = line.split(":")
        if all((kernel / part).is_file() for part in [path, *deps.split()]):
            modules.add(Path(path).name.split(".ko")[0])
    required = {"bluetooth", "btusb", "btbcm", "btrtl", "rfkill", "uhid", "hidp", "evdev",
                "hid-generic", "usbhid", "joydev", "hid-nintendo", "hid-playstation", "hid-sony",
                "hid-microsoft", "hid-logitech-hidpp", "hid-magicmouse"}
    flags = set(require("boot/config-" + kernel.name).read_text().splitlines())
    features = {"BT_LE", "BT_BREDR", "HIDRAW", "FW_LOADER_COMPRESS_ZSTD"}
    match("lib/firmware/rtl_bt/*_fw.bin.zst")
    if root.name == "aarch64":
        required.add("hci_uart")
        features.update({"BT_HCIUART_BCM", "BT_HCIUART_SERDEV", "SERIAL_DEV_BUS"})
        require("lib/firmware/brcm/BCM4345C0.raspberrypi,5-model-b.hcd.zst")
    else:
        required.update({"btintel", "btmtk", "btqca"})
        for pattern in ("intel/ibt-*.sfi.zst", "intel/ibt-*.ddc.zst", "intel/ibt-*.bseq.zst",
                        "qca/*.tlv.zst", "mediatek/BT_RAM_CODE_*.bin.zst", "brcm/*.hcd.zst"):
            match("lib/firmware/" + pattern)
    if required - modules:
        raise ValueError(f"Incomplete Bluetooth/HID modules: {sorted(required - modules)}")
    missing = {f"CONFIG_{feature}=y" for feature in features} - flags
    if missing:
        raise ValueError(f"Missing Bluetooth kernel features: {sorted(missing)}")
    print(root.name, "BlueZ, system bus, GLib, cable pairing, HID and firmware OK")
