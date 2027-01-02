"""Exercise the actual staged menu with legacy profile keys and simulated local titles."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from check_system import PAGE, URL


def check(browser, arch, model):
    page = browser.new_page(viewport=dict(width=1920, height=1080), reduced_motion="reduce")
    page.set_default_timeout(9000)
    errors, calls = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""
        localStorage.setItem('zocko.osPadReady','true');
        localStorage.setItem('zocko.recent',JSON.stringify([
            'zlocal:native:kardyron','zlocal:native:kipu','demo:kurvenwind','demo:nebelwacht','demo:bogenbucht'
        ]));
        localStorage.setItem('zocko.favorites','["zlocal:native:kipu"]');
    """)
    titles = [dict(id="native:"+key, name=name, source="ZOCKO", installed=True, available=True)
              for key, name in [('kipu','Kipu & Taro'),('kardyron','KARDYRON'),('aschorbit','ASCHORBIT')]]
    sid = 'a' * 32
    sessions = [dict(id=sid, kind='local', game='zlocal:native:aschorbit', minutes=42)]

    def route(r):
        req = r.request
        if req.url == URL:
            return r.fulfill(content_type="text/html", body=PAGE)
        if req.url == URL+"api/apps":
            return r.fulfill(json=dict(platform='linux', apps=[], games=[], localTitles=titles,
                 hardware=dict(arch=arch, model=model, intelCompact=(arch=='x86_64'))))
        if req.url == URL+"api/os":
            body = req.post_data_json
            action = body['action']
            if action == 'sessions':
                return r.fulfill(json=dict(ok=True, sessions=sessions))
            if action == 'stream-library':
                return r.fulfill(json=dict(ok=True, games=[]))
            if action in ('session-end','session-resume'):
                calls.append(body)
                return r.fulfill(json=dict(ok=True))
        if req.url.startswith(URL+"api/"):
            return r.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))
        return r.abort()

    page.route('**/*', route)
    page.goto(URL)
    hero = page.locator("html[data-menu-ready] .play-hub")
    expect(hero.locator('h1')).to_have_text('ASCHORBIT')
    expect(hero.locator('.pill')).to_have_text('Aktive Sitzung')
    expect(hero.locator('p')).to_contain_text('42 Min.')
    expect(hero.locator('.main.sel')).to_have_text('Weiterspielen')
    expect(page.locator('.console-side h2')).to_have_text('Zuletzt gespielt')
    expect(page.locator('.console-quick .gal-kardyron')).to_be_visible()
    expect(page.locator('.console-quick .gal-kipu')).to_be_visible()
    assert page.title() == 'GALAXIO'
    assert page.evaluate("""async () => {
        await document.fonts.ready;
        const el=document.querySelector('#frame');
        const url=getComputedStyle(el).backgroundImage.match(/data:image\\/jpeg;base64,[A-Za-z0-9+/=]+/);
        if(!url)return false;
        const img=new Image(); img.src=url[0]; await img.decode();
        return img.naturalWidth>=1280;
    }""")
    for w,h in ((800,480),(1280,720),(1920,1080),(3840,2160)):
        page.set_viewport_size(dict(width=w,height=h))
        failures = page.evaluate("""() => {
            const rect=b=>b.getBoundingClientRect();
            const top=rect(document.querySelector('header'));
            const footer=rect(document.querySelector('footer'));
            const tiles=[...document.querySelectorAll('.console-quick')];
            const issues=[];
            if(tiles.length<4||tiles.length>5)issues.push('tile count '+tiles.length);
            for(const b of document.querySelectorAll('.console-top button,.gal-word')){
                const r=rect(b);
                if(r.top<top.bottom-1||r.bottom>footer.top+1||r.left<0||r.right>innerWidth+1)
                    issues.push([b.className,r.x,r.y,r.width,r.height]);
            }
            const nav=rect(document.querySelector('header nav button:last-child'));
            if(nav.right>rect(document.querySelector('header .status')).left)issues.push('nav');
            if(tiles.some((b,i)=>i && rect(tiles[i-1]).right>=rect(b).left))issues.push('overlap');
            if(document.documentElement.scrollWidth>innerWidth+1)issues.push('overflow');
            return issues;
        }""")
        assert not failures, (model,w,h,failures)
        if w==1920 and os.getenv('ZOCKO_CAPTURE'):
            page.screenshot(path=str(Path(os.environ['ZOCKO_CAPTURE'])/('galaxio-'+arch+'.jpg')), quality=92)
    assert not calls
    hero.locator('.gal-options').click()
    expect(page.locator('#popup')).to_be_visible()
    page.keyboard.press('Escape')
    expect(page.locator('#popup')).to_be_hidden()
    hero.locator('[data-action^="session:ask:"]').click()
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    page.keyboard.press('Enter')
    assert not calls
    hero.locator('.main').click()
    expect(page.locator('#popup')).to_be_hidden()
    page.wait_for_timeout(300)
    assert calls == [dict(action='session-resume', id=sid)], calls
    assert page.evaluate("JSON.parse(localStorage['zocko.favorites']).includes('zlocal:native:kipu')")
    assert not errors, errors
    page.close()
    print('OK · GALAXIO OS ·',model,'· previous profile, offline covers, game actions, 800px to 4K')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
        check(browser, 'x86_64', 'ZOCKO PC')
        check(browser, 'arm64', 'Raspberry Pi 5')
        browser.close()
