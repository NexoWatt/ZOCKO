.PHONY: ui preview test test-ui android deb sd release

ui:
	python3 -B build.py

preview: ui
	python3 linux/launcher.py --windowed

test: ui
	python3 -B -m unittest discover -s linux -v
	cmp web/index.html android/assets/index.html

test-ui: ui
	node tests/check_chip8.js
	python3 -B tests/check_ui.py
	python3 -B tests/check_updates.py
	python3 -B tests/check_apps.py
	python3 -B tests/check_retro.py

android: ui
	bash android/build.sh ./dist/ZOCKO-0.4.1.apk

deb: ui
	python3 -B packaging-tools/build_deb.py ./dist/zocko_0.4.1_all.deb

sd:
	python3 -B packaging-tools/sd_pack.py ./dist

release: android deb sd
	python3 -B packaging-tools/release.py ./dist
	python3 dist/ZOCKO-0.4.1.zip --verify
