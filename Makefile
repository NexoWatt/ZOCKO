.PHONY: ui preview test test-ui android deb release

ui:
	python3 -B build.py

preview: ui
	python3 linux/launcher.py --windowed

test: ui
	python3 -B -m unittest discover -s linux -v
	cmp web/index.html android/assets/index.html

test-ui: ui
	python3 -B tests/check_ui.py

android: ui
	bash android/build.sh ./dist/ZOCKO-0.1.0.apk

deb: ui
	python3 -B packaging-tools/build_deb.py ./dist/zocko_0.1.0_all.deb

release: android deb
	python3 -B packaging-tools/release.py ./dist
	python3 dist/ZOCKO-0.1.0.zip --verify
