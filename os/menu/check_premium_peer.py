"""One real, offline Chromium canvas stream, NES keys and teardown on loopback."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:39741/premium-peer-test'
SOURCE = Path(__file__).with_name('premium_peer.js').read_text()
# Permit only the loopback adapter in the disposable browser fixture.
TEST_SOURCE = SOURCE.replace('const permitHost=value=>privateIP(value)||', "const permitHost=value=>value==='127.0.0.1'||")
FLAGS = ["--allow-loopback-in-peer-connection", "--use-fake-device-for-media-stream",
         "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
         "--autoplay-policy=no-user-gesture-required"]


def check(browser):
    context = browser.new_context(service_workers='block')
    # As in test_stream_loopback, unlock loopback ICE with synthetic devices in
    # a disposable browser. No microphone, camera or display stream is opened.
    context.grant_permissions(['camera', 'microphone'], origin=URL)
    page = context.new_page()
    page.set_default_timeout(10000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    html = '<canvas width="256" height="240"></canvas><video autoplay muted playsinline></video>'
    page.route('**/*', lambda route: route.fulfill(content_type='text/html', body=html)
               if route.request.url == URL else route.abort())
    page.goto(URL)
    assert TEST_SOURCE != SOURCE
    page.add_script_tag(content=SOURCE)
    page.add_script_tag(content=TEST_SOURCE.replace('const premiumPeer=', 'const testPeer='))
    page.evaluate("""() => {
      const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d');
      window.screenCanvas=canvas;
      window.video=document.querySelector('video');
      window.paint=0;
      function frame(){
        ctx.fillStyle='#dd1432';ctx.fillRect(0,0,256,240);
        ctx.fillStyle='#ffeedd';ctx.fillRect(paint++%240,5,16,10);
        requestAnimationFrame(frame);
      }
      // Start on a paused picture so sending the first frame cannot rely
      // on the next step from the game engine.
      ctx.fillStyle='#dd1432';ctx.fillRect(0,0,256,240);
      window.resumeGame=frame;
      window.hostStates=[];window.guestStates=[];window.inputs=[];
      const ac=new AudioContext(), zero=ac.createConstantSource(), sink=ac.createMediaStreamDestination();
      zero.offset.value=0;zero.connect(sink);zero.start();
      window.audio=sink.stream.getAudioTracks()[0];window.ac=ac;
      window.hostCallbacks={onState:x=>hostStates.push(x),onKeys:x=>inputs.push(x)};
    }""")
    offer = page.evaluate("""async()=>{
      window.h=await testPeer.host(screenCanvas,audio,hostCallbacks);
      return h.offer;
    }""")
    assert 'm=video ' in offer and 'm=audio ' in offer and 'm=application ' in offer
    assert " 127.0.0.1 " in offer and " tcp " not in offer and offer.count('a=sendonly')==2
    assert page.evaluate("""async()=>{
      const candidates=h.offer.split('\\r\\n').filter(l=>l.startsWith('a=candidate:'));
      const original=candidates[0];
      for(const row of [original, original.replace('127.0.0.1','198.51.100.5'),
        original.replace('127.0.0.1','untrusted.example'),original.replace('127.0.0.1','10.1.2.3').replace('typ host','typ relay')]){
        try{await premiumPeer.guest(h.offer.replace(original,row),video);return false}catch{}
      }
      return !video.srcObject;
    }""")
    answer = page.evaluate("""async()=>{
      window.g=await testPeer.guest(h.offer,video,{onState:s=>guestStates.push(s)});
      await h.accept(g.answer);return g.answer;
    }""")
    assert answer.count('a=recvonly')==2 and " 127.0.0.1 " in answer
    page.wait_for_function("()=>hostStates[0]==='connected'&&guestStates[0]==='connected'&&video.readyState>=2")
    color = page.evaluate("""()=>{
      const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
      ctx.drawImage(video,0,0,16,16);
      return Array.from(ctx.getImageData(8,8,1,1).data);
    }""")
    assert color[0]>150 and color[1]<70 and color[2]<100, color
    assert page.evaluate("()=>video.srcObject.getAudioTracks().length===1")
    page.evaluate("()=>resumeGame()")
    page.wait_for_function("()=>video.getVideoPlaybackQuality().totalVideoFrames>=3")
    page.evaluate("()=>g.keys(129)")
    page.wait_for_function("()=>inputs.filter(n=>n===129).length>=3")
    page.evaluate("()=>g.keys(300)")
    page.wait_for_function("()=>inputs.at(-1)===0")
    page.evaluate("()=>g.keys(255)")
    page.wait_for_function("()=>inputs.at(-1)===255")
    # Drop held-key packets while the media channel still works. The game
    # must release player two and resume input on the next heartbeat.
    page.evaluate("""()=>{
      const proto=RTCDataChannel.prototype, send=proto.send;
      window.restorePad=()=>{proto.send=send};
      proto.send=function(data){if(data[0]!==255)return send.call(this,data)};
    }""")
    page.wait_for_function("()=>inputs.at(-1)===0", timeout=3000)
    page.evaluate("()=>restorePad()")
    page.wait_for_function("()=>inputs.at(-1)===255")
    page.evaluate("()=>g.close()")
    page.wait_for_function("()=>hostStates.at(-1)==='closed'&&inputs.at(-1)===0")
    assert page.evaluate("()=>!video.srcObject&&guestStates.length===1&&audio.readyState==='live'")
    assert page.evaluate("""async()=>{
      window.hostStates=[];window.guestStates=[];window.inputs=[];
      window.h=await testPeer.host(screenCanvas,null,hostCallbacks);
      window.g=await testPeer.guest(h.offer,video,{onState:s=>guestStates.push(s)});
      await h.accept(g.answer);
      return !h.offer.includes('m=audio ')&&!g.answer.includes('m=audio ');
    }""")
    page.wait_for_function("()=>hostStates[0]==='connected'&&guestStates[0]==='connected'&&video.readyState>=2")
    assert page.evaluate("()=>video.srcObject.getAudioTracks().length===0")
    page.evaluate("()=>h.close()")
    page.wait_for_function("()=>guestStates.at(-1)==='closed'&&!video.srcObject")
    page.evaluate('()=>ac.close()')
    assert not errors, errors
    context.close()
    print('OK · local canvas and audio, real WebRTC, controller heartbeat and release, invalid ICE rejected')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'), args=FLAGS)
        check(browser)
        browser.close()
