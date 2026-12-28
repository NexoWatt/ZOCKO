'use strict';
// Only counters and a live-video flag. No stream content or address leaves this script.
let prior;
function liveTrack(v){
  // Ordinary trailers use a file or MediaSource. Require an active browser
  // MediaStream, a visible player and the same live video track over two samples.
  const source=v.srcObject;
  if(!source?.active||!source.getVideoTracks||v.readyState<2||document.hasFocus?.()===false||
     v.checkVisibility?.({opacityProperty:true,visibilityProperty:true})===false)return;
  const rect=v.getBoundingClientRect();
  if(Math.min(innerWidth,rect.right)-Math.max(0,rect.left)<innerWidth/2||
     Math.min(innerHeight,rect.bottom)-Math.max(0,rect.top)<innerHeight/2)return;
  return source.getVideoTracks().find(t=>t.enabled&&!t.muted&&t.readyState==='live');
}
setInterval(()=>{
  if(document.hidden){prior=null;return}
  const v=Array.from(document.querySelectorAll('video')).filter(v=>!v.paused&&!v.ended&&v.videoWidth>=640&&v.clientWidth>=320&&v.getVideoPlaybackQuality)
    .sort((a,b)=>b.clientWidth-a.clientWidth)[0];
  if(!v){prior=null;return}
  const q=v.getVideoPlaybackQuality(), now=performance.now();
  const old=prior;prior={v,now,track:liveTrack(v),total:q.totalVideoFrames,dropped:q.droppedVideoFrames};
  if(old?.v!==v)return;
  const dt=now-old.now, n=prior.total-old.total, d=prior.dropped-old.dropped;
  if(dt<2000||dt>9000||n<=0||d<0||d>n)return;
  const video=[Math.round((n-d)*1000/dt),Math.round(100*d/n)];
  const live=prior.track&&prior.track===old.track&&video[0]>0;
  if(video[0]<=240)chrome.runtime.sendMessage(live?{video,live:true}:{video}).catch(()=>{});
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
