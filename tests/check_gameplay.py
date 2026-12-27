"""Offline cartridge tests for game timing, audio and checkpoint portability."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

# Inject a deterministic display clock around a single real bundled game.
# A 120 Hz screen should not run the simulation twice as fast as a 60 Hz one.
CLOCK = """([hz, mode]) => {
 const raf=window.requestAnimationFrame, cancel=window.cancelAnimationFrame;
 const quality=window.ZockoQuality, make=ZSprung.create;
 let next=null,advanced=0,painted=0,last;
 try{
   window.ZockoQuality={settings:()=>({metrics:true,mode}),record:(fps,p95)=>{last={fps,p95}}};
   window.requestAnimationFrame=f=>{next=f;return 1};
   window.cancelAnimationFrame=()=>{next=null};
   ZSprung.create=canvas=>{
     const port=make(canvas), frame=port.frame;
     port.frame=show=>{advanced++;if(show)painted++;frame(show)};
     return port;
   };
   Retro.start({port:'wolkensaat',name:'Wolkensaat'},null,()=>{});
   for(let i=0;i<=hz*2;i++)next(i*1000/hz);
   const fps=document.querySelector('#console strong').textContent;
   const before=[advanced,painted],measurement=last;
   next(5010);
   const after=[advanced,painted];
   Retro.active.key('l',true);
   const paused=!next;
   const summary=document.querySelector('.pausepanel [data-summary]').textContent;
   document.querySelector('.pausepanel [data-fn=quit]').click();
   return {before,after,measurement,fps,paused,summary};
 } finally {
   window.requestAnimationFrame=raf;window.cancelAnimationFrame=cancel;
   window.ZockoQuality=quality;ZSprung.create=make;
 }
}"""


def check():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        page = browser.new_page(viewport={'width': 840, 'height': 390})
        page.set_default_timeout(6500)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto((ROOT / 'web' / 'index.html').as_uri())
        assert not errors, errors
        for hz, mode, target in [(60, 'auto', 60), (120, 'performance', 60), (120, 'eco', 30)]:
            timing = page.evaluate(CLOCK, [hz, mode])
            assert timing['before'] == [121, target * 2 + 1], timing
            assert timing['after'] == [124, target * 2 + 2], timing
            assert timing['paused'] and 'P95' in timing['summary'], timing
            assert timing['fps'].startswith(f'{target} FPS'), timing
            assert abs(timing['measurement']['fps'] - target) < .1, timing
            assert abs(timing['measurement']['p95'] - 1000 / target) < .1, timing
        print('OK · real game simulation at 60/120 Hz, battery saver, bounded stall and pause')
        page.evaluate("""() => {
          const makeGB=window.zGameBoy;
          window.zGameBoy=sink=>window.core=makeGB(sink);
          window.gameErrors=[];
          const schedule=AudioBufferSourceNode.prototype.start;
          window.played=window.nesPlayed=0;
          AudioBufferSourceNode.prototype.start=function(...args){
            if(this.buffer.sampleRate===44100&&this.buffer.getChannelData(0).some(x=>x!==0))played++;
            if(this.buffer.sampleRate===48000&&this.buffer.getChannelData(0).some(x=>Math.abs(x)>.01))nesPlayed++;
            return schedule.apply(this,args);
          };
        }""")

        def until(expr, arg=None):
            # Keep the app's offline CSP active (no eval in the page).
            for _ in range(120):
                if page.evaluate(expr, arg):
                    return
                page.wait_for_timeout(40)
            raise AssertionError((expr, errors, page.locator('#console').all_inner_texts()))

        def start(index):
            page.evaluate("""i=>{
              const a=ZGames[i];
              Retro.start(a,Retro.unpack(a),e=>{if(e)gameErrors.push(e)});
            }""", index)
            until("""()=>{
              const c=document.querySelector('#console>canvas');
              if(!c)return false;
              const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
              return new Set(new Uint32Array(a.buffer)).size>=3;
            }""")

        def click(action):
            page.locator('#console [data-fn="'+action+'"]:visible').last.click()

        def pause():
            click('pause')
            page.wait_for_selector('.pausepanel:visible')

        def resume_check():
            until("document.querySelector('.pausepanel').hidden")

        def save():
            click('save')
            until("document.querySelector('.pausepanel small').textContent.includes('gespeichert')")

        def export():
            with page.expect_download() as downloading:
                click('export')
            download = downloading.value
            assert download.suggested_filename.endswith('.zsave')
            return download.path().read_bytes()

        def load_file(data):
            with page.expect_file_chooser() as picker:
                click('import')
            picker.value.set_files({'name': 'Test.zsave', 'mimeType': 'application/octet-stream',
                                    'buffer': data})

        def moves(n):
            # Lichtspur pushes two bytes per move onto its undo stack.
            until("n=>core.memory.memoryBytes[0xc004]===2*n", arg=n)

        def verify_sound():
            # Lichtspur itself is silent. Trigger an isolated test pulse on
            # channel 1, then verify the real Web Audio output buffers.
            page.evaluate("""()=>{
              window.played=0;
              core.memory.writeByte(0xff11,128);core.memory.writeByte(0xff12,240);
              core.memory.writeByte(0xff14,128);
            }""")
            until('window.played>0')

        start(3)
        moves(0)
        until("document.querySelector('[data-fn=sound]').textContent==='Ton an'")
        verify_sound()
        pause()
        save()
        gb = export()
        assert json.loads(gb)['system'] == 'gb'
        click('resume')
        verify_sound()
        page.keyboard.press('ArrowRight')
        moves(1)
        pause()
        save()
        click('previous')
        resume_check()
        moves(0)
        pause()
        click('load')
        resume_check()
        moves(1)
        pause()
        load_file(gb)
        resume_check()
        moves(0)
        click('sound')
        until("document.querySelector('[data-fn=sound]').textContent==='Ton aus'")
        click('quit')
        start(3)
        assert page.locator('#console [data-fn=sound]').get_attribute('aria-pressed') != 'true'
        click('sound')
        until("document.querySelector('[data-fn=sound]').textContent==='Ton an'")
        pause()
        click('load')
        resume_check()
        moves(1)
        verify_sound()
        click('quit')
        print('OK · Game Boy audio, primary/previous saves, export, non-destructive import, restart')
        start(1)
        until("document.querySelector('[data-fn=sound]').textContent==='Ton an'")
        page.wait_for_timeout(650)
        page.evaluate('window.nesPlayed=0')
        page.evaluate("window.padKey('a')")
        until("window.nesPlayed>0")
        page.evaluate("window.padKeyUp('a')")
        click('quit')
        print('OK · NES cartridge sound starts automatically and controller A generates Web Audio')
        start(0)
        pause()
        nes = export()
        assert json.loads(nes)['system'] == 'nes'
        damaged = json.loads(nes)
        damaged['state']['cpu']['REG_X'] += 1
        for invalid in [gb, nes[:-3], json.dumps(damaged).encode(), b'x' * (2 * 1024 * 1024 + 1)]:
            page.evaluate("document.querySelector('.pausepanel small').textContent=''")
            load_file(invalid)
            until("document.querySelector('.pausepanel small').textContent.includes('beschädigt')")
            assert page.locator('.pausepanel:visible').count() == 1
        load_file(nes)
        resume_check()
        click('quit')
        start(1)
        pause()
        load_file(nes)
        until("document.querySelector('.pausepanel small').textContent.includes('beschädigt')")
        assert page.locator('.pausepanel:visible').count() == 1
        click('quit')
        start(0)
        pause()
        page.evaluate("window.Pad={saveCheckpoint:s=>{window.backup=s;return true}}")
        click('export')
        until("window.backup&&JSON.parse(backup).system==='nes'")
        click('quit')
        assert page.evaluate('gameErrors') == [] and not errors, (errors, page.evaluate('gameErrors'))
        print('OK · NES roundtrip, mock Android export, rejected wrong ROM, damaged and oversized backups')
        browser.close()


if __name__ == '__main__':
    check()
