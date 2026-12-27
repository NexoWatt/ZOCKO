"""Exercise the hosted ZOCKO build in Chromium using only original test software.

Run python3 tests/check_web_cores.py _site/spielen after generating the player.
"""
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
from threading import Thread
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nativecores.probe_n64 import cartridge


def snes_test():
    """A tiny original LoROM that sets the SNES backdrop to bright green."""
    rom = bytearray(32768)
    program = bytes.fromhex(
        '78 18 fb e2 20'                 # SEI, CLC, XCE, SEP #$20
        ' a9 80 8d 00 21 9c 21 21'      # force blank, reset CGRAM address
        ' a9 e3 8d 22 21 a9 03 8d 22 21'  # color 0 = RGB555 $03E3
        ' a9 0f 8d 00 21 80 fe'         # full brightness, BRA forever
    )
    rom[:len(program)] = program
    rom[0x7fc0:0x7fdc] = b'ZOCKO TEST'.ljust(21) + bytes([0x20, 0, 5, 0, 1, 1, 0])
    struct.pack_into('<H', rom, 0x7ffc, 0x8000)
    checksum = sum(rom) + 510
    struct.pack_into('<HH', rom, 0x7fdc, checksum ^ 0xffff, checksum)
    return bytes(rom)


class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def screen(page, canvas):
    # WebGL often discards its buffer after painting. Inspect what the browser
    # actually displays instead of relying on the emulator's "started" event.
    png = base64.b64encode(canvas.screenshot()).decode('ascii')
    return page.evaluate("""async png => {
        const bytes = Uint8Array.from(atob(png), c => c.charCodeAt(0));
        const image = await createImageBitmap(new Blob([bytes], {type:'image/png'}));
        const ctx = new OffscreenCanvas(160,120).getContext('2d');
        ctx.imageSmoothingEnabled=false;
        ctx.drawImage(image, 0,0,160,120);
        image.close();
        const pixels = ctx.getImageData(0,0,160,120).data;
        let white=0, cyan=0, mint=0;
        for(let y=20; y<90; y++) for(let x=28; x<132; x++) {
            const i = 4*(y*160+x), r=pixels[i], g=pixels[i+1], b=pixels[i+2];
            if (r>210 && g>210 && b>210) white++;
            if (r<120 && g>185 && b>205) cyan++;
            if (r<120 && g>185 && b>145 && b<205) mint++;
        }
        const bands = [20,60,95].map(y => {
            const i=4*(y*160+80);
            return Array.from(pixels.slice(i,i+3));
        });
        return {white, cyan, mint, bands};
    }""", png)


def expect_picture(page, condition):
    canvas = page.frame_locator('#webview iframe').locator('canvas.ejs_canvas')
    canvas.wait_for(state='visible')
    timeout = time.monotonic() + 10
    while True:
        picture = screen(page, canvas)
        if condition(picture):
            return
        if time.monotonic() >= timeout:
            raise AssertionError((page.locator('.web-bar').inner_text(), picture))
        page.wait_for_timeout(150)


def check(browser, url):
    context = browser.new_context(viewport={'width': 844, 'height': 414}, has_touch=True,
                                  service_workers='block')
    errors = []
    cores = []

    def network(route):
        req = route.request
        if req.url.startswith(url) and req.method == 'GET':
            if req.url.endswith('-wasm.data'):
                cores.append(req.url.split('/')[-1].split('-')[0])
            return route.continue_()
        if req.resource_type == 'image' and req.url.startswith((
                'https://store-images.s-microsoft.com/', 'https://shared.fastly.steamstatic.com/')):
            return route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg"/>')
        errors.append((req.method, req.url[:150]))
        route.abort()

    context.route('**/*', network)
    page = context.new_page()
    page.set_default_timeout(15000)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    frame = page.locator('#webview iframe')

    def playing(core):
        frame.wait_for()
        assert frame.get_attribute('src') == 'cores/index.html'
        page.locator('#webview .web-note[hidden]').wait_for(state='attached')
        assert page.locator('#webview .web-bar [data-action="dismiss"]').is_visible()
        assert cores == [core], cores
        cores.clear()
        assert not errors, errors

    assert not cores
    for name, color in [('sternwache', 'cyan'), ('schaltwerk', 'mint')]:
        page.locator(f'.ps-games [data-item="pack:{name}"]').tap()
        playing('pcsx_rearmed')
        expect_picture(page, lambda p: p['white'] > 40 and p[color] > 45)
        if name == 'sternwache':
            # Hold the touchscreen cross for multiple emulated frames.
            cross = page.frame_locator('#webview iframe').locator('.b_cross')
            cross.wait_for(state='visible')
            rect = cross.bounding_box()
            cdp = context.new_cdp_session(page)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [
                {'x': rect['x'] + rect['width']/2, 'y': rect['y'] + rect['height']/2}
            ]})
            page.wait_for_timeout(450)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            cdp.detach()
        else:
            page.frame_locator('#webview iframe').locator('#game').focus()
            page.keyboard.down('Enter')
            page.wait_for_timeout(450)
            page.keyboard.up('Enter')
        # A blank or crashed canvas would also lose the title lettering.
        # Require the game-specific background to remain visible as well.
        floor = 95 if name == 'schaltwerk' else 45
        expect_picture(page, lambda p: p['white'] < 30 and p[color] < 30 and p['bands'][0][2] > floor)
        page.keyboard.press('F10')
        frame.wait_for(state='detached')
        print('OK · PS1', name, 'Titel, Spielstart und Rückkehr über F10')

    page.locator('[data-action="retro:tab:2"]').first.tap()
    for system, filename, data, core in (
        ('snes', 'Gruen.sfc', snes_test(), 'snes9x'),
        ('n64', 'Streifen.z64', bytes(cartridge()), 'mupen64plus_next'),
    ):
        page.locator(f'[data-action="retro:system:{system}"]').first.tap()
        with page.expect_file_chooser() as picker:
            page.locator(f'[data-action="webplay:file:{system}"]').tap()
        picker.value.set_files({'name': filename, 'mimeType': 'application/octet-stream', 'buffer': data})
        playing(core)

        def colors(picture):
            top, middle, bottom = picture['bands']
            def green(rgb):
                return rgb[1] > 185 and max(rgb[0], rgb[2]) < 100
            if system == 'snes':
                return all(map(green, [top, middle, bottom]))
            return green(top) and middle[2] > middle[0] + 45 and bottom[0] > bottom[2] + 60

        expect_picture(page, colors)
        page.locator('#webview [data-action="dismiss"]').tap()
        frame.wait_for(state='detached')
        print('OK ·', system, 'lokale Datei, Farbtest und Rückkehr über die Leiste')

    assert not errors, errors
    assert len(context.pages) == 1 and page.url == url
    context.close()


def main(build):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / 'ZOCKO/spielen'
        shutil.copytree(build / 'cores', root / 'cores')
        shutil.copyfile(build / 'index.html', root / 'index.html')
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(Static, directory=work)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'),
                        args=['--enable-unsafe-swiftshader', '--use-angle=swiftshader'])
                    check(browser, f'http://127.0.0.1:{server.server_port}/ZOCKO/spielen/')
                    browser.close()
            finally:
                server.shutdown()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('python3 tests/check_web_cores.py <Zielordner spielen>')
    main(Path(sys.argv[1]))
