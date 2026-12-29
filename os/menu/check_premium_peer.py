"""Real Chromium loopback streams and synthetic TURN-only policy checks."""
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


def check_roles(page):
    # Three independently labelled channels to the same canvas. A viewer
    # receives a picture but can never inject a pressed or released key.
    page.evaluate("""async()=>{
      const proto=RTCDataChannel.prototype, original=proto.send;
      window.watchPackets=[];
      proto.send=function(data){
        if(data==='view'){window.viewerChannel=this;watchPackets.push(data)}
        return original.call(this,data);
      };
      window.restoreSend=()=>{proto.send=original};
      const board=document.createElement('canvas'), draw=board.getContext('2d');
      board.width=320;board.height=180;
      draw.fillStyle='#ff5611';draw.fillRect(0,0,320,180);
      const capture=board.captureStream.bind(board);
      window.requestedRates=[];
      board.captureStream=n=>{requestedRates.push(n);return capture(n)};
      window.seat=async(slot,wide,fps)=>{
        const view=document.createElement('video'),events=[],controls=[],host=[];
        view.autoplay=true;view.muted=true;document.body.appendChild(view);
        const h=await testPeer.host(board,null,{slot,wide,fps,grid:true,onState:s=>host.push(s),onKeys:m=>controls.push(m)});
        const g=await testPeer.guest(h.offer,view,{slot:2,onState:s=>events.push(s),
          onSlot:n=>events.push(n),onWide:w=>events.push(w),onGrid:()=>view.dataset.grid='yes'});
        await h.accept(g.answer);
        return {h,g,events,controls,host,view};
      };
      window.seats=await Promise.all([seat(0,true,30),seat(3,true,60),seat(4,false,30)]);
    }""")
    page.wait_for_function("""()=>seats.every(s=>s.host[0]==='connected'&&s.events[2]==='connected'&&
       s.view.videoWidth===320&&s.view.videoHeight===180)""")
    assert page.evaluate('()=>seats.map(s=>s.events.slice(0,2))') == [[0, False],[3, True],[4, False]]
    assert page.evaluate('()=>seats.map(s=>s.view.dataset.grid)') == [None,'yes','yes']
    assert page.evaluate('()=>requestedRates') == [30,60,30]
    page.evaluate('()=>{seats[0].g.keys(7);seats[1].g.keys(0xabcd);seats[2].g.keys(214)}')
    page.wait_for_function("()=>seats[1].controls.at(-1)===0xabcd&&seats[2].controls.at(-1)===214&&watchPackets.length>=3")
    assert page.evaluate('()=>!seats[0].controls.length&&seats[0].host.length===1')
    page.evaluate('()=>{seats[1].g.keys(65536);seats[2].g.keys(256)}')
    page.wait_for_function("()=>seats[1].controls.at(-1)===0&&seats[2].controls.at(-1)===0")
    page.evaluate("()=>{seats[1].g.keys(65535);viewerChannel.send(Uint8Array.of(0))}")
    page.wait_for_function("()=>seats[0].host.at(-1)==='closed'&&seats[1].controls.at(-1)===65535")
    assert page.evaluate('()=>!seats[0].controls.length&&seats[1].host.length===1&&seats[2].host.length===1')
    page.evaluate("async()=>{seats[1].g.close();seats[2].g.close();window.spectator=await seat(0,false,30)}")
    page.wait_for_function("()=>spectator.host.at(-1)==='connected'")
    page.evaluate("()=>viewerChannel.send(Uint8Array.of(255))")
    page.wait_for_function("()=>spectator.host.at(-1)==='closed'")
    assert page.evaluate("()=>!spectator.controls.length")
    page.evaluate('()=>restoreSend()')


def check_relay(page, offer, answer):
    # No external signaling or real TURN endpoint. Supply a synthetic
    # allocation to both ends and inspect the descriptions crossing the API.
    page.evaluate(r"""async ([offer,answer])=>{
      const RTC=window.RTCPeerConnection,configs=[],accepted=[];
      const row='a=candidate:123 1 udp 2122260223 93.184.216.34 49180 typ relay raddr 172.16.0.7 rport 58393 generation 0 network-id 1';
      const source=text=>text.replace(/^a=candidate:[^\r]+/m,line=>line+'\r\n'+row)
         .replace('c=IN IP4 0.0.0.0','c=IN IP4 172.16.0.7');
      const server={urls:'turns:relay.example.test:5349?transport=tcp',
        username:'2000000000:'+'a'.repeat(24),credential:'A'.repeat(27)+'='};
      const options={iceServers:[server]};
      const check=(test,msg)=>{if(!test)throw Error(msg)};
      async function reject(fn){
        try{await fn()}catch{return}
        throw Error('Unexpected online handshake');
      }
      window.RTCPeerConnection=class {
        constructor(config){configs.push(config);this.iceGatheringState='complete'}
        close(){}
        addTransceiver(){}
        createDataChannel(label){return {label,ordered:true,close(){}}}
        async createOffer(){return {type:'offer',sdp:source(offer)}}
        async createAnswer(){return {type:'answer',sdp:source(answer)}}
        async setLocalDescription(x){this.localDescription=x}
        async setRemoteDescription(x){accepted.push(x)}
      };
      try{
        for(const iceServers of [[],null,[server,server],[{...server,urls:'stun:relay.example.test'}],
          [{...server,urls:'turns:localhost:5349?transport=tcp'}],[{...server,credential:''}]]){
          await reject(()=>premiumPeer.host(screenCanvas,null,{iceServers}));
        }
        for(const mode of [{slot:1},{slot:5},{slot:'0'},{fps:120},{online:true}]){
          await reject(()=>premiumPeer.host(screenCanvas,null,mode));
        }
        check(configs.length===0,'invalid configuration started a peer');
        const h=await premiumPeer.host(screenCanvas,null,options);
        const g=await premiumPeer.guest(h.offer,video,options);
        await h.accept(g.answer);h.close();g.close();
        check(configs.length===2&&configs.every(c=>c.iceTransportPolicy==='relay'&&
            JSON.stringify(c.iceServers)===JSON.stringify([server])),'relay-only policy');
        for(const sdp of [h.offer,g.answer]){
          check(!sdp.includes('typ host')&&!sdp.includes('172.16.0.7')&&!sdp.includes(server.username)&&
            !sdp.includes(server.credential)&&sdp.includes('typ relay raddr 0.0.0.0 rport 0'),'exposed local IP');
        }
        for(const addr of ['192.168.10.1','10.1.1.1','172.31.0.1','127.0.0.1','169.254.1.1',
          '100.64.0.1','0.0.0.0','224.1.1.1','198.51.100.1','198.18.1.1','255.255.255.255']){
          await reject(()=>premiumPeer.guest(h.offer.replace('93.184.216.34',addr),video,options));
        }
        for(const bad of [offer,source(offer),h.offer.replace('typ relay','typ srflx'),
          h.offer.replace('rport 0','rport 2020'),h.offer.replace('raddr 0.0.0.0','raddr 192.168.1.24'),
          h.offer.replace(' udp ',' tcp '),h.offer.replace('49180 typ relay','3478 typ relay')]){
          await reject(()=>premiumPeer.guest(bad,video,options));
        }
        await reject(()=>premiumPeer.guest(h.offer,video,{}));
        check(accepted.length===2&&configs.length===2,'mixed ICE candidates accepted');
      }finally{window.RTCPeerConnection=RTC}
    }""",[offer,answer])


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
      window.h=await testPeer.host(screenCanvas,null,{...hostCallbacks,split:true});
      window.g=await testPeer.guest(h.offer,video,{onState:s=>guestStates.push(s),
        onSlot:n=>window.guestSlot=n,onSplit:()=>window.bottomView=true});
      await h.accept(g.answer);
      return !h.offer.includes('m=audio ')&&!g.answer.includes('m=audio ');
    }""")
    page.wait_for_function("()=>hostStates[0]==='connected'&&guestStates[0]==='connected'&&video.readyState>=2")
    assert page.evaluate("()=>guestSlot===2&&bottomView&&video.srcObject.getAudioTracks().length===0")
    page.evaluate("()=>h.close()")
    page.wait_for_function("()=>guestStates.at(-1)==='closed'&&!video.srcObject")
    check_roles(page)
    check_relay(page,offer,answer)
    page.evaluate('()=>ac.close()')
    assert not errors, errors
    context.close()
    print('OK · real Chromium local video and audio, seats 2–4, 8/16-bit controls, viewer isolation, synthetic relay policy')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'), args=FLAGS)
        check(browser)
        browser.close()
