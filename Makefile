.PHONY: ui preview test test-ui test-java android deb sd release

ui:
	python3 -B build.py

preview: ui
	python3 linux/launcher.py --windowed

test: ui
	python3 -B -m unittest discover -s linux -v
	cmp web/index.html android/assets/index.html

test-java:
	@set -e; temp=$$(mktemp -d); trap 'rm -rf -- "$$temp"' EXIT; \
	for test in PadState StreamPolicy; do \
	  javac -encoding UTF-8 -d "$$temp" android/src/org/zocko/launcher/$$test.java android/tests/org/zocko/launcher/$${test}Test.java; \
	  java -ea -cp "$$temp" org.zocko.launcher.$${test}Test; \
	done

test-ui: ui
	node tests/check_chip8.js
	node tests/check_schip.js
	python3 -B tests/check_ui.py
	python3 -B tests/check_updates.py
	python3 -B tests/check_apps.py
	python3 -B tests/check_library.py
	python3 -B tests/check_pc.py
	python3 -B tests/check_android_pc.py
	python3 -B tests/check_analog.py
	python3 -B tests/check_gameplay.py
	python3 -B tests/check_quality.py
	python3 -B tests/check_emulators.py
	python3 -B tests/check_retro.py

android: ui
	bash android/build.sh ./dist/ZOCKO-0.8.0.apk

deb: ui
	python3 -B packaging-tools/build_deb.py ./dist/zocko_0.8.0_all.deb

sd:
	python3 -B packaging-tools/sd_pack.py ./dist

release: android deb sd
	python3 -B packaging-tools/release.py ./dist
	python3 dist/ZOCKO-0.8.0.zip --verify
