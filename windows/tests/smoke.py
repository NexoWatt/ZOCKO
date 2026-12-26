#!/usr/bin/env python3
"""Exercise the APK's actual player in Chromium, using only our own Win32 code."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image
from playwright.sync_api import sync_playwright


class Local(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


def build(folder, lib):
    source = Path(__file__).with_name('test_win32.c')
    for exe in ('setup', 'demo'):
        flags = ['-Os', '-ffreestanding'] + (['-DSETUP'] if exe == 'setup' else [])
        output = folder / (exe + '.exe')
        if not lib:
            subprocess.run(['i686-w64-mingw32-gcc', *flags, '-nostdlib', '-mwindows',
                            '-Wl,-e,_entry,--no-insert-timestamp', '-s', str(source),
                            '-o', str(output), '-luser32', '-lkernel32'], check=True)
            continue
        # A Linux builder with x86 GNU binutils can link the exact same
        # freestanding fixture against MinGW's import libraries only.
        obj, winobj = folder / 'win.o', folder / 'win.obj'
        subprocess.run(['gcc', '-m32', *flags, '-fno-stack-protector', '-fno-pie',
                        '-fno-asynchronous-unwind-tables', '-fno-ident', '-c', str(source),
                        '-o', str(obj)], check=True)
        subprocess.run(['objcopy', '--prefix-symbols=_', str(obj), str(winobj)], check=True)
        subprocess.run(['objcopy', '--redefine-sym', '_MessageBoxA=_MessageBoxA@16',
                        '--redefine-sym', '_ExitProcess=_ExitProcess@4',
                        '--redefine-sym', '_CopyFileA=_CopyFileA@12',
                        '--redefine-sym', '_CreateDirectoryA=_CreateDirectoryA@8', str(winobj)], check=True)
        subprocess.run(['ld', '-mi386pe', '--subsystem', 'windows', '-e', '_entry',
                        '--no-insert-timestamp', '-s', '-o', str(output), str(winobj),
                        '-L' + str(lib), '-luser32', '-lkernel32'], check=True)
        obj.unlink()
        winobj.unlink()


def check(page, expr, seconds=100):
    # Playwright's string-based wait_for_function uses eval, disabled by our CSP.
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if page.evaluate(expr):
            return
        if page.evaluate('window.ZWinEngine?.status === "error"'):
            break
        page.wait_for_timeout(250)
    raise RuntimeError(f'Check failed: {expr}, page: {page.locator("body").inner_text()}')


def wait_dialog(page):
    # Wine paints a plain blue desktop first. Wait for the light-grey body
    # of the message box to avoid sending test input to the desktop.
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        image = Image.open(BytesIO(page.screenshot())).convert('RGB')
        region = image.crop((440, 235, 500, 265))
        if sum(region.convert('L').histogram()[201:]) > 800:
            page.wait_for_timeout(500)
            return
        page.wait_for_timeout(500)
    raise RuntimeError('No Win32 dialog appeared.')


def run(browser, folder, url, screenshot):
    page = browser.new_page(viewport={'width': 940, 'height': 500}, has_touch=True)
    page.on('pageerror', lambda error: print(error))
    unexpected = []
    page.on('request', lambda req: None if req.url.startswith(url) else unexpected.append(req.url))
    cfg = dict(id='12345678123456781234567812345678', width=800, height=600)

    def visit(exe, **options):
        (folder / 'config.js').write_text('window.ZWIN=' + json.dumps(dict(cfg, exe=exe, **options)))
        page.goto(url + 'index.html')

    def save():
        page.evaluate('ZWinEngine.flush()')
        check(page, 'ZWinEngine.flushState === "ok"', 20)

    installed = 'C:/ZOCKO Test/game.exe'
    visit('Test Installer/setup.exe', setup=True)
    check(page, f'ZWinEngine.visible && ZWinEngine.installed().includes("{installed}")')
    save()
    print('PASS: Win32 installer copied game.exe onto C: and IDBFS saved it.', flush=True)
    visit(installed)
    check(page, f'ZWinEngine.visible && ZWinEngine.installed().includes("{installed}")')
    marker = 'FS.analyzePath(ROOT + "/home/username/.wine/drive_c/ZOCKO Test/NAME").exists'
    check(page, marker.replace('NAME', 'started'))
    wait_dialog(page)
    if screenshot:
        page.screenshot(path=screenshot)
    print('PASS: Reloaded the installed program in a fresh page.', flush=True)
    page.evaluate("ZWinEngine.key('Enter',true)")
    page.wait_for_timeout(100)
    page.evaluate("ZWinEngine.key('Enter',false)")
    check(page, marker.replace('NAME', 'keyOK'), 15)
    page.wait_for_timeout(900)
    wait_dialog(page)
    bounds = page.locator('#canvas').bounding_box()
    page.touchscreen.tap(bounds['x'] + bounds['width'] * .5, bounds['y'] + bounds['height'] * .557)
    check(page, marker.replace('NAME', 'tapOK'), 15)
    print('PASS: Software Enter and touch both closed real Win32 dialogs.', flush=True)
    save()
    visit('', erase=True)
    check(page, 'ZWinEngine.eraseState === "ok"', 20)
    if page.evaluate('indexedDB.databases()') or unexpected:
        raise RuntimeError(f'Unexpected database or request: {unexpected}')
    print('PASS: Removed local drives. All requests were offline.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assets', type=Path, help='Output of windows/prepare.py')
    parser.add_argument('--chromium', help='Optional path to a Chromium executable')
    parser.add_argument('--mingw-lib', type=Path, help='Use Linux gcc + GNU binutils with 32-bit MinGW import libraries')
    parser.add_argument('--screenshot', help='Optional path to save a PNG')
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        folder = Path(work)
        for file in args.assets.iterdir():
            if file.is_file():
                shutil.copyfile(file, folder / file.name)
        build(folder, args.mingw_lib)
        with ZipFile(folder / 'package.zip', 'w', compression=ZIP_DEFLATED) as archive:
            for name in ('setup.exe', 'demo.exe'):
                archive.write(folder / name, 'Test Installer/' + name)
                (folder / name).unlink()
        handler = partial(Local, directory=str(folder))
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
            Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=args.chromium)
            try:
                run(browser, folder, f'http://127.0.0.1:{server.server_port}/', args.screenshot)
            finally:
                browser.close()
                server.shutdown()


if __name__ == '__main__':
    main()
