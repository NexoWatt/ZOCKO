"""Offline keyboard and mouse checks. Integration requires an isolated Xvfb + Openbox."""
import ctypes as c
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "bin"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "menu"))
import browser_input as keys


class Input(unittest.TestCase):
    def test_home_confirms_only_visible_orphan_popup_with_matching_xres_owner(self):
        x, xt = Mock(), Mock()
        x.XDefaultRootWindow.return_value = 1
        x.XInternAtom.side_effect = lambda d,k,f: {b'WM_DELETE_WINDOW':71, b'WM_PROTOCOLS':72,
                b'_NET_WM_STATE_HIDDEN':73, b'_NET_WM_STATE_SKIP_TASKBAR':74}[k]
        props = {b'_NET_CLIENT_LIST':(9,12), b'WM_PROTOCOLS':(70,71),
                 b'_NET_WM_STATE':(), b'_NET_WM_PID':(42,)}
        roles = {9:b'browser', 12:b'pop-up'}
        owners = {9:43, 12:42}
        self.enterContext(patch.object(keys, '_stream_role', side_effect=lambda x,d,w:roles.get(w)))
        self.enterContext(patch.object(keys, '_client_pid', side_effect=lambda d,w:owners.get(w)))
        self.enterContext(patch.object(keys, '_properties', side_effect=lambda x,d,w,k,t:props.get(k)))
        def check(close):
            return keys._orphan_popup(x, xt, None, 12, 42, close)
        self.assertTrue(check(False))
        for target, change in [(roles,{12:b'bubble'}), (roles,{12:b'browser'}),
                (owners,{9:42}), (owners,{12:None}), (owners,{12:43}), (props,{b'_NET_WM_PID':(43,)}),
                (props,{b'_NET_WM_STATE':(73,)}), (props,{b'_NET_WM_STATE':(74,)}),
                (props,{b'_NET_CLIENT_LIST':(9,)}), (props,{b'WM_PROTOCOLS':(70,)})]:
            with patch.dict(target, change):
                self.assertFalse(check(True))
        x.XSendEvent.assert_not_called()
        self.assertTrue(check(True))
        self.assertEqual(x.XSendEvent.call_args.args[1].value, 12)
        xt.XTestFakeKeyEvent.assert_not_called()

    def test_stream_close_only_current_popup_with_surviving_same_browser(self):
        x, xt = Mock(), Mock()
        x.XDefaultRootWindow.return_value = 1
        x.XInternAtom.side_effect = lambda d,k,f: {b"WM_DELETE_WINDOW":71, b"WM_PROTOCOLS":72}[k]
        props = {b"_NET_CLIENT_LIST":(9,12), b"WM_PROTOCOLS":(70,71)}
        roles = {9:b"browser", 12:b"pop-up"}
        owners = {9:42, 12:42}
        active = self.enterContext(patch.object(keys, "_active", return_value=True))
        self.enterContext(patch.object(keys, "_stream_role", side_effect=lambda x,d,w:roles.get(w)))
        self.enterContext(patch.object(keys, "_client_pid", side_effect=lambda d,w:owners.get(w)))
        self.enterContext(patch.object(keys, "_properties", side_effect=lambda x,d,w,k,t:props.get(k)))
        def close():
            return keys._close_popup(x, xt, None, 12)
        active.return_value = False
        self.assertFalse(close())
        active.assert_called_once_with(x, None, 12, stream=True)
        active.return_value = True
        for target, change in [(roles,{12:b"bubble"}), (roles,{12:b"browser"}), (roles,{9:b"pop-up"}),
                (owners,{9:13}), (owners,{12:None}), (props,{b"_NET_CLIENT_LIST":(12,)}),
                (props,{b"_NET_CLIENT_LIST":None}), (props,{b"WM_PROTOCOLS":(70,)})]:
            with patch.dict(target, change):
                self.assertFalse(close())
        x.XSendEvent.assert_not_called()
        self.assertTrue(close())
        _, target, propagate, mask, data = x.XSendEvent.call_args.args
        msg = keys._ClientMessage.from_buffer(data._obj)
        self.assertEqual((target.value,propagate,mask,msg.type,msg.window,msg.format,msg.message_type),
                         (12,0,0,33,12,32,72))
        self.assertEqual(list(msg.data),[71,0,0,0,0])
        xt.XTestFakeKeyEvent.assert_not_called()
        x.XSendEvent.reset_mock()
        x.XGrabKeyboard.return_value = 0
        x.XStringToKeysym.return_value = 65307
        x.XKeysymToKeycode.return_value = 9
        for role in (b"browser", b"popup", b"pop-up", None):
            roles[12] = role
            self.assertFalse(keys._close_popup(x, xt, None, 12, True))
        xt.XTestFakeKeyEvent.assert_not_called()
        roles[12] = b"bubble"
        self.assertTrue(keys._close_popup(x, xt, None, 12, True))
        x.XStringToKeysym.assert_called_once_with(b"Escape")
        self.assertEqual([call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list], [(9,1), (9,0)])
        x.XSendEvent.assert_not_called()

    def test_chiaki_dialog_requires_exact_launch_and_rechecks_ownership(self):
        from unittest.mock import mock_open
        x, xt = Mock(), Mock()
        pid, xid, parent = 92, 12, 14
        name = c.create_string_buffer(b"Chiaki")
        x.XGetClassHint.side_effect = lambda d,w,h: h.__setitem__(1, c.addressof(name)) or True
        x.XGetInputFocus.side_effect = lambda d,f,r: setattr(f._obj, "value", xid)
        x.XkbGetState.return_value = 0
        x.XInternAtom.side_effect = lambda d,k,f: {b"_NET_WM_WINDOW_TYPE_DIALOG":1,
                b"_NET_WM_WINDOW_TYPE_NORMAL":2, b"_NET_WM_STATE_FULLSCREEN":3, b"_NET_WM_STATE_HIDDEN":4}[k]
        props = {b"_NET_WM_PID":(pid,), b"_NET_ACTIVE_WINDOW":(xid,),
                 b"_NET_WM_WINDOW_TYPE":(1,2), b"WM_TRANSIENT_FOR":(parent,)}
        self.addCleanup(keys.bind_pairing, None)
        owner = Mock(st_uid=os.geteuid(), st_ino=90)
        self.enterContext(patch.object(Path, "stat", return_value=owner))
        image = self.enterContext(patch.object(Path, "samefile", return_value=True))
        client = self.enterContext(patch.object(keys, "_client_pid", return_value=pid))
        self.enterContext(patch.object(keys, "_properties", side_effect=lambda x,d,w,k,t: props.get(k,())))
        x.XOpenDisplay.return_value = 41
        x.XGrabKeyboard.return_value = 0
        x.XStringToKeysym.return_value = 65293
        x.XKeysymToKeycode.return_value = 36
        self.enterContext(patch.object(keys.c, "CDLL", side_effect=lambda lib: x if lib == "libX11.so.6" else xt))
        cmd = b"\0".join((b"/usr/bin/chiaki", b"--fullscreen", b"stream", b"PS5 Living", b"192.168.1.23", b""))
        def verify(raw):
            with patch.object(Path, "open", mock_open(read_data=raw)):
                return keys.chiaki_target(xid, b"Chiaki", pid)
        proof = verify(cmd)
        self.assertEqual(proof, keys.ChiakiDialog(xid, b"Chiaki", pid, 90))
        for bad in (cmd[:-1], cmd + b"-x\0", cmd + b"\0"*128, cmd.replace(b"stream", b"list"),
                    cmd.replace(b"--fullscreen", b"-f"), cmd.replace(b"/usr/bin/", b""),
                    cmd.replace(b"PS5", b"--option"), cmd.replace(b"PS5", b"x"*32),
                    cmd.replace(b"192.168.1.23", b"8.8.8.8"), cmd.replace(b"192.168.1.23", b"localhost")):
            with self.subTest(raw=bad):
                self.assertFalse(verify(bad))
        keys.bind_pairing(proof)
        self.assertTrue(keys.send(xid, "Return"))
        x.XUngrabKeyboard.assert_called_once()
        xt.XTestFakeKeyEvent.reset_mock()
        x.XGrabKeyboard.return_value = 1
        self.assertFalse(keys.send(xid, "Return"))
        x.XGrabKeyboard.return_value = 0
        for key, value in ((b"_NET_WM_PID",(pid+1,)), (b"_NET_ACTIVE_WINDOW",(parent,)),
                (b"_NET_WM_WINDOW_TYPE",(2,)), (b"_NET_WM_WINDOW_TYPE",()), (b"_NET_WM_STATE",(3,)),
                (b"_NET_WM_STATE",(4,)), (b"WM_TRANSIENT_FOR",(xid,)), (b"WM_TRANSIENT_FOR",())):
            with patch.dict(props, {key:value}):
                self.assertFalse(keys.send(xid, "Return"))
                self.assertFalse(keys.pointer(xid, click=True))
        for invalid in (xid, parent):
            client.side_effect = lambda d,w: pid+1 if w == invalid else pid
            self.assertFalse(keys.send(xid, "4"))
        client.side_effect = None
        owner.st_ino += 1
        self.assertFalse(keys.send(xid, "Return"))
        owner.st_ino -= 1
        image.return_value = False
        self.assertFalse(keys.send(xid, "Return"))
        xt.XTestFakeKeyEvent.assert_not_called()
        xt.XTestFakeButtonEvent.assert_not_called()

    def test_steam_owner_uses_xres_and_the_exact_guest_pid(self):
        helper = Mock()
        helper.XGetXCBConnection.return_value = 41
        res, release = Mock(), Mock()
        with patch.object(keys, "_res_api", return_value=(helper, res, release)):
            reply = [1, 4, 1, 0, 0, 0, 0, 0, 123, 2, 4, 402]
            res.xcb_res_query_client_ids_reply.return_value = reply
            self.assertEqual(keys._client_pid(None, 123), 402)
            self.assertEqual(list(res.xcb_res_query_client_ids.call_args.args[2]), [123, 2])
            release.assert_called_once_with(reply)
            for index, value in ((1, 2), (2, 0), (2, 2), (9, 1), (10, 0), (11, 0), (11, 2**32-1)):
                invalid = reply.copy()
                invalid[index] = value
                res.xcb_res_query_client_ids_reply.return_value = invalid
                self.assertIsNone(keys._client_pid(None, 123))
            res.xcb_res_query_client_ids_reply.return_value = None
            self.assertIsNone(keys._client_pid(None, 123))

    def test_steam_process_only_from_installed_client(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(os, "uname") as platform:
            home = Path(tmp).resolve()
            self.enterContext(patch.object(Path, "home", return_value=home))
            proc = home / "proc"
            owner = proc / "402"
            owner.mkdir(parents=True)
            (owner / "status").write_bytes(b"Name:\tsteamwebhelper\nNSpid:\t402\t47\t8\n")
            for arch, relative, accepted in (
                    ("aarch64", ".local/share/Steam/steamrtarm64/steam", True),
                    ("aarch64", ".local/share/Steam/steamrtarm64/steamwebhelper", True),
                    ("x86_64", ".var/app/com.valvesoftware.Steam/.local/share/Steam/ubuntu12_32/steam", True),
                    ("x86_64", ".var/app/com.valvesoftware.Steam/data/Steam/ubuntu12_64/steamwebhelper", True),
                    ("x86_64", ".var/app/com.valvesoftware.Steam/data/Steam/steamapps/common/steam", False),
                    ("aarch64", ".local/share/Steam/steamapps/common/steamwebhelper", False),
                    ("aarch64", ".local/share/Steam/steamrtarm64/steam_monitor", False)):
                platform.return_value.machine = arch
                path = home / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch(mode=0o755)
                (owner / "exe").symlink_to(path)
                for reported in (8, 402, 47, 98):
                    proof = keys._steam_process(402, reported, proc=proc)
                    self.assertEqual(bool(proof), accepted and reported in (8,402))
                (owner / "exe").unlink()

    def test_steam_rechecks_window_and_process_on_every_delivery(self):
        x = Mock()
        pid = os.getpid()
        path = Path("/proc") / str(pid)
        image = (path / "exe").stat()
        identity = path.stat().st_ino, image.st_dev, image.st_ino
        proof = keys.SteamTarget(12,pid,9,identity,b"steamwebhelper",b"steam")
        x.XDisplayWidth.return_value, x.XDisplayHeight.return_value = 1280,720
        def geometry(*argv):
            argv[5]._obj.value,argv[6]._obj.value = 600,400
            return True
        x.XGetGeometry.side_effect = geometry
        atoms = {b"_NET_WM_WINDOW_TYPE_DIALOG":1, b"_NET_WM_WINDOW_TYPE_NORMAL":2,
                 b"_NET_WM_STATE_FULLSCREEN":3, b"_NET_WM_STATE_HIDDEN":4}
        x.XInternAtom.side_effect = lambda d,k,f: atoms[k]
        props = {b"_NET_WM_PID":(9,), b"_NET_WM_WINDOW_TYPE":(1,)}
        with patch.object(keys,"_client_pid",return_value=pid) as client, \
             patch.object(keys,"_properties",side_effect=lambda x,d,w,k,t: props.get(k,())):
            self.assertTrue(keys._steam_window(x,None,proof))
            with patch.dict(props, {b"STEAM_GAME":(769,)}):
                self.assertTrue(keys._steam_window(x,None,proof))  # Explicit client dialog.
            props[b"_NET_WM_WINDOW_TYPE"] = (2,)
            self.assertTrue(keys._steam_window(x,None,proof))
            with patch.dict(props, {b"STEAM_GAME":(769,), b"WM_TRANSIENT_FOR":(81,)}):
                self.assertTrue(keys._steam_window(x,None,proof))
                client.side_effect = lambda display, window: pid if window == 12 else pid+1
                self.assertFalse(keys._steam_window(x,None,proof))
                client.side_effect = None
            for key, value in ((b"_NET_WM_PID",(10,)),(b"_NET_WM_STATE",(3,)),
                    (b"_NET_WM_STATE",(4,)), (b"_NET_WM_STATE",None),
                    (b"_NET_WM_WINDOW_TYPE",(3,)),(b"STEAM_GAME",(730,)),(b"STEAM_GAME",(769,)),
                    (b"STEAM_BIGPICTURE",(1,)), (b"STEAM_OVERLAY",(1,)),
                    (b"STEAM_STREAMING_CLIENT",(1,)),(b"STEAM_STREAMING_CLIENT_VIDEO",(1,))):
                with patch.dict(props, {key:value}):
                    self.assertFalse(keys._steam_window(x,None,proof))
            self.assertFalse(keys._steam_window(x,None,proof._replace(process=(1,2,3))))
            x.XDisplayWidth.return_value = 600
            self.assertFalse(keys._steam_window(x,None,proof))
            x.XDisplayWidth.return_value = 1280
            client.return_value = pid + 1
            self.assertFalse(keys._steam_window(x,None,proof))

    def test_whitelist_before_display(self):
        with patch.object(keys.c, "CDLL") as library:
            for xid in (None, True, 0, 1, -2, "1234", 2**32):
                self.assertFalse(keys.send(xid, "a"))
                self.assertFalse(keys.pointer(xid, click=True))
            for key in ("", "aa", "\n", "\t", "\0", "\x7f", "\udfff", "Ctrl+v", "Alt+F4",
                        "Super+z", "F11", "ctrl+w", "Ctrl+Return", b"a", [], None):
                self.assertFalse(keys.send(12, key))
            for args in ({}, {"dx": 0.1}, {"dy": True}, {"click": 1}, {"wheel": 9},
                         {"wheel": -9}, {"wheel": True}, {"wheel": -1, "click": True}):
                self.assertFalse(keys.pointer(12, **args))
            library.assert_not_called()

    def test_unavailable_x11(self):
        with patch.object(keys.c, "CDLL", side_effect=OSError):
            self.assertFalse(keys.send(123, "a"))
            self.assertFalse(keys.pointer(123, 1))
        with patch.dict(os.environ, {"DISPLAY": ""}):
            self.assertFalse(keys.send(123, "Return"))

    def test_lost_focus_never_delivers(self):
        x, xt = Mock(), Mock()
        x.XGetInputFocus.side_effect = lambda d, focus, revert: setattr(focus._obj, "value", 999)
        self.assertFalse(keys._deliver(x, xt, None, 123, "a"))
        xt.XTestFakeKeyEvent.assert_not_called()
        x.XUngrabServer.assert_called_once()

    def test_mouse_lost_focus_or_grab(self):
        x, xt = Mock(), Mock()
        with patch.object(keys, "_active", return_value=False):
            self.assertFalse(keys._point(x, xt, None, 123, 1, 0, 0, True))
        xt.XTestFakeMotionEvent.assert_not_called()
        x.XGrabPointer.return_value = 1
        with patch.object(keys, "_active", return_value=True), \
                patch.object(keys, "_destination", return_value=(99, 0, 150, 200)):
            self.assertFalse(keys._point(x, xt, None, 123, 0, 0, 1, False))
        xt.XTestFakeButtonEvent.assert_not_called()
        x.XUngrabPointer.assert_not_called()
        self.assertEqual(x.XUngrabServer.call_count, 2)

    def test_recheck_wheel_after_each_detent(self):
        x, xt = Mock(), Mock()
        x.XGrabPointer.return_value = 0
        with patch.object(keys, "_active", return_value=True), \
                patch.object(keys, "_destination", return_value=(99, 0, 150, 200)), \
                patch.object(keys, "_under_pointer", side_effect=[True, False]):
            self.assertFalse(keys._point(x, xt, None, 123, 0, 0, -2, False))
        self.assertEqual([call.args[1:3] for call in xt.XTestFakeButtonEvent.call_args_list],
                         [(4, 1), (4, 0)])
        x.XUngrabPointer.assert_called_once()
        x.XUngrabServer.assert_called_once()

    def test_frame_path_rejects_occlusion_and_moving_mouse(self):
        frame = (99, 110, 150, 200, 150, 200)
        client = (99, 123, 150, 200, 0, 0)
        for last in (None, (99, 123, 151, 200, 1, 0), (99, 0, 150, 200, 0, 0), client):
            with patch.object(keys, "_query", side_effect=[frame, last]):
                self.assertEqual(keys._under_pointer(None, None, 99, 123, 150, 200), last == client)
        with patch.object(keys, "_query", return_value=frame) as query:
            self.assertFalse(keys._under_pointer(None, None, 99, 123, 150, 200))
            self.assertEqual(query.call_count, 8)

    def test_focus_change_after_mapping_restores_key(self):
        x, xt = Mock(), Mock()
        x.XKeysymToKeycode.return_value = 0
        with patch.object(keys, "_active", side_effect=[True, False]), \
             patch.object(keys, "_spare", return_value=248), patch.object(time, "sleep"):
            self.assertFalse(keys._deliver(x, xt, None, 123, "Ä"))
        xt.XTestFakeKeyEvent.assert_not_called()
        first, last = x.XChangeKeyboardMapping.call_args_list
        self.assertEqual(list(first.args[3]), [ord("Ä")] * 2)
        self.assertEqual(last.args[3]._obj.value, 0)
        self.assertEqual(x.XGrabServer.call_count, x.XUngrabServer.call_count)

    def test_release_modifier_on_failure(self):
        xt = Mock()
        xt.XTestFakeKeyEvent.side_effect = [1, 0, 1]
        self.assertFalse(keys._press(xt, None, [37, 25]))
        self.assertEqual([call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list],
                         [(37, 1), (25, 1), (37, 0)])

    def german_keys(self):
        x, xt = Mock(), Mock()
        # Codes from the German pc105 layout, including native XK_EuroSign.
        mapped = {(92, 0): 0xfe03, (50, 0): 0xffe1, (24, 2): ord("@"), (26, 2): 0x20ac,
                  (17, 2): ord("["), (20, 2): ord("\\"), (12, 3): ord("£"), (39, 3): 0x1001e9e}
        choices = {symbol: code for (code, level), symbol in mapped.items()}

        def limits(display, low, high):
            low._obj.value, high._obj.value = 8, 110

        def translate(display, code, mods, used, result):
            result._obj.value = mapped.get((code, {128: 2, 129: 3}[mods]), 0)
            return bool(result._obj.value)

        x.XDisplayKeycodes.side_effect = limits
        x.XStringToKeysym.side_effect = {b"Shift_L": 0xffe1}.__getitem__
        x.XKeysymToKeycode.side_effect = lambda d, symbol: choices.get(symbol.value, 0)
        x.XkbKeycodeToKeysym.side_effect = lambda d, code, group, level: mapped.get((code, level), 0)
        x.XkbKeysymToModifiers.return_value = 128
        x.XkbLookupKeySym.side_effect = translate
        self.enterContext(patch.object(keys, "_active", return_value=True))
        return x, xt, choices, mapped

    def test_native_german_altgr_and_shift_altgr(self):
        x, xt, choices, mapped = self.german_keys()
        with patch.object(keys, "_spare", side_effect=AssertionError("unexpected remap")):
            for char, codes in (("@", [92, 24]), ("€", [92, 26]), ("[", [92, 17]),
                                ("\\", [92, 20]), ("£", [92, 50, 12]), ("ẞ", [92, 50, 39])):
                with self.subTest(char=char):
                    xt.reset_mock()
                    self.assertTrue(keys._deliver(x, xt, None, 123, char))
                    self.assertEqual([call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list],
                                     [(k, 1) for k in codes] + [(k, 0) for k in reversed(codes)])
        x.XChangeKeyboardMapping.assert_not_called()

    def test_altgr_duplicate_keycodes_and_unicode_euro(self):
        x, xt, choices, mapped = self.german_keys()
        # Xlib's first choice may belong to another group or require a modifier.
        choices[ord("@")] = 110
        choices[0xfe03] = 108
        mapped[108, 0], mapped[108, 1] = 0xffea, 0xfe03
        self.assertTrue(keys._deliver(x, xt, None, 123, "@"))
        self.assertEqual([c.args[1] for c in xt.XTestFakeKeyEvent.call_args_list if c.args[2]], [92, 24])
        xt.reset_mock()
        del choices[0x20ac]
        choices[0x10020ac], mapped[26, 2] = 26, 0x10020ac
        self.assertTrue(keys._deliver(x, xt, None, 123, "€"))
        self.assertEqual([c.args[1] for c in xt.XTestFakeKeyEvent.call_args_list if c.args[2]], [92, 26])
        x.XChangeKeyboardMapping.assert_not_called()

    def test_altgr_must_be_unshifted_unambiguous_and_verified(self):
        x, xt, choices, mapped = self.german_keys()
        for mask, sym, translated in ((0, 0xfe03, True), (136, 0xfe03, True),
                                      (128, 0xffea, True), (128, 0xfe03, False)):
            with self.subTest(mask=mask, sym=sym, translated=translated):
                mapped[92, 0] = sym
                x.XkbKeysymToModifiers.return_value = mask
                if not translated:
                    x.XkbLookupKeySym.side_effect = lambda *args: False
                with patch.object(keys, "_spare", return_value=0):
                    self.assertFalse(keys._deliver(x, xt, None, 123, "@"))
        xt.XTestFakeKeyEvent.assert_not_called()

    def test_failed_level3_key_releases_both_modifiers_without_retry(self):
        x, xt, _, _ = self.german_keys()
        xt.XTestFakeKeyEvent.side_effect = [1, 1, 0, 1, 1]
        self.assertFalse(keys._deliver(x, xt, None, 123, "£"))
        self.assertEqual([call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list],
                         [(92, 1), (50, 1), (12, 1), (50, 0), (92, 0)])
        x.XChangeKeyboardMapping.assert_not_called()

    def test_commands_use_real_modifiers(self):
        x, xt = Mock(), Mock()
        table = {name: index for index, name in enumerate(
            ("Shift_L", "Control_L", "Alt_L", "Tab", "Left", "Right", "Up", "Down", "Return",
             "BackSpace", "Escape", "Page_Up", "Page_Down", "r", "minus", "0"), 8)}
        x.XStringToKeysym.side_effect = lambda key: table[key.decode("ascii")]
        x.XKeysymToKeycode.side_effect = lambda d, s: s.value
        x.XkbKeycodeToKeysym.side_effect = lambda d, key, group, level: ord("+" if level else "=")
        with patch.object(keys, "_active", return_value=True):
            for command in keys._COMMANDS:
                xt.reset_mock()
                self.assertTrue(keys._deliver(x, xt, None, 123, command))
                expected = [{"Alt": 10, "Shift": 8, "Ctrl": 9, **table}[k]
                            for k in command.split("+") if k != "plus"]
                if command == "Ctrl+plus":
                    expected.extend((8, ord("+")))
                events = [call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list]
                self.assertEqual(events, [(k, 1) for k in expected] + [(k, 0) for k in reversed(expected)])


@unittest.skipUnless(os.environ.get("ZOCKO_TEST_XVFB") == "1", "requires isolated Xvfb and Openbox")
class DisplayTest(unittest.TestCase):
    def test_only_the_stream_popup_receives_delete_window(self):
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, GdkX11

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(.002)

        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)
        closed = []
        def create(role):
            window = Gtk.Window()
            self.addCleanup(window.destroy)
            window.set_wmclass("fixture", "ZockoStream")
            window.set_role(role)
            window.set_default_size(360, 240)
            window.connect("delete-event", lambda *_: closed.append(role) or True)
            window.show_all()
            window.present()
            pump(.25)
            xid = GdkX11.X11Window.get_xid(window.get_window())
            self.focus_browser(x, display, xid, pump)
            return xid

        main = create("browser")
        self.assertFalse(keys.close_stream_popup(main))
        popup = create("pop-up")
        self.assertFalse(keys.close_stream_popup(main))
        if not keys._client_pid(display, popup):
            # TCP-only Xvfb cannot provide local process IDs. Confirm the
            # refusal, then substitute only the same-process proof.
            self.assertFalse(keys.close_stream_popup(popup))
            self.enterContext(patch.object(keys, "_client_pid", return_value=os.getpid()))
        self.assertTrue(keys.close_stream_popup(popup))
        pump(.2)
        self.assertEqual(closed, ["pop-up"])

    def test_steam_client_xres(self):
        """Real XRes and XTest on an isolated GTK window. No Steam account."""
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, GdkX11

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(.002)

        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_wmclass("steamwebhelper", "steam")
        window.set_default_size(360, 240)
        window.show_all()
        window.present()
        pump(.3)
        xid = GdkX11.X11Window.get_xid(window.get_window())
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)
        self.addCleanup(keys.bind_pairing, None)
        self.assertEqual(keys._client_pid(display, xid), os.getpid())
        self.assertFalse(keys.steam_target(xid, b"steamwebhelper", b"steam"))  # Python, not Steam.
        proc = Path("/proc/self")
        image = (proc / "exe").stat()
        # Substitute only the binary allowlist. Keep focus, class, host PID,
        # executable and process lifetime checks on the real GTK client.
        identity = proc.stat().st_ino, image.st_dev, image.st_ino
        x.XSetInputFocus(display, c.c_ulong(xid), 2, 0)
        x.XSync(display, 0)
        with patch.object(keys, "_steam_process", return_value=identity):
            proof = keys.steam_target(xid, b"steamwebhelper", b"steam")
        self.assertTrue(proof)
        self.assertEqual(proof.pid, os.getpid())
        keys.bind_pairing(proof)
        self.assertTrue(keys.send(xid, "Tab"))
        # A previously allowed XID can be repurposed without a focus change.
        atom = x.XInternAtom(display, b"STEAM_BIGPICTURE", 0)
        x.XChangeProperty(display, c.c_ulong(xid), c.c_ulong(atom), 6, 32, 0, c.byref(c.c_ulong(1)), 1)
        x.XSync(display, 0)
        self.assertFalse(keys.send(xid, "Return"))
        self.assertFalse(keys.pointer(xid, click=True))

    def focus_browser(self, x, display, xid, pump):
        # Wait for both Openbox and the focused X11 client to agree. Do not
        # retry any input event, only the synthetic browser focus setup.
        deadline = time.monotonic() + 3
        while not keys._active(x, display, xid):
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for the browser's X11 input focus")
            x.XSetInputFocus(display, c.c_ulong(xid), 2, 0)
            x.XSync(display, 0)
            pump(0.01)

    def test_pointer_and_overlay(self):
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, Gdk, GdkX11

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(0.002)

        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_wmclass("fixture", "ZockoStream")
        window.set_default_size(360, 240)
        area = Gtk.DrawingArea()
        events = []
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.SCROLL_MASK)
        area.connect("button-press-event", lambda w, e: events.append(("down", e.button)))
        area.connect("button-release-event", lambda w, e: events.append(("up", e.button)))
        area.connect("scroll-event", lambda w, e: events.append(("wheel", e.direction)))
        window.add(area)
        window.show_all()
        window.present()
        pump(0.3)
        xid = GdkX11.X11Window.get_xid(window.get_window())
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)
        self.focus_browser(x, display, xid, pump)
        # Browser identity alone cannot override a pending native binding.
        self.addCleanup(keys.bind_pairing, None)
        keys.bind_pairing((xid, b"ZockoStream", os.getpid() + 1))
        self.assertFalse(keys.send(xid, "Tab"))
        keys.bind_pairing((xid, b"Chiaki", os.getpid()))
        self.assertFalse(keys.pointer(xid, click=True))
        keys.bind_pairing((xid, b"ZockoStream", os.getpid()))
        self.assertTrue(keys._active(x, display, xid))
        keys.bind_pairing(None)
        self.assertFalse(keys.pointer(xid + 1, click=True))
        self.assertTrue(keys.pointer(xid, -10000, 10000))
        self.assertEqual(keys._query(x, display, xid)[4:], (0, window.get_size()[1] - 1))
        self.assertTrue(keys.pointer(xid, 100, -100))
        hit = keys._query(x, display, xid)
        self.assertEqual(hit[4:], (100, window.get_size()[1] - 101))
        self.assertTrue(keys.pointer(xid, click=True))
        pump(0.1)
        # Openbox's click-to-focus reactivates GTK's hidden child. Chromium
        # keeps its X input focus on the top-level client.
        self.focus_browser(x, display, xid, pump)
        self.assertTrue(keys.pointer(xid, wheel=1))
        pump(0.1)
        self.assertTrue(keys.pointer(xid, wheel=-1))
        pump(0.1)
        self.assertEqual(events, [("down", 1), ("up", 1), ("wheel", Gdk.ScrollDirection.DOWN),
                                  ("wheel", Gdk.ScrollDirection.UP)])
        popup = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.addCleanup(popup.destroy)
        popup.set_accept_focus(False)
        popup.move(hit[2] - 20, hit[3] - 20)
        popup.set_default_size(40, 40)
        popup.show()
        pump(0.1)
        self.assertTrue(keys._active(x, display, xid))
        self.assertFalse(keys.pointer(xid, click=True))
        self.assertFalse(keys.pointer(xid, wheel=1))
        pump(0.1)
        self.assertEqual(len(events), 4)

    def test_synthetic_browser(self):
        from concurrent.futures import ThreadPoolExecutor
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, GdkX11

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(0.002)

        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_wmclass("fixture", "ZockoBrowser")
        entry = Gtk.Entry()
        window.add(entry)
        window.show_all()
        window.present()
        entry.grab_focus()
        pump(0.3)
        xid = GdkX11.X11Window.get_xid(window.get_window())
        # Match Chromium's top-level keyboard focus rather than GTK's hidden child.
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)
        self.focus_browser(x, display, xid, pump)
        # Process X mapping events on the GTK thread while the sender is active.
        with ThreadPoolExecutor(max_workers=1) as worker:
            def deliver(key):
                result = worker.submit(keys.send, xid, key)
                while not result.done():
                    pump(0.01)
                self.assertTrue(result.result())
                # Wait for GTK to consume the X events even on a busy VM.
                # A wrong character must still fail the assertion below.
                deadline = time.monotonic() + 1
                while bool(entry.get_text()) == (key == "BackSpace") and time.monotonic() < deadline:
                    pump(0.01)
            self.assertFalse(keys.send(xid + 1, "x"))
            for key in "Az @!+&?öüäÄÜÖß€£日🎲":
                entry.set_text("")
                deliver(key)
                self.assertEqual(entry.get_text(), key)
            deliver("BackSpace")
            self.assertFalse(entry.get_text())
            window.hide()
            pump(0.1)
            other = Gtk.Window()
            self.addCleanup(other.destroy)
            other.set_wmclass("fixture", "ZockoConsole")
            other.show_all()
            other.present()
            pump(0.2)
            other_xid = GdkX11.X11Window.get_xid(other.get_window())
            x.XSetInputFocus(display, c.c_ulong(other_xid), 2, 0)
            x.XSync(display, 0)
            self.assertFalse(keys.send(xid, "x"))
            self.assertFalse(keys.send(other_xid, "x"))
            self.assertFalse(keys.pointer(other_xid, click=True))


if __name__ == "__main__":
    unittest.main()
