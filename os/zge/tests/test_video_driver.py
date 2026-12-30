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

    def test_stock_is_default_and_never_touches_ui_or_argv(self):
        self.assertEqual(self.status()["mode"], "stock")
        self.assertFalse(self.selection.exists())
        baseline = dict(os.environ)
        for command in (TITLE, RETRO, NATIVE):
            env = {"HOME":"fixture", "DISPLAY":":0"}
            args = list(command)
            self.assertFalse(drv.prepare(env, args))
            self.assertEqual(args, command)
            self.assertEqual(env, {"HOME":"fixture", "DISPLAY":":0"})
        self.assertEqual(dict(os.environ), baseline)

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


    def bench(self,task,**kwargs):
        return drv.request(dict(action="video-driver-benchmark",task=task,**kwargs))

    def test_probe_inputs(self):
        for task in ('1080p',720,'--help',None,'','/tmp/file'):
            self.assertFalse(self.bench(task)['ok'])
        self.assertFalse(self.bench('720',path='file')['ok'])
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
        self.assertEqual(spawn.call_args.args[0],['/usr/bin/python3','-IBS',str(script),'--height','1080','--frames','60'])
        worker.return_value.start.assert_called_once()
        self.assertFalse(self.bench('720')['ok'])
        self.bench('stop')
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

    def test_missing_probe(self):
        with patch.object(drv,'PROBE',drv.RETRO/'missing'):
            self.assertFalse(self.bench('720')['ok'])

if __name__ == "__main__":
    unittest.main()
