#!/usr/bin/env python3
"""Exercise the installed Pi menu with simulated benchmark samples in Chromium."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import sys

from playwright.sync_api import sync_playwright

from install import frontend


URL = 'http://127.0.0.1/' + 'a' * 30 + '/'
DRIVER = 'os:video-driver'
TEST = DRIVER + ':test:'


def report(source, height, fault=False, combined=False):
    """Use the shipping text encoder. A format change must reach the table too."""
    old = sys.path.copy()
    try:
        probe = runpy.run_path(str(source / 'os/zge/zge-test'))
    finally:
        sys.path[:] = old
    samples = {'gles': (4000, 3900, 2800), 'vulkan': (5000, 5050, 7950),
               'zink': (6100, 6150, 6100)}
    sensor = dict(temp_c=52, throttled=0, available_mib=1024, arm_measured_mhz=2380, cpu_mhz=2400, v3d_mhz=960)
    sensors = [sensor]
    if combined:
        sensors = [dict(sensor, arm_measured_mhz=arm, cpu_mhz=2800, v3d_mhz=v3d, fan_rpm=3370)
                   for arm, v3d in ((2798,1048), (2800,1050))]
    rows = []
    for cycle in range(3):
        for api in samples:
            for mode in probe['order'](cycle):
                t = samples[api][probe['MODES'].index(mode)] * (2 if height == '1080' else 1)
                times = [t] * 60
                row = dict(api=api, mode=mode, cycle=cycle + 1, sensors=sensors,
                           measurement=dict(samples_us=times, checksum='ab12'),
                           statistics=probe['stats'](times))
                if fault and api == 'zink' and mode == 'base':
                    row['error'] = 'glprobe: initialize EGL <img src=x>'
                rows.append(row)
    result = dict(runs=rows, settings=dict(stress=combined, combined=combined), rounds_completed=3,
                  duration_seconds=306 if combined else 18,
                  summary={api: probe['evaluate'](rows, api, 3) for api in samples})
    if combined:
        result.update(boot_profile='fixed2800-v3d1050', cpu_busy_percent=91.3, v3d_render_percent=83.7)
    return probe['display'](result)


class Host:
    def __init__(self, source):
        self.html = frontend((source / 'web/index.html').read_text())
        self.samples = {h: report(source, h) for h in ('720', '1080')}
        self.combined = report(source, '1080', combined=True)
        self.failure = report(source, '1080', fault=True)
        self.calls = []
        self.mode = None
        self.status = dict(ok=True, running=False, lines=[])
        self.fault = False
        self.failures = 0
        self.enabled = True

    def request(self, route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type='text/html', body=self.html)
        if req.url == URL + 'api/apps':
            return route.fulfill(json=dict(platform='linux', hardware=dict(model='Raspberry Pi 5', arch='arm64'),
                                           games=[], apps=[]))
        if req.url != URL + 'api/os':
            if req.url.startswith(URL + 'api/'):
                return route.fulfill(json=dict(ok=False))
            return route.abort()
        payload = req.post_data_json
        action = payload['action']
        if action.startswith('oc-'):
            self.calls.append(payload)
            if action=='oc-stage':
                return route.fulfill(json=dict(ok=True, reboot=True))
            return route.fulfill(json=dict(ok=True, supported=True, gameOnly=True, enabled=self.enabled,
                                           canEnable=not self.enabled, canDisable=self.enabled, active=False))
        if not action.startswith('video-driver'):
            return route.fulfill(json=dict(ok=True, sessions=[]) if action == 'sessions' else dict(ok=False))
        self.calls.append(payload)
        if action in ('video-driver-status', 'video-driver-select'):
            if action == 'video-driver-select':
                self.mode = payload['mode']
            return route.fulfill(json=dict(ok=True, supported=True, available=True, mode=self.mode or 'zge',
                                           defaulted=self.mode is None,
                                           live="Zuletzt · Kipu & Taro – Die Windinseln · ZGE 0.4.3 · EGL",
                                           info=("ZGE ist Standard für kompatible Spiele. Menü und andere Spiele nutzen den Werkstreiber."
                                                 if self.mode is None else "Die Auswahl gilt ab dem nächsten Spiel.")))
        assert action == 'video-driver-benchmark', payload
        task = payload['task']
        if task in ('720', '1080'):
            self.status = dict(ok=True, running=False, height=task, stress=False,
                               lines=self.failure if self.fault else self.samples[task])
            if self.fault == 'fallback':
                self.status['lines'] = ['OpenGL ES 10.00 / 9.00 / 7.00 ms · ZGE -30.0 % zu Werk',
                                        'Vulkan 10.00 / 9.00 / 15.90 ms · ZGE +59.0 % zu Werk',
                                        'GLES über Zink 10.00 / 9.00 / 10.00 ms · ZGE +0.0 % zu Werk',
                                        'Vulkan · Fehler <img src=x>']
        elif task in ('stress720', 'stress1080', 'combo1080'):
            self.status = dict(ok=True, running=True, height='720' if task=='stress720' else '1080', stress=True,
                               combined=task=='combo1080', elapsed=72, lines=[],
                               phase='Runde 1 · Vulkan · Basis <img src=x>', step=4)
        elif task == 'stop':
            self.status.update(running=False, lines=['Abgebrochen'])
        else:
            assert task == 'status', payload
            if self.failures:
                self.failures -= 1
                return route.fulfill(json=dict(ok=False))
            if self.status['running']:
                self.status.update(elapsed=self.status['elapsed'] + 2, step=self.status['step'] + 1,
                                   phase='Runde 2 · Vulkan · ZGE')
        return route.fulfill(json=self.status)

    def tasks(self):
        return [r['task'] for r in self.calls if r['action'] == 'video-driver-benchmark']


def check(page, host, preview):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route('**/*', host.request)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(6000)
    page.goto(URL)
    page.locator('[data-action="page:3"]').first.click()
    page.locator('.os-title', has_text='Raspberry Pi 5').wait_for()
    page.locator('[data-action="os:video-driver"]').first.click()

    def pad(keys):
        for key in keys.split():
            page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)
        assert not errors, errors

    def selected(action):
        page.locator('#popup .sel[data-action="' + action + '"]').wait_for()

    def comparisons():
        for key, text, color in [('lower','30 % kürzer','rgb(120, 239, 161)'),
                                 ('higher','59 % länger','rgb(255, 179, 91)'),
                                 ('same','gleich','rgb(206, 211, 227)')]:
            cell=page.locator('#zge-result .'+key)
            assert cell.text_content()==text
            assert cell.evaluate('e=>getComputedStyle(e).color')==color

    def failure():
        cell=page.locator('#zge-result .zge-fault')
        assert cell.inner_text().startswith('Messfehler · ')
        assert cell.evaluate('e=>getComputedStyle(e).color')=='rgb(255, 158, 174)'
        assert page.locator('#zge-result img').count()==0

    def fit():
        # Include both compact handheld layouts and TV aspect ratios.
        for w, h in ((800, 480), (480, 854), (1920, 1080), (3840, 2160), (1280, 720)):
            page.set_viewport_size(dict(width=w, height=h))
            overflow = page.evaluate("""() => [...document.querySelectorAll(
                '#popup .dialog, #popup button, #zge-result, #zge-result td, #zge-result th')]
                .filter(el=>el.scrollWidth>el.clientWidth+1 || el.scrollHeight>el.clientHeight+1)
                .map(el=>[el.tagName,el.className,el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight])""")
            assert not overflow, ((w, h), overflow)

    selected(DRIVER + ':zge')
    assert page.locator('#zge-drivers button').count() == 4
    marker = page.locator('#zge-drivers [aria-pressed=true] .zge-choice')
    assert marker.inner_text() == 'Standard'
    assert 'Standard für kompatible Spiele' in page.locator('#zge-drivers .sel').inner_text()
    assert 'Standard für alle Spiele' not in page.inner_text('#zge-drivers')
    assert 'L3 + R3' in page.inner_text('#popup') and 'ZGE 0.4.3 · EGL' in page.inner_text('#popup')
    fit()
    pad('up up up a')
    selected(DRIVER)
    assert not any(c['action'] == 'video-driver-select' for c in host.calls)
    pad('right a')
    selected(DRIVER + ':stock')
    assert marker.inner_text() == 'Gewählt' and host.mode == 'stock'
    stock = dict(action='video-driver-select', mode='stock')
    pad('down a')
    selected(DRIVER)
    assert 'Automatisch pro Spiel' in page.inner_text('#modal-title')
    assert [r for r in host.calls if r['action'] == 'video-driver-select'] == [stock]
    pad('a')
    selected(DRIVER + ':stock')
    pad('down a')
    selected(DRIVER)
    pad('right')
    selected(DRIVER + ':save:auto')
    pad('a')
    selected(DRIVER + ':auto')
    assert page.locator('#zge-drivers [aria-pressed=true]').all_text_contents() == [
        page.locator('#zge-drivers .sel').text_content()]
    assert 'Gespeichert' in page.inner_text('#popup p')
    assert [r for r in host.calls if r['action'] == 'video-driver-select'] == [
        stock, dict(action='video-driver-select', mode='auto')]
    pad('down down down')
    selected(DRIVER + ':check')
    pad('a')
    selected(TEST+'1080')
    assert 'genügt der 1080p-Kurztest' in page.inner_text('#popup p')
    assert '720p optional' in page.inner_text('#popup')
    assert host.tasks() == ['status']

    for height in ('1080', '720'):
        if height == '720':
            pad('right')
        selected(TEST + height)
        pad('a')
        page.locator('#modal-title', has_text=height + 'p').wait_for()
        selected(TEST+'1080')
        assert host.tasks()[-1] == height
        table = page.get_by_role('table', name='P95-Bildzeiten und Render-FPS')
        assert table.locator('thead th').all_text_contents() == ['Grafik', 'Werk', 'Basis', 'ZGE', 'ZGE zu Werk']
        assert table.locator('tbody th').all_text_contents() == ['OpenGL ES', 'Vulkan', 'GLES über Zink']
        assert table.locator('.zge-fps td').count() == 9
        comparisons()
        assert 'Kürzere P95-Bildzeiten sind besser.' in page.inner_text('#popup p')
        assert table.locator('tbody tr').first.locator('td').first.text_content() == (
            '4,00 ms' if height == '720' else '8,00 ms')
        assert table.locator('.zge-fps td').first.text_content() == (
            '250,0 FPS' if height == '720' else '125,0 FPS')
        readings = page.inner_text('.zge-sensors')
        assert all(t in readings for t in ('ARM 2380 MHz', 'CPU-Soll 2400 MHz', 'V3D 960 MHz', '52 °C')), readings
        fit()
        if height == '1080' and preview:
            page.screenshot(path=str(preview))

    # Even with the game clock enabled, a normal test runs immediately.
    assert host.tasks() == ['status','1080','720']
    assert not [r for r in host.calls if r['action'].startswith('oc-') and r['action']!='oc-startup']
    host.enabled=False
    pad('right right right')
    selected(TEST+'clock')
    pad('a')
    page.locator('#modal-title',has_text='Spieltakt ausgeschaltet').wait_for()
    assert 'System → Konsole → Übertaktung' in page.inner_text('#popup p')
    assert page.locator('#popup [data-action="os:oc-status"]').count()==1
    assert not page.locator('#popup [data-action="os:oc-on"]').count()
    assert host.tasks()==['status','1080','720']
    pad('b')
    host.enabled=True
    page.locator('[data-action="os:video-driver"]').first.click()
    page.locator('[data-action="os:video-driver:check"]').click()
    selected(TEST+'1080')
    pad('right right right a')
    selected('os:gameclock:1080')
    assert 'Zwei Neustarts' in page.inner_text('#popup p')
    pad('right a')
    page.locator('#modal-title',has_text='720p').wait_for()
    selected('dismiss')
    assert 'zweimal neu' in page.inner_text('#popup p')
    pad('right a')
    selected(TEST+'1080')
    assert host.tasks()[-2:]==['status','720']

    host.fault = True
    pad('a')
    fault = page.locator('#zge-result .zge-fault')
    fault.wait_for()
    assert fault.inner_text() == 'Messfehler · GLES über Zink · Basis · EGL-Start fehlgeschlagen'
    failure()
    assert page.locator('#zge-result .zge-fps td').count() == 6
    fit()

    for height in ('1080', '720'):
        selected(TEST+'1080')
        previous = host.tasks()
        pad('right right')
        selected(TEST + 'stress')
        pad('a')
        selected(TEST + 'stress1080')
        assert '5 Minuten' in page.inner_text('#popup p')
        assert 'erfordert aktive Kühlung' in page.inner_text('#popup p')
        assert host.tasks() == previous
        if height == '720':
            pad('right right right a')
            selected(TEST+'1080')
            assert host.tasks() == previous + ['status']
            pad('right right a')
            selected(TEST + 'stress1080')
            pad('right')
        host.failures = 1 if height == '1080' else 0
        selected(TEST + 'stress' + height)
        pad('a')
        progress = page.locator('#zge-result progress')
        progress.wait_for()
        assert progress.get_attribute('max') == '300'
        assert '1:12 min' in page.inner_text('#popup p')
        assert height + 'p' in page.inner_text('#modal-title')
        assert 'Kombitest' not in page.inner_text('#modal-title')
        pad('right')
        selected(TEST + 'stop')
        assert 'Messung 4 · Runde 1 · Vulkan · Basis <img src=x>' in page.inner_text('#zge-result')
        assert page.locator('#zge-result img').count() == 0
        if height == '1080':
            page.evaluate("window.originalStop=document.querySelector('#popup .sel')")
            page.locator('#zge-result', has_text='Status verzögert').wait_for()
            page.locator('#zge-result progress[value="74"]').wait_for()
            assert 'Messung 5 · Runde 2 · Vulkan · ZGE' in page.inner_text('#zge-result')
            assert page.evaluate("originalStop===document.querySelector('#popup .sel')")
            selected(TEST + 'stop')
        pad('a')
        page.locator('#zge-result', has_text='Abgebrochen').wait_for()
        assert page.locator('#zge-result progress').count() == 0
        assert host.tasks()[-1] == 'stop'
        assert host.tasks().count('stress' + height) == 1

    pad('right right a')
    selected(TEST+'stress1080')
    fit()
    pad('right right')
    selected(TEST+'combo1080')
    assert 'combo1080' not in host.tasks()
    pad('a')
    page.locator('#zge-result progress').wait_for()
    assert 'Kombitest · CPU + GPU · 1080p' in page.inner_text('#modal-title')
    assert 'Aktive Kühlung erforderlich' in page.inner_text('#popup p')
    pad('right')
    selected(TEST+'stop')
    host.status.update(running=False, lines=host.combined)
    page.locator('#zge-result table').wait_for()
    assert 'Kombitest · CPU + GPU · 1080p' in page.inner_text('#modal-title')
    assert 'Aktive Kühlung erforderlich' in page.inner_text('#popup p')
    readings = page.inner_text('#zge-result')
    assert all(t in readings for t in ('ARM 2798–2800 MHz', 'V3D 1048–1050 MHz', '3370 U/min',
                                        'Festtakt', 'CPU Ø 91 %', 'V3D Render Ø 84 %')), readings
    assert host.tasks().count('combo1080') == 1
    selected(TEST+'1080')
    fit()
    # Keep one read-only query pending until its deadline. After three such
    # failures, manual recovery may only ask for status, never launch a test.
    page.evaluate("""() => {
      const original=window.fetch, schedule=window.setTimeout;
      window.setTimeout=(fn,ms,...a)=>schedule(fn,abortedStatus<3&&(ms===5000||ms===1600)?180:ms,...a);
      window.abortedStatus=0;
      window.fetch=(url,options)=>{
        const body=JSON.parse(options?.body||'{}');
        if(body.action==='video-driver-benchmark'&&body.task==='status'&&abortedStatus<3)
          return new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>{
            abortedStatus++;reject(new Error('timeout'));
          }));
        return original(url,options);
      };
    }""")
    pad('right right a')
    selected(TEST+'stress1080')
    pad('a')
    selected(TEST+'status')
    assert page.evaluate("abortedStatus") == 3
    previous=host.tasks()
    host.status.update(running=False, lines=host.samples['1080'])
    pad('a')
    page.locator('#zge-result table').wait_for()
    assert host.tasks() == previous+['status']
    host.fault = 'fallback'
    pad('a')
    page.locator('#zge-result',has_text='30 % kürzer').wait_for()
    assert '-30' not in page.inner_text('#zge-result') and '+59' not in page.inner_text('#zge-result')
    comparisons()
    failure()
    fit()
    assert not [c for c in host.calls if c['action'].startswith('oc-') and
                c['action'] not in ('oc-status', 'oc-startup')], host.calls
    previous=host.tasks()
    pad('right right right a')
    selected('os:gameclock:1080')
    pad('a')
    page.locator('[data-action="os:gameclock:boost"]').wait_for()
    selected('dismiss')
    assert 'Datenverlust' in page.inner_text('#popup p')
    assert not [r for r in host.calls if r['action']=='oc-stage']
    pad('right right a')
    page.locator('#popup',has_text='GALAXIO startet neu').wait_for()
    assert [r for r in host.calls if r['action']=='oc-stage']==[
        dict(action='oc-stage',confirm='yes',kind='benchmark',id='1080')]
    assert host.tasks()==previous
    assert not errors, errors
    print('OK · ZGE-Automatik, P95 und Render-FPS, Taktmessung, Zink-Hinweis, Lasttests und Kombitest mit Controller')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--preview', type=Path)
    args = parser.parse_args()
    host = Host(args.source)
    with sync_playwright() as pw:
        binary = os.environ.get('ZOCKO_CHROMIUM') or shutil.which('chromium-headless-shell') or pw.chromium.executable_path
        if not Path(binary).exists():
            binary = shutil.which('chromium')
        browser = pw.chromium.launch(executable_path=binary)
        try:
            check(browser.new_page(viewport=dict(width=1280, height=720)), host, args.preview)
        finally:
            browser.close()
