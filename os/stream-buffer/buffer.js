// Optional, per launch. No network requests, persistent data or media access.
// Only a WebRTC video receiver with no provider-selected target is eligible.
(() => {
  'use strict';
  const marker=Symbol.for('zocko-direct');
  let direct=false;
  try{
    direct=globalThis[marker]===true;
    delete globalThis[marker];
  }catch{return}
  const pc=globalThis.RTCPeerConnection?.prototype;
  const rx=globalThis.RTCRtpReceiver?.prototype;
  if(!pc || !rx || !('jitterBufferTarget' in rx) || typeof rx.getStats!=='function')return;
  const watched=new WeakSet(), active=new WeakSet();
  const formats=new Map([['video/h264',1],['video/h265',2],['video/hevc',2],
                         ['video/vp8',3],['video/vp9',4],['video/av1',5]]);
  // Keep the browser's driver strings inside this page. IDs correspond to the
  // fixed labels in stream_shelf.js. A wrapper alone cannot identify the GPU.
  const decoders=new Map([
    ['vaapivideodecoder',1],['vaapi',1],['ffmpeg',2],['ffmpegvideodecoder',2],
    ['libvpx',3],['vpxvideodecoder',3],['dav1d',4],['dav1dvideodecoder',4],
    ['openh264',5],['libaom',6],['aomvideodecoder',6],['externaldecoder',7],
    ['oopvideodecoder',7],['mojovideodecoder',8],['vdavideodecoder',9],['v4l2videodecoder',10]
  ]);
  function decoderId(name){
    if(typeof name!=='string'||name.length>96)return 0;
    // WebRTC appends the previous decoder after a software fallback. Never
    // attribute a failed acceleration backend to the new frames.
    const key=name.toLowerCase().replace(/ \(fallback from: [^\r\n]+\)$/,'');
    const wrapped=/^externaldecoder \(([a-z0-9]+)\)$/.exec(key);
    return decoders.get(wrapped?wrapped[1]:key)||0;
  }
  function linked(stats,id,type){
    if(typeof id!=='string'||!id)return;
    const row=stats.get?.(id);
    if(row?.type===type)return row;
  }
  function report(s,prior,stats){
    if(!prior||prior.ssrc!==s.ssrc)return;
    const received=s.packetsReceived-prior.packetsReceived, lost=Math.max(0,s.packetsLost-prior.packetsLost);
    const frames=s.framesDecoded-prior.framesDecoded, seconds=s.totalDecodeTime-prior.totalDecodeTime;
    const elapsed=s.timestamp-prior.timestamp;
    if(!(received>0&&frames>0&&seconds>=0&&elapsed>=500&&elapsed<=10000))return;
    const data=[Math.round(s.jitter*1000),Math.round(1000*lost/(received+lost)),
      Math.round(seconds*1000/frames),s.frameWidth,s.frameHeight,Math.round(frames*1000/elapsed)];
    // Both counters are cumulative. Divide added seconds by emitted frames.
    if(Number.isSafeInteger(s.jitterBufferEmittedCount)&&Number.isSafeInteger(prior.jitterBufferEmittedCount)&&
       s.jitterBufferEmittedCount>prior.jitterBufferEmittedCount&&prior.jitterBufferEmittedCount>=0&&
       Number.isFinite(s.jitterBufferDelay)&&Number.isFinite(prior.jitterBufferDelay)&&prior.jitterBufferDelay>=0){
      const count=s.jitterBufferEmittedCount-prior.jitterBufferEmittedCount;
      const delay=(s.jitterBufferDelay-prior.jitterBufferDelay)*1000/count;
      if(delay>=0&&delay<=4000)data.push(Math.round(delay));
    }
    // Follow the incoming video's references. Other candidate pairs may be idle.
    const codec=linked(stats,s.codecId,'codec');
    const format=typeof codec?.mimeType==='string'&&formats.get(codec.mimeType.toLowerCase());
    const transport=linked(stats,s.transportId,'transport');
    const rtt=linked(stats,transport?.selectedCandidatePairId,'candidate-pair')?.currentRoundTripTime;
    const measured=Number.isFinite(rtt)&&rtt>=0&&rtt<=10;
    if(format||measured){
      if(data.length===6)data.push(-1);
      data.push(format||0);
      if(measured)data.push(Math.round(1000*rtt));
    }
    if(data.every(Number.isSafeInteger)){
      // These fields are optional and privacy-gated. Never request additional
      // permissions, equate efficiency with acceleration or forward raw text.
      const id=decoderId(s.decoderImplementation);
      const efficiency=s.powerEfficientDecoder===true?2:s.powerEfficientDecoder===false?1:0;
      if(id||efficiency)data.push([id,efficiency]);
      document.dispatchEvent(new CustomEvent('zocko-stream-health',{detail:JSON.stringify(data)}));
    }
  }
  function track(event){
    const receiver=event.receiver, source=event.track;
    if(!receiver||source?.kind!=='video'||
       active.has(receiver))return;
    active.add(receiver);
    let own=null, bad=0, good=0, high=0, lower=0, previous=null, missed=0, timer;
    // Chromium exposes two distinct JS properties backed by the same native
    // minimum. A legacy provider hint also takes precedence over our request.
    const available=()=>receiver.playoutDelayHint==null&&receiver.jitterBufferTarget===own;
    let managed=available();
    const peer=event.currentTarget;
    let stopped=false, suspended=false, generation=0;
    function stop(){
      if(stopped)return;
      stopped=true;
      clearTimeout(timer);
      active.delete(receiver);
      source.removeEventListener('ended',stop);
      source.removeEventListener('mute',changed);
      source.removeEventListener('unmute',changed);
      peer?.removeEventListener('connectionstatechange',changed);
      try{
        if(managed&&own!==null&&available())receiver.jitterBufferTarget=null;
      }catch{}
    }
    function changed(){
      if(!valid())return stop();
      // A paused or disconnected track can go on receiving padding. Give
      // the browser control straight away, without polling through a pause.
      const paused=source.muted||['disconnected','failed'].includes(peer?.connectionState);
      if(paused===suspended)return;
      suspended=paused;
      generation++;
      clearTimeout(timer);
      previous=null;
      bad=good=high=lower=missed=0;
      if(!paused)return sample(); // Get a fresh baseline as soon as video returns.
      try{setTarget(null)}catch{stop()}
    }
    function valid(){
      return !stopped&&source.readyState==='live'&&peer?.connectionState!=='closed';
    }
    function setTarget(next){
      if(!available())managed=false;
      if(managed&&next!==own){
        receiver.jitterBufferTarget=next;
        own=next;
      }
    }
    function target(video){
      const ms=video.jitter*1000;
      if(direct){
        // A first reading is only a baseline. Require two complete, lossless
        // intervals with moving video before requesting the minimum delay.
        // Late frames and freezes can occur even on a lossless LAN. Treat
        // a freeze or a burst of dropped frames as an unstable interval.
        const dropped=video.framesDropped-previous?.framesDropped;
        const decoded=video.framesDecoded-previous?.framesDecoded;
        const healthy=!missed&&previous&&video.packetsReceived>previous.packetsReceived&&
          video.timestamp-previous.timestamp>=500&&video.timestamp-previous.timestamp<=2500&&
          Number.isSafeInteger(video.packetsLost)&&video.packetsLost===previous.packetsLost&&
          Number.isSafeInteger(video.framesDecoded)&&Number.isSafeInteger(previous.framesDecoded)&&
          decoded>0&&!(video.freezeCount>previous.freezeCount)&&
          !(dropped>=2&&dropped*20>=decoded+dropped);
        // Avoid toggling the minimum off for a single borderline sample.
        // This grace requires two clean intervals beforehand, an already
        // active request and explicit evidence of zero drops and freezes.
        const hold=healthy&&own===0&&good>=2&&ms>=8&&ms<12&&
          Number.isSafeInteger(video.framesDropped)&&video.framesDropped===previous.framesDropped&&
          Number.isSafeInteger(video.freezeCount)&&video.freezeCount===previous.freezeCount;
        good=healthy&&ms<8?Math.min(2,good+1):0;
        return hold||good===2||(good===1&&own===0)?0:null;
      }
      bad=ms>=12?bad+1:0;
      good=ms<8?good+1:0;
      // Two consecutive samples to change tiers. The 20–24 ms gap
      // keeps the current tier when jitter hovers near the boundary.
      high=ms>=24?high+1:0;
      lower=ms>=8&&ms<20?lower+1:0;
      if(good>=3)return null;
      if(high>=2)return 48;
      if((own===null&&bad>=2)||(own===48&&lower>=2))return 32;
      return own;
    }
    function schedule(){
      // Only a live, adjustable direct target needs a fast feedback loop.
      // Once the provider takes over, keep just the normal health reports.
      timer=setTimeout(sample,direct&&managed&&missed<3?750:2000);
    }
    async function sample(){
      const current=generation;
      try{
        if(!valid())return stop();
        const stats=await receiver.getStats();
        if(current!==generation)return;
        if(!valid())return stop();
        let video;
        stats.forEach(s=>{
          if(s.type==='inbound-rtp'&&(s.kind||s.mediaType)==='video'&&
             Number.isFinite(s.jitter)&&s.jitter>=0&&Number.isSafeInteger(s.packetsReceived)&&
             (!video||s.packetsReceived>video.packetsReceived))video=s;
        });
        if(video&&previous&&video.ssrc!==previous.ssrc){
          previous=null;
          bad=good=high=lower=0;
        }
        // Chromium can receive RTP padding while the sender has no video.
        // Older receivers may expose only the packet counter.
        if(!video||source.muted||video.packetsReceived===previous?.packetsReceived||
           (Number.isSafeInteger(video.framesDecoded)&&video.framesDecoded===previous?.framesDecoded)){
          bad=good=high=lower=0;
          if(direct)setTarget(null);
          missed++;
          // Padding may outlast a pause. Keep one slow check on a live direct
          // receiver so the same track can recover without renegotiation.
          if(missed>=5&&!direct)return stop();
        }else{
          try{report(video,previous,stats)}catch{}
          if(current!==generation)return;
          if(!valid())return stop();
          setTarget(target(video));
          missed=0;
          previous={ssrc:video.ssrc,packetsReceived:video.packetsReceived,packetsLost:video.packetsLost,
            framesDecoded:video.framesDecoded,totalDecodeTime:video.totalDecodeTime,timestamp:video.timestamp,
            framesDropped:video.framesDropped,freezeCount:video.freezeCount,
            jitterBufferDelay:video.jitterBufferDelay,jitterBufferEmittedCount:video.jitterBufferEmittedCount};
        }
        if(valid())schedule();
        else stop();
      }catch{if(current===generation)stop()}
    }
    source.addEventListener('ended',stop,{once:true});
    source.addEventListener('mute',changed);
    source.addEventListener('unmute',changed);
    peer?.addEventListener('connectionstatechange',changed);
    schedule();
    changed();
  }
  // The track event does not bubble to the document. Register a passive
  // listener before negotiation, forwarding the browser call unchanged.
  const original=pc.setRemoteDescription;
  if(typeof original!=='function')return;
  try{
    pc.setRemoteDescription=function setRemoteDescription(description){
      try{
        if(!watched.has(this)){
          this.addEventListener('track',track);
          watched.add(this);
        }
      }catch{}
      return Reflect.apply(original,this,arguments);
    };
  }catch{}
})();
