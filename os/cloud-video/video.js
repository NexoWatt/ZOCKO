'use strict';
// Only interact with the provider's visible stream settings. No navigation,
// account access, page storage, transport changes or display resizing.
(async()=>{
  const gfn=location.origin==='https://play.geforcenow.com';
  const xbox=location.origin==='https://play.xbox.com'||location.origin==='https://www.xbox.com';
  const allowed=()=>!location.username&&!location.password&&
    !/(remoteplay|remote-play|\/launch\/|\/login|\/signin|\/auth|\/payment|\/checkout)/i.test(location.href)&&
    (location.hostname!=='www.xbox.com'||/^\/(?:[a-z]{2}-[a-z]{2}\/)?play(?:\/|$)/i.test(location.pathname));
  if(window.top!==window||!(gfn||xbox)||!allowed())return;
  const key=gfn?'geforcenow':'xbox', storage=chrome.storage.local;
  if((await storage.get(key))[key])return;
  const visible=e=>e&&e.getClientRects().length&&
    e.checkVisibility({opacityProperty:true,visibilityProperty:true})&&!e.closest('[inert],[hidden],[aria-hidden=true]');
  const enabled=e=>!e.matches(':disabled')&&!e.closest('[aria-disabled=true],a[href],[inert]');
  const all=(e,s)=>Array.from(e.querySelectorAll(s));
  const text=e=>(e?.innerText||'').replace(/\s+/g,' ').trim();
  function label(e){
    const ref=e.getAttribute('aria-labelledby');
    return (e.getAttribute('aria-label')||text(ref&&document.getElementById(ref))||
      text(e.querySelector(':scope > legend'))||(e.labels?.length===1?text(e.labels[0]):'')).trim();
  }
  const hd=/^(?:720p|1280\s*[x×]\s*720)(?:\s*\((?:16:9|HD|720p)\))?(?:\s*\/?\s*3\s*GB\s*\/\s*(?:hr|h|Std\.?)\s*)?$/i;
  const higher=/^(?:1080p|1440p|1920\s*[x×]\s*1080|2560\s*[x×]\s*1440)(?:\b|$)/i;
  const groups='fieldset,[role=radiogroup],select';
  const choices='select,input[type=radio],[role=radio]';
  function settings(e){
    const title=gfn?/^Streaming[ -]?(Quality|Qualität)$/i:/^Cloud[ -]?Gaming$/i;
    const parent=e.closest('section, article, [role=region], [role=tabpanel], [role=dialog], main');
    if(!parent)return false;
    return title.test(label(parent))||all(parent,'h1,h2,h3,h4,[role=heading]').some(h=>visible(h)&&title.test(text(h)));
  }
  function context(e){
    return !!e&&/^(?:(?:Streaming|Stream|Video)[ -]?)?(?:Resolution|Auflösung)$/i.test(label(e))&&settings(e);
  }
  function controls(){
    const matches=[];
    for(const group of all(document,groups)){
      if(!visible(group)||!enabled(group)||!context(group))continue;
      const select=group.tagName==='SELECT';
      if(select&&group.multiple)continue;
      const choices=select?[...group.options]:all(group,'input[type=radio],[role=radio]');
      if(choices.length<2||choices.length>20)continue;
      if(!select&&choices.some(e=>e.tagName==='INPUT'&&(!e.name||e.name!==choices[0].name)))continue;
      const value=e=>select?e.label.trim():label(e)||text(e);
      const selected=e=>select?e.selected:e.tagName==='INPUT'?e.checked:e.getAttribute('aria-checked')==='true';
      const options=choices.filter(e=>hd.test(value(e)));
      if(options.length!==1||!choices.some(e=>higher.test(value(e)))||choices.filter(selected).length!==1)continue;
      const target=options[0];
      if(!enabled(target)||target.hidden||target.closest('[hidden],[aria-hidden=true],optgroup:disabled'))continue;
      if(!select&&(!visible(target)&&!(target.labels?.length===1&&visible(target.labels[0]))||
          !target.matches('input[type=radio], [role=radio][aria-checked=true], [role=radio][aria-checked=false]')||
          target.closest('button:not([type=button])')?.form||target.querySelector('a,button')))continue;
      matches.push({group,target,selected:selected(target),select});
    }
    return matches.length===1?matches[0]:null;
  }
  const abort=new AbortController(), opts={signal:abort.signal,passive:true,capture:true};
  let timer,expiry,ownRadio,changing=false;
  const observer=new MutationObserver(schedule);
  function stop(){
    abort.abort();
    observer.disconnect();
    clearTimeout(timer);
    clearTimeout(expiry);
  }
  function idle(){
    if(abort.signal.aborted||!allowed()||document.hidden||!document.hasFocus())return false;
    // A GeForce NOW quality preset can keep focus after revealing Resolution.
    // Only that settings panel may retain focus on a different choice.
    const active=document.activeElement, choice=active?.closest(choices);
    const preset=gfn&&choice&&settings(choice)&&!context(choice.closest(groups));
    if((!preset&&active?.closest('input,textarea,select,iframe,[contenteditable=true],[role=radio]'))||
       all(document,'input[type=password],input[autocomplete=one-time-code]').some(visible))return false;
    return !all(document,'video').some(v=>v.srcObject?.active||(!v.paused&&!v.ended));
  }
  const pause=ms=>new Promise(r=>setTimeout(r,ms));
  async function check(){
    timer=null;
    if(!idle())return;
    const before=controls();
    if(!before)return;
    changing=true;
    observer.disconnect();
    const url=location.href;
    try{
      await pause(450);
      if((await storage.get(key))[key]||url!==location.href||!idle())return;
      const now=controls();
      if(now?.target!==before.target||now.group!==before.group||now.selected!==before.selected)return;
      if(!now.selected){
        if(now.select){
          now.group.selectedIndex=now.target.index;
          now.group.dispatchEvent(new Event('input',{bubbles:true}));
          now.group.dispatchEvent(new Event('change',{bubbles:true}));
        }else{
          // Chromium emits a trusted change synchronously for radio.click().
          ownRadio=now.target;
          try{now.target.click()}finally{ownRadio=null}
        }
        await pause(350);
      }
      if(idle()&&location.href===url&&controls()?.selected)await storage.set({[key]:true});
    }finally{stop()}
  }
  function schedule(){
    // Debounce page hydration and stop entirely at game start or after setup.
    if(!changing&&!timer&&!abort.signal.aborted)timer=setTimeout(()=>check().catch(stop),180);
  }
  function interaction(e){
    if(!e.isTrusted||(e.type==='change'&&e.target===ownRadio))return;
    // Follow external <label for> links, too. Never override a user working
    // in the resolution group, or interrupt them during the final grace period.
    if(changing)return stop();
    const target=e.target?.closest?.(choices)||e.target?.closest?.('label')?.control;
    if(!target?.matches(choices))return;
    if(context(target.closest(groups)))stop();
    else if(gfn&&settings(target))schedule();
  }
  for(const name of ['keydown','pointerdown','wheel','change'])window.addEventListener(name,interaction,opts);
  window.addEventListener('pagehide',stop,opts);
  window.addEventListener('focus',schedule,opts);
  window.addEventListener('playing',event=>{if(event.target?.srcObject?.active)stop()},opts);
  observer.observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden','aria-hidden','aria-expanded','open']});
  expiry=setTimeout(stop,120000);
  schedule();
})().catch(()=>{}); // No available setting must ever prevent a game start.
