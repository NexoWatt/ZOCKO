"""Run original, tiny hardware probes through the offline Linux and WebView paths."""
import base64
import os
from pathlib import Path
import struct
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'linux'))
import launcher


def probes():
    # CGB: switch LCD off, set BG palette 0 colour 0 to red, switch LCD back on.
    rom = bytearray(32768)
    rom[0x100:0x104] = bytes.fromhex("00 c3 50 01")
    rom[0x143] = 128
    rom[0x14d] = (-25 - sum(rom[0x134:0x14d])) & 255
    code = bytes.fromhex("AF E0 40 3E 80 E0 68 3E 1F E0 69 AF E0 69 3E 91 E0 40 18 FE")
    rom[0x150:0x150+len(code)] = code
    yield "gbc", "gbc", rom, [160, 144, 255, 0, 0]

    # GBA: ARM mode 3 loop, mirror KEYINPUT to video RAM for input assertions.
    rom = bytearray(32768)
    rom[:4] = struct.pack("<I", 0xea00002e)
    rom[0xb2] = 0x96
    rom[0xbd] = (-25 - sum(rom[0xa0:0xbd])) & 255
    struct.pack_into("<10I", rom, 0xc0, 0xe3a00301, 0xe3a01003, 0xe3811c04, 0xe1c010b0,
                     0xe3a00406, 0xe59f2008, 0xe1d210b0, 0xe1c010b0, 0xeafffffc, 0x04000130)
    yield "gba", "gba", rom, [240, 160, 255, 255, 0]

    def output(port, value):
        return bytes((0x3e, value, 0xd3, port))

    # Z80: set a solid background through each model's VDP ports.
    for system, ext, region in [('sms', 'sms', 0x4c), ('gamegear', 'gg', 0x6c), ('sg1000', 'sg', 0)]:
        rom = bytearray(32768)
        if region:
            rom[0x7ff0:0x7ff8] = b'TMR SEGA'
            rom[0x7fff] = region
            code = output(0xbf, 4) + output(0xbf, 0x80)
            code += output(0xbf, 0) + output(0xbf, 0xc0)
            code += output(0xbe, 3 if ext == 'sms' else 15) + output(0xbe, 0)
        else:
            code = output(0xbf, 6) + output(0xbf, 0x87)
        code += output(0xbf, 0x40) + output(0xbf, 0x81) + bytes.fromhex('18 fe')
        rom[:len(code)] = code
        size = [160, 144] if ext == 'gg' else [256, 192]
        yield system, ext, rom, size + ([255, 0, 0] if region else [160, 32, 32])


RUN = """async ([system,ext,data])=>{
 const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
 const file=new File([bytes],'probe.'+ext);
 const id=await Retro.add(file);
 const item=(await Retro.list()).find(a=>a.id===id);
 if(item.system!==system)throw Error('wrong system detected');
 const rom=await Retro.unpack(item);
 let samples=0;
 const audio={sample(value){if(!Number.isFinite(value))throw Error('NaN');samples++}};
 const canvas=document.createElement('canvas');
 const info=ZCores.get(system);
 canvas.width=info.width;canvas.height=info.height;
 const encode=bytes=>{
   let text='';
   for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.slice(i,i+8192));
   return btoa(text);
 };
 const engine=ZCores.create(system,rom,canvas,audio,encode);
 const pixel=()=>Array.from(canvas.getContext('2d').getImageData(0,0,1,1).data).slice(0,3);
 for(let i=0;i<10;i++)engine.frame();
 const frame=[canvas.width,canvas.height,...pixel()];
 const saved=engine.save();
 for(const bad of [{...saved,format:'wrong'},{...saved,data:''},{...saved,data:'AAAA'+saved.data.slice(4)}]){
   let refused=false;
   try{engine.load(bad)}catch{refused=true}
   if(!refused)throw Error('bad snapshot accepted');
 }
 engine.load(saved);
 engine.frame();
 engine.frame();
 if(pixel().join()!==frame.slice(2).join())throw Error('state not restored');
 Retro.start(item,rom,error=>{if(error)throw Error(error)});
 if(ZCores.valid(system,new Uint8Array(8)))throw Error('bad cartridge accepted');
 return {id,samples,frame};
}"""


def check():
    with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        page = browser.new_page(viewport={'width': 830, 'height': 390}, has_touch=True, offline=True)
        page.set_default_timeout(5000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto((ROOT / 'web/index.html').as_uri())

        def until(expression):
            # Keep the application CSP active, including the ban on JS eval.
            for _ in range(120):
                if page.evaluate(expression):
                    return
                page.wait_for_timeout(40)
            raise AssertionError((expression, errors, page.locator('#console').all_inner_texts()))

        ids = []
        for system, ext, data, expected in probes():
            path = Path(system) / ('probe.' + ext)
            (work / path).parent.mkdir()
            (work / path).write_bytes(data)
            assert not launcher.supported_cart(system, data[:16])
            assert launcher.internal_cart(path)
            encoded = launcher.read_cart(Path(work), path)
            assert base64.b64decode(encoded) == data
            result = page.evaluate(RUN, [system, ext, encoded])
            assert result['frame'] == expected, (system, result)
            assert 8000 < result['samples'] < 10500, result
            ids.append(result['id'])
            if system == 'gba':
                green = "document.querySelector('#console canvas').getContext('2d').getImageData(0,0,1,1).data[1]"
                until(green + '===255')
                page.keyboard.down('q')
                until(green + '<128')
                page.keyboard.up('q')
                until(green + '===255')
                page.locator('#console [data-key=rt]').hover()
                page.mouse.down()
                until(green + '<200')
                page.mouse.up()
                until(green + '===255')
            page.locator('#console [data-fn=pause]').tap()
            page.locator('#console [data-fn=save]').tap()
            until("document.querySelector('.pausepanel small').textContent.includes('gespeichert')")
            page.locator('#console [data-fn=cover]').tap()
            until("document.querySelector('.pausepanel small').textContent.includes('Titelbild')")
            page.locator('#console [data-fn=load]').tap()
            until("document.querySelector('.pausepanel').hidden")
            page.locator('#console .deck-top [data-fn=quit]').tap()
            assert not errors, errors
            print('OK ·', system, 'local import, pixels, audio samples, checkpoints and artwork')
        page.reload()
        page.evaluate('() => Retro.list()')
        page.locator('[data-action="page:4"]').first.tap()
        until("document.querySelectorAll('#rom-grid .tile.photo img.game-photo').length===5")
        for title in ids:
            assert page.evaluate("id=>Retro.cover(id)?.startsWith('iVBOR')", title), title
            page.evaluate("id=>Retro.forget(id)", title)
        assert not page.evaluate('() => Retro.list()')
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    check()
