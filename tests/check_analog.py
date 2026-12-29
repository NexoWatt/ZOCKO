"""Chromium controller checks with mocked Android input and a standard Web Gamepad."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = (Path(__file__).resolve().parents[1] / "web/index.html").as_uri()
JAVA_MOCK = """
window.Pad={
  apps(){return JSON.stringify({platform:'android',apps:[]})},
  status(){return JSON.stringify({battery:82,online:true,charging:false})}
};
"""
WEB_MOCK = """
window.pads=[{index:2,id:'Gamepad',mapping:'standard',connected:true,
  buttons:Array.from({length:17},()=>({pressed:false,value:0})),axes:[0,0,0,0]}];
Object.defineProperty(navigator,'getGamepads',{value:()=>[null,null,...pads]});
"""
PAIR_MOCK = """
window.pads=[0,1].map(index=>({index,id:'Pro Controller',mapping:'standard',connected:true,
  buttons:Array.from({length:17},()=>({pressed:false,value:0})),axes:[0,0,0,0]}));
Object.defineProperty(navigator,'getGamepads',{value:()=>pads});
"""


def check_pair(p):
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()

    def frames():
        p.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")

    def press(index):
        for value in (True,False):
            p.evaluate('([index,value])=>pads[index].buttons[1].pressed=value',[index,value])
            frames()

    shared = "2 Pads teilen dieses Profil."
    label = p.locator('.pad-label span').first
    tap('page:3');tap('test')
    for i,axis in enumerate((.13,-.13)):
        p.evaluate('([i,x])=>pads[i].axes[0]=x',[i,axis])
        frames()
        assert label.inner_text()==f'Browser-Pad {i+1} · Pro Controller'
    assert p.evaluate('ZPad.read(0).lx>0 && ZPad.read(1).lx<0')
    assert shared in p.inner_text('#popup')
    tap('pad:tune')
    p.evaluate('pads[0].axes[0]=.6')
    frames()
    assert label.inner_text().startswith('Browser-Pad 2')
    assert shared in p.inner_text('#popup')
    for w,h in [(640,360),(800,360),(390,844),(1280,720)]:
        p.set_viewport_size(dict(width=w,height=h))
        assert p.locator('#popup .dialog').evaluate(
            'b=>b.scrollWidth<=b.clientWidth+1&&b.scrollHeight<=b.clientHeight+1'),(w,h)
    p.evaluate('pads[0].connected=false')
    frames()
    assert shared not in p.inner_text('#popup')
    p.evaluate("pads[0].axes[0]=.13;pads[0].connected=true;pads[0].mapping=''")
    frames()
    assert shared not in p.inner_text('#popup')  # Same name, different profile.
    p.evaluate("pads[0].mapping='standard'")
    frames()
    assert shared in p.inner_text('#popup')
    tap('pad:dead+');tap('pad:keep')
    assert p.evaluate('ZPad.read(0).lx===0 && ZPad.read(1).lx===0')
    tap('mapping')
    assert shared in p.inner_text('#popup')
    tap('pad:start');press(1);press(0)
    assert 'Browser-Pad 2' in p.inner_text('#modal-title')
    tap('pad:finish')
    assert 'Browser-Pad 2' in p.inner_text('#popup') and shared in p.inner_text('#popup')
    tap('pad:save')
    assert p.evaluate("""() => ['sticks','pad'].every(k=>{
        const prefix='zocko.'+k+'.v1.';
        const keys=Object.keys(localStorage).filter(key=>key.startsWith(prefix));
        return keys.length===1 && keys[0]===prefix+'web/Pro Controller/standard/17/4';
    })""")
    tap('test')
    for i in (0,1):
        press(i)
        assert p.inner_text('.testkey')=='A' and label.inner_text().startswith(f'Browser-Pad {i+1}')
    print('OK · Two identical browser pads, live labels, shared calibration and button profile')

    p.evaluate("""pads[0].id='ZOCKO Pro Controller 10 (STANDARD GAMEPAD Vendor: 045e Product: 028e)';
                  pads[1].id='ZOCKO Pro Controller 1 (STANDARD GAMEPAD Vendor: 045e Product: 028e)'""")
    frames()
    assert shared in p.inner_text('#popup'),p.inner_text('#popup')
    tap('pad:tune')
    tap('pad:dead+');tap('pad:keep')
    p.evaluate('pads[1].connected=false')
    frames()
    p.evaluate("pads[1].id=pads[1].id.replace('1 (','23 (');pads[1].connected=true")
    frames()
    assert p.evaluate("ZPad.read(1).lx===0 && pads[1].axes[0]===-.13")
    print('OK · Pro controller settings survive input number changes')


def check_polling(browser):
    # Use a private page so the frame count only includes the controller.
    p = browser.new_page()
    p.add_script_tag(content=(Path(__file__).resolve().parents[1] / "retro/controller.js").read_text())
    p.evaluate("""() => {
        let hidden=false, active=true, serial=0, reads=0;
        const pending=new Map(), keys=[];
        const pad={index:0,id:'pad',mapping:'standard',buttons:[1],axes:[.5,0,0,0]};
        navigator.getGamepads=()=>{reads++;return [pad]};
        window.requestAnimationFrame=cb=>{pending.set(serial,cb);return serial++};
        window.cancelAnimationFrame=id=>pending.delete(id);
        Object.defineProperty(document,'hidden',{get:()=>hidden});
        document.hasFocus=()=>active;
        const focus=()=>{active=true;dispatchEvent(new Event('focus'))};
        const blur=()=>{active=false;dispatchEvent(new Event('blur'))};
        const visibility=value=>{
            hidden=value;
            document.dispatchEvent(new Event('visibilitychange'));
        };
        const frame=()=>{
            const batch=[...pending.values()];
            pending.clear();
            for(const callback of batch)callback();
        };
        function check(count,samples,events,axis=false){
            if(pending.size!==count||reads!==samples||keys.join(',')!==events||
               (window.ZPad.read?.().lx>0)!==axis)
                throw Error(JSON.stringify({pending:pending.size,reads,keys,hidden,active}));
        }
        const start=android=>ZPad.create({android,isGame:()=>true,
            down:k=>keys.push(k),up:k=>keys.push('-'+k)});
        const controller=start(false);
        check(1,0,'');
        blur();frame();check(0,0,'');  // A frame handle of zero is valid.
        focus();focus();visibility(false);
        frame();frame();check(1,2,'a',true);
        blur();blur();
        padAxes('native',[1,0,0,0,0,0]);
        controller.input('b',true,'native');
        frame();check(0,2,'a,-a');
        visibility(true);visibility(false);frame();check(0,2,'a,-a');
        focus();frame();check(1,3,'a,-a,a',true);
        visibility(true);focus();frame();check(0,3,'a,-a,a,-a');
        visibility(false);focus();frame();check(1,4,'a,-a,a,-a,a',true);
        controller.destroy();focus();visibility(false);frame();check(0,4,'a,-a,a,-a,a,-a');
        visibility(true);
        const android=start(true);
        visibility(false);focus();android.input('b',true,'native');
        frame();check(0,4,'a,-a,a,-a,a,-a,b');
        android.destroy();
    }""")
    p.close()
    print('OK · Gamepad polling stops on blur, resumes once and releases held inputs')


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**({'executable_path':os.environ['ZOCKO_CHROMIUM']}
                                       if 'ZOCKO_CHROMIUM' in os.environ else {}))
        check_polling(browser)
        errors = []
        def until(p,condition):
            for _ in range(120):
                if p.evaluate(condition):
                    return
                p.wait_for_timeout(25)
            raise AssertionError((condition, errors))

        def page(script):
            p = browser.new_page(viewport=dict(width=800,height=360),has_touch=True)
            p.on('pageerror',lambda e: errors.append(str(e)))
            p.set_default_timeout(3900)
            p.add_init_script(script)
            p.goto(URL)
            until(p,"typeof window.ZPad?.read==='function'")
            return p

        p = page(JAVA_MOCK)
        def tap(action):
            p.locator('[data-action="'+action+'"]').first.tap()
        def key(name):
            p.evaluate("k=>{padKey(k,'android:abcd#3');padKeyUp(k,'android:abcd#3')}",name)
        tap('page:3');tap('test')
        p.evaluate("padAxes('android:abcd#3',[.1,0,-.56,0,.25,.71])")
        state = p.evaluate('ZPad.read()')
        assert state['lx']==0 and abs(state['rx']+.5)<1e-6 and state['lt']==.25 and state['rt']==.71
        assert p.locator('.pad-reading small').all_inner_texts()==['Roh 10 %','Roh 56 %']
        assert p.locator('.pad-values output').all_inner_texts()==['25 %','71 %']
        key('start');key('r');key('y')
        assert '14 %' in p.inner_text('.pad-label') and '105 %' in p.inner_text('.pad-label')
        for w,h in [(640,360),(800,360),(1280,720),(390,844)]:
            p.set_viewport_size(dict(width=w,height=h))
            assert p.locator('#popup .dialog').evaluate(
                'b=>b.scrollWidth<=b.clientWidth+1&&b.scrollHeight<=b.clientHeight+1')
        key('b')
        assert not p.locator('#popup').is_visible()
        tap('test');tap('pad:tune')
        assert '12 %' in p.inner_text('.pad-label') and '100 %' in p.inner_text('.pad-label')
        tap('pad:dead+');tap('pad:sens+');key('a')
        p.reload()
        p.evaluate("padAxes('android:abcd#30',[.13,0,0,0,.1,.7])")
        assert p.evaluate("ZPad.read().lx===0")
        p.evaluate("padAxes('android:abcd#31',[0,.4,.6,.8,.2,.3])")
        assert p.evaluate("ZPad.read(0).rt===.7 && ZPad.read(1).rt===.3")
        p.evaluate("padRelease('android:abcd#31')")
        assert p.evaluate('ZPad.read().rt===.7')
        tap('page:3');tap('test')
        assert '14 %' in p.inner_text('.pad-label') and '105 %' in p.inner_text('.pad-label')
        p.evaluate("padAxes('android:efgh#4',[.13,0,0,0,0,0])")
        assert p.evaluate("ZPad.read().lx>0")
        tap('pad:tune')
        p.evaluate("padRelease('android:efgh#4')")
        assert not p.locator('#popup').is_visible()
        p.evaluate("window.dispatchEvent(new Event('blur'));window.dispatchEvent(new Event('focus'))")
        assert not any(p.evaluate("Object.values(ZPad.read())"))
        p.evaluate("""()=>{
          localStorage.setItem('zocko.pad.v1.native/android:alt',JSON.stringify([['rt','a'],['left','x']]));
          padAxes('android:alt#1',[-1,0,0,0,.7,1]);
        }""")
        assert p.evaluate("ZPad.read().lx===0&&ZPad.read().rt===0&&ZPad.read().lt===.7")
        p.evaluate("padKey('rt','android:digital#2')")
        assert p.evaluate("ZPad.read().rt===1")
        p.evaluate("padKeyUp('rt','android:digital#2')")
        assert p.evaluate("ZPad.read().rt===0")
        print('OK · Android samples, dead zones, calibration, persistence, duplicate pads and disconnect')

        # Use the actual game's canvas transform for steering and the number of
        # active gold HUD segments for speed, without exposing test-only game state.
        result = p.evaluate("""()=>{
          function drive(lx,rt,lt=0,preview=false){
            padAxes('android:race#1',[lx,0,0,0,0,rt]);
            const c=document.createElement('canvas');
            if(!preview)document.body.append(c);
            const game=ZKurvenwind.create(c),ctx=c.getContext('2d');
            let x,segments=0;
            const move=ctx.translate.bind(ctx),rect=ctx.fillRect.bind(ctx);
            ctx.translate=(a,b)=>{x=a;move(a,b)};
            ctx.fillRect=(a,b,w,h)=>{
              if(a>=69&&a<=105&&b>=214&&w===3&&ctx.fillStyle==='#ffd352')segments++;
              rect(a,b,w,h);
            };
            for(let i=0;i<36;i++)game.frame(false);
            if(lt){
              padAxes('android:race#1',[0,0,0,0,lt,0]);
              for(let i=0;i<14;i++)game.frame(false);
            }
            game.frame();game.destroy();c.remove();
            return [x,segments];
          }
          return [drive(.35,1),drive(1,1),drive(0,.35),drive(0,1),drive(0,1,.5),drive(0,1,1),drive(1,1,0,true)];
        }""")
        assert 192 < result[0][0] < result[1][0],result
        assert 0 < result[2][1] < result[3][1] and result[3][1]>result[4][1]>result[5][1],result
        assert result[6]==[192,0],result
        p.close()
        print('OK · Kurvenwind steering, acceleration, braking and isolated previews')

        p = page(WEB_MOCK)
        tap('page:3');tap('test')
        p.evaluate("pads[0].axes=[.06,.08,0,0]")
        until(p,"document.querySelector('.pad-reading small').textContent==='Roh 10 %'")
        assert p.evaluate("ZPad.read().lx===0 && ZPad.read().ly===0")
        p.evaluate("pads[0].axes=[.44,0,1,-1];pads[0].buttons[6].value=.42;pads[0].buttons[7].value=.92")
        until(p,'ZPad.read().rt===.92')
        assert p.locator('.pad-reading small').all_inner_texts()==['Roh 44 %','Roh 100 %']
        state = p.evaluate('ZPad.read()')
        assert state['lt']==.42 and .35<state['lx']<.38 and .70<state['rx']<.71 and -.71<state['ry']<-.70
        p.evaluate('pads[0].connected=false')
        until(p,'Object.values(ZPad.read()).every(n=>n===0)')
        p.close()
        p = page(PAIR_MOCK)
        check_pair(p)
        p.close()
        browser.close()
        assert not errors,errors
        print('OK · Standard Gamepad API, proportional triggers and diagonal normalization')


if __name__=='__main__':
    run()
