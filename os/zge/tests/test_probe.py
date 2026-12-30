"""Read the real bundle, simulate processes, sensors, caches and reports in memory."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

# Expand the exact archive used by the OS packager in a temporary directory.
import tempfile
from unittest import addModuleCleanup
HERE = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(HERE), *sys.path]):
    import driver as staging
sandbox = tempfile.TemporaryDirectory()
addModuleCleanup(sandbox.cleanup)
DEST = Path(sandbox.name).resolve()
staging.stage(DEST)
staging.verify(DEST)
ROOT = DEST/'zge-tools'
loader = SourceFileLoader("zge_test", str(ROOT / "zge-test"))
probe = module_from_spec(spec_from_loader(loader.name, loader))
with patch.object(sys, "path", sys.path.copy()):
    loader.exec_module(probe)

CACHE = Path("/virtual/cache")
SAFE = dict(temp_c=60, throttled=0, available_mib=1024, cpu_mhz=2400, v3d_mhz=960)


def frame(api="gles", height=720, n=30):
    return dict(width=height*16//9, height=height, api="gles" if api == "zink" else api,
                renderer="zink (V3D 7.1)" if api == "zink" else "V3D 7.1",
                checksum="1234abcd", samples_us=[17000] * n)


def marker(api, mode):
    if mode == "stock":
        return ""
    return "ZGE 0.2.0 %s opt=%d\n" % ("v3d" if api == "gles" else "v3dv", mode == "zge")


class Integrity(unittest.TestCase):
    def test_real_manifest(self):
        base = DEST / "zge-mesa"
        (base/"notices").rename(DEST/"notices")
        probe.verify_bundle(base)
        read = Path.read_bytes
        for leaf in ("manifest.json", "broadcom_icd.json"):
            with self.subTest(leaf=leaf), patch.object(
                    Path, "read_bytes", lambda p: read(p) + (b" " if p.name == leaf else b"")):
                with self.assertRaises(ValueError):
                    probe.verify_bundle(base)

    def test_reject_modified_probe(self):
        with patch.object(Path, "read_bytes", return_value=b"changed"):
            for api in probe.APIS:
                with self.assertRaises(probe.Invalid):
                    probe.command(api, "stock", 1080, 60, CACHE)

    def test_real_probes_environment_and_loader(self):
        poisoned = ("LD_PRELOAD LD_LIBRARY_PATH ZGE_OPT VK_DRIVER_FILES VK_ICD_FILENAMES "
                    "MESA_LOADER_DRIVER_OVERRIDE LIBGL_ALWAYS_SOFTWARE GALLIUM_DRIVER "
                    "__GLX_VENDOR_LIBRARY_NAME __EGL_VENDOR_LIBRARY_FILENAMES ZINK_DEBUG "
                    "V3D_DEBUG V3DV_DEBUG DRI_PRIME GBM_BACKEND EGL_PLATFORM")
        initial = dict.fromkeys(poisoned.split(), "unwanted")
        initial["LANG"] = "de_DE.UTF-8"
        with patch.dict(os.environ, initial, clear=True):
            for installed in (False, True):
                driver = probe.SYS if installed else DEST / "zge-mesa"
                with patch.multiple(probe, ZOCKO=installed, DRIVER=driver):
                    for mode in probe.MODES:
                        for api in probe.APIS:
                            with self.subTest(installed=installed, mode=mode, api=api):
                                args, env = probe.command(api, mode, 1080, 60, CACHE)
                                exe = "vkprobe" if api == "vulkan" else "glprobe"
                                self.assertEqual(args[-5:], [str(ROOT/"bin"/exe), "--height", "1080",
                                                             "--frames", "60"])
                                self.assertNotIn("unwanted", env.values())
                                self.assertEqual(env["LANG"], initial["LANG"])
                                self.assertEqual(env["MESA_SHADER_CACHE_DIR"], str(CACHE))
                                self.assertEqual(env["MESA_SHADER_CACHE_MAX_SIZE"], "64M")
                                self.assertEqual(env["EGL_PLATFORM"], "surfaceless")
                                self.assertEqual(env.get("MESA_LOADER_DRIVER_OVERRIDE"),
                                                 "zink" if api == "zink" else None)
                                if installed:
                                    lib = probe.RETRO / "lib"
                                    path = str(lib) if mode == "stock" else f"{driver}:{lib}"
                                    self.assertEqual(args[:-5], [str(lib/"ld-linux-aarch64.so.1"),
                                                     "--inhibit-cache", "--library-path", path])
                                    self.assertEqual(env["__EGL_VENDOR_LIBRARY_FILENAMES"],
                                                     str(probe.RETRO/"50_mesa.json"))
                                else:
                                    self.assertEqual(args[:-5], [])
                                self.assertEqual(env.get("LD_LIBRARY_PATH"), str(driver)
                                                 if not installed and mode != "stock" else None)
                                if mode == "stock":
                                    self.assertFalse(any(k.startswith("ZGE_") for k in env))
                                    self.assertEqual(env.get("VK_DRIVER_FILES"), str(probe.RETRO /
                                                     "broadcom_icd.json") if installed else None)
                                    self.assertEqual(env.get("LIBGL_DRIVERS_PATH"),
                                                     str(probe.RETRO/"lib/dri") if installed else None)
                                else:
                                    self.assertEqual(env["LIBGL_DRIVERS_PATH"], str(driver/"dri"))
                                    self.assertEqual(env["VK_DRIVER_FILES"], str(driver/"broadcom_icd.json"))
                                    self.assertEqual(env["ZGE_OPT"], "1" if mode == "zge" else "0")
                                    self.assertEqual(env["ZGE_BO_PROBES"], "3" if mode == "zge" else "1")
            self.assertEqual(dict(os.environ), initial)


class Measurements(unittest.TestCase):
    def test_decode_all_variants(self):
        for api in probe.APIS:
            for mode in probe.MODES:
                info = frame(api)
                result = probe.decode(info, "debug\n"+marker(api, mode), api, mode, 720, 30)
                self.assertEqual(result["measurement"], info)
                self.assertEqual(result["driver_log"], marker(api, mode).splitlines())
                self.assertEqual(result["statistics"]["p95_ms"], 17)
        self.assertEqual(probe.stats([33334, 1000, 33333, 2000]),
                         dict(p50_ms=2, p95_ms=33.334, p99_ms=33.334, mean_ms=17.417, over_33ms=1))

    def test_decode_invalid_output(self):
        changes = [dict(width=1920), dict(height=1080), dict(api="vulkan"), dict(checksum=""),
                   dict(checksum=1), dict(samples_us=[1]*29), dict(samples_us="123"),
                   *[dict(samples_us=[1]*29+[x]) for x in (False, 1.5, 0, -1, None)],
                   *[dict(renderer=r) for r in ("unknown", "V3D llvmpipe", "VideoCore software",
                                                "V3D SwiftShader", "zink (V3D 7.1)")]]
        for info in [None, [], *[dict(frame(), **change) for change in changes]]:
            with self.subTest(info=info), self.assertRaises(probe.Invalid):
                probe.decode(info, "", "gles", "stock", 720, 30)
        with self.assertRaises(probe.Invalid):
            probe.decode(frame(), "", "zink", "stock", 720, 30)

    def test_wrong_driver_confirmation(self):
        for mode, log in [("stock", marker("gles", "base")), ("base", marker("gles", "zge")),
                          ("zge", ""), ("zge", marker("vulkan", "zge")),
                          ("zge", marker("gles", "zge").strip()+"0")]:
            with self.subTest(mode=mode, log=log), self.assertRaises(probe.Invalid):
                probe.decode(frame(), log, "gles", mode, 720, 30)

    def test_sensor_guard_and_history(self):
        pi, rows = Mock(), []
        for values in (dict(temp_c=74.9, throttled=0x50000, available_mib=256),
                       dict(temp_c=None, throttled=None, available_mib=None)):
            pi.sample.return_value = dict(SAFE, **values)
            probe.monitor(pi, rows)
        for values in (dict(temp_c=75), dict(throttled=1), dict(throttled=0x10004),
                       dict(available_mib=255)):
            pi.sample.return_value = dict(SAFE, **values)
            with self.assertRaises(probe.Stop):
                probe.monitor(pi, rows)
            self.assertEqual(rows[-1], pi.sample.return_value)
        self.assertEqual(len(rows), 6)

    def test_rotation(self):
        self.assertEqual([probe.order(i) for i in range(4)],
                         [("stock", "base", "zge"), ("base", "zge", "stock"),
                          ("zge", "stock", "base"), ("stock", "base", "zge")])


class Processes(unittest.TestCase):
    def setUp(self):
        self.pi = Mock()
        self.pi.sample.return_value = SAFE
        popen = patch.object(probe.subprocess, "Popen")
        self.addCleanup(popen.stop)
        self.spawn = popen.start()
        self.child = self.spawn.return_value.__enter__.return_value
        self.child.returncode = 0
        self.child.poll.return_value = 0
        self.child.communicate.return_value = (json.dumps(frame()).encode(), b"")

    def launch(self):
        return probe.launch(self.pi, "gles", "stock", 720, 30, CACHE, [])

    def test_collect_and_error(self):
        self.assertEqual(self.launch()["measurement"], frame())
        self.assertEqual(self.pi.sample.call_count, 2)
        self.child.returncode = 11
        with self.assertRaisesRegex(probe.Invalid, "11"):
            self.launch()
        self.child.returncode = 0
        self.child.communicate.return_value = (b"{broken", b"")
        with self.assertRaises(ValueError):
            self.launch()

    def test_heat_before_start(self):
        self.pi.sample.return_value = dict(SAFE, temp_c=76)
        with self.assertRaises(probe.Stop):
            self.launch()
        self.spawn.assert_not_called()

    def test_stop_running_process(self):
        self.pi.sample.side_effect = [SAFE, dict(SAFE, throttled=2)]
        self.child.communicate.side_effect = probe.subprocess.TimeoutExpired("test", .8)
        self.child.poll.return_value = None
        self.child.wait.side_effect = [probe.subprocess.TimeoutExpired("test", 2), 0]
        with self.assertRaises(probe.Stop):
            self.launch()
        self.child.terminate.assert_called_once()
        self.child.kill.assert_called_once()
        self.assertEqual(self.child.wait.call_count, 2)

    def test_timeout(self):
        self.child.communicate.side_effect = probe.subprocess.TimeoutExpired("test", .8)
        self.child.poll.return_value = None
        with patch.object(probe.time, "monotonic", side_effect=[0, 91]):
            with self.assertRaisesRegex(probe.Invalid, "Zeitlimit"):
                self.launch()
        self.child.terminate.assert_called_once()


class Suite(unittest.TestCase):
    def setUp(self):
        self.pi = SimpleNamespace(model="Pi 5")
        self.opts = SimpleNamespace(api="gles", height=720, frames=30, rounds=1)
        self.saved, self.calls = [], []

    def result(self, pi, api, mode, h, n, cache, rows):
        self.calls.append((api, mode, cache))
        rows.append(SAFE.copy())
        return probe.decode(frame(api, h, n), marker(api, mode), api, mode, h, n)

    def run_suite(self, launch=None):
        def save(path, data):
            self.assertEqual(path, CACHE/"bericht.json")
            self.saved.append(json.loads(json.dumps(data, allow_nan=False)))
        with patch.object(probe.tempfile, "TemporaryDirectory") as tmp, patch.object(Path, "mkdir"), \
                patch.object(probe, "save", side_effect=save), redirect_stderr(io.StringIO()), \
                patch.object(probe, "launch", side_effect=launch or self.result):
            tmp.return_value.__enter__.return_value = str(CACHE)
            return probe.suite(self.pi, self.opts, CACHE)

    def test_all_rounds_and_summary(self):
        self.opts.api, self.opts.rounds, self.opts.height = "all", 3, 1080
        out = self.run_suite()
        self.assertTrue(out["complete"])
        self.assertEqual(out["manifest"], probe.DIGEST)
        self.assertEqual(len(out["runs"]), 27)
        self.assertEqual(self.calls, [(api, mode, CACHE/mode/api) for i in range(3)
                                      for api in probe.APIS for mode in probe.order(i)])
        self.assertEqual(len(self.saved), 29)
        self.assertEqual(self.saved[0]["runs"], [])
        self.assertEqual(self.saved[-1], out)
        for summary in out["summary"].values():
            self.assertTrue(summary["monitoring_complete"])
            self.assertEqual(summary["median_p95_ms"], dict.fromkeys(probe.MODES, 17))
        rows = out["runs"]
        rows[0]["sensors"][0]["throttled"] = None
        rows[0]["statistics"]["p95_ms"] = 100
        summary = probe.evaluate(rows, "gles", 3)
        self.assertFalse(summary["monitoring_complete"])
        self.assertEqual(summary["median_p95_ms"]["stock"], 17)
        rows[0]["measurement"]["checksum"] = "different"
        self.assertFalse(probe.evaluate(rows, "gles", 3)["ok"])
        self.assertTrue(probe.evaluate(rows, "vulkan", 3)["ok"])
        self.assertFalse(probe.evaluate(rows[1:], "gles", 3)["ok"])

    def test_recoverable_error_continues(self):
        def failing(*args):
            if args[2] == "base":
                raise OSError("kein Start")
            return self.result(*args)
        out = self.run_suite(failing)
        self.assertFalse(out["complete"])
        self.assertFalse(out["summary"]["gles"]["ok"])
        self.assertEqual(out["runs"][1]["error"], "kein Start")
        self.assertIn("measurement", out["runs"][2])

    def test_partial_report_on_cancel(self):
        for error in (probe.Stop("zu warm"), KeyboardInterrupt()):
            with self.subTest(error=error), self.assertRaises(type(error)):
                self.run_suite(error)
            last = self.saved[-1]
            self.assertFalse(last["complete"])
            self.assertEqual(len(last["runs"]), 1)
            self.assertEqual(last["runs"][0]["error"], str(error) or "Abgebrochen")


if __name__ == "__main__":
    unittest.main()
