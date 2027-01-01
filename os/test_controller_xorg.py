"""Check staged controller rules without touching the host's input devices."""
import ast
from fnmatch import fnmatchcase
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


RULE = "etc/udev/rules.d/74-zocko-usb-pad.rules"


def staged_rules():
    stage = ast.parse(Path(__file__).with_name("stage.py").read_text())
    matches = [call for call in ast.walk(stage) if isinstance(call, ast.Call)
               and isinstance(call.func, ast.Name) and call.func.id == "write"
               and isinstance(call.args[0], ast.Constant) and call.args[0].value == RULE]
    call, = matches
    return ast.literal_eval(call.args[1])


def simulate(vendor, product, kind, bus="0003", name="USB Gamepad", node="event15", subsystem="input"):
    """Apply the exact staged predicates and forward jumps to a single input parent."""
    fields = {"SUBSYSTEM": subsystem, "KERNEL": node, "ATTRS{id/bustype}": bus,
              "ATTRS{id/vendor}": vendor, "ATTRS{id/product}": product, "ATTRS{name}": name}
    fields.update({"ENV{ID_INPUT_" + key + "}": "1" for key in kind.split()})
    lines = [line for line in staged_rules().splitlines() if line and not line.startswith("#")]
    jump = None
    for line in lines:
        if jump:
            if line == f'LABEL="{jump}"':
                jump = None
            continue
        for token in line.split(", "):
            key, op, value = re.fullmatch(r'([^=]+)(==|=)"([^"]*)"', token).groups()
            if op == "==":
                if not any(fnmatchcase(fields.get(key, ""), choice) for choice in value.split("|")):
                    break
            elif key == "GOTO":
                jump = value
            elif key == "ENV{LIBINPUT_IGNORE_DEVICE}" and value == "1":
                fields[key] = value
            elif key != "LABEL":
                raise AssertionError(f"Unexpected change to evdev properties: {token}")
    if jump:
        raise AssertionError(f"Unresolved udev target {jump}")
    return fields.get("ENV{LIBINPUT_IGNORE_DEVICE}") == "1"


class USBControllerTests(unittest.TestCase):
    def test_bluetooth_ds4_only_suppresses_the_separate_touchpad_pointer(self):
        for product in ("05c4", "09cc"):
            for kind in ("TOUCHPAD", "MOUSE", ""):
                self.assertTrue(simulate("054c", product, kind, bus="0005",
                                         name="Wireless Controller Touchpad"))
            for kind in ("JOYSTICK", "MOUSE", "ACCELEROMETER"):
                self.assertFalse(simulate("054c", product, kind, bus="0005",
                                          name="Wireless Controller"))
            self.assertFalse(simulate("054c", product, "TOUCHPAD", bus="0005",
                                      node="js0", name="Wireless Controller Touchpad"))

    def test_sony_touchpad_and_gamepad_remain_separate_from_xorg(self):
        for product in ("05c4", "09cc", "0ce6", "0df2"):
            with self.subTest(product=product):
                self.assertTrue(simulate("054c", product, "", name="Sony Wireless Controller Touchpad"))
                for kind in ("TOUCHPAD", "MOUSE", "JOYSTICK", "JOYSTICK KEYBOARD"):
                    self.assertTrue(simulate("054c", product, kind))
                self.assertFalse(simulate("054c", product, "ACCELEROMETER JOYSTICK"))
                self.assertFalse(simulate("054c", product, "JOYSTICK", node="js0"))

    def test_xbox_and_mixed_mouse_events(self):
        for product in ("028e", "028f", "02d1", "02dd", "02e3", "02ea", "0b00", "0b12"):
            for kind in ("MOUSE", "JOYSTICK", "JOYSTICK KEYBOARD MOUSE"):
                with self.subTest(product=product, kind=kind):
                    self.assertTrue(simulate("045e", product, kind))

    def test_no_other_devices_or_transports(self):
        for vendor, product in (("045e", "00cb"), ("046d", "c077"), ("054c", "0002"),
                                ("057e", "0306"), ("054c", "0ba0"), ("045e", "0719"),
                                ("054c", "0b12"), ("045e", "0ce6")):
            self.assertFalse(simulate(vendor, product, "MOUSE TOUCHPAD JOYSTICK", name="A Touchpad"))
        for vendor, product in (("054c", "0ce6"), ("045e", "028e")):
            self.assertFalse(simulate(vendor, product, "MOUSE JOYSTICK", bus="0005"))
            self.assertFalse(simulate(vendor, product, "MOUSE", bus="0006"))
            self.assertFalse(simulate(vendor, product, "MOUSE", subsystem="hidraw"))
            self.assertFalse(simulate(vendor, product, "KEYBOARD"))
            self.assertFalse(simulate(vendor, product, "TOUCHSCREEN"))

    def test_udev_parser_if_available(self):
        if not shutil.which("udevadm") or b"verify" not in subprocess.check_output(["udevadm", "--help"]):
            self.skipTest("Host has no udevadm verify")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / Path(RULE).name
            path.write_text(staged_rules())
            subprocess.run(["udevadm", "verify", str(path)], check=True)


if __name__ == "__main__":
    unittest.main()
