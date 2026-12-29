"""Optional Chromium smoke test with native H.264 / Opus receivers on loopback.

Run from the checkout with Python Playwright and a Chromium that supports
H.264 WebRTC. Set ZOCKO_CHROMIUM to an executable path if needed.

    python3 -B os/test_stream_loopback.py
    python3 -B os/test_stream_loopback.py --trial

The trial applies only in this throwaway browser. Camera and microphone
permissions are limited to the intercepted test URL with fake devices.
No provider, game, account or external media server is involved.

The 720p source requests 60 FPS. Both encoding and decoding use this host.
Decoded FPS covers the latest WebRTC sample (~750 ms). Display FPS covers
~4 s. Browser time is the median of five receive-to-display predictions.
These measurements exclude the controller, internet, game server and TV.
"""
import argparse
import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

OS = Path(__file__).resolve().parent
sys.path.insert(0, str(OS / "menu"))
from stream_router import PLAYOUT_TRIAL
URL = "http://127.0.0.1:39741/receiver-test"

# Synthetic moving bars and silence. Only pass loopback host candidates, no
# STUN/TURN. Leave the receiving browser's counters and callbacks unchanged.
START = """async () => {
  const local=c=>c?.type==='host'&&c.protocol==='udp'&&['127.0.0.1','::1'].includes(c.address);
  const a=new RTCPeerConnection({iceServers:[]}), b=new RTCPeerConnection({iceServers:[]});
  const received=new MediaStream(), v=document.querySelector('video');
  v.srcObject=received;
  b.ontrack=e=>received.addTrack(e.track);
  const canvas=document.createElement('canvas'), ctx=canvas.getContext('2d',{alpha:false});
  canvas.width=1280; canvas.height=720;
  let x=0;
  function paint(){
    ctx.fillStyle='#153159';ctx.fillRect(0,0,1280,720);
    ctx.fillStyle='#fb8c55';ctx.fillRect((x++*7)%1270,32,128,640);
    requestAnimationFrame(paint);
  }
  paint();
  const ac=new AudioContext(), zero=ac.createConstantSource(), audio=ac.createMediaStreamDestination();
  zero.offset.value=0;zero.connect(audio);zero.start();
  const video=canvas.captureStream(60).getVideoTracks()[0];
  video.contentHint='detail';
  for(const [track,mime] of [[video,'video/H264'],[audio.stream.getAudioTracks()[0],'audio/opus']]){
    const codecs=RTCRtpSender.getCapabilities(track.kind).codecs.filter(c=>c.mimeType===mime);
    if(!codecs.length)throw Error('Missing '+mime);
    a.addTransceiver(track,{direction:'sendonly'}).setCodecPreferences(codecs);
  }
  async function connect(from,to,description){
    const queued=[];
    from.onicecandidate=({candidate:c})=>{
      if(!local(c))return;
      if(to.remoteDescription)to.addIceCandidate(c);
      else queued.push(c);
    };
    if(description.sdp.includes('a=candidate:'))throw Error('Unexpected early ICE candidates');
    await from.setLocalDescription(description);
    await to.setRemoteDescription(description);
    for(const c of queued)await to.addIceCandidate(c);
  }
  await connect(a,b,await a.createOffer());
  await connect(b,a,await b.createAnswer());
  window.finish=async()=>{
    const picture=b.getReceivers().find(r=>r.track.kind==='video');
    const sound=b.getReceivers().find(r=>r.track.kind==='audio');
    const rows=[...(await sound.getStats()).values()];
    const audio=rows.find(s=>s.type==='inbound-rtp'&&s.kind==='audio');
    const data={audio:audio?.totalSamplesReceived,videoTarget:picture.jitterBufferTarget,
      audioTarget:sound.jitterBufferTarget,layouts,reads,report:messages.findLast(m=>m.live&&m.networkHealth?.[7]===1)};
    a.close();b.close();ac.close();
    return data;
  };
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial", action="store_true")
    trial = parser.parse_args().trial
    flags = ["--allow-loopback-in-peer-connection", "--use-fake-device-for-media-stream",
             "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
             "--autoplay-policy=no-user-gesture-required"]
    if trial:
        flags.append(PLAYOUT_TRIAL)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ZOCKO_CHROMIUM"), args=flags)
        context = browser.new_context(service_workers="block")
        # In a disposable profile only, with fake media devices. Chromium
        # otherwise withholds the loopback address while gathering ICE.
        context.grant_permissions(["camera", "microphone"], origin=URL)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        html = ('<style>body{margin:0}video{width:100%;height:100%}</style>'
                '<video autoplay muted playsinline></video>')
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html)
                   if route.request.url == URL else route.abort())
        # A single init script guarantees that the marker is set before buffer.js.
        page.add_init_script(script="\n".join((OS / "stream-buffer" / name).read_text()
                                             for name in ("direct.js", "buffer.js")))
        page.goto(URL)
        page.evaluate("""() => {
          window.messages=[];window.layouts=0;window.reads=0;
          window.chrome={runtime:{sendMessage:async msg=>messages.push(msg)}};
          const v=document.querySelector('video');
          const rect=v.getBoundingClientRect.bind(v), quality=v.getVideoPlaybackQuality.bind(v);
          v.getBoundingClientRect=()=>{layouts++;return rect()};
          v.getVideoPlaybackQuality=()=>{reads++;return quality()};
        }""")
        page.add_script_tag(path=OS / "stream-tab/quality.js")
        # A same-window login can remain focused while video frames arrive.
        # The extension must send no handoff signal until that field is gone.
        page.evaluate("""() => {
            const field=document.createElement('input');
            field.type='password';
            document.body.prepend(field);
            field.focus();
        }""")
        page.evaluate(START)
        page.wait_for_function("messages.some(m=>m.live&&m.networkHealth?.[7]===1)", timeout=25000)
        assert page.evaluate("document.activeElement.type==='password' && !messages.some(m=>m.padReady)")
        page.evaluate("document.querySelector('input').remove()")
        page.wait_for_function("messages.some(m=>m.live&&m.padReady===true&&m.networkHealth?.[7]===1)", timeout=16000)
        data = page.evaluate("finish()")
        assert not errors, errors
        assert data["audio"] > 0 and data["audioTarget"] is None
        assert data["videoTarget"] in (None, 0)
        assert 0 < data["layouts"] <= data["reads"]
        report = data["report"]
        fps, drop = report["video"]
        width, height, decoded, buffer = report["networkHealth"][3:7]
        assert fps > 0
        print("Chromium", browser.version, "trial" if trial else "direct", "· H.264 / Opus loopback",
              f"· {width}×{height} · {decoded} FPS decoded (~750 ms) · {fps} FPS displayed (~4 s) · {drop}% dropped",
              f"· buffer {buffer if buffer >= 0 else '?'} ms · browser {report.get('displayDelay', '?')} ms")
        browser.close()


if __name__ == "__main__":
    main()
