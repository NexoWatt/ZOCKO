"""Verify the assembled target tree, including PC compaction and Pi modules."""
from configparser import ConfigParser
import lzma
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

    for path in ("usr/lib/bluetooth/bluetoothd", "usr/bin/bluetoothctl", "usr/lib/zocko/bluetooth",
                 "usr/lib/zocko/nintendo.py", "usr/bin/dolphin-emu"):
        if not require(path).stat().st_mode & 0o111:
            raise ValueError(f"{path} not executable")
    if "::respawn:/usr/lib/zocko/bluetooth" not in require("etc/inittab").read_text().splitlines():
        raise ValueError("Bluetooth service missing from BusyBox init")
    # Alpine links the sixaxis, input (Classic + LE) and policy plugins into
    # bluetoothd. Do not silently drop cable pairing if the build flags change.
    daemon = require("usr/lib/bluetooth/bluetoothd").read_bytes()
    for plugin in (b"plugins/sixaxis.c", b"plugins/autopair.c",
                   b"Nintendo RVL-CNT-01-TR", b"profiles/input/manager.c",
                   b"profiles/input/hog.c", b"plugins/policy.c"):
        if plugin not in daemon:
            raise ValueError(f"Missing built-in BlueZ plugin: {plugin!r}")
    for name, options in {
        "main": {"General": {"FastConnectable": "true" if root.name == "aarch64" else "false",
                             "AlwaysPairable": "false", "PairableTimeout": "60",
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

    dolphin = require("usr/bin/dolphin-emu").read_bytes()
    for backend in (b"WiimoteReal/IOLinux.cpp", b"WiimoteReal/IOhidapi.cpp"):
        if backend not in dolphin:
            raise ValueError(f"Missing Dolphin Wii Remote backend: {backend!r}")
    for name in ("libbluetooth.so.3", "libhidapi-hidraw.so.0"):
        require("usr/lib/" + name)
    rules = require("etc/udev/rules.d/72-zocko.rules").read_text()
    for pattern in ('KERNEL=="uinput"', 'ATTRS{id/product}=="200[67]"',
                    'ENV{LIBINPUT_IGNORE_DEVICE}="1"', 'Nintendo Wii Remote Nunchuk',
                    'Nintendo Wii Remote Classic Controller', 'KERNELS=="000[35]:057E:2009.*"',
                    'ENV{.ZOCKO_PRO}=="1"'):
        if pattern not in rules:
            raise ValueError(f"Missing Nintendo input rule: {pattern}")
    raw_rules = [line for line in rules.splitlines() if 'SUBSYSTEM=="hidraw"' in line]
    if len(raw_rules) != 2 or not all(
            any(f'KERNELS=="000[35]:057E:{pid}.*"' in line and 'DRIVERS=="hid-generic"' in line
                and 'GROUP="input", MODE="0660"' in line for line in raw_rules)
            for pid in ("0306", "0330")):
        raise ValueError("Check Dolphin generic HID permissions")
    for pad in ("Sony DualShock 4 Controller", "Microsoft X-Box 360 pad",
                "Nintendo Switch Left Joy-Con", "Nintendo Switch Right Joy-Con",
                "Nintendo_Wii_Remote", "Nintendo_Wii_Remote_TR", "Nintendo_Wii_Remote_Classic_Controller"):
        require(f"usr/share/libretro/autoconfig/udev/{pad}.cfg")

    kernel, = (root / "lib/modules").glob("*-*-*")
    modules = {Path(path).stem for path in (kernel / "modules.builtin").read_text().splitlines()}
    for line in (kernel / "modules.dep").read_text().splitlines():
        path, deps = line.split(":")
        if all((kernel / part).is_file() for part in [path, *deps.split()]):
            modules.add(Path(path).name.split(".ko")[0])
    required = {"bluetooth", "btusb", "btbcm", "btrtl", "btintel", "btmtk", "ath3k",
                "rfkill", "uhid", "hidp", "evdev", "uinput", "hid-wiimote", "xpad",
                "hid-generic", "usbhid", "joydev", "hid-nintendo", "hid-playstation", "hid-sony",
                "hid-microsoft", "hid-logitech-hidpp", "hid-magicmouse"}
    flags = set(require("boot/config-" + kernel.name).read_text().splitlines())
    features = {"BT_LE", "BT_BREDR", "HIDRAW", "FW_LOADER_COMPRESS_ZSTD"}
    for pattern in ("rtl_bt/*_fw.bin.zst", "intel/ibt-*.sfi.zst", "intel/ibt-*.ddc.zst",
                    "intel/ibt-*.bseq.zst", "qca/rampatch_usb_*.bin.zst", "qca/nvm_usb_*.bin.zst",
                    "mediatek/BT_RAM_CODE_*.bin.zst", "brcm/*.hcd.zst", "ath3k-1.fw.zst",
                    "ar3k/AthrBT_*.dfu.zst", "ar3k/ramps_*.dfu.zst"):
        match("lib/firmware/" + pattern)
    if root.name == "aarch64":
        required.add("hci_uart")
        features.update({"BT_HCIUART_BCM", "BT_HCIUART_SERDEV", "SERIAL_DEV_BUS"})
        require("lib/firmware/brcm/BCM4345C0.raspberrypi,5-model-b.hcd.zst")
    else:
        required.add("btqca")
        match("lib/firmware/qca/*.tlv.zst")
    if required - modules:
        raise ValueError(f"Incomplete Bluetooth/HID modules: {sorted(required - modules)}")
    for driver, vendor, products in (("wiimote", "057E", ("0306", "0330")),
                                     ("nintendo", "057E", ("2006", "2007", "2009")),
                                     ("playstation", "054C", ("05C4", "09CC"))):
        module, = (kernel / "kernel/drivers/hid").glob(f"hid-{driver}.ko*")
        raw = lzma.decompress(module.read_bytes()) if module.suffix == ".xz" else module.read_bytes()
        for product in products:
            if driver == "playstation" or product == "2009":
                if f"alias=hid:b0003g*v0000{vendor}p0000{product}".encode() not in raw:
                    raise ValueError(f"Missing USB HID alias {vendor}:{product}")
            if f"alias=hid:b0005g*v0000{vendor}p0000{product}".encode() not in raw:
                raise ValueError(f"Missing Bluetooth HID alias {vendor}:{product}")
    missing = {f"CONFIG_{feature}=y" for feature in features} - flags
    if missing:
        raise ValueError(f"Missing Bluetooth kernel features: {sorted(missing)}")
    print(root.name, "BlueZ, system bus, GLib, cable pairing, HID and firmware OK")
