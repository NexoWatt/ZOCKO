'use strict';
// Only counters and a live-video flag. No stream content or address leaves this script.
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
    // Missing buffer time (-1) or codec (0) may only precede another field.
    if(!Array.isArray(data)||data.length<6||data.length>9||data[3]!==v.videoWidth||data[4]!==v.videoHeight)return;
    const min=[0,0,0,1,1,0,data.length>=8?-1:0,data.length===9?0:1,0];
    if([4000,1000,2000,8192,8192,240,4000,5,10000].slice(0,data.length).every((max,i)=>
          Number.isInteger(data[i])&&data[i]>=min[i]&&data[i]<=max))return data;
  }catch{} // Invalid page events must not affect ordinary video statistics.
}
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
  const raw=pendingHealth;
  pendingHealth=undefined;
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
  const message=live?{video,live:true}:{video};
  const health=live&&healthSample(raw,v);
  if(health)message.networkHealth=health;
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
