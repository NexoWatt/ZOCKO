'use strict';
// Only on first setup. Use Luna's own device-specific radio buttons. Do not
// change the desktop, the WebRTC negotiation or any provider storage keys.
(async()=>{
  const initial=location.href;
  const settings='/settings?subNav=audio_video_quality#zocko-hd';
  const setup=initial===location.origin+settings;
  if(window.top!==window||!['https://luna.amazon.de','https://luna.amazon.com'].includes(location.origin)||
     location.username||location.password||(!setup&&(location.search||location.hash||
       !/^\/(?:game\/[A-Za-z0-9_-]{1,100}(?:\/[A-Z0-9]{10})?\/?)?$/.test(location.pathname))))return;
  const ask=action=>chrome.runtime.sendMessage(action);
  const stop=new AbortController();
  const cancel=()=>stop.abort();
  const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const visible=e=>e&&e.getClientRects().length>0&&e.checkVisibility?.({visibilityProperty:true})!==false;
  function idle(){
    if(stop.signal.aborted||location.href!==initial||document.hidden||!document.hasFocus())return false;
    if(document.activeElement?.closest('input:not([type=radio]),select,textarea,iframe,[contenteditable=true]')||
       [...document.querySelectorAll('dialog[open],[role=dialog],[aria-modal=true],input[type=password]')].some(visible)||
       [...document.querySelectorAll('video')].some(v=>v.srcObject?.active))return false;
    return true;
  }
  // Scoped listeners never cancel the user's event, including Home.
  for(const name of ['keydown','pointerdown','wheel','pagehide','hashchange','popstate']){
    window.addEventListener(name,e=>{if(e.isTrusted)cancel()},{capture:true,passive:true,signal:stop.signal});
  }
  const signedIn=()=>[...document.querySelectorAll('header [role=button][aria-label] img[alt],header button[aria-label] img[alt]')]
    .some(img=>visible(img)&&/^(Drop-down öffnen|Open drop-?down)$/i.test(img.parentElement.closest('[aria-label]')?.getAttribute('aria-label')||''));
  function choice(){
    const radios=document.querySelectorAll('main input[type=radio]');
    const match=(id,value,size)=>[...radios].find(r=>r.id===id&&r.value===value&&!r.matches(':disabled')&&
      r.labels?.length===1&&visible(r.labels[0])&&size.test(r.labels[0].innerText));
    const hd=match('item_av_video_option_hd','LIMITED',/\b720p\b/i);
    const full=match('item_av_video_option_fhd','STANDARD',/\b1080p\b/i);
    if(radios.length===2&&hd&&full&&hd.checked!==full.checked)return {hd,full};
  }
  async function finish(ok){
    if(!idle())return;
    const dest=await ask(ok?'confirmed':'unavailable');
    if(dest&&idle())location.replace(location.origin+dest);
  }
  try{
    const phase=await ask(setup?'phase':'ready');
    if(!phase)return;
    if(document.readyState==='loading')await new Promise(r=>document.addEventListener('DOMContentLoaded',r,{once:true}));
    // Allow the initial focus transfer from Openbox and Luna's async rendering.
    for(let i=0;i<48&&!stop.signal.aborted&&location.href===initial;i++){
      if(idle()&&signedIn()){
        if(!setup){
          const next=await ask('start');
          if(next===settings&&idle())location.replace(location.origin+next);
          return;
        }
        const controls=choice();
        if(controls){
          // Wait for hydration. After a change, verify in a fresh document.
          await pause(450);
          if(!idle()||!signedIn())return;
          const ready=choice();
          if(!ready)continue;
          if(ready.hd.checked||phase==='verify')return await finish(ready.hd.checked);
          if(phase!=='open')return;
          ready.hd.click();
          await pause(900);
          if(!idle())return;
          if(!choice()?.hd.checked)return await finish(false);
          if(await ask('verify')&&idle())location.reload();
          return;
        }
      }
      await pause(250);
    }
    if(setup&&idle())await finish(false);
  }finally{cancel()}
})().catch(()=>{}); // Missing extension services must never block normal navigation.
