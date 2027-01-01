"""Private driver selection. Only temporary files and emulated identities."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

source = Path(__file__).resolve().parents[2] / "menu/video_driver.py"
sys.path.insert(0,str(source.parent))
spec = importlib.util.spec_from_file_location("zge_under_test", source)
drv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drv)

TITLE = ["/home/zocko/.local/share/zocko-native/aarch64/example/Spielen.sh"]
RETRO = ["/usr/local/bin/zocko-retro", "-L", "/opt/zocko-retro/cores/a_libretro.so", "/games/Test.rom"]
NATIVE = ["/usr/bin/dolphin-emu", "-e", "/games/Test.rvz"]
ASSETS = ("libvulkan_broadcom.so", "dri/v3d_dri.so", "dri/vc4_dri.so", "dri/zink_dri.so",
          "broadcom_icd.json", "libgallium-25.0.7.so")


def identity(st, uid):
    fields = list(st)
    fields[4] = uid
    return os.stat_result(fields)


class Device:
    """Emulate identities, never change the real user's permissions."""
    machine = "aarch64"
    real = effective = owner = 1000

    def getuid(self):
        return self.real

    def geteuid(self):
        return self.effective

    def uname(self):
        return SimpleNamespace(machine=self.machine)

    def fstat(self, fd):
        return identity(os.fstat(fd), self.owner)

    def __getattr__(self, key):
        return getattr(os, key)


class DriverTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        d = self.d = Path(temp.name).resolve()
        self.os = Device()
        self.enterContext(patch.multiple(drv, HOME=d, STORE=d/".zge-driver",
                              BUNDLE=d/"zge-mesa", RETRO=d/"glibc", SYSTEM=d/"zocko-id",
                              DT=d/"compatible", USER=1000, os=self.os))
        fake=SimpleNamespace(GAMES={'example':SimpleNamespace(distribution=SimpleNamespace(ZGE_ABI='glibc-arm64-v1'))},
            STORE=Path('/home/zocko/.local/share/zocko-native'),_argv=lambda game,base:[str(base/'Spielen.sh')])
        self.enterContext(patch.dict(sys.modules,{'native_games':fake}))
        drv.SYSTEM.touch()
        drv.DT.write_bytes(b"raspberrypi,5-model-b\0brcm,bcm2712\0")
        (drv.BUNDLE / "dri").mkdir(parents=True)
        self.files = {}
        for name in ASSETS:
            f = drv.BUNDLE / name
            f.write_bytes(b"test data for " + name.encode())
            f.chmod(0o644)
            self.files[name] = sha256(f.read_bytes()).hexdigest()
        self.manifest = drv.BUNDLE / "manifest.json"
        self.manifest.write_bytes(json.dumps(self.files, sort_keys=True).encode())
        self.manifest.chmod(0o644)
        self.enterContext(patch.object(drv, "DIGEST", sha256(self.manifest.read_bytes()).hexdigest()))
        drv.RETRO.mkdir()
        for lib in ("ld-linux-aarch64.so.1", "libEGL_mesa.so.0", "libvulkan.so.1"):
            (drv.RETRO/lib).touch()
        self.bundle_owner = 0
        real_lstat = Path.lstat
        def lstat(path):
            result = real_lstat(path)
            if path.is_relative_to(drv.BUNDLE) or path.is_relative_to(drv.RETRO):
                return identity(result, self.bundle_owner)
            return result
        self.enterContext(patch.object(Path, "lstat", lstat))
        self.selection = drv.STORE/"selection"
        self.assertTrue(drv.supported())
        self.assertTrue(drv.available())

    def status(self):
        result = drv.request({"action":"video-driver-status"})
        self.assertTrue(result["ok"], result)
        return result

    def select(self, mode):
        result = drv.request({"action":"video-driver-select", "mode":mode})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["mode"], mode)

    def observe(self, env, code):
        # Replace only the asynchronous scheduling. Exercise the real callback.
        proc = Mock()
        proc.wait.return_value = code
        def make(*, target, daemon, **kwargs):
            self.assertTrue(daemon)
            return SimpleNamespace(start=target)
        with patch.object(drv.threading, "Thread", side_effect=make):
            drv.observe(env, proc)
        if env.get("ZGE_SESSION"):
            proc.wait.assert_called_once_with()
        else:
            proc.wait.assert_not_called()

    def test_fresh_default_uses_zge_without_benchmark_only_for_compatible_games(self):
        state = self.status()
        self.assertEqual(state["mode"], "zge")
        self.assertTrue(state["defaulted"])
        self.assertIn("Standard", state["info"])
        self.assertFalse(self.selection.exists())
        baseline = dict(os.environ)
        for command in (NATIVE, ["/tmp/Spielen.sh"], ["/usr/bin/chromium"], ["steam"]):
            env = {"HOME":"fixture", "DISPLAY":":0"}
            args = list(command)
            self.assertFalse(drv.prepare(env, args))
            self.assertEqual(args, command)
            self.assertEqual(env, {"HOME":"fixture", "DISPLAY":":0"})
            self.assertFalse(self.selection.exists())
        for command in (TITLE, RETRO):
            env, args = {}, list(command)
            self.assertTrue(drv.prepare(env, args))
            self.assertEqual(args, command)
            self.assertEqual((env["ZGE_DRIVER"], env["ZGE_OPT"]), (drv.VERSION,"1"))
            self.assertRegex(env["ZGE_SESSION"], "^[a-f0-9]{32}$")
            self.assertEqual(self.status()["mode"], "stock")
            self.assertFalse(drv.prepare({}, command))
            self.observe(env, 0)
            self.assertFalse(self.selection.exists())
            self.assertTrue(self.status()["defaulted"])
        self.assertEqual(dict(os.environ), baseline)

    def test_old_profile_directory_without_selection_uses_default_on_first_launch(self):
        drv.STORE.mkdir(mode=0o700)
        other = drv.STORE / "benchmark-once"
        other.write_text("unchanged")
        env = {}
        self.assertTrue(drv.prepare(env, RETRO))
        self.assertEqual(env["ZGE_OPT"], "1")
        self.observe(env, 0)
        self.assertEqual(other.read_text(), "unchanged")
        self.assertFalse(self.selection.exists())

    def test_upgrade_preserves_each_explicit_selection_and_existing_fallback(self):
        for version in ("0.3.0","0.4.0","0.4.1","0.4.2",drv.VERSION):
            for mode in ("stock","once","auto","zge"):
                with self.subTest(version=version, mode=mode):
                    with patch.object(drv, "VERSION", version):
                        self.select(mode)
                    before = self.selection.read_bytes()
                    state = self.status()
                    self.assertFalse(state["defaulted"])
                    self.assertEqual(state["mode"], mode)
                    if mode == "stock":
                        self.assertFalse(drv.prepare({}, TITLE))
                    self.assertEqual(self.selection.read_bytes(), before)
            for reason, pending in (("fault",""), ("missing",""), ("","f"*32)):
                with patch.object(drv, "VERSION", version), drv._lock() as fd:
                    drv._save(fd, "stock", reason, pending)
                self.assertEqual(self.status()["mode"], "stock")
                self.assertFalse(drv.prepare({}, TITLE))

    def test_default_crash_and_lost_callback_leave_durable_stock(self):
        env = {}
        self.assertTrue(drv.prepare(env, TITLE))
        self.assertEqual(self.status()["mode"], "stock")
        self.assertFalse(drv.prepare({}, RETRO))
        drv._ended("a"*32, 0)
        self.assertFalse(drv.prepare({}, TITLE))
        self.observe(env, -11)
        state = self.status()
        self.assertEqual(state["mode"], "stock")
        self.assertIn("abgebrochen", state["info"])
        self.observe(env, 0)
        self.assertFalse(drv.prepare({}, TITLE))

    def test_default_exit_never_clears_a_newer_manual_selection(self):
        for choice in ("stock","auto","once","zge"):
            for code in (0,-11):
                env = {}
                self.assertTrue(drv.prepare(env, TITLE))
                self.select(choice)
                before = self.selection.read_bytes()
                self.observe(env, code)
                self.assertEqual(self.selection.read_bytes(), before)
                self.assertFalse(self.status()["defaulted"])
                self.selection.unlink()

    def test_default_verifies_package_and_requires_savable_guard(self):
        with patch.object(drv, "DIGEST", "0"*64):
            self.assertEqual(self.status()["mode"], "stock")
            self.assertFalse(drv.prepare({}, TITLE))
            self.assertFalse(self.selection.exists())
        with patch.object(drv, "_save", side_effect=PermissionError()):
            self.assertFalse(drv.prepare({}, TITLE))
        env = {}
        self.assertTrue(drv.prepare(env, TITLE))
        with patch.object(drv, "DIGEST", "0"*64):
            self.observe(env, 0)
        self.assertEqual(self.status()["mode"], "stock")
        self.assertFalse(drv.prepare({}, TITLE))

    def test_once_only_for_eligible_glibc_games_and_no_ld_paths(self):
        for command in (TITLE, RETRO):
            for code in (-11, 0):
                self.select("once")
                env = {"DISPLAY":":0"}
                original = list(command)
                self.assertTrue(drv.prepare(env, command))
                self.assertEqual(original, command)
                self.assertEqual(env, {"DISPLAY":":0", "ZGE_DRIVER":drv.VERSION, "ZGE_BO_PROBES":"3",
                                       "ZGE_BO_STATS":"1", "ZGE_OPT":"1"})
                self.assertEqual(self.status()["mode"], "stock")
                self.observe(env, code)
                self.assertFalse(drv.prepare({}, command))
                self.assertEqual(self.status()["mode"], "stock")

    def test_cache_only_never_overrides_another_driver(self):
        for command in (NATIVE, ["/usr/bin/bwrap","--clearenv","--","steam","-applaunch","11"],
                        ["/bin/busybox", "env", "DISPLAY=:0", "/usr/games/supertuxkart"]):
            env = {"GAME_MODE":"1"}
            self.select("once")
            self.assertFalse(drv.prepare(env, command))
            self.assertEqual(self.status()["mode"], "once")
            self.select("zge")
            self.assertTrue(drv.prepare(env, command))
            self.assertEqual(env, {"GAME_MODE":"1"})
            self.assertEqual(self.status()["mode"], "zge")

    def test_lookalikes_cannot_consume_a_trial(self):
        self.select("once")
        for command in ([TITLE[0]+".bak"], TITLE+["--extra"], ["/tmp/Spielen.sh"],
                        ["/tmp/zocko-retro",*RETRO[1:]], [RETRO[0]], [RETRO[0],"-L"],
                        RETRO[:-1], [*RETRO, *RETRO[1:]],
                        [RETRO[0], "-L", "/tmp/a_libretro.so", RETRO[-1]],
                        [RETRO[0], "-L", "/opt/zocko-retro/cores/../x_libretro.so", RETRO[-1]],
                        ["/usr/bin/retroarch",*RETRO[1:]], NATIVE):
            with self.subTest(command=command):
                env = {}
                self.assertFalse(drv.prepare(env, command))
                self.assertFalse(env)
                self.assertEqual(self.status()["mode"], "once")

    def test_permanent_is_only_rearmed_after_clean_exit(self):
        for command in (TITLE, RETRO):
            self.select("zge")
            for code in (0, -11):
                env = {}
                self.assertTrue(drv.prepare(env, command))
                self.assertRegex(env["ZGE_SESSION"], "^[a-f0-9]{32}$")
                self.assertEqual(self.status()["mode"], "stock")
                self.assertFalse(drv.prepare({}, command))
                self.observe(env, code)
                outcome = self.status()
                self.assertEqual(outcome["mode"], "zge" if not code else "stock")
                if code:
                    self.assertIn("abgebrochen", outcome["info"])

    def test_manual_choice_and_replacement_session_win(self):
        for choice in ("stock", "once", "zge"):
            for code in (0, 1):
                self.select("zge")
                first = {}
                self.assertTrue(drv.prepare(first, RETRO))
                self.select(choice)
                self.observe(first, code)
                self.assertEqual(self.status()["mode"], choice)
        self.select("zge")
        first, second = {}, {}
        self.assertTrue(drv.prepare(first, RETRO))
        self.select("zge")
        self.assertTrue(drv.prepare(second, TITLE))
        self.assertNotEqual(first["ZGE_SESSION"], second["ZGE_SESSION"])
        self.observe(first, 0)
        self.assertEqual(self.status()["mode"], "stock")
        self.observe(second, 1)
        self.assertEqual(self.status()["mode"], "stock")

    def test_missing_or_changed_assets_prevent_activation_and_rearming(self):
        self.select("zge")
        env = {}
        self.assertTrue(drv.prepare(env, RETRO))
        target = drv.BUNDLE / ASSETS[0]
        before = target.read_bytes()
        target.write_bytes(b"changed")
        self.observe(env, 0)
        self.assertEqual(self.status()["mode"], "stock")
        target.write_bytes(before)
        self.assertEqual(self.status()["mode"], "stock")
        for path in [self.manifest, *(drv.BUNDLE/item for item in ASSETS), *drv.RETRO.iterdir()]:
            self.select("once")
            original = path.read_bytes()
            path.unlink()
            self.assertFalse(drv.prepare({}, RETRO))
            self.assertFalse(drv.request({"action":"video-driver-select","mode":"zge"})["ok"])
            self.assertEqual(self.status()["mode"], "stock")
            self.assertFalse(self.status()["available"])
            self.select("stock")
            path.write_bytes(original)
            path.chmod(0o644)
            self.assertTrue(self.status()["available"])

    def test_manifest_digest_owner_symlink_and_permissions(self):
        self.select("zge")
        with patch.object(drv, "DIGEST", "0"*64):
            self.assertFalse(self.status()["available"])
        self.assertEqual(self.status()["mode"], "stock")
        self.bundle_owner = 1000
        self.assertFalse(drv.available())
        self.bundle_owner = 0
        f = drv.BUNDLE / ASSETS[0]
        f.chmod(0o664)
        self.assertFalse(drv.available())
        f.chmod(0o644)
        target = self.d/"untrusted-library"
        f.rename(target)
        f.symlink_to(target)
        self.assertFalse(drv.available())

    def test_corrupt_state_keeps_stock(self):
        self.select("once")
        for raw in (b"{", b"[]", b"\xff", b"\0" * 2048,
                    b'{"mode":"zge","version":"broken"}',
                    json.dumps({"mode":"other","version":drv.VERSION}).encode(),
                    json.dumps({"mode":"zge","version":drv.VERSION}).encode(),
                    json.dumps({"mode":"zge","version":drv.VERSION,"pending":"bad","reason":"fault"}).encode()):
            with self.subTest(raw=raw[:90]):
                self.selection.write_bytes(raw)
                self.assertEqual(self.status()["mode"], "stock")
                self.assertFalse(drv.prepare({}, TITLE))

    def test_symlink_fifo_and_unwritable_state(self):
        self.select("zge")
        target = self.d / "external"
        self.selection.rename(target)
        before = target.read_bytes()
        self.selection.symlink_to(target)
        self.assertFalse(drv.prepare({}, TITLE))
        self.selection.unlink()
        os.mkfifo(self.selection)
        self.assertFalse(drv.prepare({}, TITLE))
        self.selection.unlink()
        self.select("once")
        with patch.object(drv, "_save", side_effect=PermissionError()):
            child = {}
            self.assertFalse(drv.prepare(child, RETRO))
            self.assertFalse(child)
        self.assertEqual(target.read_bytes(), before)
        drv.STORE.chmod(0o755)
        self.assertFalse(drv.prepare({}, RETRO))
        self.assertFalse(drv.request({"action":"video-driver-status"})["ok"])
        drv.STORE.chmod(0o700)
        moved = self.d / "renamed"
        drv.STORE.rename(moved)
        drv.STORE.symlink_to(moved, target_is_directory=True)
        self.assertFalse(drv.prepare({}, RETRO))

    def test_wrong_device_user_or_architecture(self):
        self.select("once")
        for field in ("real", "effective", "owner", "machine"):
            with patch.object(self.os, field, "x86_64" if field=="machine" else 0):
                self.assertFalse(drv.request({"action":"video-driver-select","mode":"zge"})["ok"])
                self.assertFalse(drv.prepare({}, TITLE))
        self.assertEqual(self.status()["mode"], "once")
        for ident in (b"raspberrypi,500-model-b", b"raspberrypi,5-model-b-x", b"raspberrypi,4-model-b"):
            drv.DT.write_bytes(ident)
            self.assertFalse(drv.supported())
            self.assertFalse(drv.prepare({}, RETRO))
        drv.DT.write_bytes(b"raspberrypi,5-model-b")
        drv.SYSTEM.unlink()
        self.assertFalse(drv.supported())
        self.assertFalse(drv.prepare({}, TITLE))

    def test_request_schema(self):
        self.select("once")
        for data in (None, False, [], "video-driver-status", {}, {"action":"video-driver-select"},
                     {"action":"video-driver-status", "mode":"zge"},
                     {"action":"video-driver-select", "mode":"once","path":"/tmp"},
                     {"action":"video-driver-select", "mode":["once"]},
                     {"action":"video-driver-select", "mode":"other"}):
            self.assertFalse(drv.request(data)["ok"])
            self.assertEqual(self.status()["mode"], "once")

    def test_explicit_overrides_never_consumed(self):
        for key in ("LIBGL_ALWAYS_SOFTWARE","MESA_LOADER_DRIVER_OVERRIDE","ZGE_DRIVER","VK_DRIVER_FILES",
                    "VK_ICD_FILENAMES","ZGE_SESSION","ZGE_OPT","ZGE_BO_PROBES","ZGE_BO_STATS"):
            with self.subTest(key=key):
                self.select("once")
                child = {key:"existing"}
                self.assertFalse(drv.prepare(child, RETRO))
                self.assertEqual(child, {key:"existing"})
                self.assertEqual(self.status()["mode"], "once")

    def test_malformed_launch_parameters(self):
        for env, args in ((None, RETRO), ({}, []), ({}, [None]), ({}, [7]), ({}, None), ({}, {1:"bad"})):
            with self.subTest(args=args):
                self.select("once")
                self.assertFalse(drv.prepare(env, args))
                self.assertEqual(self.status()["mode"], "once")


    def auto_setup(self):
        self.select('auto')
        self.boot = self.enterContext(patch.object(drv, '_boot', return_value=('boot_profile','werk')))
        self.reports = self.d/'.local/share/ZOCKO/GraphicsEngine/DriverTests'
        parent = self.d
        for name in self.reports.relative_to(self.d).parts:
            parent /= name
            parent.mkdir(mode=0o700)

    def report(self, height=1080, *, gles=(5000,4800,4300), vulkan=(5000,4800,4300), zink=None):
        data = dict(version=drv.VERSION,manifest=drv.DIGEST,boot_profile='werk',
                    settings=dict(height=height,api='all',stress=False,rounds=3,frames=60),
                    summary={},runs=[],rounds_completed=3,zink_route='kopper')
        for api,values in (('gles',gles),('vulkan',vulkan),('zink',zink)):
            if not values:
                data['summary'][api] = {'ok':False}
                continue
            data['summary'][api] = dict(ok=True,monitoring_complete=True,
               median_p95_ms={k:v/1000 for k,v in zip(drv._VARIANTS,values)},
               render_fps={k:round(1e6/v,1) for k,v in zip(drv._VARIANTS,values)})
            for cycle in (1,2,3):
                for mode,us in zip(drv._VARIANTS,values):
                    image=dict(height=height,width=height*16//9,api='gles' if api=='zink' else api,
                               samples_us=[us]*60,checksum='abc123',heavy=False)
                    data['runs'].append(dict(api=api,mode=mode,cycle=cycle,measurement=image,
                                             statistics=dict(p95_ms=us/1000),
                                             sensors=[dict(temp_c=57,throttled=0,available_mib=1024)]))
        return data

    def write_report(self,data,folder='20261230-214100-aznb_3rd'):
        f = self.reports/folder/'bericht.json'
        f.parent.mkdir(mode=0o700,exist_ok=True)
        f.write_text(json.dumps(data))
        f.chmod(0o600)
        return f

    def core(self,name='mupen64plus_next',rom='/games/test.rom'):
        return [RETRO[0],'--appendconfig','/run/pads.cfg','-L',
                f'/opt/zocko-retro/cores/{name}_libretro.so',rom]

    def test_042_existing_driver_and_trial_keep_their_1080_reference(self):
        self.auto_setup()
        with patch.object(drv, 'VERSION', '0.4.2'):
            self.select('auto')
            self.write_report(self.report())
        self.assertEqual(self.status()['mode'], 'auto')
        session = {}
        self.assertTrue(drv.prepare(session, self.core()))
        self.assertEqual(session['ZGE_DRIVER'], drv.VERSION)
        self.observe(session, 0)

    def test_041_existing_driver_and_trial_keep_their_1080_reference(self):
        self.auto_setup()
        with patch.object(drv, 'VERSION', '0.4.1'):
            self.select('auto')
            self.write_report(self.report())
        self.assertEqual(self.status()['mode'], 'auto')
        session = {}
        self.assertTrue(drv.prepare(session, self.core()))
        self.assertEqual(session['ZGE_DRIVER'], drv.VERSION)
        self.observe(session, 0)

    def test_040_upgrade_keeps_choice_benchmarks_and_fault_guards(self):
        self.auto_setup()
        with patch.object(drv, 'VERSION', '0.4.0'):
            self.select('zge')
        self.assertEqual(self.status()['mode'], 'zge')
        with patch.object(drv, 'VERSION', '0.4.0'):
            self.select('auto')
            self.write_report(self.report())
            session = {}
            self.assertTrue(drv.prepare(session, self.core()))
            self.observe(session, -11)
        self.assertEqual(self.status()['mode'], 'auto')
        self.assertFalse(drv.prepare({}, self.core()))
        session = {}
        self.assertTrue(drv.prepare(session, self.core('xemu')))
        self.assertEqual(session['ZGE_DRIVER'], drv.VERSION)
        self.observe(session, 0)

    def test_auto_is_per_renderer_and_falls_back_on_uncertainty(self):
        self.auto_setup()
        self.assertFalse(drv.prepare({}, self.core()))
        self.write_report(self.report(gles=(5000,5200,4300),vulkan=(4500,3900,4900)))
        self.assertFalse(drv.prepare({}, self.core('play')))  # missing Zink only blocks Play!
        self.assertFalse(drv.prepare({}, RETRO))  # no common winner for unknown API
        for core,expected in [('mupen64plus_next','1'),('xemu','0'),('xenia_edge','0')]:
            env = {}
            self.assertTrue(drv.prepare(env,self.core(core)))
            self.assertEqual(env['ZGE_OPT'],expected)
            self.assertEqual(env['ZGE_BO_PROBES'],'3' if expected=='1' else '1')
            self.observe(env,0)
        self.write_report(self.report(zink=(7000,6800,4500)))
        for command in [self.core('play'), RETRO, TITLE]:
            env = {}
            self.assertTrue(drv.prepare(env,command))
            self.assertEqual(env['ZGE_OPT'],'1')
            self.assertNotIn('LD_LIBRARY_PATH',env)
            self.assertNotIn('Test.rom',env['ZGE_SESSION'])
            self.observe(env,0)
        self.assertEqual(self.status()['mode'],'auto')

    def test_auto_keeps_faults_local_even_after_power_loss(self):
        self.auto_setup()
        self.write_report(self.report())
        key='rom:'+'c'*32
        first,other,third={},{},{}
        self.assertTrue(drv.prepare(first,self.core(rom='/run/session1/game.rom'),key))
        self.assertFalse(drv.prepare({},self.core(rom='/run/session2/game.rom'),key))
        self.assertTrue(drv.prepare(other,self.core(rom='/run/session2/game.rom'),'rom:'+'d'*32))
        self.observe(other,-11)
        self.assertFalse(drv.prepare({},self.core(),'rom:'+'d'*32))
        self.assertTrue(drv.prepare(third,self.core('xemu'),key))
        self.select('stock')
        self.observe(third,0)
        self.assertEqual(self.status()['mode'],'stock')
        self.select('auto')
        self.assertFalse(drv.prepare({},self.core(),key))
        self.observe(first,0)
        old={}
        self.assertTrue(drv.prepare(old,self.core(),key))
        self.observe(first,0)  # unrelated or delayed clean exit cannot unblock a new trial
        self.assertFalse(drv.prepare({},self.core(),key))
        self.observe(old,0)
        self.assertTrue(drv.prepare({},self.core(),key))
        self.assertNotIn('game.rom',str(list(drv.STORE.iterdir())))

    def test_default_central_engine_uses_verified_pi_games_and_fault_guard(self):
        import studio_games
        store=sys.modules['native_games']
        store.os=self.os
        store.STORE=self.d/'library'
        engine=self.d/'zge1'
        engine.mkdir(mode=0o755)
        (engine/'core.gd').write_bytes(b'fixture')
        self.enterContext(patch.multiple(studio_games,ZGE_DIR=engine,ZGE_OWNER=os.geteuid()))
        # Stub the receipt only. Exercise the real OS command, immutable PCK
        # link checks, private Mesa selection and durable crash guard together.
        receipt=self.enterContext(patch.object(studio_games,'installed'))
        for game,title in (('aschorbit-free','ASCHORBIT'),('kardyron','KARDYRON')):
            with self.subTest(game=game):
                root=studio_games.zge_root(game)
                root.mkdir(parents=True)
                meta=dict(id=game,runtime='zge1',arch='aarch64',version='1.2.3',entry=title+'.pck')
                receipt.return_value=SimpleNamespace(meta=meta)
                (engine/title).write_bytes(b'fixture')
                (engine/title).chmod(0o755)
                (root/meta['entry']).write_bytes(b'fixture')
                link=engine/meta['entry']
                link.symlink_to(root/meta['entry'])
                argv=studio_games.command(root,meta)
                base=dict(LD_LIBRARY_PATH=str(drv.RETRO),LIBGL_DRIVERS_PATH=str(drv.RETRO/'dri'),
                          ZOCKO_ORBIT_SESSION='8',ZOCKO_GAME_ID=game,ZOCKO_GAME_VERSION=meta['version'],
                          ZOCKO_ENGINE_ABI='1')
                for bad in (dict(ZOCKO_GAME_ID='other'),dict(ZOCKO_GAME_VERSION='0.0.0'),
                            dict(ZOCKO_ENGINE_ABI=''),dict(ZOCKO_ENGINE_ABI='2')):
                    self.assertFalse(drv.prepare(dict(base,**bad),argv))
                self.assertFalse(drv.prepare(dict(base),argv+['--main-pack','other.pck']))
                self.assertFalse(drv.prepare(dict(base),[str(root/title),*argv[1:]]))
                link.unlink()
                link.symlink_to(root/'other.pck')
                self.assertFalse(drv.prepare(dict(base),argv))
                self.assertFalse(self.selection.exists())
                link.unlink()
                link.symlink_to(root/meta['entry'])
                env=dict(base)
                self.assertTrue(drv.prepare(env,argv))
                self.assertEqual(env['ZGE_DRIVER'],drv.VERSION)
                self.assertEqual(env['ZOCKO_ENGINE_ABI'],'1')
                self.assertEqual(env['LIBGL_DRIVERS_PATH'],str(drv.BUNDLE/'dri'))
                self.assertEqual(self.status()['mode'],'stock')
                self.observe(env,0)
                self.assertTrue(self.status()['defaulted'])
        self.assertTrue(drv.prepare(env:=dict(base),argv))
        self.observe(env,-11)
        self.assertFalse(drv.prepare(dict(base),argv))
        self.assertIn('abgebrochen',self.status()['info'])

    def test_auto_orbit_shares_one_guard_for_usb_and_installed(self):
        self.auto_setup()
        self.write_report(self.report(gles=(4800,4300,5000),vulkan=None))
        root=sys.modules['native_games'].STORE/'aarch64/aschorbit'
        orbit=SimpleNamespace(PORTABLE=Path('/run/portable'),
                              command=lambda path,arch:[str(path/'ASCHORBIT'),'--pi'])
        self.enterContext(patch.dict(sys.modules,aschorbit=orbit))
        base=dict(LD_LIBRARY_PATH=str(drv.RETRO),LIBGL_DRIVERS_PATH=str(drv.RETRO/'dri'),
                  ZOCKO_ORBIT_SESSION='8')
        env=dict(base)
        self.assertTrue(drv.prepare(env,orbit.command(root,'aarch64')))
        self.assertEqual(env['ZGE_OPT'],'0')
        self.assertEqual(env['LD_LIBRARY_PATH'],f'{drv.BUNDLE}:{drv.RETRO}')
        self.observe(env,1)
        env=dict(base)
        self.assertFalse(drv.prepare(env,orbit.command(orbit.PORTABLE,'aarch64')))
        self.assertEqual(env,base)

    def test_auto_only_accepts_representative_zink_route(self):
        self.auto_setup()
        self.write_report(dict(self.report(zink=(7000,6800,4500)),zink_route='dri3'))
        self.assertFalse(drv.prepare({},self.core('play')))
        self.assertTrue(drv.prepare(env:={},self.core()))
        self.observe(env,0)

    def test_auto_reads_older_reports_only_if_resolution_still_needed(self):
        self.auto_setup()
        older=self.write_report(self.report(720,gles=(4400,4450,4900)))
        newer=self.write_report(self.report(),'20261230-215000-abcdefgh')
        os.utime(older.parent,(10,10))
        os.utime(newer.parent,(20,20))
        for command,reads,enable in ((RETRO,1,True),(self.core(),2,False)):
            with patch.object(drv.os,'open',wraps=os.open) as opened:
                self.assertEqual(drv.prepare(env:={},command),enable)
                self.assertEqual(sum(call.args[0]=='bericht.json' for call in opened.call_args_list),reads)
            self.observe(env,0)

    def test_pi_godot_full_hd_with_separate_fault_guards(self):
        self.auto_setup()
        def choose(slug='zg-aschorbit-free'):
            with drv._lock() as fd:
                return drv._automatic(fd,[],None,slug)
        self.write_report(self.report(720,gles=(5000,4100,4700)))
        games=('aschorbit','zg-aschorbit-free','zg-kardyron')
        for slug in games:
            self.assertEqual(drv._target([],None,slug),('native:'+slug,('gles',),1080))
            self.assertIsNone(choose(slug))  # 720p alone is insufficient.
        self.assertIsNone(drv._target([],None,'zg-other')[2])
        self.write_report(self.report(),'20261230-215000-abcdefgh')
        for slug in games:
            mode,token=choose(slug)
            self.assertEqual(mode,'zge')  # 720p favours base, 1080p favours ZGE.
            drv._ended(token,-11 if slug=='zg-aschorbit-free' else 0)
        self.assertIsNone(choose())
        mode,token=choose('aschorbit')
        self.assertEqual(mode,'zge')
        drv._ended(token,0)

    def test_auto_compares_drivers_within_each_clock_profile(self):
        self.auto_setup()
        # Matching the Pi tests, gains can differ between firmware profiles.
        # Only the short benchmarks should drive the decision, never a stress run.
        self.write_report(self.report(gles=(7790,5580,5520)))
        boost=dict(self.report(gles=(5100,5120,5200)),boot_profile='cpu2800-v3d1050')
        self.write_report(boost,'20261230-215001-abcdefgh')
        for profile, expected in (('werk',True), ('cpu2800-v3d1050',False), ('fixed2800-v3d1050',False), ('werk',True)):
            self.boot.return_value=('boot_profile',profile)
            env={}
            self.assertEqual(drv.prepare(env,self.core()),expected)
            if expected:
                self.observe(env,0)
            else:
                self.assertNotIn('ZGE_DRIVER',env)

    def test_auto_latest_results_resolution_and_profile(self):
        self.auto_setup()
        path=self.write_report(self.report(720))
        self.assertFalse(drv.prepare({},self.core()))
        other=self.write_report(self.report(1080,gles=(4400,4450,4900)),'20261230-215000-abcdefgh')
        self.assertFalse(drv.prepare({},RETRO))
        env={}
        self.assertTrue(drv.prepare(env,self.core()))  # N64 has a known 720p target
        self.observe(env,0)
        self.boot.return_value=('boot_profile','cpu2800-v3d1050')
        self.assertFalse(drv.prepare({},self.core()))
        self.boot.return_value=('boot_id','test-boot')
        self.assertFalse(drv.prepare({},self.core()))
        self.write_report(dict(self.report(),boot_id='test-boot'))
        self.assertTrue(drv.prepare(env:={},self.core()))
        self.observe(env,0)
        other.unlink()
        other.parent.rmdir()
        self.boot.return_value=('boot_profile','werk')
        self.write_report(self.report(gles=(5000,4990,4960)),'20261230-215001-abcdefgh')
        os.utime(path.parent, (10,10))
        self.assertFalse(drv.prepare({},self.core()))

    def test_1080_is_required_and_optional_720_is_local_to_known_targets(self):
        self.auto_setup()
        self.write_report(self.report(720,gles=(4400,4450,4900)))
        self.assertFalse(drv.prepare({},RETRO))
        self.write_report(self.report(),'20261230-215000-abcdefgh')
        self.assertTrue(drv.prepare(env:={},RETRO))
        self.observe(env,0)
        self.assertFalse(drv.prepare({},self.core()))  # 720p data favours stock on N64
        self.write_report(dict(self.report(720),rounds_completed=0))
        self.assertTrue(drv.prepare(env:={},self.core()))  # Incomplete optional data
        self.observe(env,0)
        self.write_report(self.report(720))
        self.write_report(dict(self.report(),rounds_completed=0),'20261230-215000-abcdefgh')
        self.assertFalse(drv.prepare({},self.core()))

    def test_auto_checks_every_round_and_rejects_bogus_results(self):
        self.auto_setup()
        for change in (
                lambda d:d.update(version='stale'),
                lambda d:d.update(manifest='bad'),
                lambda d:d['settings'].update(stress=True),
                lambda d:d['settings'].update(combined=True),
                lambda d:d['settings'].update(rounds=1),
                lambda d:d['summary']['gles'].update(monitoring_complete=False),
                lambda d:d['summary']['gles']['median_p95_ms'].update(zge=1),
                lambda d:d['runs'][0].update(error='failed'),
                lambda d:d['runs'][0].update(cycle=2),
                lambda d:d['runs'].pop(1),
                lambda d:d['runs'][2]['measurement'].update(checksum='different'),
                lambda d:d['runs'][2]['measurement'].update(samples_us=[1]*60),
                lambda d:d['runs'][2]['measurement'].update(samples_us=[4300]*59+[800000]),
                lambda d:d['runs'][0]['sensors'][0].update(throttled=1),
                lambda d:d['runs'][0]['sensors'][0].update(temp_c=75),
                lambda d:d['runs'][0]['sensors'][0].pop('available_mib'),
                lambda d:d['runs'][0]['sensors'][0].update(available_mib=255),
                lambda d:d.update(rounds_completed=1),
                lambda d:d.update(runs=None),
                lambda d:d.update(summary=None),
                lambda d:d['runs'][0].update(mode='../../game'),
        ):
            with self.subTest(change=change.__code__.co_firstlineno):
                data=self.report(gles=(5000,5500,4300))
                change(data)
                self.write_report(data)
                env={}
                self.assertFalse(drv.prepare(env,self.core()))
                self.assertEqual(env,{})
        self.assertEqual(self.status()['mode'],'auto')

    def test_auto_rejects_linked_oversize_or_unreadable_report(self):
        self.auto_setup()
        p=self.write_report(self.report())
        p.chmod(0o666)
        self.assertFalse(drv.prepare({},self.core()))
        p.chmod(0o600)
        moved=self.d/'other'
        p.rename(moved)
        p.symlink_to(moved)
        self.assertFalse(drv.prepare({},self.core()))
        p.unlink()
        os.mkfifo(p)
        self.assertFalse(drv.prepare({},self.core()))
        p.unlink()
        p.write_bytes(moved.read_bytes()+b' '*(1024*1024))
        self.assertFalse(drv.prepare({},self.core()))
        p.unlink()
        moved.rename(p)
        p.parent.rename(moved)
        p.parent.symlink_to(moved,target_is_directory=True)
        self.assertFalse(drv.prepare({},self.core()))

    def test_auto_never_accepts_launch_or_env_from_report(self):
        self.auto_setup()
        data=self.report()
        data.update(command='/should/not/run', env={'LD_PRELOAD':'/bad'}, driver='../../bad')
        self.write_report(data)
        env={}
        self.assertTrue(drv.prepare(env,RETRO))
        self.assertEqual(set(env),{'ZGE_DRIVER','ZGE_SESSION','ZGE_OPT','ZGE_BO_STATS','ZGE_BO_PROBES'})
        self.observe(env,0)
        for args in (NATIVE, [*RETRO,'/extra.rom'], ['/tmp/Spielen.sh']):
            self.assertFalse(drv.prepare({},args))
        self.assertFalse(drv.prepare({'MESA_LOADER_DRIVER_OVERRIDE':'unknown'},RETRO))

    def test_auto_reads_only_clock_status(self):
        with patch.object(drv.socket,'socket') as sock:
            channel=sock.return_value.__enter__.return_value
            channel.getsockopt.return_value=drv.struct.pack('3i',5,0,0)
            channel.recv.return_value=b'{"ok":true,"bootProfile":"werk"}'
            self.assertEqual(drv._boot(),('boot_profile','werk'))
            channel.sendall.assert_called_once_with(b'{"action":"oc-status"}')
            channel.recv.return_value=b'{"ok":true,"bootProfile":"fixed2800-v3d1050"}'
            self.assertEqual(drv._boot(),('boot_profile','fixed2800-v3d1050'))
            channel.recv.return_value=b'{"ok":true,"bootProfile":"unbekannt"}'
            boot='01234567-89ab-cdef-0123-456789abcdef'
            with patch.object(Path,'read_text',return_value=boot):
                self.assertEqual(drv._boot(),('boot_id',boot))
                channel.getsockopt.return_value=drv.struct.pack('3i',5,1000,1000)
                channel.sendall.reset_mock()
                self.assertEqual(drv._boot(),('boot_id',boot))
                channel.sendall.assert_not_called()

    def bench(self,task,**kwargs):
        return drv.request(dict(action="video-driver-benchmark",task=task,**kwargs))

    def test_probe_inputs(self):
        for task in ('1080p',720,'--help',None,'','/tmp/file','combo720','combo','combo1080 --frames 30'):
            self.assertFalse(self.bench(task)['ok'])
        self.assertFalse(self.bench('720',path='file')['ok'])
        self.assertFalse(self.bench('stress1080',combined=True)['ok'])
        self.assertTrue(self.bench('status')['ok'])
        self.os.real=0
        self.assertFalse(self.bench('status')['ok'])

    def test_probe_process(self):
        script=drv.RETRO/'probe'
        script.touch()
        self.enterContext(patch.multiple(drv, PROBE=script,_probe_job=None,
             _probe_info={'running':False,'lines':[],'ok':True}))
        sessions=Mock()
        self.enterContext(patch.dict(sys.modules,game_sessions=sessions))
        spawn=self.enterContext(patch.object(drv.subprocess,'Popen'))
        worker=self.enterContext(patch.object(drv.threading,'Thread'))
        sessions.request.return_value={'ok':True,'sessions':[{'kind':'local'}]}
        self.assertFalse(self.bench('720')['ok'])
        spawn.assert_not_called()
        sessions.request.return_value={'ok':True,'sessions':[]}
        self.select('once')
        self.assertTrue(self.bench('1080')['running'])
        self.assertEqual(spawn.call_args.args[0],['/usr/bin/python3','-IBS',str(script),'--height','1080','--frames','60','--rounds','3'])
        worker.return_value.start.assert_called_once()
        self.assertFalse(self.bench('720')['ok'])
        self.assertTrue(self.bench('stop')['stopping'])
        self.assertTrue(self.bench('stop')['stopping'])
        proc=spawn.return_value
        proc.terminate.assert_called_once()
        proc.returncode=1
        proc.communicate.return_value=('','ignored\nAbgebrochen\n')
        drv._probe_done(proc,worker.call_args.kwargs["args"][1])
        state=self.bench('status')
        self.assertFalse(state['running'])
        self.assertEqual(state['lines'],['Abgebrochen'])
        self.assertEqual(self.status()['mode'],'once')
        self.assertTrue(self.bench('720')['running'])
        proc.returncode=0
        proc.communicate.return_value=('OpenGL ES\nVulkan\n','')
        drv._probe_done(proc,worker.call_args.kwargs["args"][1])
        self.assertEqual(self.bench('status')['lines'],['OpenGL ES','Vulkan'])
        self.assertEqual(self.status()['mode'],'once')

        self.assertTrue(self.bench('stress720')['running'])
        self.assertEqual(spawn.call_args.args[0][-7:],['--height','720','--frames','120','--rounds','3','--stress'])
        self.assertTrue(self.bench('status')['stress'])
        self.assertFalse(self.bench('stress1080')['ok'])
        proc.returncode=2
        proc.communicate.return_value=('abc\n'*9,'')
        drv._probe_done(proc,worker.call_args.kwargs["args"][1])
        self.assertEqual(len(self.bench('status')['lines']),9)
        self.assertTrue(self.bench('status')['stress'])
        self.assertEqual(self.bench('status')['height'],'720')
        self.assertFalse(self.bench('status')['combined'])

        self.assertTrue(self.bench('combo1080')['running'])
        self.assertEqual(spawn.call_args.args[0][-8:],
                         ['--height','1080','--frames','120','--rounds','3','--stress','--combined'])
        self.assertTrue(self.bench('status')['combined'])
        self.assertFalse(self.bench('1080')['ok'])
        proc.returncode=0
        proc.communicate.return_value=('P95 in ms\nKombitest\n','')
        drv._probe_done(proc,worker.call_args.kwargs["args"][1])
        self.assertEqual(self.bench('status'),dict(ok=True,running=False,height='1080',stress=True,
                                                 combined=True,lines=['P95 in ms','Kombitest']))
        self.assertEqual(self.status()['mode'],'once')

    def test_missing_probe(self):
        with patch.object(drv,'PROBE',drv.RETRO/'missing'):
            self.assertFalse(self.bench('720')['ok'])

    def test_running_probe_only_exposes_validated_progress(self):
        state=dict(ok=True,running=True,started=0,height='1080',stress=False,lines=[])
        proc=Mock(returncode=2)
        self.enterContext(patch.multiple(drv,_probe_job=proc,_probe_info=state))
        stderr=b'Bericht \xc2\xb7 /private/path\nZGE_PROGRESS 1 gles stock\nZGE_PROGRESS 2 zink b'
        def replies(timeout):
            if not state.get('step'):
                raise drv.subprocess.TimeoutExpired('test',timeout,stderr=stderr)
            status=self.bench('status')
            self.assertNotIn('private',str(status))
            if status['step']==1:
                self.assertEqual(status['phase'],'Runde 1 · OpenGL ES · Werkstreiber')
                raise drv.subprocess.TimeoutExpired('test',timeout,stderr=stderr+b'ase\n')
            self.assertEqual(status['step'],2)
            self.assertEqual(status['phase'],'Runde 2 · GLES über Zink · ZGE Basis')
            return ('Vulkan\nGLES über Zink · EGL-Start fehlgeschlagen\n','')
        proc.communicate.side_effect=replies
        guard=Mock()
        drv._probe_done(proc,guard)
        guard.close.assert_called_once()
        self.assertFalse(self.bench('status')['running'])
        self.assertNotIn('phase',self.bench('status'))
        self.assertEqual(self.bench('status')['lines'][0],'Vulkan')
        self.assertEqual(drv._progress(b'ZGE_PROGRESS 4 gles invalid\n'),{})

    def test_unresponsive_probe_has_a_deadline(self):
        proc=Mock()
        timeout=drv.subprocess.TimeoutExpired('probe',1)
        proc.communicate.side_effect=[timeout,timeout,('','')]
        with patch.object(drv.time,'monotonic',side_effect=[0,901]):
            self.assertIsNone(drv._probe_output(proc))
        proc.terminate.assert_called_once()
        proc.kill.assert_called_once()

if __name__ == "__main__":
    unittest.main()
