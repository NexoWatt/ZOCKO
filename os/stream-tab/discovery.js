'use strict';
// Only public game links under an explicit "recently added" heading.
// No account details, title text, query strings, background requests or clicks.
(()=>{
 const labels=/^(?:neu(?: bei (?:amazon )?luna| (?:im|bei) (?:xbox )?game pass)?|neu hinzugefügt|kürzlich (?:hinzugefügt|erschienen)|neue spiele|new(?: (?:on|to) (?:amazon )?luna| (?:to|on) (?:xbox )?game pass)?|recently added|new releases|new games)$/i;
 let sent='', timer, idlePending=false;
 function scan(){
   // The Xbox catalogue can navigate to a private console in the same document.
   if(/\/remoteplay(?:\/|$)/i.test(location.pathname))return;
   // WebRTC attaches a MediaStream through srcObject, usually with no src
   // attribute at all. Skip the catalogue walk while the player is running.
   if(document.hidden||Array.from(document.querySelectorAll('video')).some(v=>
       !v.paused&&!v.ended&&v.srcObject?.active&&v.srcObject.getVideoTracks?.().length))return;
   for(const h of document.querySelectorAll('h1,h2,h3,[role="heading"]')){
     // Most headings are unrelated. Don't force layout for each game tile.
     if(!labels.test(h.textContent.trim())||!h.getClientRects().length)continue;
     let parent=h.parentElement;
     for(let i=0;parent&&i<4;i++,parent=parent.parentElement){
       if(parent===document.body||parent.querySelectorAll('h1,h2,h3,[role="heading"]').length>1)break;
       const fresh=[];
       for(const a of parent.querySelectorAll('a[href]')){
         let u;
         try{u=new URL(a.href)}catch{continue}
         if(u.origin!==location.origin||u.username||u.password||!a.getClientRects().length)continue;
         const address=u.origin+u.pathname.replace(/\/$/,'');
         if(address.length<=200&&/\/(game|products|games)\//i.test(u.pathname)&&!fresh.includes(address))fresh.push(address);
         if(fresh.length===4)break;
       }
       if(!fresh.length)continue;
       if(fresh.join()!==sent){
          sent=fresh.join();
          chrome.runtime.sendMessage({fresh}).catch(()=>{sent=''});
       }
       return;
     }
   }
 }
 // Catalogue suggestions can wait while the provider renders its controls.
 // Coalesce focus, clicks and the delayed second pass if the page is busy.
 function whenIdle(){
   if(document.hidden||idlePending)return;
   if(typeof window.requestIdleCallback!=='function')return scan();
   idlePending=true;
   window.requestIdleCallback(()=>{idlePending=false;scan()},{timeout:3000});
 }
 function schedule(){clearTimeout(timer);timer=setTimeout(whenIdle,1500)}
 window.addEventListener('focus',schedule);
 document.addEventListener('visibilitychange',schedule);
 document.addEventListener('click',schedule,{passive:true});
 schedule();
 setTimeout(whenIdle,5500);
})();
