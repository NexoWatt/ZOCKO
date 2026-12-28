"""Use the published page, never a physical drive or external server."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
url = (ROOT / 'docs/android-pi.html').as_uri()
config = b'[all]\r\nkernel=Image\r\ninitramfs ramdisk.img followkernel\r\n# Boot\r\ndtoverlay=android-sdcard\r\n#dtoverlay=android-usb\r\n#dtoverlay=android-nvme\r\n'
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    page = browser.new_page(has_touch=True)
    external, errors = [], []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('request', lambda req: external.append(req.url) if req.url.startswith('http') else None)
    page.goto(url)
    field = page.locator('#source')
    status = page.locator('#status')
    link = page.locator('#save')
    for raw in (config, config.replace(b'\r',b''), b'\xef\xbb\xbf'+config):
        field.set_input_files(dict(name='config.txt', mimeType='text/plain', buffer=raw))
        expect(link).to_be_visible()
        for w in (320, 390, 800, 1280):
            page.set_viewport_size(dict(width=w, height=800))
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        with page.expect_download() as save:
            link.tap()
        assert save.value.suggested_filename == 'config.txt'
        copy = save.value.path().read_bytes()
        assert copy == raw.replace(b'dtoverlay=android-sdcard', b'#dtoverlay=android-sdcard').replace(b'#dtoverlay=android-usb',b'dtoverlay=android-usb')
        field.set_input_files(dict(name='config.txt', mimeType='text/plain', buffer=copy))
        expect(status).to_contain_text('bereits aktiviert')
        expect(link).to_be_hidden()
    for raw in (b'os_prefix=A/\n', b'\0'+config, config+b'dtoverlay=android-nvme\r\n', config+b'set_reboot_order=42\r\n',
                config+b'#dtoverlay=android-usb\r\n',config+b'kernel=Image\n',config+b'x'*65536, b'\xff'+config):
        field.set_input_files(dict(name='config.txt', mimeType='text/plain', buffer=raw))
        expect(status).to_have_class('bad')
        expect(link).to_be_hidden()
        assert not link.get_attribute('href')
    assert not errors and not external, (errors,external)
    browser.close()
    print('OK · local Android USB settings, no uploads, byte preservation, invalid files, mobile layouts')
