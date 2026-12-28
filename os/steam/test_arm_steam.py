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
from types import SimpleNamespace
import unittest
from unittest.mock import patch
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
        for action in ("install", "store", "run"):
            uri = "steam://" + action + "/42"
            options = {"installed_id": "42"} if action == "run" else {}
            self.assertTrue(arm.forward_uri(uri, **options))
            self.assertEqual(os.read(fd, 100), f"steam {uri}\n".encode("ascii"))
        for bad in (None, {}, "steam://run/42", "steam://install/٠١", "steam://store/0",
                    "steam://store/4294967295", "steam://install/42\nsteam -exitsteam",
                    "steam://run/42//-x", "steam://openurl/https://example.org", "steam://install/01"):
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

    def test_malicious_archives(self):
        item = zipfile.ZipInfo('steamrtarm64/steam')
        item.external_attr = (stat.S_IFLNK | 0o755) << 16
        for path in (item, '../test', 'bad\\..\\name', '/bad'):
            archive_path = self.home / 'bad.zip'
            archive_path.write_bytes(archive([(path, b'test')]))
            with self.assertRaises(ValueError):
                arm.unpack_client(archive_path, self.home / 'target')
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

    def test_dependency_pins(self):
        index = ''.join(f'Package: {name}\nArchitecture: arm64\nSHA256: {"0"*64}\n'
                        f'Filename: pool/main/t/test/{name}.deb\nSize: 1\nDepends: {deps}\n\n'
                        for name, deps in [('test', 'libx (>= 42), other'), ('libx', 'liby:any'), ('liby', 'libx')])
        self.assertEqual(set(arm_index.project(StringIO(index), ['test'])), {'test', 'libx', 'liby'})
        with self.assertRaises(ValueError):
            arm_index.project(StringIO(index.replace("pool/main/", "pool/main/../")), ['test'])


if __name__ == "__main__":
    unittest.main()
