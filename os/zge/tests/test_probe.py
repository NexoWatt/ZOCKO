"""Read the real bundle, simulate processes, sensors, caches and reports in memory."""
import io
import json
import os
import shutil
import subprocess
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


def frame(api="gles", height=720, n=30, heavy=False):
    return dict(width=height*16//9, height=height, api="gles" if api == "zink" else api,
                renderer="zink (V3D 7.1)" if api == "zink" else "V3D 7.1",
                heavy=heavy, draws_per_frame=480*(1+heavy), draw_calls_per_frame=576*(1+heavy),
                checksum="1234abcd", samples_us=[17000] * n)


def marker(api, mode):
    if mode == "stock":
        return ""
    return "ZGE 0.3.0 %s opt=%d\n" % ("v3d" if api == "gles" else "v3dv", mode == "zge")


class Integrity(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'C compiler required')
    def test_gles_context_selection(self):
        # Compile the actual EGL setup against a deterministic fake. No GPU,
        # system EGL headers, display server or private game package required.
        source=(HERE/'benchmark/gles/glprobe.c').read_text()
        helpers=source[source.index('static void fatal('):source.index('static void check_gl(')]
        helpers+=source[source.index('static int has_extension('):source.index('// The 1x1 pbuffer')]
        fixture=(HERE/'tests/probe_egl.c').read_text()
        with tempfile.TemporaryDirectory() as work:
            exe=Path(work)/'probe'
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-x','c','-','-o',exe],
                           input=fixture.replace('/* EGL_SETUP */',helpers),text=True,check=True)
            for case,error in (('core',''),('extension',''),('configless',''),('pbuffer',''),
                               ('x11',''),('no-config','no EGL GLES3 surfaceless configuration'),
                               ('native','no EGL GLES3 pbuffer configuration'),
                               ('bad-extension','no EGL GLES3 pbuffer configuration')):
                with self.subTest(case=case):
                    run=subprocess.run([exe,case],env=dict(os.environ,EGL_PLATFORM='x11' if case=='x11' else 'surfaceless'),
                                       text=True,capture_output=True)
                    self.assertEqual(run.returncode,int(bool(error)),run.stderr)
                    self.assertEqual(run.stderr,('glprobe: '+error+'\n') if error else '')

    def test_real_manifest(self):
        base = DEST / "zge-mesa"
        (base/"notices").rename(DEST/"notices")
        probe.verify_bundle(base)
        for leaf in ("manifest.json", "broadcom_icd.json", "libgallium-25.0.7.so"):
            # Change the last byte in the staged copy, past the first read
            # buffer for the real Gallium library. Restore even on failure.
            with self.subTest(leaf=leaf), (base/leaf).open('r+b') as f:
                f.seek(-1, os.SEEK_END)
                last = f.read(1)
                try:
                    f.seek(-1, os.SEEK_END)
                    f.write(bytes([last[0] ^ 1]))
                    f.flush()
                    with self.assertRaises(ValueError):
                        probe.verify_bundle(base)
                finally:
                    f.seek(-1, os.SEEK_END)
                    f.write(last)
        probe.verify_bundle(base)

    def test_reject_modified_probe(self):
        with patch.object(Path, "read_bytes", return_value=b"changed"):
            for api in probe.APIS:
                with self.assertRaises(probe.Invalid):
                    probe.command(api, "stock", 1080, 60, CACHE)

    def test_real_probes_environment_and_loader(self):
        poisoned = ("LD_PRELOAD LD_LIBRARY_PATH ZGE_OPT VK_DRIVER_FILES VK_ICD_FILENAMES D3D_ALWAYS_SOFTWARE "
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
                                self.assertEqual(env.get("GALLIUM_DRIVER"), "zink" if api == "zink" else None)
                                self.assertNotIn("LIBGL_KOPPER_DISABLE", env)
                                if api=="zink":
                                    self.assertEqual(env.get("VK_ICD_FILENAMES"),env.get("VK_DRIVER_FILES"))
                                if installed:
                                    lib = probe.RETRO / "lib"
                                    path = str(lib) if mode == "stock" else f"{driver}:{lib}"
                                    preload = ["--preload", str(lib/"libvulkan.so.1")] if api == "zink" else []
                                    self.assertEqual(args[:-5], [str(lib/"ld-linux-aarch64.so.1"), *preload,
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
        changes = [dict(width=1920), dict(height=1080), dict(api="vulkan"), dict(heavy=True), dict(draws_per_frame=42), dict(checksum=""),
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

    def test_stress_fails_closed(self):
        for key,label in (("temp_c","Temperatur"),("throttled","Drosselungsstatus"),
                          ("available_mib","freier RAM")):
            pi=Mock()
            pi.sample.return_value=dict(SAFE,**{key:None})
            with self.subTest(key=key),self.assertRaisesRegex(probe.Stop,label+" nicht lesbar"):
                probe.monitor(pi,[],stress=True)

    def test_active_warnings_outrank_missing_values(self):
        for data,label in ((dict(temp_c=75,throttled=None),"75 °C"),
                           (dict(temp_c=None,throttled=1),"Unterspannung"),
                           (dict(available_mib=None,throttled=4),"Leistungsbegrenzung"),
                           (dict(available_mib=255,throttled=None),"256 MiB")):
            pi=Mock()
            pi.sample.return_value=dict(SAFE,**data)
            with self.subTest(data=data),self.assertRaisesRegex(probe.Stop,label):
                probe.monitor(pi,[],stress=True)
            pi.sample.assert_called_once()

    def test_missing_throttling_data_distinguishes_service_from_firmware(self):
        for reply,detail in ((True,"Messdienst erreicht, Firmwarewert fehlt"),
                             (False,"Keine gültige Antwort vom Messdienst")):
            pi=Mock()
            pi.sample.return_value=dict(SAFE,throttled=None,sensor_reply=reply)
            with self.subTest(reply=reply),self.assertRaisesRegex(probe.Stop,"Drosselungsstatus.*"+detail):
                probe.monitor(pi,[],stress=True)

    def test_heavy_geometry_checked_and_impostors_rejected(self):
        for api in probe.APIS:
            info=frame(api,heavy=True)
            self.assertEqual(probe.decode(info,"",api,"stock",720,30,True)["measurement"],info)
            with self.assertRaises(probe.Invalid):
                probe.decode(frame(api),"",api,"stock",720,30,True)
            key="draw_calls_per_frame" if api=="vulkan" else "draws_per_frame"
            info[key]//=2
            with self.assertRaises(probe.Invalid):
                probe.decode(info,"",api,"stock",720,30,True)
        with self.assertRaises(probe.Invalid):
            probe.decode(frame(),"ZGE 0.2.0 v3d opt=1", "gles","stock",720,30)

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

    def test_early_and_periodic_sensor_samples(self):
        self.child.communicate.side_effect=[
            probe.subprocess.TimeoutExpired("test",.15),
            probe.subprocess.TimeoutExpired("test",.5),
            (json.dumps(frame()).encode(),b"")]
        self.launch()
        self.assertEqual([c.kwargs["timeout"] for c in self.child.communicate.call_args_list],[.15,.5,.5])
        self.assertEqual(self.pi.sample.call_count,4)

    def test_heavy_process_and_dri(self):
        args,env=probe.command("zink","base",720,120,CACHE,True,"dri3")
        self.assertEqual(args[-1],"--heavy")
        self.assertEqual(env["MESA_LOADER_DRIVER_OVERRIDE"],"zink")
        self.assertEqual(env["GALLIUM_DRIVER"],"zink")
        self.assertEqual(env["LIBGL_KOPPER_DISABLE"],"1")
        self.assertNotIn("LIBGL_ALWAYS_SOFTWARE",env)
        self.pi.sample.return_value=dict(SAFE,throttled=None)
        with self.assertRaises(probe.Stop):
            probe.launch(self.pi,"gles","stock",720,120,CACHE,[],heavy=True)
        self.spawn.assert_not_called()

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
        with patch.object(probe.time, "monotonic", side_effect=[0, 30]):
            with self.assertRaisesRegex(probe.Invalid, "Zeitlimit"):
                self.launch()
        self.child.terminate.assert_called_once()

    def test_stress_hung_or_crashed_process_stops_immediately(self):
        self.child.returncode=-11
        with self.assertRaisesRegex(probe.Stop,"unerwartet"):
            probe.launch(self.pi,"gles","stock",720,120,CACHE,[],heavy=True)
        self.child.communicate.side_effect=probe.subprocess.TimeoutExpired("test",.15)
        self.child.poll.return_value=None
        with patch.object(probe.time,"monotonic",side_effect=[0,31]):
            with self.assertRaisesRegex(probe.Stop,"antwortet nicht"):
                probe.launch(self.pi,"gles","stock",720,120,CACHE,[],heavy=True)
        self.child.terminate.assert_called_once()


class Suite(unittest.TestCase):
    def setUp(self):
        self.pi = SimpleNamespace(model="Pi 5",render_ticks=lambda:None)
        self.opts = SimpleNamespace(api="gles", height=720, frames=30, rounds=1)
        self.saved, self.calls = [], []
        self.stderr=io.StringIO()

    def result(self, pi, api, mode, h, n, cache, rows, heavy=False, route="kopper"):
        self.calls.append((api, mode, cache))
        rows.append(SAFE.copy())
        info=frame(api,h,n,heavy)
        if api=='zink':
            info.update(egl_platform='x11' if route=='x11' else 'surfaceless',egl_surface='none')
        return probe.decode(info, marker(api, mode), api, mode, h, n, heavy)

    def run_suite(self, launch=None, keep_reports=True):
        def save(path, data):
            self.assertEqual(path, CACHE/"bericht.json")
            if keep_reports:
                self.saved.append(json.loads(json.dumps(data, allow_nan=False)))
        with patch.object(probe.tempfile, "TemporaryDirectory") as tmp, patch.object(Path, "mkdir"), \
                patch.object(probe, "save", side_effect=save), redirect_stderr(self.stderr), \
                patch.object(probe, "launch", side_effect=launch or self.result):
            tmp.return_value.__enter__.return_value = str(CACHE)
            return probe.suite(self.pi, self.opts, CACHE)

    def test_all_rounds_and_summary(self):
        self.opts.api, self.opts.rounds, self.opts.height = "all", 3, 1080
        out = self.run_suite()
        self.assertTrue(out["complete"])
        self.assertEqual(out["manifest"], probe.DIGEST)
        self.assertEqual(len(out["runs"]), 27)
        self.assertEqual(self.calls, [(api, mode, CACHE/mode/api/'kopper' if api=='zink' else CACHE/mode/api) for i in range(3)
                                      for api in probe.APIS for mode in probe.order(i)])
        self.assertEqual([len(s["runs"]) for s in self.saved], [0,9,18,27])
        messages=self.stderr.getvalue().splitlines()
        self.assertEqual(messages[::2],[f"ZGE_PROGRESS {i+1} {api} {mode}" for i in range(3)
                                       for api in probe.APIS for mode in probe.order(i)])
        self.assertEqual(messages[1::2],[probe.LABELS[a]+" "+probe.NAMES[m] for a,m,_ in self.calls])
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
        self.opts.api="all"
        def failing(*args):
            if args[1:3] == ("gles","base"):
                raise OSError("kein Start")
            return self.result(*args)
        out = self.run_suite(failing)
        self.assertFalse(out["complete"])
        self.assertFalse(out["summary"]["gles"]["ok"])
        self.assertEqual(out["runs"][1]["error"], "kein Start")
        self.assertEqual(out["runs"][2]["api"],"vulkan")
        self.assertIn("measurement", out["runs"][2])
        self.assertTrue(out["summary"]["vulkan"]["ok"])
        self.assertTrue(out["summary"]["zink"]["ok"])

    def test_short_timeout_isolated_and_not_relaunched(self):
        self.opts.api,self.opts.rounds="all",3
        attempts=[]
        def failing(*args):
            if args[1]=="gles":
                attempts.append(args[2])
                raise probe.Invalid("Zeitlimit des Grafiktests erreicht")
            return self.result(*args)
        out=self.run_suite(failing)
        self.assertEqual(attempts,["stock"])
        self.assertEqual(len(out["runs"]),19)
        self.assertFalse(out["complete"])
        self.assertTrue(out["summary"]["vulkan"]["ok"])
        self.assertTrue(out["summary"]["zink"]["ok"])
        lines=probe.display(out)
        self.assertIn("OpenGL ES · Werk · Zeitlimit erreicht",lines)
        self.assertIn("2/3 Grafikwege",lines[-1])

    def test_missing_sensor_shown_and_not_eligible_for_automatic_driver(self):
        def incomplete(*args):
            result=self.result(*args)
            args[6][0]["throttled"]=None
            return result
        out=self.run_suite(incomplete)
        self.assertTrue(out["summary"]["gles"]["ok"])
        self.assertFalse(out["summary"]["gles"]["monitoring_complete"])
        self.assertIn("Drosselungsstatus nicht lesbar",probe.display(out)[-1])

    def test_egl_failure_names_the_stage_and_keeps_raw_log_private(self):
        error="Start- oder Renderfehler 2 · glprobe: create GLES3 context (EGL 0x300a)\n<img src=x>"
        failed=probe.evaluate([dict(mode="base",api="zink",error=error)],"zink",1)
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["text"],"GLES über Zink · Basis · EGL 0x300A · GLES-3-Kontext fehlgeschlagen")
        self.assertIn("Initialisierung",probe.diagnostic("glprobe: initialize EGL (EGL 0x3001)"))
        self.assertNotIn("secret",probe.diagnostic("glprobe: secret path (EGL 0x3001)"))
        self.assertIn("Bildpuffer",probe.diagnostic("glprobe: no EGL GLES3 pbuffer configuration"))
        self.assertEqual(probe.diagnostic("ZINK: failed to choose pdev\nglprobe: initialize EGL (EGL 0x3001)"),
                         "Kein passendes Vulkan-Gerät")
        self.assertIn("GLES-Treiber",probe.diagnostic("glprobe: GLES identity unavailable"))

    def test_unknown_clocks_are_identified_and_never_replaced_by_targets(self):
        out=self.run_suite()
        for row in out["runs"]:
            for sample in row["sensors"]:
                sample.update(cpu_mhz=2800,arm_measured_mhz=None,v3d_mhz=None)
        readings=probe.display(out)[-2]
        self.assertIn("ARM nicht lesbar",readings)
        self.assertIn("CPU-Soll 2800 MHz",readings)
        self.assertIn("V3D nicht lesbar",readings)

    def test_fps_uses_total_time_and_p95_delta_uses_stock(self):
        def measured(*args):
            row=self.result(*args)
            # FPS is 100 from total times of 5 ms and 15 ms, not 133 or 67.
            t=[5000,15000]*15 if args[2]=="stock" else [7500]*30
            row["measurement"]["samples_us"]=t
            row["statistics"]=probe.stats(t)
            return row
        out=self.run_suite(measured)
        report=out["summary"]["gles"]
        self.assertEqual(report["render_fps"],{"stock":100,"base":133.3,"zge":133.3})
        self.assertEqual(report["p95_change_percent"],{"stock":0,"base":-50,"zge":-50})
        self.assertIn("-50.0 %",report["text"])

    def test_forced_zink_retry_repeats_all_modes(self):
        self.opts.api="zink"
        self.opts.rounds=3
        routes=[]
        def start(*args):
            routes.append((args[2],args[-1]))
            if args[2]=="base" and args[-1]=="kopper":
                raise probe.Invalid("glprobe: initialize EGL")
            return self.result(*args)
        out=self.run_suite(start)
        self.assertTrue(out["complete"])
        self.assertEqual(out["zink_route"],"dri3")
        self.assertEqual(len(out["zink_before_retry"]),2)
        self.assertEqual(len(out["runs"]),9)
        self.assertEqual(routes,[("stock","kopper"),("base","kopper")]+[
            (m,"dri3") for i in range(3) for m in probe.order(i)])
        self.assertTrue(out["summary"]["zink"]["ok"])

    def test_zink_egl_retry_only_on_local_x11_with_matched_modes(self):
        self.opts.api="all"
        self.opts.rounds=3
        def start(*args):
            if args[1]=="zink" and args[2]=="base" and args[-1]!="x11":
                raise probe.Invalid("glprobe: initialize EGL (EGL 0x3001)")
            return self.result(*args)
        self.pi.boot_profile=lambda:"werk"
        with patch.object(probe,"ZOCKO",True), patch.dict(os.environ,
                DISPLAY=":0", XDG_SESSION_TYPE="x11", XAUTHORITY="/run/user/1000/Xauthority"):
            out=self.run_suite(start)
            self.assertTrue(out["complete"])
            self.assertEqual(out["zink_route"],"x11")
            self.assertEqual(len(out["zink_before_x11"]),2)
            self.assertEqual([r["route"] for r in out["runs"] if r["api"]=="zink"],["x11"]*9)
            self.assertEqual(len(out["runs"]),27)
            for mode in probe.MODES:
                _,env=probe.command("zink",mode,1080,60,CACHE,route="x11")
                self.assertEqual(env["EGL_PLATFORM"],"x11")
                self.assertEqual(env["LIBGL_KOPPER_DRI2"],"1")
                self.assertNotIn("LIBGL_KOPPER_DISABLE",env)
                self.assertNotIn("LIBGL_ALWAYS_SOFTWARE",env)
            with patch.dict(os.environ, DISPLAY="host:0"):
                self.assertFalse(probe.local_x11())
                with self.assertRaises(probe.Invalid):
                    probe.command("zink","stock",1080,60,CACHE,route="x11")

    def test_zink_failure_does_not_leak_logs_or_mix_drivers(self):
        self.opts.api="all"
        self.opts.rounds=3
        def start(*args):
            if args[1]=="zink" and args[2]=="base":
                raise probe.Invalid("EGL error <b>arbitrary stderr</b>")
            return self.result(*args)
        out=self.run_suite(start)
        self.assertFalse(out["complete"])
        self.assertEqual(len(out["zink_before_retry"]),2)
        self.assertEqual(sum(r["api"]=="zink" for r in out["runs"]),2)
        self.assertTrue(out["summary"]["gles"]["ok"])
        self.assertTrue(out["summary"]["vulkan"]["ok"])
        self.assertFalse(out["summary"]["zink"]["ok"])
        lines=probe.display(out)
        self.assertIn("GLES über Zink · Basis · EGL-Start fehlgeschlagen",lines)
        self.assertIn("2/3 Grafikwege",lines[-1])
        self.assertNotIn("arbitrary",str(lines))

    def test_zink_missing_pbuffer_restarts_all_modes_and_rejects_mixed_surfaces(self):
        self.opts.api,self.opts.rounds='all',3
        self.pi.boot_profile=lambda:'werk'
        def start(*args):
            if args[1]=='zink' and args[2]=='zge' and args[-1]!='x11':
                raise probe.Invalid('glprobe: no EGL GLES3 pbuffer configuration')
            return self.result(*args)
        with patch.object(probe,'ZOCKO',True), patch.dict(os.environ,
                DISPLAY=':0', XDG_SESSION_TYPE='x11', XAUTHORITY='/run/user/1000/Xauthority'):
            out=self.run_suite(start)
            self.assertTrue(out['complete'])
            self.assertEqual(out['zink_route'],'x11')
            for retry in ('zink_before_retry','zink_before_x11'):
                self.assertEqual(len(out[retry]),3)
            self.assertEqual([(r['mode'],r['route']) for r in out['runs'] if r['api']=='zink'],
                             [(m,'x11') for i in range(3) for m in probe.order(i)])
            for case in ('pbuffer','wrong-platform','legacy'):
                def mismatch(*args):
                    result=start(*args)
                    if args[1:3]==('zink','base') and args[-1]=='x11':
                        data=result['measurement']
                        if case=='pbuffer':data['egl_surface']='pbuffer'
                        if case=='wrong-platform':data['egl_platform']='surfaceless'
                        if case=='legacy':
                            del data['egl_platform'],data['egl_surface']
                    return result
                with self.subTest(case=case):
                    out=self.run_suite(mismatch)
                    self.assertFalse(out['summary']['zink']['ok'])
                    self.assertIn('nicht vergleichbar',out['summary']['zink']['text'])
                    self.assertTrue(out['summary']['gles']['ok'] and out['summary']['vulkan']['ok'])
            with patch.dict(os.environ,DISPLAY='remote:0'):
                out=self.run_suite(start)
                self.assertEqual(out['zink_route'],'dri3')
                self.assertIn('GLES-3-Bildpuffer',out['summary']['zink']['text'])

    def test_render_queue_rejects_resets_missing_and_mismatches(self):
        start=("renderD129",1000,40,500)
        for end in (None, start, ("renderD129",1100,41,601), ("renderD129",1100,10,520),
                    ("renderD128",1100,41,520),("renderD129",1100,41,499)):
            self.assertIsNone(probe.render_usage(start,end))
        self.assertEqual(probe.render_usage(start,("renderD129",1100,40,500)),0.0)

    def test_combined_detects_new_firmware_history_not_preexisting_events(self):
        for flag,detail in ((1,"Unterspannung"),(2,"Taktbegrenzung"),(4,"Drosselung"),(8,"Drosselung")):
            before=(15 ^ flag)<<16
            self.pi.sample=Mock(side_effect=[dict(SAFE,throttled=before),dict(SAFE,throttled=before),
                                             dict(SAFE,throttled=15<<16)])
            device=probe.Combined(self.pi)
            for _ in range(2):probe.monitor(device,[],True)
            with self.assertRaisesRegex(probe.Stop,detail):
                probe.monitor(device,[],True)

    def test_combined_requires_explicit_1080_stress_and_valid_sensors(self):
        self.opts.combined=True
        with patch.object(probe,'LoadWorkers') as load:
            for stress,height,api in ((False,1080,'all'),(True,720,'all'),(True,1080,'gles')):
                self.opts.stress,self.opts.height,self.opts.api=stress,height,api
                with self.assertRaisesRegex(probe.Stop,"1080p"):
                    self.run_suite()
            self.opts.api='all'
            for fault,detail in ((dict(fan_rpm=0),"Lüfter"),(dict(throttled=1),"Unterspannung"),
                                 (dict(temp_c=75),"75 °C"),(dict(throttled=None),"Drosselungsstatus"),
                                 (dict(available_mib=100),"256 MiB")):
                self.pi.sample=lambda:dict(SAFE,**fault)
                with self.assertRaisesRegex(probe.Stop,detail):
                    self.run_suite()
            load.assert_not_called()
            self.assertFalse(self.calls)

    def test_cpu_occupancy_ignores_guest_and_iowait_and_rejects_bad_counters(self):
        with patch('builtins.open',return_value=io.BytesIO(b"cpu 1 2 3 4 5 6 7 8 9 10\n")):
            ticks=probe.cpu_ticks()
            self.assertEqual(ticks,(1,2,3,4,5,6,7,8))
        self.assertEqual(probe.cpu_usage((0,)*8,ticks),75.0)
        self.assertIsNone(probe.cpu_usage(ticks,ticks))
        self.assertIsNone(probe.cpu_usage(ticks,None))
        self.assertIsNone(probe.cpu_usage(ticks,(3,6,9,12,4,20,21,30)))
        with patch('builtins.open',return_value=io.BytesIO(b"bad value")):
            self.assertIsNone(probe.cpu_ticks())

    def test_combined_runs_load_through_rotations_and_displays_rpm_and_cpu(self):
        self.opts.api,self.opts.height,self.opts.stress,self.opts.combined='all',1080,True,True
        self.pi.render_ticks=Mock(side_effect=[("renderD129",1000,3,200),("renderD129",2000,5,1040)])
        self.pi.sample=lambda:dict(SAFE,fan_rpm=3210,arm_measured_mhz=2799)
        def launch(*args):
            probe.monitor(args[0],args[6],True)
            report=self.result(*args)
            args[6][-1].update(arm_measured_mhz=2800,fan_rpm=3100)
            return report
        with patch.object(probe,'LoadWorkers') as load,patch.object(probe,'cpu_ticks',
                side_effect=[(0,)*8,(70,10,12,7,1,0,0,0)]),patch.object(
                probe.time,'monotonic',side_effect=[0,303,303]):
            out=self.run_suite(launch)
            self.assertTrue(out['complete'])
            self.assertEqual(out['cpu_busy_percent'],92.0)
            self.assertEqual(load.return_value.__enter__.return_value.check.call_count,28)
            load.return_value.__exit__.assert_called_once()
            self.assertEqual(len(self.calls),27)
            lines=probe.display(dict(out,boot_profile="fixed2800-v3d1050"))
            self.assertIn("ARM 2799–2800 MHz",lines[-2])
            self.assertIn("Lüfter max. 3210 U/min",lines[-2])
            self.assertIn("Festtakt · CPU Ø 92 % · V3D Render Ø 84 %",lines[-1])
            self.assertEqual(out['v3d_render_percent'],84.0)
            self.assertTrue(all(len(line)<=140 for line in lines))
            self.assertEqual(self.saved[-1],out)

    def test_combined_aborts_and_reaps_on_lost_load_or_sensor_fault(self):
        self.opts.api,self.opts.height,self.opts.stress,self.opts.combined='all',1080,True,True
        for error,detail in ((probe.LoadError("CPU-Helfer"),"CPU-Helfer"),(None,"75 °C")):
            self.pi.sample=Mock(side_effect=[SAFE,dict(SAFE,temp_c=76)])
            with patch.object(probe,"LoadWorkers") as load:
                load.return_value.__enter__.return_value.check.side_effect=error
                with self.assertRaisesRegex(probe.Stop,detail):
                    self.run_suite(lambda *a:probe.monitor(a[0],a[6],True))
                load.return_value.__exit__.assert_called_once()
                self.assertFalse(self.saved[-1]['complete'])

    def test_combined_tachometer_grace_and_no_load_by_default(self):
        self.pi.sample=Mock(side_effect=[SAFE,dict(SAFE,fan_rpm=0,temp_c=47),
               dict(SAFE,fan_rpm=0),dict(SAFE,fan_rpm=1210)]+[dict(SAFE,fan_rpm=0)]*3)
        device=probe.Combined(self.pi)
        device.workers=Mock()
        with patch.object(probe.time,'monotonic',side_effect=[1,4,6,7]):
            for _ in range(6):probe.monitor(device,[],True)
            with self.assertRaisesRegex(probe.Stop,'Lüfter'):
                probe.monitor(device,[],True)
        with patch.object(probe,'LoadWorkers') as load:
            self.run_suite()
            self.opts.stress=True
            with patch.object(probe.time,'monotonic',side_effect=[0,300,300]):
                self.run_suite()
            load.assert_not_called()

    def test_stress_repeats_rotations_and_displays_all_results(self):
        self.opts.api="all"
        self.opts.stress=True
        with patch.object(probe.time,"monotonic",side_effect=[0,295,312,312]):
            out=self.run_suite()
        self.assertEqual(out["rounds_completed"],6)
        self.assertEqual(out["duration_seconds"],312)
        self.assertTrue(out["complete"])
        self.assertEqual(len(self.calls),54)
        self.assertTrue(all(r["measurement"]["heavy"] for r in out["runs"]))
        self.assertTrue(all(len(r["measurement"]["samples_us"])==120 for r in out["runs"]))
        lines=probe.display(out)
        self.assertEqual(len(lines),9)
        self.assertTrue(all(len(line)<=95 for line in lines))
        self.assertIn("Lasttest · 6 Runden · 312 s",lines[-1])
        self.assertIn("Render-FPS",lines[2])
        self.assertIn("V3D 960",lines[-2])

    def test_stress_stops_on_bad_image_or_no_paths(self):
        self.opts.stress=True
        def damaged(*args):
            result=self.result(*args)
            if args[2]=="base":
                result["measurement"]["checksum"]="different"
            return result
        with self.assertRaisesRegex(probe.Stop,"Kontrollbild"):
            self.run_suite(damaged)
        self.assertFalse(self.saved[-1]["complete"])
        with self.assertRaisesRegex(probe.Stop,"Kein vollständiger Grafikweg"):
            self.run_suite(probe.Invalid("Treiberkennung fehlt"))
        self.assertFalse(self.saved[-1]["complete"])

    def test_partial_stress_skips_failed_path(self):
        self.opts.api="all"
        self.opts.stress=True
        def start(*args):
            if args[1]=='zink':
                raise probe.Invalid("Treiberkennung fehlt")
            return self.result(*args)
        with patch.object(probe.time,"monotonic",side_effect=[0,302,302]):
            out=self.run_suite(start)
        self.assertFalse(out["complete"])
        self.assertTrue(out["summary"]["gles"]["ok"])
        self.assertFalse(out["summary"]["zink"]["ok"])
        self.assertEqual(len(out["runs"]),19)

    def test_partial_stress_budget_counts_only_attempted_probes(self):
        self.opts.api="all"
        self.opts.stress=True
        def partial(*args):
            if args[1]!="vulkan":
                raise probe.Invalid("Treiberkennung fehlt")
            return self.result(*args)
        # 120 rounds * one valid API is below the cap of 360 groups.
        with patch.object(probe.time,"monotonic",side_effect=[0]+[290]*40+[301,301]):
            out=self.run_suite(partial,keep_reports=False)
        self.assertEqual(out["rounds_completed"],123)
        self.assertTrue(out["summary"]["vulkan"]["ok"])
        self.assertFalse(out["complete"])

    def test_stress_aborts_on_new_errors_in_later_rounds(self):
        self.opts.stress=True
        def late_failure(*args):
            if len(self.calls)>=3:
                raise probe.Invalid("EGL error <b>arbitrary stderr</b>")
            return self.result(*args)
        with self.assertRaisesRegex(probe.Stop,"Basis · EGL-Start fehlgeschlagen") as aborted:
            self.run_suite(late_failure)
        self.assertNotIn("arbitrary",str(aborted.exception))
        self.assertIn("arbitrary",self.saved[-1]["runs"][-1]["error"])
        self.assertFalse(self.saved[-1]["complete"])

    def test_boot_fields_and_malformed_uuid(self):
        self.pi.boot_profile=lambda:"werk"
        uuid="01234567-89ab-cdef-0123-456789abcdef"
        with patch.object(probe,"ZOCKO",True),patch.object(probe,"BOOT_ID") as boot:
            boot.read_text.return_value=uuid+"\n"
            out=self.run_suite()
            self.assertEqual(out["boot_id"],uuid)
            self.assertEqual(out["boot_profile"],"werk")
            for profile, label in (("werk", "Werkstakt"), ("cpu2800-v3d1050", "Boostprofil"),
                                   ("fixed2800-v3d1050", "Festtakt"),
                                   ("unbekannt", "Taktprofil unbestätigt"), ("extern", "Taktprofil unbestätigt")):
                # Neither CPU-Soll nor missing instantaneous readings can select a profile.
                for row in out["runs"]:
                    for sensor in row["sensors"]:
                        sensor.update(cpu_mhz=2800,arm_measured_mhz=None,v3d_mhz=None)
                lines=probe.display(dict(out,boot_profile=profile))
                self.assertTrue(lines[-1].startswith(label+" · "),lines)
                self.assertIn("V3D nicht lesbar",lines[-2])
                self.assertIn("CPU-Soll 2800 MHz",lines[-2])
            boot.read_text.return_value="sensitive data"
            self.assertIsNone(probe.boot_id())
            boot.read_text.side_effect=OSError()
            self.assertIsNone(probe.boot_id())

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
