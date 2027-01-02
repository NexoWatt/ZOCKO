"""Install the OS-only kiosk overlay in a fresh staging copy of GALAXIO 0.12.26."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
STEAM = HERE.parent / "steam"


def change(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Unbekannter GALAXIO-Stand oder bereits installiert: {before[:60]}")
    return source.replace(before, after)


def replace_part(source, start, end, value):
    begin = source.index(start)
    stop = source.index(end, begin)
    return source[:begin] + value + source[stop:]


def provider_images(text):
    hosts = ("https://m.media-amazon.com/images/I/ https://xboxwire.thesourcemediaassets.com/sites/ "
             "https://blogs.nvidia.com/wp-content/uploads/ https://images.ctfassets.net/5lpapfxq15sk/ "
             "https://shadow.tech/app/uploads/")
    return change(text, "https://store-images.s-microsoft.com; font-src",
                  "https://store-images.s-microsoft.com " + hosts + "; font-src")


def backend(text):
    text = provider_images(text)
    text = change(text, "img-src 'self' data: blob:", "media-src 'self' blob:; img-src 'self' data: blob:")
    text = change(text, 'limit = 4096 if route == "api/browser" else 512',
                  'limit = 3 * 1024 * 1024 if route == "api/premium-backup" else 24576 if route in ("api/premium-link", "api/premium-online") else 4096 if route == "api/browser" else 512')
    # Only the private, local menu. Gamepad events are not DOM activation events.
    text = change(text, '"--class=ZockoConsole", "--ozone-platform=x11"',
                  '"--class=ZockoConsole", "--ozone-platform=x11", "--start-fullscreen", "--force-dark-mode", "--autoplay-policy=no-user-gesture-required"')
    text = change(text, 'import heroicgames', 'import heroicgames\nimport zocko_os\nimport zocko_deck\nfrom steam_account import SteamAccount')
    text = replace_part(text, 'def launch(argv):', 'class ReleaseRateLimit',
                         "def launch(argv, game_id=None, n64='auto', *, session_id=None):\n    return zocko_os.launch_native(argv, game_id, n64, session_id=session_id)\n\n\n")
    text = change(text, "                launch(argv)\n", """                if route == "api/rom":
                    launch(argv, data["id"])
                elif (route == "api/launch" and Path(argv[0]).name != "xdg-open"
                      and (app.startswith(("console:", "heroic:"))
                           or app == "geforcenow" or app == "steam" and Path(argv[0]).name == "steamlink")):
                    launch(argv, session_id=app)
                else:
                    launch(argv)
""")
    text = change(text, 'self.pc = PCSetup(sys.modules[__name__])',
                  '''self.pc = PCSetup(sys.modules[__name__])
        import game_graphics
        game_graphics.set_launcher(sys.modules[__name__])
        self.deck = zocko_deck.SteamSetup(sys.modules[__name__])
        self.steam_link = SteamAccount(Path.home()/".config/zocko", zocko_deck.open_steam_page)
        zocko_os.start_bluetooth()
        if zocko_os.OS_ID.is_file():
            import hdmi_test
            hdmi_test.pc_default()
            import audio_output
            audio_output.after_display_change()''')
    text = change(text, 'def native_command(app):',
                  'def native_command(app):\n    if app == "app_steam":\n        return zocko_deck.client()')
    text = change(text, '            return installed\n    url = CLOUD',
                  '''            if app in ("ppsspp", "retroarch"):
                return emulator_pads.configure(installed, "", app)
            if app == "app_steam":
                import steam_game
                return installed + [steam_game.ui_flag(installed)]
            return installed
    url = CLOUD''')
    text = change(text, 'model = "Linux-PC" if arch in ("x86_64", "x86") else "Linux-Gerät"',
                  'model = zocko_deck.model() if arch == "x86_64" else "ZOCKO"')
    text = change(text, 'import zocko_os', 'import zocko_os\nimport xbox\nimport zocko_cores\nimport emulator_pads')
    text = change(text, '\n    if hardware_info()["arch"] != "x86_64":',
                  '\n    if hardware_info()["arch"] != "x86_64" and not zocko_deck.client():')
    text = change(text, 'if not steam_id(number) or hardware_info()["arch"] != "x86_64":',
                  'if not steam_id(number) or (hardware_info()["arch"] != "x86_64" and not zocko_deck.client()):')
    text = change(text, 'steam = steam_games(client) if client and device["arch"] == "x86_64" else {}',
                  """device["steamArm"] = bool(device["arch"] == "arm64" and client)
            import hardware
            device["intelCompact"] = hardware.intel_compact()
            driver, node = hardware.compact_adapter()
            device["compactGPU"] = bool(driver)
            if device["intelCompact"] or node:
                hardware.va_h264(hardware.intel_render() if device["intelCompact"] else node, background=True)
            steam = steam_games(client) if client else {}
            import gaming, steam_requirements
            ids = {app['steamId'] for app in APPS.values() if app.get('steamId')}
            ids.update(key[6:] for key in steam)
            device["requirements"] = steam_requirements.inventory(ids)
            device.update(gaming.device_info(device["steamArm"]))
            local_titles = gaming.inventory()""")
    text = change(text, '"steamGames": sorted(steam.values()', '"localTitles": local_titles, "steamGames": sorted(steam.values()')
    text = change(text, '        if route == "api/apps":', '''        if route == "api/steam-library":
            # Home after Steam: only re-read manifests, not the USB/ROM trees.
            client = native_command("app_steam")
            if not client:
                return self.error(404, "Steam nicht gefunden.")
            games = sorted(steam_games(client).values(), key=lambda row: row["name"].casefold())
            return self.reply(200, {"ok": True, "steamGames": games})
        if route == "api/apps":''')
    text = change(text, 'def rom_command(entry, emulator, root=None, selected_core=None):', '''def rom_command(entry, emulator, root=None, selected_core=None):
    argv = _rom_command(entry, emulator, root, selected_core)
    return emulator_pads.plan(argv, system_key(entry.parts[0]), emulator)


def _rom_command(entry, emulator, root=None, selected_core=None):
    console = system_key(entry.parts[0])
    if console in ("xbox", "xbox360"):
        if selected_core is not None or emulator != {"xbox":"xemu","xbox360":"xenia"}[console]:
            raise ValueError("Die gewählte Variante passt nicht zu dieser Konsole.")
        return xbox.command(console, (root or ROM_HOME) / entry)''')
    text = change(text, 'def installed_core(name, paths):', '''def installed_core(name, paths):
    # The glibc runtime only receives SHA-256 verified cores. Never mix with musl.
    if name in zocko_cores.PINS:
        stock = zocko_cores.STOCK / zocko_cores.filename(name)
        return stock if stock.is_file() else zocko_cores.installed(name)
    return stock_core(name, paths)


def stock_core(name, paths):''')
    # Defaults for alternate extensions reported by the packaged cores.
    # An explicit user choice always has priority.
    text = change(text, '        paths = core_paths(flatpak)', '''        if selected_core is None:
            automatic = {("snes",".fig"): "mednafen_snes",
                         ("lynx",".lyx"): "mednafen_lynx"}.get((key, game.suffix.lower()))
            if automatic in names:
                names = [automatic] + [n for n in names if n != automatic]
        paths = core_paths(flatpak)''')
    text = change(text, '    check_console_program(game, key, emulator)', '''    # Validate MIPS binaries exactly like PCSX2. Alien ELF files stay blocked.
    is_play = key == "ps2" and emulator == "retroarch" and selected_core in ("play", None)
    if is_play and game.suffix.lower() == ".elf":
        selected_core = "play"
    check_console_program(game, key, "pcsx2" if is_play else emulator)''')
    text = change(text, '                return argv + ["-L", str(core), str(game)]', '''                if core == zocko_cores.installed(name):
                    zocko_cores.check_format(name, game.suffix)
                    argv = [zocko_cores.WRAPPER]
                return argv + ["-L", str(core), str(game)]''')
    # Preserve the launcher's random session path, POST Origin + Host checks,
    # JSON Content-Type requirement and per-route body limits.
    text = replace_part(text, '        if route == "api/exit" and data == {}:',
                        '        if not isinstance(data, dict)', '''        if route in ("api/exit", "api/pc", "api/wine", "api/update-open"):
            return self.error(403, "In GALAXIO OS nicht verfügbar")
        if route == "api/deck":
            return self.reply(200, self.server.deck.request(data))
        if route == "api/steam-account":
            return self.reply(200, zocko_deck.account_request(self.server.steam_link, data))
        if route == "api/premium":
            # The launcher, never the privileged OS service, owns checkout.
            import premium_service
            return self.reply(200, premium_service.handle(data))
        if route in ("api/premium-remote-pro", "api/premium-monitor", "api/premium-lan", "api/premium-pass", "api/premium-link", "api/premium-online", "api/premium-core"):
            import premium_service
            # A running game presents its random short-lived session capability.
            # Do not spawn a receipt-verification process for every video frame.
            if route == "api/premium-core" and isinstance(data, dict) and data.get("action") in ("frame", "stop"):
                import premium_core
                return self.reply(200, premium_core.handle(data, self.server, sys.modules[__name__]))
            active = premium_service.handle({"action":"premium-status"}).get("active") is True
            if route == "api/premium-online":
                import premium_online
                return self.reply(200, premium_online.handle(data, active))
            if route in ("api/premium-lan", "api/premium-link"):
                guest_ops = ("join", "leave", "poll", "answer", "on", "off")
                if not active and (not isinstance(data, dict) or data.get("action") not in guest_ops):
                    return self.error(403, "Nur der Gastgeber benötigt Premium.")
                import premium_link, premium_lan
                rooms = premium_link if route == "api/premium-link" else premium_lan
                return self.reply(200, rooms.handle(data, active=active))
            if not active:
                return self.error(403, "Premium ist nicht aktiv.")
            if route == "api/premium-core":
                import premium_core
                return self.reply(200, premium_core.handle(data, self.server, sys.modules[__name__]))
            if route == "api/premium-pass":
                return self.reply(200, premium_service.player_pass(data))
            if route == "api/premium-monitor":
                import premium_monitor
                return self.reply(200, premium_monitor.handle(data))
            import premium_remote_pro
            return self.reply(200, premium_remote_pro.handle(data))
        if route == "api/premium-backup":
            # Safe removal must remain available if a test receipt has expired.
            if data == {"action":"backup-usb-eject"}:
                return self.reply(200, zocko_os.request(data))
            import premium_service
            if not premium_service.handle({"action":"premium-status"}).get("active"):
                return self.error(403, "Premium ist nicht aktiv.")
            if data == {"action":"backup-usb-open","confirm":"yes"}:
                return self.reply(200, zocko_os.request(data))
            import premium_backup
            return self.reply(200, premium_backup.handle(data))
        if route == "api/os":
            if isinstance(data, dict) and str(data.get("action", "")).startswith("backup-"):
                return self.error(403, "Bitte über GALAXIO Backup öffnen.")
            if isinstance(data, dict) and str(data.get("action", "")).startswith("xbox-"):
                return self.reply(200, xbox.request(data))
            if isinstance(data, dict) and str(data.get("action", "")).startswith("cores-"):
                return self.reply(200, zocko_cores.manager.request(data))
            return self.reply(200, zocko_os.request(data))
''')
    text = change(text, 'import zocko_deck', 'import zocko_deck\nfrom transfers import Transfers\nimport usb_games\nfrom contextlib import nullcontext')
    text = change(text, '                        return self.reply(200, {"ok": True, "data": read_cart(root, entry)})',
                  '''                        with self.server.usb_games.pin(data["id"]) if root == usb_games.ROOT else nullcontext():
                            cart = read_cart(root, entry)
                        return self.reply(200, {"ok": True, "data": cart})''')
    text = change(text, '                    launch(argv, data["id"])',
                  '''                    with self.server.usb_games.pin(data["id"]) if root == usb_games.ROOT else nullcontext():
                        proc = launch(argv, data["id"], data.get("n64", "auto"))
                    if zocko_os.emulator_name(argv) == "mupen64plus_next":
                        import n64_session
                        n64_session.check_start(proc)''')
    text = change(text, 'set(data) in ({"id", "emulator"}, {"id", "emulator", "core"})',
                  'set(data) in ({"id", "emulator"}, {"id", "emulator", "core"}, {"id", "emulator", "core", "n64"})')
    text = change(text, '                    argv = rom_command(entry, data["emulator"], root, data.get("core"))',
                  '''                    if "n64" in data:
                        import n64_session
                        if (system_key(entry.parts[0]) != "n64" or data["emulator"] != "retroarch"
                                or data["core"] != n64_session.CORE):
                            return self.error(400, "Nur für Nintendo-64-Module.")
                        if data["n64"] == "check":
                            import n64_file
                            with self.server.usb_games.pin(data["id"]) if root == usb_games.ROOT else nullcontext():
                                report = n64_file.inspect(game)
                            return self.reply(200, {"ok": True, **report})
                        if data["n64"] not in (*n64_session.MODES, "probe"):
                            return self.error(400, "Unbekannter N64-Startmodus.")
                    argv = rom_command(entry, data["emulator"], root, data.get("core"))''')
    text = change(text, '            except OSError:\n                return self.error(503, "Start fehlgeschlagen")',
                  '            except ValueError as exc:\n                return self.error(400, str(exc))\n'
                  '            except OSError:\n                return self.error(503, "Start fehlgeschlagen")')
    text = change(text, 'self.sd = SDLibrary(config)',
                  'self.sd = SDLibrary(config)\n        self.transfers = Transfers(ROM_HOME, SYSTEMS, PROFILE, APPS)\n'
                  '        import rom_delete, rom_inbox\n'
                  '        self.inbox_files = rom_inbox.Inbox(ROM_HOME, self.transfers.files)\n'
                  '        self.removals = rom_delete.Removals(ROM_HOME, scan_games)\n'
                  '        self.usb_games = usb_games.Library(scan_games, SYSTEMS)')
    text = change(text, '            self.sd.close()', '''            self.sd.close()
        import rom_share
        rom_share.close()
        if hasattr(self, "steam_link"):
            self.steam_link.close()
        if hasattr(self, "transfers"):
            self.transfers.close()''')
    text = change(text, '        if route == "api/update-status":', """        if route in ("api/downloads", "api/download-status"):
            return self.reply(200, {"ok": True, **self.server.transfers.status(route == "api/downloads")})
        if route == "api/update-status":""")
    # Reuse an existing window in the same profile. A streaming provider
    # never receives the browser's session or the local console profile.
    text = replace_part(text, '    """Use reversible browser fullscreen', '    args = [browser,',
                        '    import web_display\n')
    text = change(text, 'window_mode, "--new-window"]',
                  '*web_display.flags(), "--load-extension=/usr/share/zocko/download-keeper,/usr/share/zocko/web-keyboard"]')
    text = change(text, '                    argv = browser_window(data["url"])', '''                    argv = browser_window(data["url"])
                    import web_navigation
                    if web_navigation.navigate("web", data["url"]):
                        self.server.next_launch = time.monotonic() + 0.4
                        return self.reply(200, {"ok": True, "resumed": True})''')
    # OS-wide Chromium policy takes precedence, including for running profiles.
    text = replace_part(text, '    try:\n        browser_downloads(web_profile)', '    return chromium_window(browser, web_profile', '')
    text = change(text, '                if app.startswith("screen:"):', '''                if app in ("chiaki", "moonlight") or app in ROM_APPS:
                    return self.error(400, "Öffne Remote oder wähle ein Spiel in GALAXIO.")
                if app == "console:xbox":
                    try:
                        argv = xbox.command("xbox", None)
                    except ValueError as exc:
                        return self.error(400, str(exc))
                    except (RuntimeError, OSError):
                        return self.error(404, "Prüfe deine Xbox-Einrichtung.")
                elif app.startswith("screen:"):''')
    text = change(text, '"localTitles": local_titles,', '"consoles": xbox.request({"action":"xbox-status"}).get("devices", {}), "localTitles": local_titles,')
    text = change(text, '            if route == "api/browser" and set(data) == {"url"}:', """            if route == "api/steam-game":
                import steam_game
                try:
                    argv = steam_game.command(sys.modules[__name__], data)
                except (ValueError, OSError) as exc:
                    return self.error(400, str(exc))
            elif route == "api/browser" and set(data) == {"url"}:""")
    text = change(text, '                if route == "api/rom":\n                    with self.server.usb_games.pin(data["id"]) if root == usb_games.ROOT else nullcontext():', """                if route == "api/steam-game" or (route == "api/launch" and (app == "app_steam" or app.startswith(("steam:", "install:")))):
                    import steam_game
                    try:
                        import game_sessions
                        if route == "api/launch" and app == "app_steam" and argv[-1] != steam_game.ui_flag(argv[:-1]):
                            raise ValueError("Steam ist nicht mehr verfügbar. Prüfe die Einrichtung unter System → Spiele.")
                        argv = steam_game.prepare_uri(argv)
                        game = app if route == "api/launch" and app.startswith("steam:") else None
                        with game_sessions.LOCK:
                            resumed = game and game_sessions.guard(game)
                            forwarded = not resumed and steam_game.forward(argv)
                            if game and forwarded:
                                game_sessions.pending(game)
                            if not resumed and not forwarded:
                                proc = launch(argv, session_id=game) if game else launch(argv)
                                game_sessions.remember_steam(proc)
                        self.server.next_launch = time.monotonic() + 1
                        return self.reply(200, {"ok": True, "resumed": bool(resumed or forwarded)})
                    except ValueError as exc:
                        return self.error(400, str(exc))
                if route == "api/rom":
                    with self.server.usb_games.pin(data["id"]) if root == usb_games.ROOT else nullcontext():""")
    text = change(text, '                        argv = stream_window(app.partition(":")[2])', '''                        import stream_router
                        try:
                            argv = stream_router.prepare(app.partition(":")[2], stream_window)
                        except OSError as exc:
                            raise ValueError("Cloud-Fenster konnte nicht aktiviert werden. Bitte erneut versuchen.") from exc
                        if argv is None:
                            self.server.next_launch = time.monotonic() + 0.4
                            return self.reply(200, {"ok": True, "resumed": True})''')
    text = change(text, '        if route == "api/os":', '''        if route == "api/os":
            if isinstance(data, dict) and data.get("action") in ("rom-delete-preview", "rom-delete", "rom-inbox", "n64-import"):
                files = self.server.transfers.files
                with self.server.lock, files.guard:
                    inbox = data["action"] in ("rom-inbox", "n64-import") or str(data.get("id")).startswith("inbox:")
                    handler = self.server.inbox_files if inbox else self.server.removals
                    result = handler.request(data)
                    if result.get("ok") and data["action"] in ("rom-delete", "n64-import"):
                        files.revision += 1
                return self.reply(200, result)
            if isinstance(data, dict) and data.get("action") in ("rom-usb-status", "rom-usb-open", "rom-usb-eject",
                                                                 "rom-usb-remember", "rom-usb-forget",
                                                                 "rom-usb-measure-on", "rom-usb-measure-off",
                                                                 "rom-usb-measure-sync"):
                with self.server.lock:
                    result = zocko_os.request(data)
                    if result.get("ok") and result.get("active"):
                        result["storage"] = self.server.usb_games.storage()
                return self.reply(200, result)
            if isinstance(data, dict) and data.get("action") == "cloud-news":
                import cloud_titles
                return self.reply(200, cloud_titles.request(data))
            if isinstance(data, dict) and data.get("action") in ("stream-library","stream-clear"):
                import stream_library
                return self.reply(200, stream_library.request(data))''')
    text = change(text, '            sd, card, partial = self.server.sd.snapshot()',
                  '            sd, card, partial = self.server.sd.snapshot()\n'
                  '            usb, usb_partial = self.server.usb_games.snapshot()')
    text = change(text, 'for kind, library in (("local", found), ("sd", card))',
                  'for kind, library in (("local", found), ("sd", card), ("usb", usb))')
    text = change(text, '"gamesTruncated": truncated or partial', '"gamesTruncated": truncated or partial or usb_partial')
    text = change(text, '                            root, entry = ROM_HOME, scan_games()[0].get(data["id"])',
                  '''                            root, entry = self.server.usb_games.lookup(data["id"])
                        if not entry:
                            root, entry = ROM_HOME, scan_games()[0].get(data["id"])''')
    text = change(text, '                return image\n        return ""\n\n    def server_close(self):',
                  '                return image\n        return self.usb_games.cover(key)\n\n    def server_close(self):')
    return text


def game_covers(games, folder=HERE / "covers"):
    """Bundle one local title image for every free or premium GALAXIO game."""
    import base64
    import re
    result = {}
    seen = set()
    for key, game in games.items():
        if game.distribution is None:
            continue
        if not re.fullmatch(r"[a-z0-9_-]{1,48}", key):
            raise ValueError("Ungültige Spielkennung")
        # Privately distributed titles bring their artwork in the authenticated
        # game receipt. The system image contains no copy of that artwork.
        if key == "aschorbit":
            result[key] = ""
            continue
        cover = folder / (key + ".webp")
        if cover.is_symlink() or not cover.is_file() or not 30 <= cover.stat().st_size <= 400000:
            raise ValueError(f"Titelbild fehlt oder ist zu groß: {key}")
        data = cover.read_bytes()
        if (data[:4] != b"RIFF" or data[8:12] != b"WEBP"
                or int.from_bytes(data[4:8], "little") + 8 != len(data)
                or data[12:16] not in (b"VP8 ", b"VP8X", b"VP8L") or data in seen):
            raise ValueError(f"Ungültiges oder doppeltes Titelbild: {key}")
        seen.add(data)
        result[key] = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
    return result


def frontend(text):
    text = provider_images(text)
    # The standalone file preview has its own layout. Never paint it between
    # the OS splash and the actual TV menu, even while parsing embedded assets.
    text = replace_part(text, '<section id="file-preview"', '<div id="frame">', '')
    text = change(text, "$('#file-preview')?.remove();", "")
    text = change(text, '<meta name="theme-color" content="#090c13"><title>GALAXIO</title>',
                  """<meta name="theme-color" content="#070b13"><meta name="color-scheme" content="dark">
<title>GALAXIO · Start</title>
<style>html{background:#070b13;color-scheme:dark}html:not([data-menu-ready]) body{visibility:hidden}</style>""")
    text = change(text, " if(previewsPaused)return;\n updates.poll();",
                  """ if(previewsPaused&&document.documentElement.hasAttribute('data-menu-ready'))return;
 osShowMenu();
 updates.poll();""")
    text = change(text, "const image=false; // replaced only in the OS staging copy",
                  "const image=true; // GALAXIO OS")
    text = change(text, "  jet:'<path", '  download:\'<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>\',\n  jet:\'<path')
    text = change(text, '<time></time>', '''<time></time>
<button id="os-power" data-action="os:power" aria-label="Neu starten oder ausschalten" title="Neu starten oder ausschalten" aria-haspopup="dialog">
 <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
  <path d="M12 2v10 M6.5 5.9a9 9 0 1 0 11 0"/>
 </svg>
</button>''')
    text = change(text, '<template id="license">', '<template id="license">'
                  'PlayStation Remote Play · Chiaki 2.2.0 und Kopplungshelfer\n'
                  'GNU AGPL Version 3 mit zusätzlicher OpenSSL-Erlaubnis. '
                  'Quellcode und Lizenztexte im Archiv ZOCKO-OS-Quellen.zip auf der Downloadseite.\n\n')
    text = change(text, "options.push(['retro:launch:'+help[a.id],'Kopplung erklären']);",
                  "options.push([a.id==='chiaki'?'remote:help:chiaki':'retro:launch:'+help[a.id],'Kopplung erklären']);")
    text = change(text, "chiaki:'chiaki-ng',moonlight:", "chiaki:'PlayStation Remote Play',moonlight:")
    text = change(text, "chiaki:'chiaki-ng über Flathub installieren und öffnen. Kopple im Client deine PS4 oder PS5. Für eine Konsole kannst du dort Auto Connect aktivieren.',",
                  "chiaki:'Kopple die PS4 oder PS5 unter Remote → PlayStation.',")
    text = text.replace("PS4 / PS5 · chiaki-ng", "PS4 / PS5 · Remote Play")
    text = change(text, "if(a.id==='chiaki')return profile().os==='linux'?'chiaki-ng':'PS Remote Play';",
                  "if(a.id==='chiaki')return 'PlayStation Remote Play';")
    text = change(text, "if(a.id==='chiaki'&&a.available)detail=android?'PS Remote Play':'chiaki-ng';",
                  "if(a.id==='chiaki'&&a.available)detail='PlayStation Remote Play';")
    text = change(text, '</head>', '<style>\n' + (HERE / 'menu.css').read_text() + '\n' + (HERE / 'cloud_discovery.css').read_text() + '\n' +
                  (HERE / 'gaming.css').read_text() + '\n' + (HERE / 'game_store.css').read_text() + '\n' + (HERE / 'ports.css').read_text() + '\n' + (HERE / 'system.css').read_text() + '\n' + (HERE / 'bluetooth.css').read_text() + '</style>\n</head>')
    text = change(text, "       if(!pad||pad.connected===false)return;", """       if(!pad||pad.connected===false||window.zockoSeatOutput?.(pad))return;
       if(!wizard&&(!isGame()||window.Retro?.active)&&!isTest()&&window.zockoMenuPad&&!window.zockoMenuPad(pad,list))return;""")
    text = change(text, " if(id.startsWith('droid:'))", """ if(id.startsWith('steam:'))return book.start({...a,localId:id});
 if(id.startsWith('zlocal:'))return window.zockoGames.open(id);
 if(id.startsWith('droid:'))""")
    text = change(text, 'function settings(){\n const row=', "window.zockoMinimum=" + json.dumps(json.loads((HERE / 'steam_minimum.json').read_text())) + ";\n" + (HERE / 'compatibility.js').read_text() + '\n' + (HERE / 'ports.js').read_text() + '\n' + (HERE / 'clock_launch.js').read_text() + '\n' + (HERE / 'gaming.js').read_text() + '\n' + (HERE / 'game_store.js').read_text() + '\n' + (HERE / 'console_care.js').read_text() + '\n' + (HERE / 'system.js').read_text() + '\n' + (HERE / 'transfers.js').read_text() + '\n' + (HERE / 'rom_share.js').read_text() + '\n' + (HERE / 'n64.js').read_text() + '\n' + (HERE / 'rom_erase.js').read_text() + '\n' + (HERE / 'rom_import.js').read_text() + '\n' + (HERE / 'play_boost.js').read_text() + '\n' + (HERE / 'consoles.js').read_text() + '\n' + (HERE / 'menu.js').read_text() + '\n' +
                  (HERE / 'players.js').read_text() + '\n' + (HERE / 'bluetooth.js').read_text() + '\n' +
                  (STEAM / 'free.js').read_text() + '\n' + (STEAM / 'deck.js').read_text() + '\n' + (STEAM / 'account.js').read_text() + '\nfunction settings(){\n const row=')
    text = change(text, "if(action.startsWith('book:'))return book.action(action.slice(5));",
                  """if(action==='book:steam'||action==='book:account:app_steam')return osSteam('status');
 if(action.startsWith('free:'))return osFree(action.slice(5));
 if(action.startsWith('steam-account:'))return osSteam(action.slice(14));
 if(action.startsWith('book:'))return book.action(action.slice(5));""")
    text = change(text, ' updates.refresh();\n if(tab===4', ' updates.refresh();osTask.renderStatus();osSystem.sync(keep);\n if(tab===4')
    # A library refresh can replace the launcher while a dialog is open.
    # Keep the dialog's selection and rebind its return button separately.
    text = change(text, ' choose(next||preferred(),false);', """ if(keep&&!modal.hidden&&returnTarget&&!returnTarget.isConnected){
   const target=returnTarget, place=focusRegion(target);
   returnTarget=[...$('#frame').querySelectorAll('button[data-action]:not(:disabled),#stage input[type=search]')].find(b=>
     b.dataset.action===target.dataset.action&&idOf(b)===idOf(target)&&
     focusRegion(b)===place&&b.getClientRects().length);
 }
 choose(next||(modal.hidden?preferred():buttons()[0]),false);""")
    text = change(text, 'clock();render();previewRoute();', 'clock();render();previewRoute();osPlayers.refresh();osInputs.boot();transfers.boot();')
    text = change(text, 'if(modal.hidden)returnTarget=selection;',
                  'osClearWifi();if(modal.hidden)returnTarget=selection;')
    text = change(text, 'function close(){\n portal.clear();',
                  'function close(){\n if(osRollbackPending)return;\n osClearWifi();osInputs.end();portal.clear();')
    text = change(text, 'function back(){\n if(!modal.hidden)', """function back(){
 if(osRoom.back())return;
 if(osInputs.back())return;
 if(!modal.hidden&&modal.firstChild?.dataset.steamBack)return osFree(modal.firstChild.dataset.steamBack);
 if(!modal.hidden)""")
    text = change(text, 'function move(key){\n const box=', 'function move(key){\n if(osInputs.move(key)||osSystem.move(key))return;\n const box=')
    text = change(text, "if(action.startsWith('pc:'))return pc.action(action.slice(3));",
                  "if(action.startsWith('localstore:'))return window.zockoGameStore(action.slice(11));\n if(action.startsWith('games:'))return window.zockoGames.action(action.slice(6));\n if(action.startsWith('deck:'))return hub.profile().arch==='arm64'?window.zockoGames.action('arm'):deckAction(action.slice(5));")
    text = change(text, "if(action.startsWith('quality:'))return quality.action(action.slice(8));",
                  "if(action==='os:bt'||action.startsWith('os:bt:'))return osInputs.action(action.slice(6));\n if(action.startsWith('os:'))return osAction(action.slice(3));\n if(action.startsWith('quality:'))return quality.action(action.slice(8));")
    text = change(text, "if(e.target.matches('.apc-fields input')){",
                  """if(e.target.id==='os-secret'){
     if(e.key==='Enter'||e.key==='Escape'){
       e.preventDefault();e.target.blur();if(e.key==='Enter')osAction('connect');else close();
     }
     return
   }
   if(e.target.matches('.apc-fields input')){""")
    text = replace_part(text, """return '<div class="section"><h2>System</h2>""", "\n}\nfunction buttons()",
                        "return osSystem.view(row,'0.12.26');")
    text = replace_part(text, "case 'console':return dialog('GALAXIO als Linux-Sitzung'", "\n }\n}", """case 'console':return dialog('Zurück zu GALAXIO','Im Cloud-Spiel hältst du für die Maus Share + Options oder View + Menü 1,2 Sekunden zusammen und lässt los. Für die Tastatur im Textfeld View + Y oder Share + Dreieck 0,8 Sekunden halten und loslassen. Im Webmodus reicht Share oder Select. R3 wechselt ins Spiel. L1 und R1 wechseln das Feld, Start bestätigt. Mit Home oder PS kommst du zurück. Wähle unten „Weiterspielen“ oder öffne System → Spiele → Laufendes Spiel zum Beenden. Mit Super + Z (Windows-Taste + Z) holst du GALAXIO auch aus Spielen in den Vordergrund. Alt + Tab wechselt zwischen offenen Fenstern. Mit Alt + F4 schließt du das aktive Fenster. Speichere zuerst deinen Spielstand.');
  case 'leave':return osPower();""")
    # Keep the built-in games, SD card tools and web routes. Desktop-only
    # installers and package upgrade actions don't apply to a boot image.
    text = change(text, "linux:'Linux'})[host]", "linux:'GALAXIO OS'})[host]")
    text = change(text, "host()==='linux'?'Linux':'Vorschau'", "host()==='linux'?'GALAXIO OS':'Vorschau'")
    text = change(text, "function poll(){\n   if(host()!=='browser'", "function poll(){\n   if(host()==='android'")
    text = change(text, "Die Spiele laufen beim Anbieter. Öffne den Dienst und prüfe Spiel, Gerät und Tarif.",
                  "Tastatur im Feld · View + Y oder Share + Dreieck 0,8 s halten und loslassen. Maus · Share + Options oder View + Menü 1,2 s halten. R3 zum Spiel.")
    text = text.replace("read('streamWindow',true)", "true")
    text = change(text, "const allowed=()=>hub.profile().os==='linux'&&hub.profile().arch==='x86_64'&&(demo()||host()==='linux');",
                  "const allowed=()=>false;")
    text = change(text, "if(os!=='linux'||!a?.linux)return false;", "if(!native(a))return false;")
    text = text.replace("['app_steam','app_heroic','app_epic','app_gog'].includes(a.id)", "a.id==='app_steam'")
    # Keep Steam entry points in the kiosk. Only a deliberate client action
    # or the selected game's launch may hand control to Steam.
    text = change(text, "async function run(id,recommended=false){",
                  "async function run(id,recommended=false){\n if(id==='app_steam')return osFree('hub');")
    text = change(text, "btn('games:steam',ico('steam')+'Steam','plain')",
                  "btn('free:hub',ico('steam')+'Steam','plain')")
    text = change(text, "if(a.id==='shop_steam')options.unshift(['book:steam','Steam-Konto']);",
                  "if(a.id==='shop_steam')options.unshift(['free:hub','Steam in GALAXIO'],['free:home','Free-to-Play'],['book:steam','Steam-Konto']);")
    text = change(text, "if(a.id==='app_steam')options.push(['book:steam','Steam-Konto']);",
                  "if(a.id==='app_steam')return run('app_steam');")
    text = change(text, "if(steamReady)options.push(['book:install:'+a.id,'Über Steam installieren']);",
                  "options.push(['free:title:'+a.steamId,'Spiel in GALAXIO ansehen']);\n     if(steamReady)options.push(['book:install:'+a.id,'Über Steam installieren']);")
    text = change(text, " if(recommended||tab===0||tab===1&&filter!==5&&a.localId){",
                  """ if(tab===1&&filter===6&&a.localId?.startsWith('steam:'))return book.start(a);
 if(recommended||tab===0||tab===1&&filter!==5&&a.localId){""")
    text = change(text, "  return await res.json()\n}", """  const result=await res.json();
  if(result?.ok&&endpoint==="launch"&&body?.id?.startsWith("screen:"))osSessions.cloudStarted?.(body.id);
  if(result?.ok&&(endpoint==='steam-game'||endpoint==='launch'&&/^(app_steam$|steam:|install:)/.test(body?.id)))
    window.zockoGames.watchSteam();
  return result
}""")
    text = change(text, "const pc=host()==='linux'&&hub().profile().arch==='x86_64';",
                  "const pc=host()==='linux'&&(hub().profile().arch==='x86_64'||hub().profile().steamArm);")
    text = change(text, "options.push(['book:store:'+a.id,'Preis bei Steam']);",
                  "options.push(['free:title:'+a.steamId,'Spiel in GALAXIO ansehen'],['book:store:'+a.id,'Preis im Webshop']);")
    text = change(text, "btn('retro:tab:4','Game Center','link')+'<span class=\"store-context",
                  "btn('free:home','Free-to-Play','link')+btn('retro:tab:4','Game Center','link')+'<span class=\"store-context")
    text = text.replace("'pc:open'", "'deck:status'").replace("'Linux-PC einrichten'", "'Steam einrichten'")
    text = text.replace("'PC einrichten'", "'Steam und Proton'").replace("' PC einrichten'", "' Steam und Proton'")
    text = text.replace("if(!steamReady)options.push(['hub:details:app_steam','Steam einrichten']);", "")
    text = text.replace("if(!native(a)&&a.id!=='xboxremote'&&profile().os==='linux'&&profile().arch==='x86_64')options.unshift(['pc:remote:'+a.id,'Mit GALAXIO einrichten']);", "")
    text = text.replace("In der Android-Cloudansicht führt L1 + R1 + Start oder F10 direkt zurück.", "Cloud-Spiele starten im Vollbild. Für die Anmeldung Share + Options oder View + Menü 1,2 Sekunden halten und loslassen. Im Textfeld View + Y oder Share + Dreieck 0,8 Sekunden halten und loslassen. R3 wechselt zurück ins Spiel. PS / Home oder Super + Z holt GALAXIO zurück. Alt + F4 schließt das aktive Cloud-Fenster.")
    text = text.replace("Cloud-Angebote nutzen unter Android die integrierte Webansicht.", "Cloud-Spiele starten im Vollbild. Für die Web-Leiste Share + Options oder View + Menü 1,2 Sekunden halten und loslassen.")
    text = text.replace("Für PS4 oder PS5 unter Linux unterstützt chiaki-ng die automatische Verbindung.", "Je nach Dienst ist ein zusätzlicher Client erforderlich.")
    text = text.replace("GALAXIO speichert keine Passwörter und liest keine Käufe aus.", "GALAXIO liest weder deine Kontopasswörter noch deine Käufe aus.")
    text = text.replace("PC-Lizenz. Prüfe vor dem Kauf die Anforderungen für dein Gerät.", "PC-Lizenz. Der Kauf im Shop installiert dieses Spiel nicht in GALAXIO OS.")
    text = text.replace("Mit Super + Z (Windows-Taste + Z)", "Drücke am unterstützten Gamepad kurz Guide, PS oder Home. Mit L1 + R1 + Start oder Super + Z (Windows-Taste + Z)")
    text = text.replace("Super + Z holt GALAXIO zurück.", "L1 + R1 + Start am unterstützten Gamepad oder Super + Z holt GALAXIO zurück.")
    # Combine the writable home library and the read-only boot partition.
    text = replace_part(text, "function showSD(){", "function trackSD(){", """function showSD(){
 sdPopup=true;
 const state=sd.busy?'Suche läuft …':'Eigene Spiele · '+nativeGames.length;
 const actions=sd.busy?[]:[['retro:rescan','Neu laden']];
 const note=hub.profile()?.arch==='x86_64'?'ROMs, installierte Spiele und ZOCKO/Downloads liegen im Datenbereich. Nutze „Spiele übertragen“ für den Import per Heimnetz oder USB.':
    'Windows zeigt ROMs auf der Startpartition. „Spiele übertragen“ und ZOCKO/Downloads nutzen den Datenbereich.';
 dialog('Spielespeicher',state+' '+(sd.error||'')+' '+note,[...actions,['os:rom-drive','USB-Spielespeicher'],['os:roms','Spiele übertragen'],['os:downloads','Downloads'],['retro:systems','Systeme und Formate'],['browser:show','Webbrowser'],['dismiss','Schließen']]);
}
function showStarter(){showSD()}
""")
    text = replace_part(text, "case 'add':", "  case 'systems':close();tab=4;", "case 'add':return showSD();\n")
    text = change(text, "case 'export':return exportStarter();", "case 'export':return showSD();")
    text = text.replace("btn('retro:starter','SD-Starterpaket')+", "")
    text = text.replace("packed?'SD-Starterpaket'", "packed?'Starterspiel'")
    text = text.replace("['retro:starter','ZIP für SD-Karte']", "['retro:card','Spielespeicher']")
    text = text.replace("const folder='ZOCKO/ROMs/'+s.id+'/';", "const folder=(hub.profile()?.arch==='x86_64'?'ZOCKO/ROMs/':'ROMs/')+s.id+'/';")
    text = text.replace("if(isIntegrated(s))options.push(['retro:import:'+s.id,'Intern importieren']);", "")
    text = change(text, "if(host==='linux')options.push(['retro:pick:'+s.id,'Spieleordner öffnen']);",
                  "options.push(['retro:card','Spielespeicher']);")
    text = change(text, "if(!preferred&&get('retroarch')?.native)info+=' Prüfe die Einrichtung der Konsole.';",
                  "if(!preferred){info+=' Unter Retro-Konsolen kannst du weitere Systeme einrichten.';options.unshift(['os:cores-status','Retro-Konsolen']);}")
    text = change(text, "info+=' Je nach Spiel kann eigene Firmware nötig sein.';", """if(s.id==='psx'){
     if(preferred?.core==='pcsx_rearmed')info+=' Viele Spiele starten ohne BIOS. Ein eigenes BIOS kann die Kompatibilität verbessern.';
     else info+=' Ein eigenes PlayStation-BIOS kann erforderlich sein.';
     info+=' Lege dein BIOS in BIOS/ ab. Wähle für CDs eine CUE-Datei mit allen Tonspuren oder CHD.';
   }else if(s.id==='ps2')info+=' Einzelne Titel können langsam laufen oder scheitern.';
   else info+=' Je nach Spiel wird eigene Firmware in BIOS/ benötigt.';""")
    text = change(text, "if(start)options.push(['retro:launch:'+start.id,start.name+' spielen']);", """if(start)options.push(['retro:launch:'+start.id,start.name+' spielen']);
 for(const game of playStationTitles())if(game.system===s.id&&emulatorChoice(game))
   options.push(['retro:launch:'+game.id,game.name+' spielen']);
 if(['psx','ps2'].includes(s.id))options.push(['os:consoles:sony','PlayStation Store · PS4 und PS5']);""")
    text = replace_part(text, "const playStationTitles=", "const retroList=",
                        "const playStationTitles=()=>pack.filter(a=>a.system==='psx'&&['pcsx_rearmed','mednafen_psx','mednafen_psx_hw'].some(c=>installedCores.has(c))||a.system==='ps2'&&installedCores.has('play'));\n")
    text = change(text, "&&!(game?.ext==='elf'&&a.id==='retroarch')", "")
    text = change(text, " return (a&&lookup(read(defaultKey(s,a),'')))||lookup(read(defaultKey(s),''))||options[0];",
                  """ const variant=s.id==='snes'&&a?.ext==='fig'?'mednafen_snes':s.id==='lynx'&&a?.ext==='lyx'?'mednafen_lynx':'';
 return (a&&lookup(read(defaultKey(s,a),'')))||lookup(read(defaultKey(s),''))||lookup('retroarch@'+variant)||options[0];""")
    text = change(text, "else for(const core of s.cores)if(installedCores.has(core))",
                  "else for(const core of s.cores)if(installedCores.has(core)&&(game?.ext!=='elf'||s.id==='ps2'&&core==='play'))")
    text = change(text, "if(a.system==='psx'&&selected.core?.startsWith('mednafen_psx'))", """if(a.system==='psx'&&selected.core==='pcsx_rearmed')
       return state('installed','PlayStation','Viele Spiele starten ohne BIOS. Einzelne Spiele benötigen eigene Firmware.',true);
     if(a.system==='psx'&&selected.core?.startsWith('mednafen_psx'))""")
    text = change(text, "dialog(a.name,s.name+' · '+where+' '+hint.trim(),options);",
                  "dialog(a.name,s.name+' · '+where+' '+hint.trim()+(a.system==='psx'&&preferred?.core?.startsWith('mednafen_psx')?' Eigenes PlayStation-BIOS im Ordner BIOS/ erforderlich.':''),options);")
    text = text.replace("btn('retro:card','SD-Karte'+(sd.busy?' …':sd.connected?' · '+sd.count:'')",
                        "btn('retro:card','Spielespeicher'+(sd.busy?' …':' · '+nativeGames.length)")
    text = text.replace("a.source==='sd'?' · SD':a.id.startsWith('rom:')?' · Extern'",
                        "a.source==='usb'?' · USB':a.source==='sd'?' · FAT32':a.id.startsWith('rom:')?' · Persönlich'")
    text = text.replace("a.source==='sd'?'SD-Karte':'Lokale Datei'",
                        "a.source==='usb'?'USB-Speicher · nur lesen':a.source==='sd'?'Startpartition (FAT32)':'Persönlicher Ordner'")
    text = text.replace("['retro:card','SD-Karte']", "['retro:card','Spielespeicher']")
    text = text.replace("Hinweise in der Linux-Anleitung.", "Prüfe die Anzahl der Dateien und Ordner.")
    text = text.replace("[['psx','PS1 / PSX'],['ps2','PS2'],['n64','Nintendo 64']]", "[['psx','PS1 / PSX'],['snes','Super Nintendo'],['gba','GBA'],...(installedCores.has('play')?[['ps2','PS2']]:[]),...(installedCores.has('mupen64plus_next')?[['n64','Nintendo 64']]:[])]")
    text = replace_part(text, "for(const a of romApps(s))options.push(['retro:launch:'+a.id,", "\n options.push(['dismiss','Zurück']);",
                        "osRoom.consoleOptions(s,options);")
    text = change(text, "Wähle beim Download den Systemordner unter ZOCKO/ROMs. Mit Alt + F4 schließt du das Fenster.",
                  "Weiter surfen bringt dich zur offenen Seite zurück. ↑ oder F10 zeigt die Leiste mit Zoom. Share oder View öffnet die Tastatur. R3 wechselt ins Spiel. Zurück zum Web mit Share + Options oder View + Menü (1,2 s halten).")
    text = change(text, 'setInterval(clock,20000);', """window.addEventListener('focus',async()=>{
 if(host!=='linux')return;
 try{
   const r=await hostAPI('os',{action:'web-action'});
   const steam=/^steam:[1-9][0-9]{0,9}$/.test(r?.menu||'');
   if(!r?.ok||!steam&&!['address','downloads'].includes(r.menu)||!document.hasFocus()||osRollbackPending||
      Retro.active||window.jetInput||portal.game()||testing)return;
   if(!modal.hidden)close();
   if(steam)return osFree('title:'+r.menu.slice(6));
   await act(r.menu==='address'?'browser:show':'os:downloads');
 }catch{}
});
setInterval(()=>{if(osFocused())clock()},20000);""")
    text = change(text, '<strong>Webbrowser</strong><small>', '<strong>GALAXIO Web</strong><small>')
    text = change(text, "dialog('Webbrowser',note,", "dialog('GALAXIO Web',note,")
    text = change(text, "['browser:open','Öffnen'],['browser:save'",
                  "['browser:open','Öffnen'],['browser:resume','Weiter surfen'],['os:downloads','Downloads'],['browser:save'")
    text = change(text, "box.addEventListener('input',()=>error(''));", """box.addEventListener('input',()=>error(''));
   box.addEventListener('click',()=>{
     const pad=document.querySelector('.web-keypad');
     if(pad.hidden)action('keys');else choose(pad.querySelector('button'),false);
   });""")
    text = change(text, "box.value=cmd==='empty'?'':cmd==='erase'?box.value.slice(0,-1):box.value+ch;",
                  """if(cmd==='empty')box.value='';
     else{
       let start=box.selectionStart;
       const end=box.selectionEnd,erase=cmd==='erase';
       if(erase&&start===end&&start)start-=Array.from(box.value.slice(0,start)).pop().length;
       box.setRangeText(erase?'':ch,start,end,'end');
     }""")
    text = change(text, "if(cmd==='show')return editor();", """if(cmd==='show')return editor();
   if(cmd==='resume'){
     if(pending||!field())return;
     const origin=field();
     pending=true;
     try{
       const reply=await call('os',{action:'web-resume'});
       if(field()!==origin)return;
       if(reply?.ok)close();
       else error(reply?.error||'Kein offenes Browserfenster.');
     }catch{if(field()===origin)error('Browser ist nicht erreichbar.')}
     finally{pending=false}
     return;
   }""")
    text = change(text, "btn('retro:rescan',ico('refresh')+' Neu laden','plain')",
                  """btn('os:downloads','Downloads<span class="dl-count"></span>','plain')+btn('retro:rescan',ico('refresh')+' Neu laden','plain')""")
    text = change(text, "const client=response.platform", "osConsoles.sync(response.consoles);\n    const client=response.platform")
    text = change(text, "=>ready||(!webplay.active()&&!insideOnly()&&romApps(s).length>0)",
                  "=>ready||osConsoles.isXbox(s.id)||(!webplay.active()&&!insideOnly()&&romApps(s).length>0)")
    text = change(text, "const state=webplay.uses(s.id)?", "const state=osConsoles.isXbox(s.id)?osConsoles.status(s.id):webplay.uses(s.id)?")
    text = change(text, "function inspectSystem(s){", """function inspectSystem(s){
 if(osConsoles.isXbox(s?.id))return osConsoles.show(s.id);""")
    text = change(text, "if(!s||game?.available===false)return [];", """if(!s||game?.available===false)return [];
 if(osConsoles.isXbox(s.id))return osConsoles.choice(s.id);""")
    # The OS manages console support centrally, not through desktop app launches.
    # A missing alternative must not duplicate setup for an already playable game.
    text = replace_part(text, "for(const em of romApps(s,a)){", "\n if(!packed)options.push(['art:game:'",
                        """if(osConsoles.isXbox(s.id))options.push(['os:consoles:'+s.id,'Konsole und Dateien prüfen']);
 else if(!preferred)options.push(['retro:system:'+s.id,'Einrichtung prüfen']);""")
    text = change(text, "dialog(em.name,why,[", """if(osConsoles.isXbox(a.system))return dialog(em.name,why,[['os:consoles:'+a.system,'Konsole und Dateien prüfen'],['dismiss','Zurück']]);
 dialog(em.name,why,[""")
    text = change(text, "const scan=host==='linux'?btn('retro:scan'", "const scan=host==='linux'?btn('os:consoles','PlayStation und Xbox','plain')+btn('retro:scan'")
    # OS boots into the same mixed shelf that the Start button selects.
    text = change(text, "test(location.pathname))tab=4;", "test(location.pathname))tab=0;")
    text = change(text, "selection=el;el.classList.add('sel');", """selection=el;el.classList.add('sel');
 if(tab===0&&modal.hidden&&!pcOpen){
   const mini=$('footer .mini');
   if(mini)mini.textContent=el.matches('.console-quick,.console-cover')?
     (el.querySelector('strong')?.textContent||'Spielen'):'L1 / R1 · Bereich wechseln';
 }""")
    picks = json.dumps(json.loads((HERE / "luna.json").read_text()),ensure_ascii=False)
    xbox = json.dumps(json.loads((HERE / "xbox_picks.json").read_text()),ensure_ascii=False)
    covers = json.dumps(json.loads((HERE / "cloud_covers.json").read_text()))
    text = change(text, "const homeScreen=window.ZConsole", "const cloudCovers="+covers+";\nconst lunaPicks="+picks+
                  ".map(([key,name,path,hi,bg])=>({id:'luna-'+key,name,hi,bg,productId:path.split('/')[1],kind:'Luna',provider:'luna',search:'Amazon Luna'}));\n"+
                  "const xboxPicks="+xbox+".map(([key,name,path,hi,bg])=>({id:'pick-'+key,name,hi,bg,productId:path.split('/')[0],kind:'Xbox',provider:'xbox',search:'Xbox Cloud'}));\nconst homeScreen=window.ZConsole")
    text = change(text, "window.ZConsole=({get,btn,", "window.ZConsole=({streams,get,btn,")
    text = change(text, "window.ZConsole({get,btn,", "window.ZConsole({streams:()=>osStreams,get,btn,")
    text = change(text, "cloudGames.map(cloud).join('')", "streams().homeTitles(cloudGames,cloud)")
    text = change(text, "function home(){return homeScreen.home()}", "function home(){queueMicrotask(()=>{osStreams.refresh();osSessions.homeEntered?.()});return homeScreen.home()}")
    text = change(text, "function logged(id){recent=", "function logged(id){osStreams.stamp(id);recent=")
    text = change(text, "case 'clear':fav=[];recent=[];", "case 'clear':osStreams.forget();fav=[];recent=[];")
    text = change(text, "<h2>Schnellstart</h2>'+btn('page:1','Bibliothek '+ico('arrow'),'link')", "'+streams().heading()")
    text = change(text, "fast.map(quick).join('')", "streams().shortcuts(fast,quick)")
    text = change(text, "esc(source)+'</small></span>'+ico('play')", "esc(a.source||source)+'</small></span>'+ico('play')")
    text = change(text, """class="console-quick" data-item="'+esc(a.id)+'" data-action="run">""",
                  """class="console-quick" data-item="'+esc(a.id)+'" data-action="'+(a.action||'run')+'">""")
    text = change(text, '<h2>Cloud-Spiele</h2>', '<h2>Neu &amp; empfohlen</h2>')
    text = change(text, "'Alle '+catalog.filter(a=>a.kind==='Stream').length+' ansehen '", "'Cloud-Spiele '")
    text = change(text, "))),catalog.filter(a=>a.kind==='Stream'),", "))),[...lunaPicks,...xboxPicks,...catalog.filter(a=>a.kind==='Stream'),...osDiscovery.extra()],")
    text = change(text, "if(a.kind==='Stream')return homeScreen.cloud(a);", "if(a.provider)return osStreams.tile(a);if(a.kind==='Stream')return homeScreen.cloud(a);")
    text = change(text, "Eine Kachel öffnet direkt die Xbox-Spielseite. Melde dich dort an. Gerät, Lizenz und Tarif bestimmen, ob du spielen kannst.", "RT zum Reiter Neuheiten · Wähle eine Spielseite. Der Anbieter prüft Region, Gerät und Abo. Ein Wechsel kann das aktuelle Spiel beenden.")
    text = change(text, "const cloudViews=['Dienste','Spiele','Eigene Käufe'];",
                  (HERE / 'cloud_discovery.js').read_text() + "\n" + (HERE / 'stream_shelf.js').read_text() +
                  "\nconst cloudViews=['Dienste','Spiele','Eigene Käufe','Meine Cloud','Neuheiten'];")
    text = change(text, "function cloudCards(){", "function cloudCards(){\n if(cloudPage===4)return osDiscovery.cards();\n if(cloudPage===3)return osStreams.cards();")
    heads = "const heads=[1,0,2].map(i=>btn('cloud:'+i,cloudViews[i],i===cloudPage?'active':'')).join('');"
    text = change(text, heads, "queueMicrotask(osDiscovery.enter);\n if(cloudPage===3)queueMicrotask(()=>osStreams.refresh());\n " +
                  heads.replace("[1,0,2]", "[1,4,0,3,2]") + "\n if(cloudPage===4)return osDiscovery.view(heads);")
    text = change(text, "function cloudAction(id){", """function cloudAction(id){
 if(id.startsWith('news-')||id.startsWith('post-')||id==='article')return osDiscovery.open(id);
 if(id.startsWith('new-')||id.startsWith('buffer')||id==='luna'||id==='more'||id.startsWith('pick-')||id==='tiles'||id.startsWith('set-')||id.startsWith('luna-')||id==='clear'||id==='refresh'||id.startsWith('recent-'))return osStreams.open(id);""")
    text = change(text, "async function hostAPI(endpoint,body,signal){", """async function hostAPI(endpoint,body,signal){
  if(endpoint==='launch'&&body?.id?.startsWith('screen:')){
    body={...body,id:osStreams.launchId(body.id)};
  }""")
    text = change(text, "btn('cloud:gta','GTA VI','plain')+",
                  "(cloudPage===0?btn('cloud:luna-check','Luna-Browser prüfen','plain')+btn('cloud:buffer','Stream einstellen','plain'):btn('cloud:gta','GTA VI','plain'))+")
    text = change(text, "cloudPage===1?'Spiel suchen …'", "cloudPage===1||cloudPage===3?'Spiel suchen …'")
    text = change(text, "btn('retro:launch:xbox_all','Xbox-Katalog','plain')+", """(cloudPage===3?btn('cloud:tiles','Luna auf Startseite','plain')+btn('cloud:refresh','Aktualisieren','plain')+btn('cloud:clear','Liste leeren','plain'):
 btn('retro:launch:xbox_all','Xbox-Katalog','plain')+""")
    text = change(text, "btn('retro:guide',ico('info')+' Einrichtung','link')+'</div>'+",
                  "btn('retro:guide',ico('info')+' Einrichtung','link'))+'</div>'+")
    text = change(text, "Ein Kauf allein garantiert keinen Cloud-Zugang.'",
                  "Ein Kauf allein garantiert keinen Cloud-Zugang.',\n  'Zuletzt geöffnete Spielseiten dieser Sitzung. Erkannte Spielstarts bleiben auf dem Gerät. Vor dem Kontowechsel Liste leeren. Online-Spiele können weiterlaufen.'")
    text = change(text, "(cloudPage+(key==='rt'?1:2))%3", "[1,4,0,3,2][([1,4,0,3,2].indexOf(cloudPage)+(key==='rt'?1:4))%5]")
    text = change(text, "cloudPage=[0,1,2].includes", "cloudPage=[0,1,2,3,4].includes")
    text = text.replace("a.source==='sd'?' · SD':", "a.source==='usb'?' · USB':a.source==='sd'?' · SD':")
    text = change(text, "if(!packed)options.push(['art:game:'+a.id,'Cover auswählen']);",
                  """if(osN64.supports(a))options.push(['os:n64:check:'+a.id,'N64 · Bild und Ton']);
 if(!packed)options.push(['art:game:'+a.id,'Cover auswählen']);""")
    text = change(text, "async function via(a,key){", "async function via(a,key,n64Choice){")
    text = change(text, "const res=await hostAPI('rom',{id:a.id,emulator:em.id,...(em.core?{core:em.core}:{})});",
                  "const res=await hostAPI('rom',{id:a.id,emulator:em.id,...(em.core?{core:em.core}:{}),...osN64.settings(a,em,n64Choice)});")
    text = change(text, "if(res.ok){logged(a.id);close();return}", "if(res.ok){logged(a.id);close();return true}")
    text = change(text, "dialog(em.name,why,[['retro:scan','Neu prüfen']",
                  "dialog(em.name,why,[...(osN64.supports(a)&&em.core==='mupen64plus_next'?[['os:n64:check:'+a.id,'N64 · Bild und Ton']]:[]),['retro:scan','Neu prüfen']")
    profile = "if(host==='linux')options.push(['quality:title:'+a.id,'Spielprofil']);"
    text = change(text, profile, profile + "\n if(romErase.local(a))options.push(['os:rom-erase:'+a.id,'Vom Gerät löschen']);")
    # OS library shortcut. Do not change Select inside games, modals, or the desktop launcher.
    text = change(text, "if(key==='select')return quality.action('title:'+idOf(selection));",
                  "if(tab===1&&!pcOpen&&key==='select')return romErase.shortcut(selection);\n"
                  " if(key==='select'||key==='profile'||(tab===1&&!pcOpen&&key==='rs'))return quality.action('title:'+idOf(selection));")
    text = change(text, "const key=map[e.key];if(!key)return;",
                  "const key=tab===1&&!pcOpen&&e.key==='F1'?'profile':map[e.key];if(!key)return;")
    text = change(text, "if(tab===0&&modal.hidden&&!pcOpen){", """if(tab===1&&modal.hidden&&!pcOpen){
   const mini=$('footer .mini');
   if(mini)mini.textContent=romErase.target(el)?'Select · Löschen    R3 · Spielprofil':searchField()?'Y · Suche öffnen':'Gedrückt halten für Favoriten';
 }
 if(tab===0&&modal.hidden&&!pcOpen){""")
    # Keep the save and its backup for cartridges reimported with the same content ID.
    text = change(text, """const forget=id=>transaction(['titles','data','states'],'readwrite',s=>{
   for(const table of ['data','titles','states'])s(table).delete(id);
   s('states').delete([id,'previous']);""", """const forget=id=>transaction(['titles','data'],'readwrite',s=>{
   for(const table of ['data','titles'])s(table).delete(id);""")
    text = change(text, "return dialog('Eintrag entfernen?',arg.startsWith('cart:')?'Die interne Kopie und ihr GALAXIO-Spielstand werden gelöscht. Die Originaldatei bleibt erhalten.'",
                  "return dialog('Spiel löschen?',arg.startsWith('cart:')?'Die interne Kopie von „'+(a?.name||'Spiel')+'“ wird gelöscht. Spielstand und Originaldatei bleiben erhalten.'")
    # Keep all native app entry points (including library, favourites and setup)
    # inside the controller-driven OS until the user expressly starts a session.
    text = change(text, "</style>\n</head>", (HERE / "living_room.css").read_text() + "</style>\n</head>")
    text = change(text, "function settings(){\n const row=",
                  (HERE / "living_room.js").read_text() + "\nfunction settings(){\n const row=")
    text = change(text, "if(action.startsWith('remote:'))return remote.action(action.slice(7));",
                  "if(action.startsWith('room:'))return osRoom.action(action.slice(5));\n if(action.startsWith('remote:start:')&&osRoom.manages(action.slice(13)))return osRoom.load(action.slice(13));\n if(action.startsWith('remote:'))return remote.action(action.slice(7));")
    text = change(text, "if(host==='linux'&&a.kind==='Emulator'&&a.native){",
                  "if(osRoom.manages(id))return osRoom.load(id);\n if(host==='linux'&&a.kind==='Emulator'&&a.native){")
    text = change(text, "async function openExternal(id,url){",
                  "async function openExternal(id,url){\n if(osRoom.manages(id)){await osRoom.load(id);return false}")
    text = change(text, "let displayName=a.name;", "let displayName=osRoom.label(a);")
    text = change(text, "btn('retro:configure:'+group,'Einstellungen','plain')",
                  "btn('retro:configure:'+group,'Spieloptionen','plain')")
    text = replace_part(text, "  case 'configure':", "  case 'emulator':",
                        "  case 'configure':return osRoom.consolePanel(arg);\n")
    text = change(text, "Nach der ersten Kopplung wählst du dein Gerät im jeweiligen Programm. Zurück mit Super + Z oder L1 + R1 + Start.",
                  "Wähle eine Verbindung und merke dir das Ziel auf diesem Gerät. Mit PS oder Guide kommst du zurück. Eine offene Verbindung kannst du hier fortsetzen.")
    text = change(text, "Öffne Moonlight und wähle den PC aus. Falls er fehlt, füge ihn über seine lokale IP-Adresse hinzu.",
                  "Wähle Gaming-PC. Trage unter IPv4 im Heimnetz die Adresse des PCs ein und drücke „PC koppeln“.")
    text = change(text, "Gib die angezeigte PIN in Sunshine auf dem PC ein. Wähle danach ein Spiel oder den Desktop in Moonlight.",
                  "Gib die PIN aus Moonlight in Sunshine auf dem PC ein. Wähle danach in GALAXIO unter Programm den Desktop oder gib den exakten Spielenamen aus Sunshine ein.")
    text = change(text, "Teste zunächst 720p bei 60 Bildern pro Sekunde.", "Teste am Pi zuerst 720p mit 30 Bildern pro Sekunde.")
    text = change(text, "Wähle deine Xbox aus. Schließe für Spiele einen kompatiblen Controller an.",
                  "Stick bewegt den Zeiger, A/Kreuz klickt. View/Share öffnet die Tastatur. L1/R1 wechselt das Feld. Wähle deine Xbox. Bei laufendem Video geht die Steuerung ans Spiel.")
    text = change(text, "Die Sitzung läuft beim Anbieter. Die Unterstützung hängt von Browser und Gerät ab.",
                  "Bei Bedarf View + Menü oder Share + Options 1,2 Sekunden halten, um zwischen Web und Spiel zu wechseln. Home führt zu GALAXIO.")
    text = change(text, "if(!packed)options.push(['art:game:'+a.id,'Cover auswählen']);",
                  """if(preferred?.armEngine||['retroarch','ppsspp','dolphin','mednafen'].includes(preferred?.id))
   options.push(['games:graphics:'+a.id,'Grafik für dieses Spiel']);
 if(!packed)options.push(['art:game:'+a.id,'Cover auswählen']);""")
    # The OS parks an internal game in memory rather than constructing a second engine.
    text = change(text, "const osSystem=(()=>{", (HERE / 'game_sessions.js').read_text() + "\nconst osSystem=(()=>{")
    text = change(text, "   active={\n     key(k,down){", """   active={
     id:'internal',game:item.id,name:item.name,kind:'local',
     park(){if(busy||switching)return false;pause(true);root.hidden=true;return true},
     resume(){root.hidden=false;pause(false)},
     end(){stop()},
     key(k,down){""")
    text = change(text, 'get active(){return active}', "get active(){return document.getElementById('console')?.hidden?null:active}")
    text = change(text, 'window.jetInput=null;window.jetStop=null;', 'window.jetInput=null;window.jetStop=null;window.jetSession=null;')
    text = change(text, 'window.jetInput=input;window.jetStop=close;', """window.jetInput=input;window.jetStop=close;
    window.jetSession={
      id:'internal',game:'jet',name:'Jetstrom',kind:'local',
      park(){pause();canvas.hidden=true;window.jetInput=null;return true},
      resume(){canvas.hidden=false;window.jetInput=input;canvas.focus({preventScroll:true});if(mode==='pause')play()},
      end:close
    };""")
    text = change(text, "async function startCart(a){", """async function startCart(a,checkpoint){
 if(!a||!premiumFamily.allowed(a)||!await osSessions.guard(a.id)||!premiumFamily.allowed(a))return;
 if(checkpoint&&!checkpoint.form.isConnected)return;
 osSessions.setLoading(true);
 try{return await openCart(a,checkpoint)}finally{osSessions.setLoading(false)}
}
async function openCart(a,checkpoint){""")
    text = change(text, "   quality.begin(id);logged(id);$('#frame').inert=true;window.jetStart(", """   if(!await osSessions.guard(id))return;
   quality.begin(id);logged(id);$('#frame').inert=true;window.jetStart(""")
    text = change(text, " if(!em)return romMenu(a);\n let why=", " if(!em)return romMenu(a);\n if(!await osSessions.guard(a.id))return;\n if(await osGameClock.offer({kind:'rom',id:a.id,key:em.key,n64:osN64.settings(a,em,n64Choice).n64||'auto'}))return;\n let why=")
    text = change(text, "   const res=await hostAPI('launch',{id});\n   if(!res.ok)", """   if((cloud||id==='steam'||/^(steam|wine|game):/.test(id))&&!await osSessions.guard(id))return false;
   const res=await hostAPI('launch',{id});
   if(!res.ok)""")
    text = change(text, "if(action.startsWith('free:'))", "if(action.startsWith('session:'))return osSessions.action(action.slice(8));\n if(action.startsWith('free:'))")
    text = change(text, """$('footer').innerHTML='<div class="mini">""", """$('footer').innerHTML='<button hidden id="os-playing" data-action="session:show"></button><div class="mini">""")
    text = change(text, " const scrollView=$('.pc-scroll')", " osSessions.paint();\n const scrollView=$('.pc-scroll')")
    text = change(text, "if(b===selection||b.closest('footer'))", "if(b===selection||b.closest('footer')&&b.id!=='os-playing')")
    text = change(text, "if(selection&&!selection.closest('footer'))selection.click()", "if(selection&&(!selection.closest('footer')||selection.id==='os-playing'))selection.click()")
    text = change(text, "const steam=/^steam:", "if(!r?.menu){await osSessions.refresh(true);return}\n   const steam=/^steam:")
    text = change(text, "transfers.boot();", "transfers.boot();osSessions.refresh();")
    # Store only in the OS. Leave the existing catalogue and standalone apps unchanged.
    extra = ("premium_stats", "premium_cup", "premium_saves", "premium_profiles", "premium_graphics",
             "premium_rewind", "premium_capture", "premium_family", "premium_backup",
             "premium_multi", "premium_quick", "premium_achievements", "premium_pad_pro",
             "premium_monitor", "premium_remote_pro", "premium_race", "premium_lan",
             "premium_smart", "premium_pass", "premium_timeline", "premium_friends", "premium_peer", "premium_core",
             "premium_arena", "premium_pcparty", "premium_share", "premium")
    styles = "\n".join((HERE / (name + ".css")).read_text() for name in
                       ("premium_stats", "premium_cup", "premium", "premium_capture", "premium_family",
                        "premium_monitor", "premium_remote_pro", "premium_share"))
    import base64
    import premium_duel
    import native_games
    text = change(text, "__ZOCKO_GAME_COVERS__", json.dumps(game_covers(native_games.GAMES)))
    scripts = "\n".join((HERE / (name + ".js")).read_text() for name in extra)
    scripts = change(scripts, "__ZOCKO_ORBIT_DUEL__", base64.b64encode(premium_duel.cartridge()).decode("ascii"))
    text = change(text, "img-src data: https://shared.fastly.steamstatic.com",
                  "media-src blob:; img-src data: blob: https://shared.fastly.steamstatic.com")
    text = change(text, 'async function exportFile(bytes,system,state){', 'async function premiumFile(bytes,system,state){')
    text = change(text, 'requireState(text.length<=limit);', '''requireState(text.length<=limit);
   return text;
 }
 async function exportFile(bytes,system,state){
   const text=await premiumFile(bytes,system,state);''')
    text = change(text, 'window.Retro={preview,cover,',
                  'window.Retro={premiumDB:db,premiumFile,premiumImport:importFile,preview,cover,')
    text = change(text, "const id=item.saveId||item.id;",
                  "const id=window.zockoSaveOwner(item.saveId||item.id);")
    text = change(text, "function start(item,bytes,exit){", "function start(item,bytes,exit,checkpoint){")
    text = change(text, "if(error)dialog('Emulation gestoppt',error);\n   });",
                  "if(error)dialog('Emulation gestoppt',error);\n   },checkpoint?.state);")
    text = change(text, "   if(!modal.hidden)close();\n   if(Retro.active||window.jetInput)return;",
                  """   if(checkpoint&&(!checkpoint.form.isConnected||!premium.active()||premiumFamily.locked()))return;
   if(!modal.hidden)close();
   if(Retro.active||window.jetInput)return;""")
    text = change(text, "let running=true,paused=false,sound=false,last=null,request,slot=0,busy=false,switching=false;",
                  """if(checkpoint!==undefined){
     try{
       engine.load(checkpoint);
       for(const key of activeKeys)engine.input(key,false);
     }catch(error){engine.destroy?.();throw error}
   }
   let running=true,paused=false,sound=false,last=null,request,slot=0,busy=false,switching=false;""")
    text = change(text, 'await saveWithBackup(id,engine.save());', '''const saved=engine.save();
         await saveWithBackup(id,saved);
         if(running){
           window.zockoPremiumBackup?.(item,bytes,()=>saved);
           window.zockoTimeline?.(item,saved,bytes);
         }''')
    text = change(text, "const controls=Array.from(panel.querySelectorAll('button'));",
                  """const familyClock=window.zockoFamily?.attach(panel,notice,()=>pause(true));
   const perfHud=familyClock?null:window.zockoPerf?.attach(root,panel,notice);
   const tv=ownChip||familyClock?null:window.zockoPremiumTV?.(root,screen,panel,()=>pause(true),notice);
   const rewind=window.zockoRewind?.(item,engine,panel,notice,state=>restore(state,true));
   const capture=window.zockoFamily?.locked()?null:window.ZCapture?.attach({root,screen,item,notice,resume:()=>pause(false)});
   const controls=Array.from(panel.querySelectorAll('button'));""")
    text = change(text, "engine.frame(present);last+=period;count++;",
                  "engine.frame(present);last+=period;count++;rewind?.frame(period);")
    text = change(text, "find('small').textContent='';", "find('small').textContent='';rewind?.pause();capture?.stop();")
    text = change(text, "if(fn==='cover'&&own){", """if(fn==='rewind5'||fn==='rewind10')return rewind?.jump(fn);
     if(fn==='capture-shot'||fn==='capture-clip')return capture?.action(fn);
     if(fn==='cover'&&own){""")
    text = change(text, "function restore(state){\n     engine.load(state);",
                  "function restore(state,rewinding=false){\n     engine.load(state);\n     if(!rewinding)rewind?.reset();")
    text = change(text, "engine.destroy?.();active=null;root.remove();exit(error);",
                  """if(!error&&engine.save){
       let state;
       const snapshot=()=>state??=engine.save();
       window.zockoPremiumBackup?.(item,bytes,snapshot);
       window.zockoQuick?.finish(item,bytes,snapshot);
     }
     perfHud?.dispose();familyClock?.dispose();rewind?.dispose();capture?.dispose();engine.destroy?.();active=null;root.remove();exit(error);
     window.zockoFamily?.returned(error);""")
    text = change(text, "if(!running||paused===value)return;", """if(!running||paused===value)return;
     if(!value&&familyClock?.expired())return notice('Tageszeit verbraucht. Bitte zum Menü zurückkehren.');
     familyClock?.tick();""")
    text = change(text, "const stat=frames.sample(now);", "const stat=frames.sample(now);if(stat)perfHud?.record(stat);")
    text = change(text, "if(fn==='metrics'){", """if(fn==='perf-hud'&&paused)return perfHud?.toggle();
     if(fn==='tv'&&paused&&tv)return tv();
     if(fn==='metrics'){""")
    # Keep the original local keys for the shared library, including before receipt verification.
    text = change(text, "const read=(key,d)=>", """let premiumSlot=0;
const playerKey=key=>'zocko.'+(premiumSlot&&['favorites','recent','playedAt','premiumLayout','tvPicture'].includes(key)?'player.'+premiumSlot+'.':'')+key;
const read=(key,d)=>""")
    text = change(text, "localStorage.getItem('zocko.'+key)", "localStorage.getItem(playerKey(key))")
    text = change(text, "localStorage.setItem('zocko.'+key,JSON.stringify(v))", "localStorage.setItem(playerKey(key),JSON.stringify(v))")
    text = change(text, '</head>', '<style>' + styles + '</style>\n</head>')
    text = change(text, "const osSystem=(()=>{", scripts + "\nconst osSystem=(()=>{")
    text = change(text, "const keyDown=key=>{", "const keyDown=key=>{\n if(premiumFamily.control(key))return;")
    text = change(text, "async function act(action,el){", """async function act(action,el){
 if(premiumFamily.locked()&&!premiumFamily.childAction(action,el))return;""")
    text = change(text, "function previewRoute(){", "function previewRoute(){\n if(premiumFamily.locked())return;")
    text = change(text, "if(osInputs.back())return;", "if(osInputs.back()||premium.back())return;")
    text = change(text, "if(osInputs.move(key)||osSystem.move(key))return;",
                  "if(osInputs.move(key)||osSystem.move(key)||premium.move(key))return;")
    text = change(text, """ico('pad')+'<span>Spieler 1</span>""",
                  """ico('pad')+'<span>'+esc(premiumProfiles.name(premiumSlot||1))+'</span>""")
    text = change(text, "if(action.startsWith('session:'))", """if(action.startsWith('premium:'))return premium.action(action.slice(8));
 if(action.startsWith('pstats:'))return premium.stats(action.slice(7));
 if(action.startsWith('session:'))""")
    text = change(text, "transfers.boot();osSessions.refresh();",
                  "transfers.boot();osSessions.refresh();premium.boot();")
    text = change(text, "<h2>Retro Store</h2>", """<h2>GALAXIO Store</h2>'+btn('localstore:free','Kostenlose Spiele','zs-free')+btn('localstore:premium','Premium-Spiele','zs-premium')+btn('premium:home',ico('star')+' Premium','zp-entry')+'""")
    text = change(text, ":'Spiel auswählen')+'</div>'+",
                  ":streams().player()||'Spiel auswählen')+'</div>'+")
    text = change(text, "window.ZConsole({streams:()=>osStreams,", """window.ZConsole({streams:()=>({
   homeTitles:osStreams.homeTitles,
   player:()=>premiumProfiles.badge(),
   resume:()=>premiumQuick.latest(),
   shortcuts:(fast,quick)=>premium.shortcuts(quick)||osStreams.shortcuts(fast,quick),
   heading:()=>premium.heading()||osStreams.heading()
 }),""")
    text = change(text, "function banner(s){\n   const poster=s?.item", """function banner(s){
   s=s||streams().resume();
   const poster=s?.item""")
    # Record actual completed events, never frames from detached previews.
    text = change(text, "function logged(id){osStreams.stamp(id);",
                  "function logged(id){premiumAwards.launched(id);osStreams.stamp(id);")
    for marker, event in (("times[index]=ticks;best[index]=Math.min(best[index]??Infinity,ticks);",
                           "'race',index,ticks<=track.target*60"),
                          ("scores[index]=shots.length;wait=20;state='sunk';", "'golf',index,shots.length===1"),
                          ("phase=index===stages.length-1?'won':'clear';", "'jump',index,phase==='won'")):
        text = change(text, marker, marker + "if(canvas.isConnected)window.zockoAwards?.event(" + event + ");")
    import premium_pad_pro
    import premium_race
    text = premium_race.install(text, change)
    text = premium_pad_pro.install(text, change)
    import premium_link_player
    text = premium_link_player.install(text, change)
    text = change(text, "if(window.zockoFamily?.locked()){Retro.active?.key('menu',true);return}",
                  "if(premiumShare.homeKey())return;\n   if(window.zockoFamily?.locked()){Retro.active?.key('menu',true);return}")
    text = change(text, "if(premiumFamily.control(key))return;",
                  "if(premiumFamily.control(key)||premiumShare.down(key))return;")
    text = change(text, "const keyUp=key=>{heldGameKeys.delete(key);",
                  "const keyUp=key=>{if(premiumShare.up(key))return;heldGameKeys.delete(key);")
    text = change(text, "window.padBack=()=>Retro.active?",
                  "window.padBack=()=>premiumShare.back()?true:Retro.active?")
    text = change(text, "isGame:()=>!!Retro.active||",
                  "isGame:()=>premiumShare.playing()||!!Retro.active||")
    return text


def install(target):
    server = target / "linux/launcher.py"
    ui = target / "web/index.html"
    keeper = target / "download-keeper"
    keeper.mkdir(exist_ok=True)
    for name in ("manifest.json", "worker.js", "transfer.html", "transfer.js"):
        shutil.copyfile(HERE / "download-keeper" / name, keeper / name)
    for helper in ("game_sessions", "game_clock", "web_actions", "web_display", "web_navigation", "hardware", "hardware_manager", "device_profile", "pc_3d", "pc_scene", "video_driver", "hdmi_test", "remote_pc", "remote_ps", "remote_play", "psn_lookup", "ps_pair", "downloads", "download_progress", "transfers", "emulator_pads", "live_pads", "pro_recovery", "pad_translation", "virtual_pad", "dolphin_pads", "native_pads", "player_slots", "pad_measure", "audio_output", "gaming", "native_games", "zocko_games", "ports", "game_graphics", "retro_graphics", "standalone_graphics", "steam_requirements", "rom_import", "rom_share", "rom_delete", "rom_inbox", "rom_sources", "rom_usb", "usb_games", "measurement_usb", "measurement_watch", "measurement_copy", "n64_session", "n64_file", "n64_unpack", "n64_zip", "n64_archive", "boost", "pc_fan", "cloud_boost", "cloud_gpu", "cloud_memory", "link_speed", "net_probe", "xbox", "xbox_disc", "stream_router", "stream_session", "stream_performance", "stream_bridge", "stream_library", "cloud_news", "cloud_titles", "console_report"):
        shutil.copyfile(HERE / (helper + ".py"), server.with_name(helper + ".py"))
    for module in ("aschorbit.py", "studio_games.py", "game_package.py", "kardyron.py", "zge_live.py"):
        shutil.copyfile(HERE / module, server.with_name(module))
    # Trust is provisioned in the OS, never taken from the removable volume.
    publisher = HERE / "game-publisher.pub"
    dest = server.with_name(publisher.name)
    dest.unlink(missing_ok=True)
    if publisher.exists() or publisher.is_symlink():
        if publisher.is_symlink() or not publisher.is_file() or publisher.stat().st_size > 8192:
            raise ValueError("Ungültiger Spieleschlüssel.")
        data = publisher.read_bytes()
        checked = subprocess.run(["openssl", "rsa", "-pubin", "-pubout"], input=data,
                                 capture_output=True, timeout=10)
        if checked.returncode or checked.stdout != data or not data:
            raise ValueError("Nur den öffentlichen RSA-Spieleschlüssel im PEM-Format einbinden.")
        size = subprocess.run(["openssl", "rsa", "-pubin", "-noout", "-text"], input=data,
                              capture_output=True, timeout=10, check=True).stdout.splitlines()[0]
        if size not in (b"Public-Key: (3072 bit)", b"Public-Key: (4096 bit)"):
            raise ValueError("RSA-Spieleschlüssel mit 3072 oder 4096 Bit erforderlich.")
        dest.write_bytes(data)
    shutil.copyfile(HERE.parents[1] / "nativecores/probe_n64.py", server.with_name("probe_n64.py"))
    shutil.copyfile(HERE / "retroarch-play.cfg", server.with_name("retroarch-play.cfg"))
    shutil.copyfile(HERE / "xbox_picks.json", server.with_name("xbox_picks.json"))
    shutil.copyfile(HERE / "luna.json", server.with_name("luna.json"))
    server.with_name("stream_bridge.py").chmod(0o755)
    server.with_name("web_navigation.py").chmod(0o755)
    shutil.copyfile(HERE / "steam_minimum.json", server.with_name("steam_minimum.json"))
    shutil.copyfile(HERE.parent / "android/android_boot.py", server.with_name("android_boot.py"))
    # Keep the optional Store modules independent of the OS controller list.
    for helper in ("premium_service", "premium_graphics", "premium_backup", "premium_usb",
                   "premium_monitor", "premium_remote_pro", "premium_lan", "premium_link",
                   "premium_online", "premium_core", "premium_retro_worker"):
        shutil.copyfile(HERE / (helper + ".py"), server.with_name(helper + ".py"))
    source = backend(server.read_text())
    page = frontend(ui.read_text())
    # Match the actual filenames supplied by Alpine's Beetle builds.
    catalog = target / "linux/catalog.json"
    records = json.loads(catalog.read_text())
    # The OS integrates Remote Play itself. Keep desktop install guidance on desktop only.
    for app in records["apps"]:
        if app["id"] in ("chiaki_help", "chiaki"):
            def encode(row):
                return json.dumps(row, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
            before = encode(app)
            if app["id"] == "chiaki_help":
                app["name"] = "PlayStation Remote Play"
            else:
                app["info"] = "Öffne Remote → PlayStation, wähle deine Konsole und gib PSN-Name und Kopplungs-PIN ein."
            page = change(page, before, encode(app))
    # These are optional native installations in GALAXIO OS only. Keep the
    # personal and SD library allowlists identical to the UI catalogue.
    consoles = [dict(id=key, name=name, group="Microsoft", ext=["iso"], cores=[], emulators=[app])
                for key, name, app in (("xbox", "Xbox", "xemu"), ("xbox360", "Xbox 360", "xenia"))]
    records["systems"].extend(consoles)
    page = change(page, "const profiles=systems;", "systems.push(..." + json.dumps(consoles, ensure_ascii=False) + ");\nconst profiles=systems;")
    systems = {row["id"]: row for row in records["systems"]}
    # Restrict the OS catalog to the actual Play! and Citra file interfaces.
    for key, formats in (("n64", ["n64","v64","z64","zip","7z"]), ("ps2", ["iso","cue","chd","cso","elf","isz"]), ("3ds", ["3ds","3dsx"])):
        old = json.dumps(systems[key]["ext"], separators=(",", ":"))
        systems[key]["ext"] = formats
        page = change(page, '"ext":' + old, '"ext":' + json.dumps(formats, separators=(",", ":")))
    for key, core in (("snes", "mednafen_snes"), ("psx", "mednafen_psx")):
        cores = systems[key]["cores"]
        old = json.dumps(cores, separators=(",", ":"))
        if core not in cores:
            cores.append(core)
            page = change(page, '"cores":' + old, '"cores":' + json.dumps(cores, separators=(",", ":")))
    # Use the same default in the UI and the native launch path. An explicit
    # per-game or system choice still wins. The older Beetle core crashed on
    # unload in our ARM test and failed the 0x20/0x05 DSP probe.
    cores = systems["snes"]["cores"]
    old = json.dumps(cores, separators=(",", ":"))
    cores.remove("bsnes")
    cores.insert(0, "bsnes")
    page = change(page, '"cores":' + old, '"cores":' + json.dumps(cores, separators=(",", ":")))
    compile(source, str(server), "exec")
    catalog.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    server.write_text(source)
    ui.write_text(page)
    shutil.copyfile(HERE / "zocko_os.py", server.with_name("zocko_os.py"))
    shutil.copyfile(HERE / "zocko_bluetooth.py", server.with_name("zocko_bluetooth.py"))
    for name in ("zocko_cores.py", "provenance.json"):
        shutil.copyfile(HERE.parent / "extra-cores" / name, server.with_name(name))
    for name in ("zocko_deck.py", "steam_game.py", "arm_steam.py", "steam_account.py", "flathub.flatpakrepo"):
        shutil.copyfile(STEAM / name, server.with_name(name))


if __name__ == "__main__":
    install(Path(sys.argv[1]))
