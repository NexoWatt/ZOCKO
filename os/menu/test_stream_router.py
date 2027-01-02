"""Cloud launch and resume paths with no provider credentials or real network."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

import stream_router as router


APPS={row["id"]:row for row in json.loads((Path(__file__).resolve().parents[2]/"linux/catalog.json").read_text())["apps"]}


def build(key):
    row=APPS[key]
    scope=key if row["kind"]=="Cloud" else "xbox"
    return ["/usr/bin/chromium","--user-data-dir=/home/zocko/.local/share/zocko-"+scope,
            "--class=ZockoStream","--start-fullscreen","--load-extension=/usr/share/zocko/web-keyboard","--",row["url"]]


def x11_window(key):
    args = build(key)
    return [*args[:2], "--profile-directory=Default", "--no-first-run", "--no-default-browser-check",
            *args[2:4], "--kiosk", "--force-device-scale-factor=1",
            "--load-extension=/usr/share/zocko/download-keeper,/usr/share/zocko/web-keyboard",
            "--ozone-platform=x11", "--force-dark-mode", "--disable-features=Translate", *args[-2:]]


class RouterTests(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(TemporaryDirectory()))
        self.store=root/"stream-recent.json"
        self.enterContext(patch.object(router.stream_library,"STORE",self.store))
        self.enterContext(patch.object(router,"STARTED",{}))
        self.bridge=self.enterContext(patch.object(router.stream_bridge,"contact",return_value={}))
        self.resume=self.enterContext(patch.object(router.stream_session,"resume",return_value=False))

    def test_news_uses_only_validated_snapshot_ids(self):
        for provider, url in (("xbox", "https://play.xbox.com/de-de/products/9NZQPT0MWTD0/asphalt-legends"),
                              ("luna", "https://luna.amazon.de/game/007-first-light/B0HV5P4F86")):
            item = router.stream_bridge.title(provider, url)
            self.assertIsNotNone(item)
            token = "new-" + item["id"]
            with patch("cloud_titles.lookup", return_value=item) as lookup:
                self.assertEqual(router.prepare("direct:" + token, build)[-1], url)
                lookup.assert_called_once_with(item["id"])
                for bad in (None, dict(item, url="https://invalid.example/"), dict(item, url=url+"2")):
                    lookup.return_value = bad
                    self.assertRaises(ValueError, router.prepare, token, build)
                self.assertRaises(ValueError, router.prepare, "new-abc", build)

    def test_luna_first_then_return_without_loading_provider_again(self):
        argv=router.prepare("luna",build)
        self.assertIn(router.EXTENSION,argv[-3])
        self.assertEqual(argv[-1],"https://luna.amazon.de/")
        self.assertRaises(ValueError,router.prepare,"luna",build)
        self.resume.return_value=True
        self.assertIsNone(router.prepare("luna",build))
        self.resume.reset_mock()
        self.bridge.return_value={"ok":True}
        for _ in range(20):
            self.assertIsNone(router.prepare("luna",build))
            self.bridge.assert_called_with("luna",{"open":""})
        self.resume.assert_not_called()

    def test_stream_modes_are_optional_exclusive_and_keep_the_same_session_key(self):
        import game_sessions
        with patch.object(router.stream_session,"PROFILES",Path("/home/zocko/.local/share")):
            for mode in ("", "direct:", "buffer:"):
                for token,provider in (("luna","luna"), (next(iter(router.LUNA)),"luna"),
                                       (next(iter(router.XBOX)),"xbox"), ("luna-compat","luna-compat"),
                                       ("geforcenow","geforcenow")):
                    with self.subTest(mode=mode,token=token):
                        router.STARTED.clear()
                        argv=router.prepare(mode+token,build)
                        self.assertEqual(game_sessions.stream_key(argv),"screen:"+provider)
                        for key,path in router.MODES.items():
                            self.assertEqual(path in " ".join(argv),mode==key+":" and token!="luna-compat")
                        if token=="luna-compat":
                            self.assertIn("--disable-extensions",argv)
                        self.assertTrue(argv[-1].startswith("https://"))
                        router.closed("screen:"+provider)
                        self.assertFalse(router.STARTED)

    def video_device(self):
        env = self.enterContext(patch.dict(router.os.environ, {}, clear=True))
        self.enterContext(patch.object(router.stream_session, "PROFILES", Path("/home/zocko/.local/share")))
        self.enterContext(patch.object(router.stream_session, "_running", return_value=False))
        uname = self.enterContext(patch.object(router.os, "uname"))
        uname.return_value.machine = "aarch64"
        pi = self.enterContext(patch.object(router.boost, "pi5", return_value=True))
        model = self.enterContext(patch.object(router.hardware, "_model", return_value="ZOCKO PC"))
        self.compact = self.enterContext(patch.object(router.hardware, "intel_compact", return_value=False))
        self.adapter = self.enterContext(patch.object(router.hardware, "compact_adapter", return_value=(None, None)))
        return env, uname, pi, model

    def test_pi_luna_video_only_on_fresh_regular_luna_launches(self):
        window = x11_window
        env, uname, pi, _ = self.video_device()
        card, url = next(iter(router.LUNA.items()))
        recent = router.stream_bridge.title("luna", "https://luna.amazon.com/game/test")
        self.enterContext(patch.object(router.stream_bridge, "inventory", return_value=[recent]))
        for token, address in (("luna", APPS["luna"]["url"]), (card, url), ("recent-"+recent["id"], recent["url"])):
            for mode in ("default", "direct", "buffer"):
                with self.subTest(token=token, mode=mode):
                    router.STARTED.clear()
                    args = router.prepare(token if mode=="default" else mode+":"+token, window)
                    self.assertEqual(args[-2:], ["--", address])
                    loads = [s.split("=", 1)[1] for s in args if s.startswith("--load-extension=")]
                    self.assertEqual(len(loads), 1)
                    self.assertEqual(loads[0].split(","), [
                        "/usr/share/zocko/download-keeper", "/usr/share/zocko/web-keyboard", router.EXTENSION,
                        *([router.MODES[mode]] if mode!="default" else []), "/usr/share/zocko/luna-video"])
                    with patch.object(router.stream_session, "_arguments", return_value=args):
                        self.assertEqual(router.launch_mode(55, "screen:luna"), mode)
        for token in ("luna-compat", "direct:luna-compat", "xbox", "trial:xbox", "buffer:geforcenow"):
            router.STARTED.clear()
            self.assertNotIn(router.LUNA_VIDEO, " ".join(router.prepare(token, window)))
        self.resume.return_value = True
        self.assertIsNone(router.prepare("direct:luna", window))
        self.assertNotIn(router.LUNA_VIDEO, " ".join(self.resume.call_args.args[0]))
        self.resume.return_value = False

        def skipped(args):
            router.STARTED.clear()
            self.assertNotIn(router.LUNA_VIDEO, " ".join(router.prepare("luna", lambda _: args.copy())))
        args = window("luna")
        for extra in ("--disable-extensions", "--disable-extensions-except=/tmp/custom", "--load-extension=/tmp/custom",
                      "--type=renderer", "--user-data-dir=/tmp/zocko-luna", "--class=ZockoBrowser",
                      "--ozone-platform=wayland", "--"):
            skipped([*args[:-2], extra, *args[-2:]])
        skipped([s for s in args if not s.startswith("--load-extension=")])
        skipped(["/tmp/chromium", *args[1:]])
        skipped([args[0], "--user-data-dir=/tmp/zocko-luna", *args[2:]])
        skipped([*args[:-1], "https://luna.amazon.de.evil.test/game/test"])
        env["CHROMIUM_USER_FLAGS"] = "--disable-extensions"
        skipped(args)
        env.clear()
        pi.return_value = False
        skipped(args)
        pi.return_value = True
        uname.return_value.machine = "x86_64"
        skipped(args)

    def test_pi_deck_and_ak1_video_helpers_keep_provider_profiles_modes_and_manual_choice(self):
        import game_sessions
        _, uname, pi, model = self.video_device()
        recent = router.stream_bridge.title("xbox", next(iter(router.XBOX.values())))
        self.enterContext(patch.object(router.stream_bridge, "inventory", return_value=[recent]))
        for arch, product in (("aarch64", "Raspberry Pi 5"), ("x86_64", "Steam Deck LCD"),
                              ("x86_64", "Steam Deck OLED"), ("x86_64", "AK1")):
            uname.return_value.machine = arch
            pi.return_value = arch == "aarch64"
            self.compact.return_value = product == "AK1"
            model.return_value = "ZOCKO PC" if self.compact.return_value else product
            for name, tokens, helper in (
                ("luna", ["luna", next(iter(router.LUNA))], router.LUNA_VIDEO),
                ("xbox", ["xbox", "xbox_all", "stream_fortnite", next(iter(router.XBOX)),
                          "recent-" + recent["id"]], router.CLOUD_VIDEO),
                ("geforcenow", ["geforcenow"], router.CLOUD_VIDEO),
            ):
                for token in tokens:
                    for mode in ("", "direct:", "buffer:"):
                        with self.subTest(product=product, token=token, mode=mode):
                            router.STARTED.clear()
                            args = router.prepare(mode + token, x11_window)
                            loads = next(s for s in args if s.startswith("--load-extension=")).split(",")
                            self.assertEqual([s for s in loads if s in (router.CLOUD_VIDEO, router.LUNA_VIDEO)], [helper])
                            self.assertEqual(game_sessions.stream_key(args), "screen:" + name)
                            with patch.object(router.stream_session, "_arguments", return_value=args):
                                self.assertEqual(router.launch_mode(55, "screen:" + name), mode[:-1] or "default")
                            router.closed("screen:" + name)
                            native = router.prepare("native:" + mode + token, x11_window)
                            self.assertEqual(native, [s.removesuffix("," + helper) for s in args])

    def test_ak1_tuning_resolution_and_buffer_are_independent(self):
        _, uname, pi, _ = self.video_device()
        uname.return_value.machine = "x86_64"
        pi.return_value = False
        self.compact.return_value = True
        with patch.object(router.stream_performance, "tune", side_effect=lambda args: args) as tune:
            for name in ("luna", "xbox", "geforcenow", "xboxremote", "boosteroid", "shadow", "antstream"):
                for mode in ("", "direct:", "buffer:"):
                    for resolution in ("", "native:"):
                        with self.subTest(name=name, mode=mode, resolution=resolution):
                            launch = resolution + mode + name
                            router.STARTED.clear()
                            tune.reset_mock()
                            auto = router.prepare(launch, x11_window)
                            tune.assert_called_once_with(auto)
                            router.STARTED.clear()
                            tune.reset_mock()
                            stock = router.prepare("stock:" + launch, x11_window)
                            tune.assert_not_called()
                            self.assertEqual(auto, stock)
                            loaded = " ".join(stock)
                            self.assertEqual(router.LUNA_VIDEO in loaded, name == "luna" and not resolution)
                            self.assertEqual(router.CLOUD_VIDEO in loaded, name in ("xbox", "geforcenow") and not resolution)
            self.resume.return_value = True
            self.assertIsNone(router.prepare("stock:native:direct:luna", x11_window))
            tune.assert_not_called()
        for token in ("stock:", "stock:stock:xbox", "native:stock:luna", "stock:direct:native:luna",
                      "stock:trial:xbox", "stock:direct:trial:luna"):
            self.assertRaises(ValueError, router.prepare, token, x11_window)
        self.compact.return_value = False
        self.assertRaises(ValueError, router.prepare, "stock:xbox", x11_window)
        uname.return_value.machine = "aarch64"
        pi.return_value = self.compact.return_value = True
        self.assertRaises(ValueError, router.prepare, "stock:luna", x11_window)

    def test_compact_amd_video_and_tuning_can_be_disabled_independently(self):
        _, uname, pi, _ = self.video_device()
        uname.return_value.machine = "x86_64"
        pi.return_value = False
        self.adapter.return_value = ("amdgpu", Path("/dev/dri/renderD129"))
        with patch.object(router.stream_performance, "tune", side_effect=lambda argv: argv) as tune:
            for prefix in ("", "stock:", "native:", "stock:native:"):
                router.STARTED.clear()
                tune.reset_mock()
                argv = router.prepare(prefix + "luna", x11_window)
                self.assertEqual(router.LUNA_VIDEO in " ".join(argv), "native:" not in prefix)
                self.assertEqual(tune.called, "stock:" not in prefix)

    def test_video_defaults_never_guess_or_reload_an_active_session(self):
        _, uname, pi, model = self.video_device()
        for arch, product in (("x86_64", "ZOCKO PC"), ("x86_64", "Steam Deck"),
                              ("x86_64", "Steam Deck OLED Plus"), ("aarch64", "Steam Deck LCD"),
                              ("arm", "Steam Deck OLED")):
            uname.return_value.machine = arch
            pi.return_value = False
            model.return_value = product
            for token in ("luna", "xbox", "geforcenow"):
                router.STARTED.clear()
                args = router.prepare(token, x11_window)
                self.assertEqual(args[-1], APPS[token]["url"])
                for helper in (router.LUNA_VIDEO, router.CLOUD_VIDEO):
                    self.assertNotIn(helper, " ".join(args))
        uname.return_value.machine = "aarch64"
        pi.return_value = True
        for token in ("xboxremote", "boosteroid", "shadow", "antstream", "luna-compat"):
            router.STARTED.clear()
            args = router.prepare(token, x11_window)
            for helper in (router.LUNA_VIDEO, router.CLOUD_VIDEO):
                self.assertNotIn(helper, " ".join(args))
        self.resume.return_value = True
        with patch.object(router, "_video_extension") as helper:
            for token in ("native:luna", "direct:xbox", "buffer:geforcenow"):
                self.assertIsNone(router.prepare(token, x11_window))
            helper.assert_not_called()
        for invalid in ("native:", "native:native:luna", "direct:native:xbox", "native:trial:direct:xbox"):
            self.assertRaises(ValueError, router.prepare, invalid, x11_window)

    def test_cloud_video_requires_exact_x11_profile_and_game_url(self):
        env, _, _, _ = self.video_device()
        for token, other, urls in (
            ("xbox", "geforcenow", ("https://www.xbox.com/remoteplay", "https://www.xbox.com/de-DE/play?code=x",
                                     "https://play.xbox.com/login", "https://play.xbox.com.evil.test/")),
            ("geforcenow", "xbox", ("https://play.geforcenow.com/login", "https://play.geforcenow.com/?token=x",
                                     "https://play.geforcenow.com.evil.test/", "http://play.geforcenow.com/")),
        ):
            args = x11_window(token)
            self.assertIsNone(router._video_extension(token, [*x11_window(other)[:-1], args[-1]]))
            for url in urls:
                self.assertIsNone(router._video_extension(token, [*args[:-1], url]))
            for extra in ("--ozone-platform=wayland", "--profile-directory=Other", "--incognito", "--guest",
                          "--load-extension=/tmp/custom", "--type=renderer", "--user-data-dir=/tmp/custom"):
                self.assertIsNone(router._video_extension(token, [*args[:-2], extra, *args[-2:]]))
            env["CHROMIUM_USER_FLAGS"] = "--disable-extensions"
            self.assertIsNone(router._video_extension(token, args))
            env.clear()

    def test_one_process_playout_experiment_exclusively_for_a_fresh_pi_provider(self):
        def window(key):
            args=build(key)
            return [*args[:-2],"--ozone-platform=x11",*args[-2:]]
        env=self.enterContext(patch.dict(router.os.environ,{},clear=True))
        self.enterContext(patch.object(router.stream_session,"PROFILES",Path("/home/zocko/.local/share")))
        uname=self.enterContext(patch.object(router.os,"uname"))
        pi=self.enterContext(patch.object(router.boost,"pi5",return_value=True))
        busy=self.enterContext(patch.object(router.stream_session,"_running",return_value=False))
        uname.return_value.machine="aarch64"
        for name in ("direct:luna","buffer:luna","luna","luna-compat","direct:xbox","buffer:xbox","xbox"):
            router.STARTED.clear()
            self.assertNotIn(router.PLAYOUT_TRIAL,router.prepare(name,window))
        router.STARTED.clear()
        for bad in ("trial:luna-compat","trial:direct:xbox","trial:xbox_all","trial:geforcenow"):
            self.assertRaises(ValueError,router.prepare,bad,window)
        for provider,other in (("luna","xbox"),("xbox","luna")):
            token="trial:"+provider
            args=router.prepare(token,window)
            busy.assert_called_with(router.stream_session.PROFILES/("zocko-"+provider))
            self.assertIn(router.PLAYOUT_TRIAL,args[:-2])
            self.assertIn(router.MODES["direct"]," ".join(args))
            self.assertEqual(router.LUNA_VIDEO in " ".join(args),provider=="luna")
            self.assertEqual(router.CLOUD_VIDEO in " ".join(args),provider=="xbox")
            self.assertEqual(args[-2:],["--",APPS[provider]["url"]])
            with patch.object(router.stream_session,"_arguments",return_value=args):
                self.assertEqual(router.launch_mode(55,"screen:"+provider),"trial")
                self.assertIsNone(router.launch_mode(55,"screen:"+other))
            stripped=[arg for arg in args if not arg.startswith("--load-extension=")]
            with patch.object(router.stream_session,"_arguments",return_value=stripped):
                self.assertEqual(router.launch_mode(55,"screen:"+provider),"trial")
            router.closed("screen:"+provider)
            self.assertFalse(router.STARTED)
            native = router.prepare("native:" + token, window)
            self.assertEqual(native, [s.removesuffix("," + router.LUNA_VIDEO).removesuffix("," + router.CLOUD_VIDEO)
                                      for s in args])
            router.closed("screen:"+provider)
            busy.return_value=True
            self.assertRaisesRegex(ValueError,"Downloads",router.prepare,token,window)
            busy.return_value=False
            for bad in (build,lambda _:window(other),lambda _:["/tmp/browser",*window(provider)[1:]],
                        lambda _: [*window(provider)[:-2],"--force-fieldtrials=Other/",*window(provider)[-2:]],
                        lambda _: [*window(provider)[:-1],APPS[other]["url"]],
                        lambda _: [*window(provider)[:-1],APPS[provider]["url"]+"?trial=1"]):
                self.assertRaises(ValueError,router.prepare,token,bad)
            env["CHROMIUM_USER_FLAGS"]="user"
            self.assertRaises(ValueError,router.prepare,token,window)
            env.clear()
            pi.return_value=False
            self.assertRaises(ValueError,router.prepare,token,window)
            pi.return_value=True
            uname.return_value.machine="x86_64"
            self.assertRaises(ValueError,router.prepare,token,window)
            uname.return_value.machine="aarch64"

    def test_ordinary_start_cannot_reuse_a_background_trial(self):
        for provider in ("xbox","luna"):
            root=self.store.parent/("zocko-"+provider)
            root.mkdir()
            (root/"SingletonLock").symlink_to("host-72")
            with patch.object(router.stream_session,"PROFILES",self.store.parent), \
                 patch.object(router,"launch_mode",return_value="trial") as check:
                self.assertRaisesRegex(ValueError,provider.title()+"-Test",router.prepare,"direct:"+provider,build)
                check.assert_called_once_with(72,"screen:"+provider)
                self.assertFalse(router.STARTED)
                check.return_value="direct"
                self.assertNotIn(router.PLAYOUT_TRIAL,router.prepare("direct:"+provider,build))
                router.STARTED.clear()

    def test_german_picks_use_the_luna_sign_in_origin(self):
        self.assertTrue(router.LUNA)
        for url in router.LUNA.values():
            self.assertTrue(url.startswith(APPS["luna"]["url"] + "game/"))

    def test_compat_is_a_separate_native_profile_not_an_alias_for_last_session(self):
        import game_sessions
        with patch.object(router.stream_session,"PROFILES",Path("/home/zocko/.local/share")), \
             patch.object(router.stream_performance,"tune") as tune:
            argv=router.prepare("luna-compat",build)
            self.assertEqual(game_sessions.stream_key(argv),"screen:luna-compat")
            self.assertEqual(argv[-2:],["--","https://luna.amazon.de/"])
            self.assertIn("--disable-extensions",argv)
            self.assertIn("--class=ZockoStream",argv)
            self.assertNotIn("--kiosk",argv)
            self.assertNotIn("--force-dark-mode",argv)
            self.assertFalse(any(s.startswith(("--load-extension","--user-agent","--no-sandbox","--disable-gpu")) for s in argv))
            self.bridge.assert_not_called()
            tune.assert_not_called()
            self.assertRaises(ValueError,router.prepare,"luna-compat",build)
            router.closed("screen:luna-compat")
            self.assertEqual(router.prepare("luna-compat",build),argv)
            self.resume.return_value=True
            self.assertIsNone(router.prepare("luna-compat",build))
            self.assertRaises(ValueError,router.prepare,"luna-compat",lambda _:build("xbox"))
            self.assertRaises(ValueError,router.prepare,"luna-compat",lambda _:build("luna")[:-1]+["https://example.org/"])

    def test_explicit_title_goes_to_its_own_tab(self):
        url="https://luna.amazon.de/game/test"
        game=router.stream_bridge.title("luna",url)
        self.bridge.return_value={"ok":True}
        with patch.object(router.stream_bridge,"inventory",return_value=[game]):
            self.assertIsNone(router.prepare("recent-"+game["id"],build))
            self.bridge.assert_called_with("luna",{"open":url})
            self.assertRaises(ValueError,router.prepare,"recent-"+"d"*24,build)
        for key,row in APPS.items():
            if row["kind"]=="Stream":
                self.assertIsNotNone(router.stream_bridge.title("xbox",row["url"]),row["url"])
                self.assertIsNone(router.prepare(key,build))
                self.bridge.assert_called_with("xbox",{"open":row["url"]})

    def test_provider_separation(self):
        for key,app in APPS.items():
            if app["kind"]=="Cloud":
                argv=router.prepare(key,build)
                self.assertTrue(argv[1].endswith("zocko-"+key))
                self.assertIn("--start-fullscreen",argv)
                self.assertEqual(router.EXTENSION in argv[-3],key in ("luna","xbox"))
                self.assertEqual(argv[-1],app["url"])
        self.resume.side_effect=OSError("window")
        self.assertRaises(OSError,router.prepare,"geforcenow",build)

    def test_prepared_title_cards_start_and_reopen_in_own_profiles(self):
        for provider, cards in (("luna",router.LUNA), ("xbox",router.XBOX)):
            self.assertTrue(cards)
            for key, url in cards.items():
                with self.subTest(key=key):
                    router.STARTED.clear()
                    self.bridge.return_value={}
                    self.assertIsNotNone(router.stream_bridge.title(provider,url))
                    argv=router.prepare(key,build)
                    self.assertEqual(argv[1],"--user-data-dir=/home/zocko/.local/share/zocko-"+provider)
                    self.assertIn("--start-fullscreen",argv)
                    self.assertIn(router.EXTENSION,argv[-3])
                    self.assertEqual(argv[-2:],["--",url])
                    self.bridge.return_value={"ok":True}
                    self.resume.reset_mock()
                    self.assertIsNone(router.prepare(key,build))
                    self.bridge.assert_called_with(provider,{"open":url})
                    self.resume.assert_not_called()

    def test_recent_reopens_after_window_close_then_forgets_on_clear(self):
        for provider,cards in (("luna",router.LUNA),("xbox",router.XBOX)):
            url=next(iter(cards.values()))
            game=router.stream_bridge.title(provider,url)
            ident="recent-"+game["id"]
            game["played"]=time.time_ns()//1_000_000
            with patch.object(router.stream_bridge,"inventory",return_value=[game]):
                response=router.stream_library.request({"action":"stream-library"})
                self.assertEqual(response["played"][0]["id"],game["id"])
                self.assertNotIn(url,json.dumps(response))
            # The live bridge no longer reports this game, and no existing
            # process can be focused. Only the persisted reference remains.
            with patch.object(router.stream_bridge,"inventory",return_value=[]):
                self.bridge.return_value={}
                argv=router.prepare(ident,build)
                self.assertEqual(argv[-2:],["--",url])
                self.assertEqual(argv[1],build(provider)[1])
                self.bridge.return_value={"ok":True}
                self.assertIsNone(router.prepare(ident,build))
                self.bridge.assert_called_with(provider,{"open":url})
                self.assertTrue(router.stream_library.request({"action":"stream-clear"})["ok"])
                self.assertRaises(ValueError,router.prepare,ident,build)

    def test_rejects_bad_stored_urls_before_start_or_activation(self):
        constructor=Mock(side_effect=build)
        with patch.object(router.stream_bridge,"inventory",return_value=[]):
            for provider,url in (
                ("luna","https://luna.amazon.de/game/test?session=private"),
                ("luna","https://luna.amazon.de/game/test#profile"),
                ("luna","https://luna.amazon.de@evil.invalid/game/test"),
                ("luna","https://luna.amazon.de/account"),
                ("luna","https://127.0.0.1/game/test"),
                ("xbox","https://play.xbox.com/de-de/products/9ABCDEF12345/title?token=private"),
                ("xbox","https://luna.amazon.de/game/test"),
                ("xbox","file:///tmp/test"),
            ):
                with self.subTest(url=url):
                    ident=hashlib.sha256(url.encode()).hexdigest()[:24]
                    self.store.write_text(json.dumps([{"provider":provider,"url":url,"id":ident,
                                                       "played":time.time_ns()//1_000_000}]))
                    self.assertRaises(ValueError,router.prepare,"recent-"+ident,constructor)
        for table in (router.LUNA,router.XBOX):
            key=next(iter(table))
            with patch.dict(table,{key:"https://127.0.0.1/game/test"}):
                self.assertRaises(ValueError,router.prepare,key,constructor)
        constructor.assert_not_called()
        self.bridge.assert_not_called()
        self.resume.assert_not_called()


if __name__=="__main__":
    unittest.main()
