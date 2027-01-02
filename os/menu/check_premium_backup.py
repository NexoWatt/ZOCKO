"""Real Lichtspur, controller, IndexedDB and local .zsave service in a private test home."""
import base64
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from check_premium import pad_to
from check_system import PAGE, URL
from ui_probe import configure_waits
import premium_backup


PACK = json.loads((Path(__file__).resolve().parents[2] / "commerce/demo-pack.json").read_text())
GAME = "demo:lichtspur"
ENDPOINT = URL + "api/premium-backup"


def check(browser):
    with tempfile.TemporaryDirectory() as work:
        home = Path(work).resolve()
        mounts = home/"mountinfo"
        mounts.write_text("")
        with patch.multiple(premium_backup, USER=os.getuid(), HOME=home, USB=home/"usb",
                            AUTOMOUNT=home/"auto", NAS=home/"nas", MOUNTS=mounts,
                            BLOCK=home/"block", BOOT=home/"boot"):
            _exercise(browser, home)


def _exercise(browser, home):
    assert premium_backup.HOME == home and home != Path.home()
    page = browser.new_page(viewport=dict(width=1280, height=720))
    probe = configure_waits(page, timeout=9000)
    errors, requests, writes = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if url == URL+"api/premium":
            assert route.request.post_data_json == dict(action="premium-status")
            return route.fulfill(json=dict(ok=True, active=True, enabled=True, pack=PACK))
        if url == ENDPOINT:
            data = route.request.post_data_json
            action = data["action"]
            assert action in ("backup-targets", "backup-list", "backup-read", "backup-write")
            if action != "backup-targets":
                assert (data["id"], data["system"], data["target"]) == (GAME, "gb", "local")
            requests.append(action)
            reply = premium_backup.handle(data)
            assert reply["ok"], (action, reply.get("error"))
            if action == "backup-targets":
                assert [v["id"] for v in reply["targets"] if v["available"]] == ["local"]
            if action == "backup-write":
                records = list(home.rglob(reply["token"]+".zsave"))
                assert len(records) == 1
                raw = records[0].read_bytes()
                assert raw == base64.b64decode(data["file"], validate=True)
                writes.append(json.loads(raw)["state"])
            return route.fulfill(json=reply)
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def choose(selector, scope="#popup", selected=".sel"):
        button = page.locator(scope+" "+selector)
        if scope == "#popup":
            pad_to(button)
            return pad("a")
        button.wait_for()
        step = button.evaluate("""(b,args)=>{
          const all=[...document.querySelectorAll(args[0]+' button')];
          const from=all.findIndex(e=>e.matches(args[1]));
          return from < 0 ? null : all.indexOf(b)-from
        }""", [scope, selected])
        assert step is not None, selector
        for _ in range(abs(step)):
            pad("right" if step > 0 else "left")
        assert button.evaluate("(b,q)=>b.matches(q)", selected), selector
        pad("a")

    def option(command):
        choose('[data-fn="'+command+'"]', '#console .pausepanel', '.chosen')

    def control(command):
        return page.locator('#popup [data-action="premium:'+command+'"]')

    def select(command):
        choose('[data-action="premium:'+command+'"]')

    def confirm(area="vault"):
        control(area+":confirm").wait_for()
        assert "Abbrechen" in page.locator('#popup .sel').inner_text()
        select(area+":confirm")

    def start():
        page.goto(URL)
        page.locator('.zp-badge').wait_for()
        # Observe the real engine's move counter, without injecting a saved state.
        page.evaluate("""() => {
          const makeGB=window.zGameBoy;
          window.zGameBoy=sink=>{
            const engine=makeGB(sink);
            if(sink)window.playingGB=engine;
            return engine;
          }
        }""")
        for key in ["r", "r", "right", "right", "right"]:
            pad(key)
        page.locator('.sel[data-item="demo:lichtspur"]').wait_for()
        pad("a")
        page.locator('#console>canvas').wait_for()
        probe("""() => {
            const c=document.querySelector('#console>canvas');
            const pixels=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
            return new Set(new Uint32Array(pixels.buffer)).size>=3;
        }""")

    def moves(n):
        # Lichtspur records two bytes per move on its own undo stack. Wait
        # for PREV to observe release too, otherwise an immediate pause
        # can freeze the first press and the next tap is interpreted as held.
        probe("""n=>{
            const m=window.playingGB.memory.memoryBytes;
            return m[0xc004]===2*n && m[0xc005]===0;
        }""", arg=n)

    def open_backup():
        page.reload()
        page.locator('.zp-badge').wait_for()
        for key in ["r", "r", "r", "r", "up", "up", "a"]:
            pad(key)
        select("vault")
        select("vault:target:local")
        select("vault:title:"+GAME)

    def saved(previous=False):
        return page.evaluate("""async id=>{
          const db=await Retro.premiumDB();
          return new Promise((ok,fail)=>{
            const req=db.transaction('states').objectStore('states').get(id);
            req.onsuccess=()=>ok(req.result);
            req.onerror=()=>fail(req.error);
          });
        }""", [GAME, "previous"] if previous else GAME)

    def writing(response):
        return response.url == ENDPOINT and response.request.post_data_json["action"] == "backup-write"

    page.route("**/*", serve)
    start()
    moves(0)
    pad("l")
    option("save")
    page.locator('#console small', has_text='gespeichert').wait_for()
    option("quit")
    baseline = saved()
    assert baseline and saved(True) is None
    open_backup()
    assert not writes and not list(home.rglob("*.zsave"))
    select("vault:enable")
    control("vault:confirm").wait_for()
    pad("b")
    control("vault:enable").wait_for()
    assert not page.evaluate("localStorage.getItem('zocko.backup.v1.gb.demo:lichtspur')")
    select("vault:enable")
    confirm()
    control("vault:disable").wait_for()

    # Two distinct backups. Automatic quit must not overwrite the regular save.
    start()
    pad("right")
    moves(1)
    pad("l")
    with page.expect_response(writing):
        option("save")
    page.locator('#console small', has_text='gespeichert').wait_for()
    regular = saved()
    assert regular == writes[0] and saved(True) == baseline
    option("resume")
    pad("right")
    moves(2)
    pad("l")
    with page.expect_response(writing):
        option("quit")
    assert len(writes) == len(list(home.rglob("*.zsave"))) == 2
    assert writes[1] != regular and saved() == regular
    assert base64.b64decode(writes[1]["arrays"][1])[0xc004] == 4

    open_backup()
    control("vault:version:1").wait_for()
    select("vault:version:0")
    control("vault:confirm").wait_for()
    assert saved() == regular
    confirm()
    control("saves:title:"+GAME).wait_for()
    assert saved() == writes[1] and saved(True) == baseline
    select("saves:title:"+GAME)
    select("saves:undo")
    confirm("saves")
    page.locator('#popup', has_text='Stand wiederhergestellt').wait_for()
    assert saved() == regular and saved(True) == baseline

    open_backup()
    select("vault:disable")
    confirm()
    control("vault:enable").wait_for()
    assert not page.evaluate("localStorage.getItem('zocko.backup.v1.gb.demo:lichtspur')")
    start()
    pad("l")
    option("load")
    moves(1)
    pad("l")
    option("quit")
    assert requests.count("backup-write") == 2 and "backup-read" in requests
    assert len(list(home.rglob("*.zsave"))) == 2
    assert not errors, errors
    page.close()
    print("OK · Lichtspur controller, opt-in, real local save and quit backups, restore, undo and opt-out")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
