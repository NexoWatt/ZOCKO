"""OS seat detection, controller hand-off, comeback and local launch paths."""
import os
from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(12000)
    errors, launches, seats = [], [], [1, 2, 2, None]
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""
        localStorage.setItem('zocko.osPadReady','true');
        if(!localStorage.getItem('seed')){
          localStorage.setItem('zocko.recent','["demo:kurvenwind"]');
          localStorage.setItem('zocko.playedAt',JSON.stringify({'demo:kurvenwind':Date.now()}));
          localStorage.setItem('seed','1');
        }
    """)

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux",apps=[],games=[],
                localTitles=[dict(id="native:supertuxkart",name="SuperTuxKart",source="Alpine Linux"),
                             dict(id="native:wesnoth",name="Wesnoth <img>",source="Alpine Linux")],
                hardware=dict(model="Gaming PC",arch="x86_64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True,active=True,enabled=True,pack=PACK))
        if url == URL+"api/os":
            body = route.request.post_data_json
            if body.get('action') == 'players':
                return route.fulfill(json=dict(ok=True,players=[dict(slot=i,id=str(k)) for k,i in enumerate(seats)]))
            if body.get('action') == 'native-play':
                launches.append(body['id'])
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True,ready=True,sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}",key)

    def choose(key):
        button=page.locator('#popup [data-action="premium:'+key+'"]')
        button.wait_for()
        assert button.evaluate("""b=>{
          const el=b.closest('.dialog'),buttons=[...el.querySelectorAll('button')];
          const n=buttons.indexOf(b)-buttons.findIndex(x=>x.matches('.sel'));
          const dir=n>0?'right':'left';
          for(let i=0;i<Math.abs(n);i++){padKey(dir);padKeyUp(dir)}
          const r=b.getBoundingClientRect();
          return b.matches('.sel')&&r.top>=-1&&r.bottom<=innerHeight+1&&el.scrollWidth<=el.clientWidth+1;
        }"""), key
        pad('a')

    def visible(text):
        page.locator('#popup',has_text=text).wait_for()

    def store():
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').first.click()
        page.locator('.zp-landing').wait_for()

    page.route("**/*",serve)
    page.goto(URL)
    page.locator('.zp-badge').wait_for()
    store()
    choose('more')
    page.locator('[data-action="premium:smart"].sel').wait_for()
    choose('install')
    for key in ['deck:status','games:linux','games:windows']:
        assert page.locator('#popup [data-action="'+key+'"]').count()
    pad('b')
    choose('party')
    visible('2 Controller zugeordnet')
    assert 'SuperTuxKart' in page.locator('#popup').inner_text()
    assert 'Wesnoth' not in page.locator('#popup').inner_text()
    choose('party:rules')
    visible('Wesnoth <img>')
    assert not page.locator('#popup img').count()
    choose('party:game1')
    choose('party:size2')
    pad('b')
    visible('2 Controller zugeordnet')
    visible('Wesnoth')
    seats[:]=[1,2,3]
    choose('party:poll')
    visible('3 Controller zugeordnet')
    assert 'Wesnoth' not in page.locator('#popup').inner_text()
    choose('party:vote')
    choose('roulette:vote1')
    choose('roulette:continue')
    choose('roulette:vote0')
    choose('roulette:continue')
    choose('roulette:vote0')
    assert page.locator('#popup meter').evaluate_all("m=>m.map(x=>x.value)") == [2,1,0]
    assert not launches
    pad('b')
    visible('3 Controller zugeordnet')
    pad('b')
    choose('roulette')
    choose('roulette:n2')
    choose('roulette:vote1')
    choose('roulette:continue')
    choose('roulette:vote0')
    visible('Gleichstand')
    pad('b')
    choose('roulette:n1')
    choose('roulette:vote2')
    assert page.locator('#popup meter').count()==3
    pad('b')
    pad('b')
    choose('comeback')
    choose('comeback:pick0')
    visible('Zuletzt am')
    visible('Beschleunigen')
    choose('comeback:edit')
    choose('comeback:char10')
    choose('comeback:char0')
    choose('comeback:del')
    choose('comeback:space')
    choose('comeback:char1')
    choose('comeback:save')
    visible('A w')
    page.reload()
    page.locator('.zp-badge').wait_for()
    store()
    choose('comeback')
    choose('comeback:pick0')
    visible('A w')
    choose('comeback:delete')
    choose('comeback:cancel')
    visible('A w')
    choose('comeback:delete')
    choose('comeback:erase')
    visible('Was steht als Nächstes an?')
    pad('b')
    pad('b')
    choose('party')
    choose('party:start0')
    page.locator('#popup').wait_for(state='hidden')
    assert launches == ['supertuxkart'] and not errors, (launches,errors)
    page.close()
    print('OK · Party counts unique seats, filters local games, handles vote ties and saves/deletes Comeback notes')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        check(browser)
        browser.close()
