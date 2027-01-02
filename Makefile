.DEFAULT_GOAL := ui
.PHONY: covers ui web-player preview test test-ui test-java android deb sd release

covers:
	python3 -B packaging-tools/covers.py

ui:
	python3 -B build.py

web-player: ui
	python3 -B packaging-tools/web-cores.py build/site/spielen/cores
	python3 -B packaging-tools/web-ps2.py build/site/spielen/ps2
	python3 -B packaging-tools/web-pages.py build/site/spielen

preview: ui
	python3 linux/launcher.py --windowed

.PHONY: test-store
test-store: ui
	node os/menu/test_premium_stats.js
	node os/menu/test_premium_cup.js
	node os/menu/test_premium_saves.js
	node os/menu/test_premium_rewind.js
	node os/menu/test_premium_pad_pro.js
	python3 -B os/menu/test_premium_monitor.py
	python3 -B os/menu/test_premium_remote_pro.py
	python3 -B os/menu/test_premium_lan.py
	python3 -B os/menu/test_premium_link.py
	python3 -B os/menu/test_premium_online.py
	node --test commerce/party.test.mjs
	python3 -B os/menu/test_premium_core.py
	python3 -B os/menu/test_premium_retro_worker.py
	node os/menu/test_premium_capture.js
	python3 -B os/menu/test_premium_backup.py
	python3 -B os/menu/test_premium_usb.py
	python3 -B os/menu/test_premium_api.py
	python3 -B os/menu/test_premium_graphics.py
	python3 -B os/menu/test_game_graphics.py
	python3 -B os/menu/test_premium_service.py
	ZOCKO_TEST_OS=1 node --test commerce/test.mjs
	python3 -B os/menu/check_premium.py
	python3 -B os/menu/check_premium_family.py
	python3 -B os/menu/check_premium_remote_pro.py
	python3 -B os/menu/check_premium_pad_pro.py
	python3 -B os/menu/check_premium_monitor.py
	python3 -B os/menu/check_premium_achievements.py
	python3 -B os/menu/check_premium_progress.py
	python3 -B os/menu/check_premium_race.py
	python3 -B os/menu/check_premium_timeline.py
	python3 -B os/menu/check_premium_pass.py
	python3 -B os/menu/check_premium_lan.py
	python3 -B os/menu/check_premium_link_player.py
	python3 -B os/menu/check_premium_peer.py
	python3 -B os/menu/check_premium_share.py
	python3 -B os/menu/check_premium_arena.py
	python3 -B os/menu/check_premium_pcparty.py
	python3 -B os/menu/check_premium_developer.py
	python3 -B os/menu/check_premium_group.py
	python3 -B os/menu/check_premium_core.py
	python3 -B os/menu/check_premium_smart.py
	python3 -B os/menu/check_premium_friends.py
	python3 -B os/menu/check_premium_rewind.py
	python3 -B os/menu/check_premium_capture.py
	python3 -B os/menu/check_premium_backup.py
	python3 -B tests/check_store.py

test: ui
	python3 -B tests/check_brand_compat.py
	python3 -B -m unittest discover -s linux -v
	cmp web/index.html android/assets/index.html
	python3 -B os/test_ota.py
	python3 -B os/test_rollback.py
	python3 -B os/retro-runtime/test_runtime.py RuntimeTests.test_wrapper_keeps_paths_and_drops_inherited_library_environment
	python3 -B android/tests/check_webscreen.py
	python3 -B os/test_usb_update.py
	python3 -B os/test_pad.py
	python3 -B os/test_start_cover.py
	python3 -B os/test_browser_pad.py
	python3 -B os/test_controller_xorg.py
	python3 -B os/test_browser_input.py
	python3 -B os/test_browser_commands.py
	python3 -B os/test_web_keyboard.py
	python3 -B os/test_keyboard_window.py
	python3 -B os/test_keyboard_mode.py
	python3 -B os/menu/test_web_display.py
	python3 -B os/menu/test_web_actions.py
	python3 -B os/menu/test_web_navigation.py
	node os/menu/test_web_navigation.js
	node os/menu/test_single_page.js
	node os/menu/test_steam_web.js
	python3 -B os/steam/test_steam_game.py
	python3 -B os/menu/test_downloads.py
	python3 -B os/menu/test_download_progress.py
	node os/menu/test_download_keeper.js
	python3 -B os/intro/test_boot.py
	python3 -B os/test_nintendo.py
	python3 -B os/test_wiiled.py
	python3 -B os/menu/check.py .
	python3 -B os/menu/test_player_slots.py
	node os/menu/test_players.js
	node os/menu/test_menu_input.js
	python3 -B os/menu/test_pad_measure.py
	python3 -B os/menu/test_audio_output.py
	python3 -B os/extra-cores/test_cores.py
	python3 -B os/extra-cores/test_xbox_sources.py
	python3 -B os/extra-cores/test_prepare_image.py
	python3 -B os/menu/test_bluetooth.py
	python3 -B os/menu/test_emulator_pads.py
	python3 -B os/menu/test_pad_translation.py
	python3 -B os/menu/test_live_pads.py
	python3 -B os/menu/test_native_pads.py
	python3 -B os/menu/test_dolphin_pads.py
	python3 -B os/menu/test_network.py
	python3 -B os/menu/test_boost.py
	python3 -B os/menu/test_pc_fan.py
	node os/menu/test_pc_fan.js
	python3 -B os/menu/test_cloud_gpu.py
	python3 -B os/test_oc_testboot.py
	python3 -B os/test_pi_start.py
	python3 -B os/test_pi_throttled.py
	python3 -B os/menu/test_sensor_socket.py
	python3 -B os/zge/tests/test_pi.py
	python3 -B os/zge/tests/test_load_workers.py
	python3 -B os/zge/tests/test_video_driver.py
	python3 -B os/menu/test_kardyron.py
	python3 -B os/menu/test_kardyron_quality.py
	python3 -B os/test_zge_overlay.py
	python3 -B os/zge/egl/test_egl.py
	python3 -B os/menu/test_zge_live.py
	python3 -B os/zge/tests/test_wrapper.py
	python3 -B os/zge/tests/test_probe.py
	python3 -B os/menu/test_cloud_memory.py
	python3 -B os/menu/test_stream_performance.py
	python3 -B os/menu/test_stream_session.py
	python3 -B os/menu/test_remote_pc.py
	python3 -B os/menu/test_remote_ps.py
	python3 -B os/menu/test_psn_lookup.py
	python3 -B os/menu/test_ps_pair.py
	python3 -B os/menu/test_remote_play.py
	python3 -B os/menu/test_stream_bridge.py
	python3 -B os/menu/test_stream_router.py
	python3 -B os/menu/test_stream_library.py
	python3 -B os/menu/test_cloud_news.py
	python3 -B os/menu/test_cloud_titles.py
	node tests/test_artwork.js
	node tests/test_retro_counts.js
	node os/menu/test_stream_tab.js
	node os/menu/test_luna_video.js
	node os/menu/test_stream_buffer.js
	python3 -B os/menu/test_hdmi_test.py
	node os/menu/test_stream_home.js
	node os/menu/test_premium_stats.js
	node os/menu/test_premium_cup.js
	node os/menu/test_premium_saves.js
	node os/menu/test_premium_rewind.js
	node os/menu/test_premium_pad_pro.js
	python3 -B os/menu/test_premium_monitor.py
	python3 -B os/menu/test_premium_remote_pro.py
	python3 -B os/menu/test_premium_lan.py
	python3 -B os/menu/test_premium_link.py
	python3 -B os/menu/test_premium_online.py
	node --test commerce/party.test.mjs
	python3 -B os/menu/test_premium_core.py
	python3 -B os/menu/test_premium_retro_worker.py
	node os/menu/test_premium_capture.js
	python3 -B os/menu/test_premium_backup.py
	python3 -B os/menu/test_premium_usb.py
	python3 -B os/menu/test_premium_api.py
	python3 -B os/menu/test_premium_graphics.py
	python3 -B os/menu/test_premium_service.py
	python3 -B os/menu/test_link_speed.py
	python3 -B os/menu/test_net_probe.py
	python3 -B os/menu/test_hardware.py
	python3 -B os/menu/test_hardware_manager.py
	python3 -B os/menu/test_device_profile.py
	python3 -B os/menu/test_pc_3d.py
	python3 -B os/menu/test_native_games.py
	python3 -B os/menu/test_console_care.py
	python3 -B os/menu/test_play_options.py
	python3 -B os/menu/test_aschorbit_usb.py
	python3 -B os/menu/test_game_package.py
	python3 -B os/menu/test_studio_games.py
	python3 -B os/menu/test_zge_games.py
	python3 -B os/menu/test_zocko_stick.py
	python3 -B os/menu/test_preview_pass.py
	python3 -B os/menu/check_kipu_install.py
	python3 -B os/menu/test_game_store.py
	python3 -B os/menu/test_staging_kipu.py
	python3 -B os/menu/test_gaming.py
	python3 -B os/menu/test_xbox.py
	python3 -B os/menu/test_steam_requirements.py
	python3 -B os/menu/test_game_graphics.py
	python3 -B os/menu/test_standalone_graphics.py
	python3 -B os/menu/test_retro_graphics.py
	python3 -B os/menu/test_ports.py
	python3 -B os/android/test_android_boot.py
	python3 -B os/card/test_prepare.py
	python3 -B os/menu/test_rom_import.py
	python3 -B os/menu/test_rom_usb.py
	python3 -B os/menu/test_measurement_usb.py
	python3 -B os/menu/test_measurement_copy.py
	python3 -B os/menu/test_measurement_watch.py
	python3 -B os/menu/test_usb_games.py
	python3 -B os/menu/test_rom_delete.py
	python3 -B os/menu/test_rom_inbox.py
	python3 -B os/menu/test_n64_file.py
	python3 -B os/menu/test_n64_session.py
	python3 -B os/menu/test_game_sessions.py
	python3 -B os/menu/test_game_clock.py
	python3 -B os/menu/test_n64_archive.py
	python3 -B os/menu/test_n64_zip.py
	python3 -B os/menu/test_rom_share.py
	python3 -B os/steam/check.py
	python3 -B os/steam/test_account.py
	python3 -B os/steam/test_arm_steam.py
	python3 -B packaging-tools/test_ci_inputs.py

test-java: ui
	@set -e; temp=$$(mktemp -d); trap 'rm -rf -- "$$temp"' EXIT; \
	src=android/src/org/zocko/launcher; tests=android/tests/org/zocko/launcher; \
	javac -encoding UTF-8 -d "$$temp" $$src/AndroidAppPolicy.java $$tests/AndroidAppPolicyTest.java $$src/CoverFiles.java $$tests/CoverFilesTest.java $$src/PadState.java $$src/StreamPolicy.java $$src/BrowserPolicy.java $$src/BrowserTransfer.java $$src/GameIO.java $$src/WinPackage.java $$src/WinImport.java $$tests/PadStateTest.java $$tests/StreamPolicyTest.java $$tests/BrowserPolicyTest.java $$tests/WinPackageTest.java $$tests/GameIOTest.java; \
	for test in AndroidAppPolicy CoverFiles PadState StreamPolicy BrowserPolicy WinPackage GameIO; do \
	  java -Xmx48m -ea -cp "$$temp" org.zocko.launcher.$${test}Test; \
	done

test-ui: ui
	node tests/check_chip8.js
	node tests/check_center_nes.js
	python3 -B tests/check_center.py
	python3 -B tests/check_browser.py
	python3 -B tests/check_play_page.py
	python3 -B tests/check_portal.py
	python3 -B tests/check_downloads.py
	python3 -B tests/check_pi_card.py
	python3 -B tests/check_android_pi.py
	node tests/check_schip.js
	python3 -B tests/check_ui.py
	python3 -B tests/check_updates.py
	python3 -B tests/check_apps.py
	python3 -B tests/check_library.py
	python3 -B tests/check_rom_art.py
	python3 -B tests/check_pc.py
	python3 -B tests/check_android_pc.py
	python3 -B tests/check_android_games.py
	python3 -B tests/check_media_apps.py
	python3 -B os/menu/check_openttd.py
	python3 -B os/menu/check_kipu_ui.py
	python3 -B os/menu/check_packages_ui.py
	python3 -B os/menu/check_ps_input.py
	python3 -B tests/check_analog.py
	python3 -B tests/check_gameplay.py
	python3 -B tests/check_quality.py
	python3 -B tests/check_readiness.py
	python3 -B os/menu/check_system.py
	python3 -B os/menu/check_galaxio.py
	python3 -B os/menu/check_navigation.py
	python3 -B os/menu/test_clock_ui.py .
	python3 -B os/menu/check_clock_launch.py
	python3 -B os/menu/check_update_clock.py
	python3 -B os/menu/check_cloud_keyboard.py
	python3 -B os/menu/check_cloud_sessions.py
	python3 -B os/menu/check_cloud_news.py
	python3 -B os/menu/check_showcase.py
	python3 -B os/menu/test_intel_menu.py
	python3 -B os/menu/check_console_care.py
	python3 -B os/menu/check_search_keyboard.py
	python3 -B os/menu/check_zge_ui.py .
	python3 -B os/menu/check_premium.py
	python3 -B os/menu/check_premium_family.py
	python3 -B os/menu/check_premium_remote_pro.py
	python3 -B os/menu/check_premium_pad_pro.py
	python3 -B os/menu/check_premium_monitor.py
	python3 -B os/menu/check_premium_achievements.py
	python3 -B os/menu/check_premium_progress.py
	python3 -B os/menu/check_premium_race.py
	python3 -B os/menu/check_premium_timeline.py
	python3 -B os/menu/check_premium_pass.py
	python3 -B os/menu/check_premium_lan.py
	python3 -B os/menu/check_premium_link_player.py
	python3 -B os/menu/check_premium_peer.py
	python3 -B os/menu/check_premium_share.py
	python3 -B os/menu/check_premium_arena.py
	python3 -B os/menu/check_premium_pcparty.py
	python3 -B os/menu/check_premium_developer.py
	python3 -B os/menu/check_premium_group.py
	python3 -B os/menu/check_premium_core.py
	python3 -B os/menu/check_premium_smart.py
	python3 -B os/menu/check_premium_friends.py
	python3 -B os/menu/check_premium_rewind.py
	python3 -B os/menu/check_premium_capture.py
	python3 -B os/menu/check_premium_backup.py
	python3 -B os/menu/check_bluetooth.py
	python3 -B os/menu/check_gaming.py
	python3 -B os/test_luna_video.py --shell
	python3 -B os/test_cloud_video.py --shell
	python3 -B tests/check_emulators.py
	python3 -B tests/check_retro.py
	python3 -B tests/check_store.py
	python3 -B tests/check_artwork.py
	python3 -B tests/check_cores.py
	python3 -B tests/check_windows.py
	python3 -B tests/check_arm64.py

android: ui
	bash android/build.sh ./dist/ZOCKO-0.12.55.apk

deb: ui
	python3 -B packaging-tools/build_deb.py ./dist/zocko_0.12.55_all.deb

sd:
	python3 -B packaging-tools/sd_pack.py ./dist

release: android deb sd
	python3 -B packaging-tools/linux_zip.py ./dist
	python3 dist/ZOCKO-0.12.55.zip --verify
