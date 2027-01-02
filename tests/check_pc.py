"""Desktop setup: browser simulation and loopback API fixtures, with no external installs."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
url = (ROOT / 'web/index.html').as_uri()
prefix = 'http://127.0.0.1:38764/' + 'p' * 32 + '/'
wine_id, heroic_id = 'wine:' + 'b' * 32, 'heroic:' + 'a' * 32

with sync_playwright() as pw:
    path = os.getenv('ZOCKO_CHROMIUM')
    b = pw.chromium.launch(**({'executable_path': path} if path else {}))
    p = b.new_page(viewport={'width': 1152, 'height': 720}, has_touch=True)
    p.set_default_timeout(4500)
    problems, calls = [], []
    p.on('pageerror', lambda e: problems.append(str(e)))
    p.on('request', lambda req: calls.append(req.url) if '/api/' in req.url else None)

    def button(key):
        return p.locator('[data-action="' + key + '"]').first

    def tap(key):
        button(key).tap()

    def verify_size():
        for w, h in ((320, 640), (390, 844), (568, 320), (800, 360), (896, 414), (1366, 936)):
            p.set_viewport_size({'width': w, 'height': h})
            assert p.evaluate("""() => [...document.querySelectorAll('#stage button,.pc-card,.pc-owned')].every(b=>{
                const r=b.getBoundingClientRect();
                return r.left>=-1 && r.right<=innerWidth+1 && r.width>0 && r.height>0
                    && b.scrollWidth <= b.clientWidth+1;
            })"""), (w, h, p.inner_text('#stage'))

    confirm = p.locator('[data-action^="pc:confirm:"]')
    p.goto(url + '#linux')
    expect(p.locator('.pc-message')).to_contain_text('Simulation')
    expect(p.locator('.pc-ready')).to_have_count(1)
    verify_size()
    tap('pc:plan:all')
    expect(p.locator('.pc-steps li')).to_have_count(3)
    tap('dismiss')
    expect(p.locator('.pc-ready')).to_have_count(1)
    tap('pc:plan:all')
    confirm.tap()
    expect(p.locator('.pc-ready')).to_have_count(4)
    verify_size()
    tap('pc:portable')
    expect(p.locator('#popup')).to_contain_text('Vorschau')
    tap('dismiss')
    tap('pc:refresh')
    tap('pc:library')
    expect(p.locator('#book-grid .book-title')).to_have_count(22)
    p.locator('[data-item="game_stardew"]').first.tap()
    expect(button('book:protondb:game_stardew')).to_be_visible()
    p.locator('#popup [data-action="pc:open"]').tap()
    tap('pc:back')
    expect(p.locator('#book-grid .book-title')).to_have_count(22)
    p.goto(url + '#apps/pi')
    expect(p.locator('.hub-heading')).to_contain_text('Raspberry')
    expect(button('pc:open')).to_have_count(0)
    p.goto(url + '#start/pc')
    for w,h in ((320,640),(568,320),(800,360),(1366,936)):
        p.set_viewport_size({'width':w,'height':h})
        assert p.evaluate('''() => [...document.querySelectorAll('#stage button')].every(e=>{
            if(innerHeight<innerWidth)e.scrollIntoView({block:'nearest'});
            const r=e.getBoundingClientRect();
            return r.width>0 && r.height>0 && r.right<=innerWidth+1 && r.left>=-1 &&
                   (innerHeight>=innerWidth || (r.top>=-1 && r.bottom<=innerHeight+1));
        })'''), (w,h)
    p.goto(url + '#remote/pc')
    tap('pc:remote:chiaki')
    expect(p.locator('.pc-steps')).to_contain_text('Auto Connect')
    confirm.tap()
    expect(p.locator('.remote-grid')).to_be_visible()
    tap('page:2')
    expect(p.locator('#cloud-grid .console-cover')).to_have_count(21)
    p.locator('#cloud-search').fill('GTA 5')
    expect(p.locator('#cloud-grid .console-cover')).to_have_count(1)
    assert 'nicht bestätigt' not in p.inner_text('#cloud-grid')
    assert not calls, calls
    print('OK · Linux setup simulation, six sizes, cancellation, reset and architecture gating')

    installed, actions = set(), []
    win = {'ok': True, 'busy': False, 'wine': True, 'picker': True,
           'message': '', 'error': '', 'games': []}
    job = {}
    failed = False

    def apps(route):
        route.fulfill(json={'platform':'linux', 'hardware':{'arch':'x86_64', 'model':'Linux-PC'},
            'apps':[{'id':'app_'+s, 'name':s.title(), 'native':s in installed, 'available':True}
                     for s in ('steam','heroic')],
            'heroicGames':[{'id':heroic_id, 'name':'Heroic <img>', 'store':'GOG'}],
            'wineGames':[g for g in win['games'] if g['ready']]})

    def setup(route):
        post = route.request.post_data_json
        if post:
            name = post['action']
            actions.append(name)
            job.update(action=name, state='running', message='Bitte warten')
        elif job.get('state') == 'running':
            job.update(state='error' if failed else 'done', message='Abgebrochen' if failed else 'Anfrage übermittelt')
            if not failed and job['action'] != 'proton':
                installed.add(job['action'])
        tools = {}
        for name, required in [('steam','flathub'),('flatpak',None),('flathub','flatpak'),('heroic','flathub'),
                               ('wine',None),('proton','steam'),('picker','wine')]:
            tools[name] = dict(installed=name in installed, available=not required or required in installed, reason='Fehlt')
        route.fulfill(json=dict(ok=True, supported=True, tools=tools, job=job, vulkan='software', busy=bool(post)))

    def wine(route):
        post = route.request.post_data_json
        if post:
            task = post['action']
            actions.append(task)
            if task == 'install':
                win['games'] = [dict(id=wine_id, name='Setup <b>', ready=False)]
            elif task == 'select:'+wine_id:
                win['games'][0].update(name='Spiel <b>',ready=True)
            elif task == 'forget:'+wine_id:
                win['games'] = []
        route.fulfill(json=win)

    def start(route):
        actions.append(route.request.post_data_json['id'])
        route.fulfill(json={'ok': True})

    p.route(prefix, lambda r:r.fulfill(path=ROOT/'web/index.html',content_type='text/html'))
    p.route(prefix+'api/apps',apps)
    p.route(prefix+'api/update',lambda r:r.fulfill(json={'state':'none'}))
    p.route(prefix+'api/pc',setup)
    p.route(prefix+'api/wine',wine)
    p.route(prefix+'api/launch',start)
    p.goto(prefix)
    p.wait_for_timeout(350)
    expect(p.locator('.retro-scroll')).to_be_visible()
    tap('page:0')
    with p.expect_response(prefix+'api/launch'):
        p.locator('[data-item="stream_forza"]').tap()
    assert actions.pop()=='screen:stream_forza'
    tap('page:5')
    with p.expect_response(prefix+'api/launch'):
        p.locator('[data-item="xboxremote"]').tap()
    assert actions.pop()=='screen:xboxremote'
    tap('page:7')
    tap('pc:open')
    tap('pc:plan:all')
    expect(p.locator('.pc-steps li')).to_have_count(6)
    assert not actions
    failed=True
    confirm.tap()
    expect(p.locator('.pc-error')).to_contain_text('Abgebrochen')
    assert actions==['flatpak']
    failed=False
    tap('pc:plan:all')
    confirm.tap()
    expect(p.locator('.pc-message')).to_contain_text('Anfrage übermittelt',timeout=13000)
    assert actions==['flatpak','flatpak','flathub','heroic','wine','steam','proton'],actions
    expect(p.locator('.pc-ready')).to_have_count(3)
    installed.update({'picker','proton'})
    tap('pc:refresh')
    expect(p.locator('.pc-ready')).to_have_count(4)
    tap('pc:use:heroic')
    tap('pc:install')
    tap('pc:select:'+wine_id)
    expect(button('pc:play:'+wine_id)).to_be_visible()
    assert not p.locator('.pc-owned strong b').count()
    tap('pc:library')
    tap('filter:2')
    for key in (heroic_id,wine_id):
        p.locator('[data-item="'+key+'"]').first.tap()
    p.wait_for_timeout(170)
    assert actions[-5:]==['app_heroic','install','select:'+wine_id,heroic_id,'play:'+wine_id], actions
    assert not p.locator('#book-grid strong img,#book-grid strong b').count()
    tap('pc:open')
    tap('pc:forget:'+wine_id)
    tap('dismiss')
    assert actions[-1]=='play:'+wine_id
    tap('pc:forget:'+wine_id)
    tap('pc:remove:'+wine_id)
    expect(p.locator('.pc-game')).to_have_count(0)
    assert actions[-1]=='forget:'+wine_id
    assert not problems, problems
    print('OK · consent, simulated install chain, stop on error, explicit Proton recheck, Heroic & Wine play, unlink')
    b.close()
