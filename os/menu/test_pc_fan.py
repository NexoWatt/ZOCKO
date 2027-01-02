"""Use temporary directories only. Never probe or command the host's fans."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pc_fan as pc
import zocko_os as system

STATUS = {"action":"fan-status"}
ON = {"action":"fan-on", "confirm":"yes"}
OFF = {"action":"fan-off", "confirm":"yes"}


class Cooling(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(pc, "SYS", root / "sys"))
        self.enterContext(patch.object(pc, "CHOICE", root / "save"))
        self.arch = self.enterContext(patch.object(os, "uname", return_value=SimpleNamespace(machine="x86_64")))
        self.worker = self.enterContext(patch.object(pc.Controller, "ensure_worker"))
        self.service = pc.Controller()
        self.enterContext(patch.object(system, "fan", self.service))
        thermal = pc.SYS / "class/thermal"
        self.package = thermal / "thermal_zone0"
        self.zone = thermal / "thermal_zone1"
        self.device = thermal / "cooling_device1"
        cpu = thermal / "cooling_device2"
        self.fw = pc.SYS / "bus/acpi/devices/PNP0C0B:00"
        self.platform = pc.SYS / "devices/platform/PNP0C0B:00"
        self.driver = pc.SYS / "bus/platform/drivers/acpi-fan"
        self.board = pc.SYS / "class/dmi/id/board_name"
        self.board.parent.mkdir(parents=True)
        self.board.write_text("Test Mainboard")
        for p in (self.package, self.zone, self.device, cpu, self.fw, self.platform, self.driver):
            p.mkdir(parents=True)
        for link, real in ((self.zone / "cdev1", self.device), (self.zone / "cdev2", cpu),
                           (self.fw / "physical_node", self.platform), (self.platform / "driver", self.driver),
                           (self.platform / "thermal_cooling", self.device), (self.device / "device", self.platform),
                           (self.platform / "firmware_node", self.fw)):
            link.symlink_to(real)
        (cpu / "type").write_text("Processor")
        (self.package / "type").write_text("x86_pkg_temp")
        self.temp(66500)
        for key, value in dict(type="acpitz", mode="enabled", temp="55000", cdev1_trip_point="1",
                               trip_point_1_type="active", trip_point_1_temp="78000",
                               cdev2_trip_point="2", trip_point_2_type="passive").items():
            (self.zone / key).write_text(value)
        (self.device / "type").write_text("Fan")
        (self.device / "max_state").write_text("20")
        self.state = self.device / "cur_state"
        self.state.write_text("0\n")
        (self.fw / "fine_grain_control").write_text("1")
        self.rpm = self.fw / "fan_speed_rpm"
        self.rpm.write_text("0\n")

    def temp(self, value):
        (self.package / "temp").write_text(str(value))

    def test_confirm_required_and_no_client_control_over_files_or_speeds(self):
        for packet in (dict(action="fan-on"), dict(ON, path=str(self.state)), dict(ON,pwm=255),
                       dict(ON,rpm="3200"), dict(ON,confirm="no"), dict(ON,step="5"), dict(ON,temp="0")):
            self.assertFalse(system.dispatch(packet)["ok"])
        self.assertTrue(system.dispatch(STATUS)["available"])
        self.assertEqual(system.dispatch(STATUS)["rpm"],0)
        self.rpm.unlink()
        self.assertIsNone(system.dispatch(STATUS)["rpm"])
        self.assertFalse(pc.CHOICE.exists())
        self.worker.assert_not_called()
        self.assertEqual(self.state.read_text(),"0\n")

    def test_boost_independent_and_persistent_only_after_explicit_opt_in(self):
        self.assertFalse(system.dispatch(STATUS)["enabled"])
        self.assertTrue(system.dispatch(ON)["enabled"])
        saved = pc.Controller()
        saved.start()
        self.assertTrue(saved.handle(STATUS)["enabled"])
        self.assertTrue(self.worker.called)
        self.assertEqual(self.state.read_text(),"0\n")
        self.assertFalse(system.dispatch(OFF)["enabled"])
        self.assertFalse(pc.CHOICE.exists())

    def test_ramp_and_exact_70_degree_boundary_then_no_forced_slowdown(self):
        self.assertTrue(system.dispatch(ON)["ok"])
        for temperature, value in ((59999,0),(60000,10),(66999,10),(69999,10),(70000,20),
                                   (75000,20),(65600,20),(64000,20),(50000,20)):
            self.temp(temperature)
            self.service.tick()
            self.assertEqual(int(self.state.read_text()),value)
        system.dispatch(OFF)
        self.assertEqual(int(self.state.read_text()),20)
        self.assertEqual((self.zone / "mode").read_text(),"enabled")
        self.assertEqual((self.zone / "trip_point_1_temp").read_text(),"78000")

    def test_does_not_override_stronger_cooling_or_fight_governor(self):
        system.dispatch(ON)
        self.state.write_text("18\n")
        self.service.tick()
        self.assertEqual(self.state.read_text(),"18\n")
        self.temp(71000)
        self.service.tick()
        self.assertEqual(int(self.state.read_text()),20)
        self.state.write_text("16\n")
        self.service.tick()
        self.assertEqual(self.state.read_text(),"16\n")
        self.assertIn("Vorrang",system.dispatch(STATUS)["message"])

    def test_skip_intermediate_near_native_trip(self):
        (self.zone / "temp").write_text("76000")
        system.dispatch(ON)
        self.service.tick()
        self.assertEqual(int(self.state.read_text()),0)
        self.temp(70000)
        self.service.tick()
        self.assertEqual(int(self.state.read_text()),20)

    def test_no_writes_when_unavailable_or_topology_changes(self):
        system.dispatch(ON)
        self.temp(80000)
        for p, bad in ((self.device / "cur_state","unknown"),(self.device / "max_state","0"),
                       (self.zone / "mode","disabled"),(self.zone / "type","gpu"),
                       (self.zone / "trip_point_1_type","passive"),(self.zone / "cdev2_trip_point","-1"),
                       (self.package / "temp","-1"), (self.package / "temp","0"),
                       (self.fw / "fine_grain_control","0"),(self.device / "max_state","30")):
            with self.subTest(path=p):
                old = p.read_text()
                p.write_text(bad)
                self.assertFalse(system.dispatch(STATUS)["available"])
                self.service.tick()
                self.assertEqual(self.state.read_text(),bad if p==self.state else "0\n")
                p.write_text(old)
        (self.fw.parent / "INT3404:00").mkdir()
        self.service.tick()
        self.assertEqual(self.state.read_text(),"0\n")
        self.assertFalse(system.dispatch(STATUS)["available"])
        self.assertFalse(system.dispatch(OFF)["enabled"])

    def test_pi_excluded_and_no_unlabelled_or_gpu_channel(self):
        self.arch.return_value.machine = "aarch64"
        self.assertFalse(system.dispatch(ON)["ok"])
        self.assertFalse(system.dispatch(STATUS)["ok"])
        self.arch.return_value.machine = "x86_64"
        (self.platform / "driver").unlink()
        chip = pc.SYS / "class/hwmon/hwmon2"
        chip.mkdir(parents=True)
        (chip / "fan1_input").write_text("2345")
        (chip / "fan1_label").write_text("GPU")
        self.assertIsNone(system.dispatch(STATUS)["rpm"])
        (chip / "fan1_label").write_text("CPU Fan")
        self.assertEqual(system.dispatch(STATUS)["rpm"],2345)
        self.assertFalse(system.dispatch(ON)["ok"])
        self.assertFalse(pc.CHOICE.exists())

    def test_recheck_binding_temperature_and_board_before_write(self):
        fan = pc.detect()
        for temp in (55000, 70000):
            self.temp(temp)
            self.assertFalse(pc.raise_fan(fan,False))
        self.temp(66000)
        self.board.write_text("")
        with self.assertRaises(OSError):
            pc.raise_fan(fan,False)
        self.assertFalse(system.dispatch(ON)["ok"])
        self.assertEqual(self.state.read_text(),"0\n")

    def test_zero_after_spinup_vs_unavailable(self):
        self.temp(71000)
        system.dispatch(ON)
        for _ in range(3):
            self.service.tick()
        self.assertIn("0 U/min trotz",system.dispatch(STATUS)["message"])
        self.rpm.unlink()
        self.service.tick()
        self.assertNotIn("0 U/min trotz",system.dispatch(STATUS)["message"])

    def test_hot_status_uses_only_unique_cpu_tachometer_when_acpi_has_no_rpm(self):
        self.temp(70000)
        chip = pc.SYS / "class/hwmon/hwmon9"
        chip.mkdir(parents=True)
        (chip / "fan1_label").write_text("CPU Fan 1")
        (chip / "fan1_input").write_text("2430")
        self.assertIn("0 U/min", system.dispatch(STATUS)["message"])
        self.rpm.unlink()
        self.assertEqual(system.dispatch(STATUS)["rpm"],2430)
        (chip / "fan2_label").write_text("CPU_FAN_1")
        (chip / "fan2_input").write_text("0")
        data = system.dispatch(STATUS)
        self.assertIsNone(data["rpm"])
        self.assertNotIn("0 U/min",data["message"])
        self.assertFalse(data["enabled"])
        self.assertEqual(self.state.read_text(),"0\n")

    def test_discrete_fan_only_trust_validated_full_speed(self):
        (self.device / "max_state").write_text("2")
        (self.fw / "fine_grain_control").write_text("0")
        for i, row in enumerate(("0:0:0:0:0", "40:1:1000:0:0", "90:2:3100:0:0")):
            (self.fw / f"state{i}").write_text(row)
        self.assertFalse(system.dispatch(ON)["ok"])
        (self.fw / "state2").write_text("100:2:3100:0:0")
        self.assertTrue(system.dispatch(ON)["ok"])
        self.service.tick()
        self.assertEqual(int(self.state.read_text()),1)
        self.temp(70000)
        self.service.tick()
        self.assertEqual(int(self.state.read_text()),2)


if __name__ == "__main__":
    unittest.main()
