'use strict';
// Only counters and controller hints. No stream content or address leaves this script.
let prior, pendingHealth;
// The optional buffer runs in the page world. A site can fire this event too.
// Keep at most one short string. Parse and forward only at the normal video tick.
document.addEventListener('zocko-stream-health',event=>{
  if(event.target!==document||!(event instanceof CustomEvent)||!prior?.track||document.hidden)return;
  const raw=event.detail;
  if(typeof raw==='string'&&raw.length<=64)pendingHealth=raw;
});
function healthSample(raw,v){
  if(!raw)return;
  try{
    const data=JSON.parse(raw);
    // The page can forge events. Only admit the two bounded numeric hints on
    // a matching live sample. Older senders have a flat array without them.
    if(!Array.isArray(data)||data.length<6||data.length>10)return;
    let decoder;
    if(Array.isArray(data.at(-1))){
      decoder=data.pop();
      if(decoder.length!==2||!Number.isInteger(decoder[0])||decoder[0]<0||decoder[0]>10||
         !Number.isInteger(decoder[1])||decoder[1]<0||decoder[1]>2||!(decoder[0]||decoder[1]))return;
    }
    // Missing buffer time (-1) or codec (0) may only precede another field.
    if(data.length<6||data.length>9||data[3]!==v.videoWidth||data[4]!==v.videoHeight)return;
    const min=[0,0,0,1,1,0,data.length>=8?-1:0,data.length===9?0:1,0];
    if([4000,1000,2000,8192,8192,240,4000,5,10000].slice(0,data.length).every((max,i)=>
          Number.isInteger(data[i])&&data[i]>=min[i]&&data[i]<=max))
      return decoder?{networkHealth:data,decoder}:{networkHealth:data};
  }catch{} // Invalid page events must not affect ordinary video statistics.
}
function liveTrack(v,checkLayout=true){
  // Ordinary trailers use a file or MediaSource. Require an active browser
  // MediaStream, a visible player and the same live video track over two samples.
  const source=v.srcObject;
  if(!source?.active||!source.getVideoTracks||v.readyState<2||document.hasFocus?.()===false)return;
  if(checkLayout){
    if(v.checkVisibility?.({opacityProperty:true,visibilityProperty:true})===false)return;
    const rect=v.getBoundingClientRect();
    if(Math.min(innerWidth,rect.right)-Math.max(0,rect.left)<innerWidth/2||
       Math.min(innerHeight,rect.bottom)-Math.max(0,rect.top)<innerHeight/2)return;
  }
  return source.getVideoTracks().find(t=>t.enabled&&!t.muted&&t.readyState==='live');
}
// A sign-in dialog can overlap live playback. Never inspect input values
// or enter nested frames. Let the player finish using the web controls.
function readyForPad(){
  if(document.hidden||!document.hasFocus?.())return false;
  let node=document.activeElement;
  while(node?.shadowRoot?.activeElement)node=node.shadowRoot.activeElement;
  return !!node&&!node.isContentEditable&&
    !node.closest('input,textarea,select,iframe,frame,dialog,[role="dialog"],[role="textbox"],[aria-modal="true"]');
}

// Console pairing belongs to Web mode. Switch only after two snapshots
// confirm that this foreground MediaStream actually presents new frames.
// Queue a single short burst on playback or focus, never a game-time poll.
const xbox=['play.xbox.com','www.xbox.com'].includes(location.hostname);
const remotePage=()=>xbox&&/^\/(?:[a-z]{2}-[a-z]{2}\/)?(?:play\/)?remoteplay(?:\/|$)/i.test(location.pathname);
const remoteOnly=remotePage();
let setupSent=false,remoteTimer,locked,wakePending=false;
function queueRemote(delay=60,old,tries=3){
  if(locked||!remotePage())return;
  if(remoteTimer!=null){wakePending=true;return}
  remoteTimer=setTimeout(()=>{
    remoteTimer=undefined;
    // Login may finish during the last queued sample. Coalesce the event
    // while still allowing a second frame after the field loses focus.
    if(wakePending){tries=3;wakePending=false}
    if(document.hidden||!document.hasFocus?.()||!remotePage())return;
    let busy=false;
    for(const v of document.querySelectorAll('video')){
      // A paused or buffering connection still belongs to the game.
      if(v.srcObject?.active||(!v.paused&&!v.ended))busy=true;
      if(v.paused||v.ended||!v.videoWidth||!v.getVideoPlaybackQuality)continue;
      const track=liveTrack(v);
      if(!track||!readyForPad())continue;
      const q=v.getVideoPlaybackQuality(),now=performance.now();
      if(old?.v===v&&old.track===track){
        const dt=now-old.now,n=q.totalVideoFrames-old.total,d=q.droppedVideoFrames-old.dropped;
        if(dt>=100&&dt<=900&&n>d&&d>=0){
          const video=[Math.round((n-d)*1000/dt),Math.round(100*d/n)];
          if(video[0]>0&&video[0]<=240){lockRemote(v,track,video,tries);return}
        }
      }
      if(tries)queueRemote(180,{v,track,now,total:q.totalVideoFrames,dropped:q.droppedVideoFrames},tries-1);
      return;
    }
    if(busy){
      if(tries)queueRemote(180,undefined,tries-1);
    }else if(!setupSent){
      setupSent=true;
      const retry=()=>{
        setupSent=false;
        if(tries)queueRemote(350,undefined,tries-1);
      };
      chrome.runtime.sendMessage({remote:'setup'}).then(accepted=>{
        if(!accepted)retry();
      }).catch(retry);
    }
  },delay);
}
function lockRemote(v,track,video,tries){
  setupSent=false;
  const controller=new AbortController();
  locked=controller;
  const options={signal:controller.signal};
  function release(event){
    if(locked!==controller)return;
    controller.abort();
    locked=null;
    // A disconnected extension must not turn a short burst into a loop.
    if(event||tries)queueRemote(350,undefined,event?3:tries-1);
  }
  track.addEventListener('ended',release,options);
  v.srcObject.addEventListener('inactive',release,options);
  v.addEventListener('emptied',release,options);
  chrome.runtime.sendMessage({remote:'playing',video,live:true,padReady:true})
    .then(accepted=>{if(!accepted)release()}).catch(()=>release());
}
if(xbox){
  if(remoteOnly)queueRemote(300);
  window.addEventListener('focus',event=>{
    if(event.isTrusted&&!locked&&remotePage()){setupSent=false;queueRemote(200)}
  });
  const wake=event=>{if(event.isTrusted)queueRemote()};
  for(const name of ['playing','loadeddata','resize','visibilitychange','focusout','pageshow'])
    window.addEventListener(name,wake,true);
  window.navigation?.addEventListener('navigatesuccess',wake);
}
// Five valid snapshots per four seconds, only on the current live foreground player.
// receiveTime is the last incoming packet, expectedDisplayTime is the browser's
// prediction. The result excludes the TV and is not controller-to-screen time.
function measureDisplay(sample){
  const {v,track}=sample;
  if(!track||typeof v.requestVideoFrameCallback!=='function')return;
  // Space the same five callbacks across the interval. A same-document game
  // change can reuse both the video element and its track.
  const samples=[],path=location.pathname;
  let attempts=0;
  function next(){
    if(prior!==sample||document.hidden||document.hasFocus?.()===false)return;
    try{
      sample.callback=v.requestVideoFrameCallback((now,meta)=>{
        sample.callback=null;
        // Check geometry at both ends of the interval. Avoid forcing style
        // or layout updates in the path that presents a new video frame.
        if(prior!==sample||document.hidden||location.pathname!==path||liveTrack(v,false)!==track)return;
        const {receiveTime,expectedDisplayTime}=meta;
        const ms=expectedDisplayTime-receiveTime;
        // A very short playout target sometimes yields an already-past
        // prediction. Never clamp it to zero or discard four good readings.
        if(!Number.isFinite(receiveTime)||!Number.isFinite(expectedDisplayTime))return;
        const valid=receiveTime>=sample.now-1000&&ms>=0&&ms<=4000;
        if(valid)samples.push(ms);
        attempts++;
        if(samples.length===5){
          samples.sort((a,b)=>a-b);
          sample.delay=Math.round(samples[2]);
          sample.peak=Math.round(samples[4]);
          sample.path=path;
        }else if(attempts<8)sample.next=setTimeout(next,valid?800:100);
      });
    }catch{} // Frame timing is optional, even on a working stream.
  }
  next();
}
function cancelDisplay(sample){
  if(sample?.next!=null)clearTimeout(sample.next);
  if(sample?.callback!=null)try{sample.v.cancelVideoFrameCallback(sample.callback)}catch{}
}
if(!remoteOnly)setInterval(()=>{
  cancelDisplay(prior);
  const raw=pendingHealth;
  pendingHealth=undefined;
  if(remotePage()){prior=null;queueRemote();return}
  if(document.hidden){prior=null;return}
  // A trailer may stay mounted behind the game. Prefer the foreground
  // MediaStream even when an adaptive player temporarily falls below 640 pixels wide.
  let v,track,width=0;
  for(const candidate of document.querySelectorAll('video')){
    if(candidate.paused||candidate.ended||!candidate.videoWidth||!candidate.getVideoPlaybackQuality)continue;
    const size=candidate.clientWidth;
    if(size<320)continue;
    track=liveTrack(candidate);
    if(track){v=candidate;break}
    if(candidate.videoWidth>=640&&size>width){v=candidate;width=size}
  }
  if(!v){prior=null;return}
  const q=v.getVideoPlaybackQuality(), now=performance.now();
  const old=prior;prior={v,now,track,route:location.pathname,total:q.totalVideoFrames,dropped:q.droppedVideoFrames};
  measureDisplay(prior);
  if(old?.v!==v)return;
  const dt=now-old.now, n=prior.total-old.total, d=prior.dropped-old.dropped;
  if(dt<2000||dt>9000||n<=0||d<0||d>n)return;
  const video=[Math.round((n-d)*1000/dt),Math.round(100*d/n)];
  const live=prior.track&&prior.track===old.track&&video[0]>0;
  const message=live?{video,live:true}:{video};
  if(live&&readyForPad())message.padReady=true;
  const health=live&&old.route===prior.route&&healthSample(raw,v);
  if(health)Object.assign(message,health);
  if(live&&old.delay!=null&&old.path===location.pathname){
    message.displayDelay=old.delay;
    message.displayPeak=old.peak;
  }
  if(video[0]<=240)chrome.runtime.sendMessage(message).catch(()=>{});
},4000);
// Look only for a visible sign-out affordance. A hint for arranging tiles,
// never a proof of identity, subscription or permission to launch a game.
if(['luna.amazon.de','luna.amazon.com'].includes(location.hostname)){
  let indicated=false;
  const check=()=>{
    if(indicated||document.hidden)return;
    const node=document.querySelector('button[aria-label="Abmelden" i],a[aria-label="Abmelden" i],button[aria-label="Sign out" i],a[aria-label="Sign out" i],a[href$="/signout"],a[href$="/logout"]');
    if(node&&node.getClientRects().length){
      indicated=true;chrome.runtime.sendMessage({lunaHint:true}).catch(()=>{indicated=false});
    }
  };
  window.addEventListener('focus',check);
  document.addEventListener('click',()=>setTimeout(check,450),{passive:true});
  setTimeout(check,2200);
}
