"""Wire a deliberately hosted NES session into the staged OS player only."""


def install(text, change):
    # The renderer and emulator use different closures. Carry the grant on a
    # one-launch copy of the item, never on a persistent library record.
    text = change(text, " if(checkpoint&&!checkpoint.form.isConnected)return;",
                  """ if(checkpoint&&!checkpoint.form.isConnected)return;
 if(a.partyHost===true){
   if(a.system!=='nes'||a.port||!premium.active()||premiumFamily.locked()||
      typeof window.zockoPartyHost?.attach!=='function')return;
   const slot=premiumSlot;
   a={...a,partyGrant:()=>premium.active()&&slot===premiumSlot&&!premiumFamily.locked()};
 }""")
    # Tap only the mono buffers already being sent to the game speakers.
    # No microphone, tab, desktop or other application is an audio source.
    text = change(text, "function audioQueue(rate){",
                  """function audioQueue(rate){
   let gameBus;
   function gameTrack(){
     if(!ctx?.createMediaStreamDestination||ctx.state==='closed')return null;
     if(gameBus?.stream.getAudioTracks()[0]?.readyState!=='live')gameBus=ctx.createMediaStreamDestination();
     return gameBus.stream.getAudioTracks()[0]||null;
   }
   function closeTrack(){
     for(const track of gameBus?.stream.getTracks()||[])track.stop();
     gameBus=null;
   }""")
    text = change(text, "source.buffer=buffer;source.connect(ctx.destination);",
                  """source.buffer=buffer;source.connect(ctx.destination);
     if(gameBus)source.connect(gameBus);""")
    text = change(text, "return {sample,sound,resyncs:()=>resyncs,destroy(){",
                  """return {sample,sound,gameTrack,closeTrack,resyncs:()=>resyncs,destroy(){
     closeTrack();""")
    # JSNES bits 0..7 are A, B, Select, Start, Up, Down, Left, Right. Clear
    # turbo first in case a restored state had it on. Player one is untouched.
    text = change(text, "nes.loadROM(data);\n   return {",
                  """nes.loadROM(data);
   return {
     gameTrack:audio.gameTrack,closeTrack:audio.closeTrack,
     guest(mask){
       if(!mask){nes.buttonUp(2,8);nes.buttonUp(2,9)}
       for(let bit=0;bit<8;bit++)nes[mask&(1<<bit)?'buttonDown':'buttonUp'](2,bit);
     },""")
    # CSS clipping is local only. Canvas capture still sees all 256x240 pixels.
    text = change(text, "</head>", """<style>
#console[data-party-view]{background:#05070a}
#console[data-party-view]>canvas{position:fixed;filter:none;object-fit:contain}
#console[data-party-view]>:is(.joy,.deck-top,.deck-bottom){position:fixed;z-index:2;opacity:.65}
#console[data-party-view]>.joy{--key:min(4.6vw,9vh);top:50%;transform:translateY(-50%)}
#console[data-party-view]>.joy:has(.arrows){left:2vw}
#console[data-party-view]>.joy:has(.letters){right:2vw}
#console[data-party-view]>.deck-top{width:auto;inset:2vh 2vw auto}
#console[data-party-view]>.deck-top strong{display:none}
#console[data-party-view]:not([data-zp-tv])>.deck-bottom{
 display:grid;inset:auto 2vw 2vh;grid-template-columns:auto auto;justify-content:space-between;gap:1vh
}
#console[data-party-view]>.deck-bottom [data-fn=sound]{grid-column:2;grid-row:2}
#console[data-party-view]>.deck-bottom [data-key=start]{grid-column:1;grid-row:2}
#console[data-party-view]>:is(.joy,.deck-top,.deck-bottom):active{opacity:1}
#console[data-party-view]>.pausepanel{z-index:4}
</style>
</head>""")
    text = change(text, "   function fail(){stop('Das Modul konnte nicht weiterlaufen.",
                  """   // No guest input goes through the host's menus, keyboard or pad mapper.
   let party=item.partyHost===true&&item.system==='nes'&&engine.guest&&item.partyGrant?.()
     ?window.zockoPartyHost:null;
   let releaseTimer,guestHeld=0,guestPress=0,guestTail=0;
   const permitted=()=>!!party&&running&&item.partyGrant();
   const inGame=()=>permitted()&&!paused&&!root.hidden&&!document.hidden&&panel.hidden&&
     document.getElementById('popup')?.hidden===true;
   function releaseGuest(){
     clearTimeout(releaseTimer);
     guestHeld=guestPress=guestTail=0;
     if(party)engine.guest(0);
   }
   function guestKeys(mask){
     if(!inGame()||!Number.isInteger(mask)||mask<0||mask>255)return releaseGuest();
     clearTimeout(releaseTimer);
     // Keep rising edges between network packets, even if a release arrives
     // before the next emulation step. A repeated heartbeat adds no edges.
     guestPress|=mask&~guestHeld;
     guestHeld=mask;
     engine.guest(mask);
     // A held button needs periodic fresh input, even on a silent disconnect.
     if(mask)releaseTimer=setTimeout(releaseGuest,1500);
   }
   function guestFrame(present){
     // Match the local player's two-step latch, independent of monitor Hz.
     // Pausing, parking or closing the link discards even unconsumed taps.
     const extra=(guestPress|guestTail)&~guestHeld;
     guestTail=guestPress;guestPress=0;
     if(extra)engine.guest(guestHeld|extra);
     engine.frame(present);
     if(extra)engine.guest(guestHeld);
   }
   function fitParty(){
     if(!party)return;
     const mode=root.dataset.partyView;
     const halfWidth=mode==='left'||mode==='right',halfHeight=mode==='top'||mode==='bottom';
     const w=halfWidth?128:256,h=halfHeight?120:240;
     const x=mode==='right'?128:0,y=mode==='bottom'?120:0;
     const scale=Math.min(innerWidth/w,innerHeight/h);
     Object.assign(screen.style,{
       width:256*scale+'px',height:240*scale+'px',
       left:(innerWidth-w*scale)/2-x*scale+'px',top:(innerHeight-h*scale)/2-y*scale+'px',
       clipPath:'inset('+[y?50:0,x+w===128?50:0,y+h===120?50:0,x?50:0].join('% ')+'%)'
     });
   }
   function viewParty(layout){
     if(!permitted()||!['full','top','bottom','left','right'].includes(layout))return false;
     root.dataset.partyView=layout;
     fitParty();return true;
   }
   function endParty(){
     if(!party)return;
     const bridge=party;
     releaseGuest();party=null;
     window.removeEventListener('resize',fitParty);
     window.removeEventListener('pagehide',endParty);
     engine.closeTrack();
     delete root.dataset.partyView;
     for(const key of ['width','height','left','top','clip-path'])screen.style.removeProperty(key);
     try{Promise.resolve(bridge.ended?.()).catch(()=>{})}catch{}
   }
   function attachParty(){
     if(!permitted())return;
     viewParty('full');
     window.addEventListener('resize',fitParty);
     window.addEventListener('pagehide',endParty);
     try{
       const opening=party.attach({
         canvas:screen,keys:guestKeys,release:releaseGuest,setView:viewParty,
         paused:()=>paused||!running,
         pause:value=>{if(permitted()&&!root.hidden&&typeof value==='boolean')pause(value)},
         detach:endParty,stop:()=>{if(party)stop()},
         audio:async()=>{
           if(!permitted()||(!sound&&!switching))return null;
           try{return engine.gameTrack()}catch{return null}
         }
       });
       Promise.resolve(opening).catch(endParty);
     }catch{endParty()}
   }
   function fail(){stop('Das Modul konnte nicht weiterlaufen.""")
    text = change(text, "running=false;cancelAnimationFrame(request);",
                  "running=false;cancelAnimationFrame(request);endParty();")
    text = change(text, "engine.frame(present);last+=period;count++;",
                  """if(party)guestFrame(present);else engine.frame(present);
         last+=period;count++;""")
    text = change(text, "paused=value;panel.hidden=!value;last=null;frames.reset();",
                  """paused=value;panel.hidden=!value;last=null;frames.reset();
     if(party)releaseGuest();""")
    text = change(text, "if(!running||paused)return;\n     if(now>=checkAt){",
                  """if(!running||paused)return;
     if(party&&!inGame()){
       if(!permitted())endParty();
       else releaseGuest();
     }
     if(now>=checkAt){""")
    return change(text, "   request=requestAnimationFrame(tick);\n }\n window.Retro={",
                  """   request=requestAnimationFrame(tick);
   if(party)attachParty();
 }
 window.Retro={""")
