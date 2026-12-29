"""Offline Steam ARM installer tests. No network, root, client or APK required."""
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
from threading import Barrier, Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

import arm_index
import arm_steam as arm


ELF = b'\x7fELF\x02\x01\x01' + bytes(11) + b'\xb7\x00' + bytes(44)
BINS = 'bins_linuxarm64_linuxarm64'
NAME = BINS + '.zip.' + '1' * 40


def archive(items):
    data = BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        for name, blob in items:
            archive.writestr(name, blob)
    return data.getvalue()


def deb(entries):
    data = BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as tar:
        for name, blob in entries:
            entry = tarfile.TarInfo(name)
            entry.mode = 0o4755
            if isinstance(blob, str):
                entry.type = tarfile.SYMTYPE
                entry.linkname = blob
                tar.addfile(entry)
            else:
                entry.size = len(blob)
                tar.addfile(entry, BytesIO(blob))

    def member(name, blob):
        return f"{name:<16}{'':32}{len(blob):<10}`\n".encode() + blob + b"\n" * (len(blob) % 2)
    return b'!<arch>\n' + member('control.tar.xz', b'odd') + member('data.tar.xz', data.getvalue())


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Install(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        pins = self.home / "arm-runtime.json"
        binary = archive([("steamrtarm64\\steam", ELF)])
        package = deb([('./' + arm.LIB + '/ld-linux-aarch64.so.1', ELF),
                       ('./usr/bin/dash', ELF), ('./usr/lib/link.so', '/usr/bin/dash')])
        self.sources = {
            arm.BETA: f'"{BINS}"\n{{\n "file" "{NAME}"\n"sha2" "{digest(binary)}"\n}}'.encode(),
            arm.VALVE + NAME: binary,
            arm.DEBIAN + 'pool/main/test.deb': package,
            arm.FEX: b'test',
        }
        pins.write_text(json.dumps({'test': ["pool/main/test.deb", digest(package), len(package)]}))
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.multiple(arm, PINS=pins, UID=os.getuid(), BWRAP='/bin/true',
                                         namespaces=lambda: True, FEX_SHA256=digest(b'test')))
        self.enterContext(patch.object(arm.os, 'uname', return_value=SimpleNamespace(machine='aarch64')))
        self.enterContext(patch.object(arm.os, 'sysconf', return_value=4096))
        self.enterContext(patch.object(arm.shutil, 'disk_usage', return_value=SimpleNamespace(free=20*1024**3)))
        self.opener = self.enterContext(patch.object(arm.urllib.request, 'build_opener'))
        self.opener.return_value.open.side_effect = self.open
        self.launch = self.enterContext(patch.object(arm.subprocess, 'run', side_effect=self.run_cmd))

    def open(self, url, timeout):
        stream = BytesIO(self.sources[url])
        stream.status = 200
        stream.headers = {}
        return stream

    def run_cmd(self, args, **kwargs):
        self.assertIn('--unshare-user', args)
        self.assertIn('--unshare-net', args)
        if '/usr/bin/unsquashfs' in args:
            guest = Path(args[args.index('--bind') + 1]) / 'guest'
            (guest / "usr/lib").mkdir(parents=True)
            (guest / "graphics_provider.json").write_text('{}')
        else:
            self.assertIn('--list', args)
        return SimpleNamespace(returncode=0)

    def test_complete_install(self):
        self.assertTrue(arm.status()["canInstall"])
        messages = []
        arm.provision("install", messages.append)
        self.assertTrue(any("Debian" in m for m in messages))
        self.assertTrue(arm.status()["ready"])
        self.assertFalse(arm.status()["fex"])
        self.assertFalse(arm.status()["proton"])
        root = self.home / arm.RUNTIME
        self.assertEqual((root / 'usr/lib/link.so').resolve(), root / 'usr/bin/dash')
        self.assertEqual((root / 'usr/bin/dash').stat().st_mode & 0o7777, 0o755)
        self.assertEqual((self.home / arm.STEAM / 'package/beta').read_text(), 'publicbeta\n')
        arm.provision('fex')
        self.assertTrue(arm.status()["fex"])
        cmd = arm.client()
        self.assertIn(arm.PROVIDER, cmd)
        self.assertIn("--dev-bind", cmd)
        self.assertNotIn(str(self.home), cmd)
        self.assertEqual(cmd[-1], "/home/zocko/.local/share/Steam/steamrtarm64/steam")
        proton = self.home / arm.STEAM / "steamapps/common/Proton 11.0 (ARM64)"
        proton.mkdir(parents=True)
        for f in ('proton', 'compatibilitytool.vdf'):
            (proton/f).touch()
        self.assertFalse(arm.status()['proton'])
        (proton / "proton").write_text("test")
        (proton / "proton").chmod(0o755)
        self.assertTrue(arm.status()['proton'])
        for action in ('fex', 'install'):
            with self.assertRaises(ValueError):
                arm.provision(action)

    def test_running_client_accepts_only_fixed_steam_commands(self):
        pipe = arm.local(arm.PRIVATE + "/.steam", True) / "steam.pipe"
        self.assertFalse(arm.forward_uri("steam://store/42"))
        os.mkfifo(pipe, 0o600)
        self.assertFalse(arm.forward_uri("steam://install/42"))  # Stale FIFO, no reader.
        fd = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, fd)
        self.assertTrue(arm.open_big_picture())
        self.assertEqual(os.read(fd, 100), b"steam steam://open/bigpicture\n")
        for action in ("install", "store", "run"):
            uri = "steam://" + action + "/42"
            options = {"installed_id": "42"} if action == "run" else {}
            self.assertTrue(arm.forward_uri(uri, **options))
            self.assertEqual(os.read(fd, 100), f"steam {uri}\n".encode("ascii"))
        for bad in (None, {}, "steam://run/42", "steam://install/٠١", "steam://store/0",
                    "steam://store/4294967295", "steam://install/42\nsteam -exitsteam",
                    "steam://run/42//-x", "steam://openurl/https://example.org", "steam://install/01",
                    "steam://open/bigpicture", "steam://open/bigpicture\nsteam -exitsteam"):
            with self.assertRaises(ValueError):
                arm.forward_uri(bad)
        with self.assertRaises(ValueError):
            arm.forward_uri("steam://run/42", installed_id="24")
        with patch.object(arm.os, "geteuid", return_value=arm.UID+1), self.assertRaises(ValueError):
            arm.forward_uri("steam://store/42")
        with patch.object(arm.os, "write", side_effect=BlockingIOError), self.assertRaises(ValueError):
            arm.forward_uri("steam://install/42")
        self.assertEqual(os.read(fd, 100), b"")
        self.launch.assert_not_called()

    def test_pipe_links_use_guest_paths_and_reject_untrusted_targets(self):
        arm.prepare_home()
        pipe = self.home / arm.PRIVATE / ".steam/steam.pipe"
        target = arm.local(arm.STEAM + "/ipc", True) / "steam.pipe"
        os.mkfifo(target, 0o600)
        reader = os.open(target, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        for name in ("root/ipc/steam.pipe", "../.local/share/Steam/ipc/steam.pipe",
                     "/home/zocko/.local/share/Steam/ipc/steam.pipe"):
            pipe.symlink_to(name)
            self.assertTrue(arm.forward_uri("steam://store/42"))
            self.assertEqual(os.read(reader, 100), b"steam steam://store/42\n")
            pipe.unlink()
        for unsafe in ("steam.pipe", "/tmp/steam.pipe", "/home/zocko/.ssh/config",
                       "../.config/private", str(target)):
            pipe.symlink_to(unsafe)
            with self.assertRaises(ValueError):
                arm.forward_uri("steam://store/42")
            pipe.unlink()
        pipe.write_bytes(b"untouched")
        with self.assertRaises(ValueError):
            arm.forward_uri("steam://store/42")
        self.assertEqual(pipe.read_bytes(), b"untouched")
        self.assertEqual(os.read(reader, 100), b"")

    def test_tv_handoff_uses_one_atomic_write_and_never_switches_a_game(self):
        pipe = arm.local(arm.PRIVATE + "/.steam", True) / "steam.pipe"
        os.mkfifo(pipe, 0o600)
        reader = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        for action in ("install", "store", "run"):
            uri = f"steam://{action}/42"
            message = f"steam {uri}\n".encode()
            if action != "run":
                message = b"steam steam://open/bigpicture\n" + message
            with self.subTest(action=action), patch.object(os, "write", wraps=os.write) as write:
                self.assertTrue(arm.forward_uri(uri, installed_id="42", tv=True))
                write.assert_called_once()
                self.assertEqual(os.read(reader, 512), message)
        with self.assertRaises(ValueError):
            arm.forward_uri("steam://store/42\nsteam -exitsteam", tv=True)
        with patch.object(os, "write", side_effect=BlockingIOError), self.assertRaises(ValueError):
            arm.forward_uri("steam://install/42", tv=True)
        self.assertEqual(os.read(reader, 512), b"")

    def test_tv_wrapper_independent_of_fex_and_host_scale_environment(self):
        arm.provision("install")
        for fex in (False, True):
            if fex:
                arm.provision("fex")
            with self.subTest(fex=fex), patch.dict(os.environ, GDK_SCALE="3", QT_SCALE_FACTOR="2"):
                cmd = arm.client()
                self.assertIn("--clearenv",cmd)
                self.assertEqual("STEAM_COMPAT_GRAPHICS_PROVIDER" in cmd,fex)
                self.assertNotIn("GDK_SCALE",cmd)
                self.assertNotIn("QT_SCALE_FACTOR",cmd)
                with patch.dict(os.environ, ZOCKO_SESSION="1",DISPLAY=":0",XDG_SESSION_TYPE="x11"), \
                        patch.dict("sys.modules", boost=SimpleNamespace(pi5=lambda: True)):
                    self.assertTrue(arm.tv_client(cmd))
                    self.assertFalse(arm.tv_client(cmd+["steam://install/42"]))
                    self.assertFalse(arm.tv_client(cmd+["-applaunch","42"]))

    def test_client_library_path_and_bounded_update_restart(self):
        # Only the fixed, local test stub is executed, outside the mocked
        # installer. The real client and host setup are never invoked.
        arm.provision("install")
        probe = self.launch.call_args.args[0]
        self.assertEqual(probe[probe.index("--library-path") + 1],
                         "/steam/steamrtarm64:/steam/steamrtarm64/panorama")
        command = arm.client()
        argv = command[command.index("/bin/sh"):-1]
        stub = self.home / "fake client"
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$LD_LIBRARY_PATH" "$@" >> calls\nexit "$CODE"\n')
        stub.chmod(0o700)
        calls = self.home / "calls"
        path = "/home/zocko/.local/share/Steam/steamrtarm64"
        for code, args, attempts in [
                (0, [], 1), (42, [], 2), (42, ["-bigpicture"], 2), (1, ["-bigpicture"], 1),
                (42, ["-gamepadui"], 2), (0, ["-gamepadui"], 1),
                (42, ["-gamepadui", "steam://install/42"], 1), (42, ["-gamepadui", "steam://store/42"], 1),
                (42, ["steam://install/42"], 1), (42, ["steam://store/42"], 1),
                (42, ["steam://run/42"], 1), (42, ["-applaunch", "42"], 1),
                (42, ["'$(touch sentinel)'"], 1)]:
            calls.write_text("")
            child = subprocess.Popen([*argv, str(stub), *args], cwd=self.home, env={"CODE": str(code)})
            self.assertEqual(child.wait(timeout=3), code)
            self.assertEqual(calls.read_text().splitlines(), [path + ":" + path + "/panorama", *args] * attempts)
            self.assertFalse((self.home / "sentinel").exists())

    def test_fail_closed(self):
        for target, name, value in [(arm.os, "sysconf", 16384), (arm.os, "geteuid", 999),
                                    (arm.os, "uname", SimpleNamespace(machine="x86_64")),
                                    (arm, "namespaces", False)]:
            with patch.object(target, name, return_value=value):
                self.assertFalse(arm.status()["canInstall"])
                self.assertIsNone(arm.client())
                with self.assertRaises(ValueError):
                    arm.provision('install')
        for action in ("install:/tmp/n", "update", "fex"):
            with self.assertRaises(ValueError):
                arm.provision(action)
        with patch.object(arm.shutil, "disk_usage", return_value=SimpleNamespace(free=5)):
            with self.assertRaisesRegex(ValueError, 'GiB'):
                arm.provision('install')
        self.opener.assert_not_called()

    def test_reject_tampering(self):
        for url in (arm.VALVE + NAME, arm.DEBIAN + "pool/main/test.deb"):
            with patch.dict(self.sources, {url: b"bad"}):
                with self.assertRaisesRegex(ValueError, 'Prüfsumme'):
                    arm.provision("install")
                self.assertFalse((self.home / arm.STEAM).exists())
                self.assertFalse((self.home / arm.RUNTIME).exists())
        self.launch.assert_not_called()
        arm.provision("install")
        self.sources[arm.FEX] = b'bad'
        with self.assertRaisesRegex(ValueError, 'Prüfsumme'):
            arm.provision("fex")
        self.assertFalse((self.home / arm.GUEST).exists())

    def test_no_overwrite(self):
        steam = arm.local(arm.STEAM, True)
        (steam / 'existing').write_text('keep')
        with self.assertRaises(ValueError):
            arm.provision('install')
        self.assertEqual((steam / 'existing').read_text(), 'keep')
        steam.rename(steam.with_name("other"))
        steam.symlink_to('other')
        self.assertFalse(arm.status()['canInstall'])
        self.opener.assert_not_called()

    def test_probe_client_before_publishing(self):
        binary = archive([(arm.BINARY, ELF), ("steamrtarm64/steamclient.so", ELF)])
        self.sources[arm.BETA] = self.sources[arm.BETA].replace(
            digest(self.sources[arm.VALVE + NAME]).encode(), digest(binary).encode())
        self.sources[arm.VALVE + NAME] = binary
        def probe(args, **kwargs):
            result = self.run_cmd(args, **kwargs)
            if args[-1].endswith('/steamclient.so'):
                return SimpleNamespace(returncode=127, stderr=b'libpipewire-0.3.so.0: cannot open shared object file')
            return result
        self.launch.side_effect = probe
        with self.assertRaisesRegex(ValueError, 'libpipewire-0.3.so.0'):
            arm.provision("install")
        self.assertEqual([call.args[0][-1] for call in self.launch.call_args_list],
                         ['/steam/steamrtarm64/steam', '/steam/steamrtarm64/steamclient.so'])
        self.assertFalse((self.home / arm.STEAM).exists())
        self.assertFalse((self.home / arm.RUNTIME).exists())
        self.launch.side_effect = self.run_cmd
        arm.provision("install")
        self.assertTrue(arm.status()['ready'])

    def test_native_client_libraries_in_runtime(self):
        self.assertTrue({"libpipewire-0.3-0t64", "libnm0", "libssh2-1t64"}.issubset(arm_index.SEEDS))

    def test_existing_runtime_gets_read_only_ipc_tools_without_download(self):
        arm.provision("install")
        runtime = self.home / arm.RUNTIME
        self.assertFalse((runtime / "usr/bin/lsof").exists())
        self.opener.reset_mock()
        before = sorted(runtime.rglob("*"))
        args = arm.client()
        self.opener.assert_not_called()
        self.assertEqual(sorted(runtime.rglob("*")), before)
        mount = args.index(arm.IPC_TOOLS)
        self.assertEqual(args[mount-1:mount+2], ["--ro-bind", arm.IPC_TOOLS, arm.IPC_TOOLS])
        self.assertEqual(args[args.index("PATH")+1], "/opt/zocko-steam-ipc/bin:/usr/bin:/usr/sbin")
        self.assertNotIn(arm.IPC_TOOLS, arm.sandbox(runtime))
        self.assertNotIn(arm.IPC_TOOLS, args[-2])
        for flag in ("--unshare-pid", "--unshare-user", "--clearenv", "--proc", "--die-with-parent"):
            self.assertIn(flag, args)

    def test_valve_library_aliases_and_helpers(self):
        # The ARM64 ZIP uses a mix of separators. Aliases precede their files
        # and even the web helper and graphics probes lack execute bits.
        def entry(name, mode):
            item = zipfile.ZipInfo('steamrtarm64\\' + name)
            item.create_system = 3
            item.external_attr = mode << 16
            return item

        libs = {'libcurl.so': 'libcurl.so.4.8.0', 'libnghttp2.so': 'libnghttp2.so.14.20.1',
                'libnghttp2.so.14': 'libnghttp2.so.14.20.1'}
        items = [(entry('libs/', stat.S_IFDIR), b'')]
        items.extend((entry('libs\\'+k, stat.S_IFLNK | 0o755), v.encode()) for k,v in libs.items())
        items.extend((entry('libs/'+name, stat.S_IFREG | 0o666), ELF) for name in sorted(set(libs.values())))
        for name in ('steam', 'steamwebhelper', 'steamwebhelper.sh', 'steam_monitor', 'vulkandriverquery'):
            items.append((entry(name, stat.S_IFREG | 0o666), ELF))
        binary = archive(items)
        self.sources[arm.BETA] = self.sources[arm.BETA].replace(
            digest(self.sources[arm.VALVE + NAME]).encode(), digest(binary).encode())
        self.sources[arm.VALVE + NAME] = binary
        arm.provision("install")
        root = self.home / arm.STEAM / 'steamrtarm64'
        self.assertTrue(arm.status()['ready'])
        for name, actual in libs.items():
            f = root / 'libs' / name
            self.assertFalse(f.is_symlink())
            self.assertTrue(f.samefile(root / 'libs' / actual))
            self.assertFalse(f.stat().st_mode & 0o111)
        for name in ('steam', 'steamwebhelper', 'steamwebhelper.sh', 'steam_monitor', 'vulkandriverquery'):
            self.assertTrue(os.access(root / name, os.X_OK))

    def test_unsafe_library_aliases_rejected(self):
        base = 'steamrtarm64/libs/'
        def alias(name, dest):
            link = zipfile.ZipInfo(base + name)
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o755) << 16
            return link, dest
        ok = alias('libcurl.so', b'libcurl.so.4')
        for i, entries in enumerate((
                [ok],
                [alias('libcurl.so', b'/etc/passwd')],
                [alias('libcurl.so', b'../steam')],
                [alias('libcurl.so', b'..\\steam')],
                [alias('libcurl.so', b'libcurl.so.4\0')],
                [alias('libcurl.so', b'libother.so.4'), (base+'libother.so.4', ELF)],
                [alias('libcurl.so', b'libcurl.so.4'), (base+'libcurl.so.4/', b'')],
                [ok, alias('libcurl.so.4', b'libcurl.so.4.8'), (base+'libcurl.so.4.8', ELF)],
                [ok, (base+'libcurl.so.4', ELF), (base+'libcurl.so/injected', ELF)],
                [ok, (base+'libcurl.so.4', ELF), ('steamrtarm64\\libs\\libcurl.so', ELF)],
                [alias('evil.so', b'evil.so.4'), (base+'evil.so.4', ELF)])):
            path = self.home / 'bad.zip'
            path.write_bytes(archive([(arm.BINARY, ELF), *entries]))
            target = self.home / f'target-{i}'
            with self.subTest(i=i), self.assertRaises(ValueError):
                arm.unpack_client(path, target)
            self.assertFalse(any(f.is_symlink() for f in target.rglob('*')))

    def test_malicious_archives(self):
        item = zipfile.ZipInfo('steamrtarm64/steam')
        item.external_attr = (stat.S_IFLNK | 0o755) << 16
        for n, path in enumerate((item, '../test', 'bad\\..\\name', '/bad', 'C:\\bad')):
            archive_path = self.home / 'bad.zip'
            archive_path.write_bytes(archive([(path, b'test')]))
            with self.assertRaises(ValueError):
                arm.unpack_client(archive_path, self.home / f'bad-{n}')
        path = self.home / 'bad.deb'
        path.write_bytes(deb([("usr/bin/../../../bad", ELF)]))
        with self.assertRaises(ValueError):
            arm.unpack_deb(path, self.home / "target", {}, [1000, 100])
        with self.assertRaises(ValueError):
            arm.valve_entry(self.sources[arm.BETA].decode().replace(NAME, '../bad'))
        with self.assertRaises(ValueError):
            arm.download("http://example.org", path, 1)
        with self.assertRaises(ValueError):
            arm.download(arm.BETA, path, 1)

    def test_interrupted_download(self):
        for response, body in [(206, b"def"), (200, b"abcdef")]:
            with self.subTest(response=response), patch.object(arm.time, "sleep"):
                first, second = BytesIO(b"abc"), BytesIO(body)
                first.status, second.status = 200, response
                first.headers = {"Content-Length": "6"}
                second.headers = {"Content-Range": "bytes 3-5/6"}
                self.opener.return_value.open.side_effect = [first, second]
                path = arm.download(arm.FEX, self.home / "part", 6, digest(b"abcdef"), exact=True)
                self.assertEqual(path.read_bytes(), b"abcdef")
                request = self.opener.return_value.open.call_args.args[0]
                self.assertEqual(request.headers["Range"], "bytes=3-")

    def test_debian_stops_peers_on_missing_pin(self):
        # A later transfer fails while the first one is still waiting. Never
        # queue the whole runtime or lose the failure behind the first file.
        pins = {f"lib{i}": [f"pool/main/lib{i}.deb", digest(b"x"), 1] for i in range(20)}
        arm.PINS.write_text(json.dumps(pins))
        barrier = Barrier(4, timeout=3)
        heartbeat, stopped = Event(), Event()
        messages, opened, cancelled = [], [], []

        def progress(message):
            messages.append(message)
            if "wird geladen (" in message:
                heartbeat.set()

        def network(url, timeout):
            name = Path(url).stem
            opened.append(name)
            barrier.wait()
            if name == "lib2":
                self.assertTrue(heartbeat.wait(3))
                raise HTTPError(url, 404, "Not Found", {}, BytesIO())
            if stopped.wait(3):
                cancelled.append(name)
            return self.open(arm.DEBIAN + "pool/main/test.deb", timeout)

        self.opener.return_value.open.side_effect = network
        with patch.object(arm, "DEB_HEARTBEAT", .02), patch.object(arm, "Event", return_value=stopped):
            with self.assertRaisesRegex(ValueError, "lib2 .*HTTP 404"):
                arm.install_runtime(self.home, progress)
        self.assertIn("0 von 20", messages[0])
        self.assertCountEqual(opened, ["lib0", "lib1", "lib2", "lib3"])
        self.assertCountEqual(cancelled, ["lib0", "lib1", "lib3"])
        self.assertFalse(any(self.home.glob("*.deb")))

    def test_debian_progress_is_independent_of_submission_order(self):
        pins = json.loads(arm.PINS.read_text())
        for i in range(8):
            name = f"lib{i}"
            data = deb([(f"./usr/lib/{name}", ELF)])
            path = f"pool/main/{name}.deb"
            pins[name] = [path, digest(data), len(data)]
            self.sources[arm.DEBIAN + path] = data
        arm.PINS.write_text(json.dumps(pins))
        first_done = Event()
        messages = []

        def progress(message):
            messages.append(message)
            if "von 9 Paketen geprüft · lib" in message:
                first_done.set()

        def network(url, timeout):
            if url.endswith("/test.deb"):
                self.assertTrue(first_done.wait(3))
            return self.open(url, timeout)

        self.opener.return_value.open.side_effect = network
        runtime = arm.install_runtime(self.home, progress)
        self.assertIn("9 von 9", messages[-1])
        self.assertEqual(len(list((runtime / "usr/lib").glob("lib[0-7]"))), 8)
        self.assertFalse(any(self.home.glob("*.deb")))

    def test_debian_timeout_and_retries(self):
        url = arm.DEBIAN + "pool/main/test.deb"
        opening = self.opener.return_value.open
        dest = self.home / "test.deb"
        # A slow response makes steady progress, never raising a socket timeout.
        clock = SimpleNamespace(now=0)
        stream = self.open(url, 15)

        def slow(size):
            clock.now += 61
            return b"x"

        stream.read1 = slow
        opening.side_effect = [stream]
        with patch.object(arm, "time", SimpleNamespace(monotonic=lambda: clock.now)):
            with self.assertRaisesRegex(ValueError, "Zeitlimit"):
                arm.download(url, dest, arm.MIB)
        self.assertLessEqual(opening.call_args.kwargs["timeout"], 15)
        self.assertEqual(clock.now, 122)
        opening.reset_mock()
        opening.side_effect = [HTTPError(url, 503, "Unavailable", {}, BytesIO()) for _ in range(3)]
        with patch.object(arm.time, "sleep"):
            with self.assertRaisesRegex(ValueError, "HTTP 503"):
                arm.download(url, dest, 1)
        self.assertEqual(opening.call_count, 3)

    def test_dependency_pins(self):
        index = ''.join(f'Package: {name}\nArchitecture: arm64\nSHA256: {"0"*64}\n'
                        f'Filename: pool/main/t/test/{name}.deb\nSize: 1\nDepends: {deps}\n\n'
                        for name, deps in [('test', 'libx (>= 42), other'), ('libx', 'liby:any'), ('liby', 'libx')])
        self.assertEqual(set(arm_index.project(StringIO(index), ['test'])), {'test', 'libx', 'liby'})
        with self.assertRaises(ValueError):
            arm_index.project(StringIO(index.replace("pool/main/", "pool/main/../")), ['test'])


if __name__ == "__main__":
    unittest.main()
