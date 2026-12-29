// The server owns external windows. Never persist or reconstruct a session from history.
const osSessions=(()=>{
 let active=null, parked=null, busy=false, loading=false, generation=0, starting=false, recheck;
 const selected=()=>parked||active;
 const waiting=s=>s.starting&&s.kind==='stream'&&s.game.startsWith('screen:');
 const endLabel=s=>s.game==='waydroid:home'?'Android schließen':waiting(s)?'Start freigeben':s.kind==='stream'||s.kind==='remote'?'Verbindung beenden':'Spiel beenden';
 let pending=null;
 const item=s=>get(s.game)||get(s.game.replace(/^screen:/,''))||
    (s.game.startsWith('steam:')&&all().find(a=>a.localId===s.game));
 const label=s=>s.name||(s.game==='waydroid:home'?'Android auf dem Pi 5':'')||osStreams.liveTitle(s.game)||item(s)?.name||
    ({chiaki:'PlayStation',moonlight:'Gaming-PC','screen:xbox':'Xbox Cloud','screen:luna':'Amazon Luna','screen:luna-compat':'Luna · Kompatibilitätsmodus'}[s.game])||
    ({stream:'Cloud-Spiel',remote:'Remote Play'}[s.kind])||'Lokales Spiel';
 function describe(s){
   const a=item(s), stream=s.kind==='stream', remote=s.kind==='remote';
   const platform=stream?({'screen:xbox':'Xbox Cloud','screen:luna':'Amazon Luna','screen:luna-compat':'Luna · Kompatibilitätsmodus'}[s.game]||'Cloud-Gaming'):
     remote?'Remote Play':s.game.startsWith('steam:')?'Steam':system(a?.system)?.name||'Lokal';
   return {item:a,title:label(s),platform:s===parked?platform+' · Pausiert':platform,
     status:s.starting?'Spiel startet':s.closing?'Beenden prüfen':'Aktive Sitzung',
     play:s.starting?'session:show':'session:play:'+s.id, primary:s.starting?'Aktualisieren':'Weiterspielen',
     stop:(!s.starting||waiting(s))&&'session:ask:'+s.id,secondary:endLabel(s)};
 }
 function paint(){
   const mark=document.querySelector('#os-playing'),hub=stage.querySelector('.play-hub'),s=selected();
   if(!mark)return;
   mark.hidden=!s||!!hub;
   if(s)mark.textContent='▶ '+(s.starting?'Spiel startet':s.closing?'Spiel prüfen':'Weiterspielen')+' · '+label(s);
   if(hub){
     const state=s&&describe(s);
     const key=state&&JSON.stringify([s.id,state.title,state.status,state.platform]);
     if((hub.dataset.session||null)!==key){
       const target=hub.contains(selection)&&selection.dataset.action;
       if(key)hub.dataset.session=key;else delete hub.dataset.session;
       hub.innerHTML=homeScreen.banner(state);
       if(target&&modal.hidden)choose([...hub.querySelectorAll('button')].find(b=>b.dataset.action===target)||preferred(),false);
     }
   }
   if(mark.hidden&&selection===mark&&modal.hidden)choose(preferred(),false);
 }
 const countdown=s=>Number.isInteger(s.remaining)&&s.remaining>=0&&s.remaining<=15?
   'Noch kein Cloud-Fenster. Automatische Freigabe in '+s.remaining+(s.remaining===1?' Sekunde.':' Sekunden.'):
   'Noch kein Cloud-Fenster erkannt. Nach spätestens 15 Sekunden wird der Start automatisch freigegeben.';
 function panel(s,info=''){
   const streaming=s.kind==='stream'||s.kind==='remote';
   const hint=waiting(s)?countdown(s):streaming?'Online kann die Partie weiterlaufen. Speichere vor dem Trennen im Spiel.':
     s.starting?'Das Spiel startet noch. Warte, bis das Spielfenster bereit ist.':'Speichere deinen Fortschritt vor dem Beenden.';
   const key=s.id;
   const opts=[s.starting?['session:show','Aktualisieren']:['session:play:'+key,'Weiterspielen']];
   if(!s.starting||waiting(s))opts.push(['session:ask:'+key,endLabel(s)]);
   dialog(label(s),[info,hint].filter(Boolean).join(' '),[...opts,['dismiss','Zurück zu ZOCKO']]);
   modal.firstChild.classList.add('local-games');
 }
 // Home, the first controller press and launch checks can arrive together.
 // Share one snapshot. A completed close invalidates any older read.
 function refresh(focus=false,force=false){
   if(!pending||force){
     const read=snapshot();
     pending=read;
     const done=()=>{if(pending===read)pending=null};
     read.then(done,done);
   }
   return pending.then(ok=>{
     if(ok&&focus&&selected()&&modal.hidden&&!$('#frame').inert&&document.hasFocus()&&
        !osRollbackPending&&!testing&&!portal.game()&&!document.activeElement?.matches('input,textarea,select')){
       if(tab!==0||pcOpen)changePage(0);
       choose(preferred(),false);
     }
     return ok;
   });
 }
 async function snapshot(){
   clearTimeout(recheck);
   const gen=++generation;
   let r;
   try{r=await hostAPI('os',{action:'sessions'})}catch{}
   if(gen!==generation)return false;
   if(!r?.ok||!Array.isArray(r.sessions)){
     if(active)recheck=setTimeout(()=>{if(!busy&&document.hasFocus())refresh()},5000);
     return false;
   }
   active=r.sessions.find(s=>s&&['local','remote','stream'].includes(s.kind)&&
     typeof s.game==='string'&&/^[a-f0-9]{32}$/.test(s.id))||null;
   paint();
   if(active?.closing||active?.starting){
     const prior=active, origin=modal.firstChild;
     recheck=setTimeout(async()=>{
       if(!document.hasFocus()||parked||generation!==gen||busy)return;
       if(await refresh()&&origin&&origin===modal.firstChild&&!modal.hidden&&
          origin.querySelector('[data-action="session:show"],[data-action="session:play:'+prior.id+'"]')&&
          !origin.querySelector('[data-action^="session:end:"]')){
         if(!active)close();
         else if(waiting(active)&&prior.id===active.id)origin.querySelector('p').textContent=countdown(active);
         else if(!active.starting&&!active.closing)panel(active);
       }
     },1400);
   }else if(active&&!parked){
     // A game can close itself while the launcher is visible.
     recheck=setTimeout(()=>{
       if(!document.hasFocus()||parked||generation!==gen||busy)return;
       refresh();
       if(active?.kind==='stream'&&tab===0)osStreams.refresh();
     },5000);
   }
   return true;
 }
 function present(s){
   if(!s||s.id!==selected()?.id)return;
   if(!modal.hidden)close();
   parked=null;
   heldGameKeys.clear();
   $('#frame').inert=true;
   paint();
   s.resume();
 }
 async function action(value){
   const [cmd,id]=value.split(':');
   if(busy||osRollbackPending)return;
   if(cmd==='show'){
     if(!parked&&!await refresh())return show('Das laufende Spiel konnte nicht geprüft werden.');
     const s=selected();
     if(!s){
       if(!modal.hidden&&modal.querySelector('[data-action="session:show"]'))close();
       return show('Kein Spiel geöffnet. Du kannst jetzt ein Spiel starten.');
     }
     const checked=waiting(s)&&!modal.hidden&&modal.querySelector('[data-action="session:show"]');
     return panel(s,checked?'Gerade geprüft.':'');
   }
   const s=selected();
   if(!s||s.id!==id)return show('Dieses Spiel ist nicht mehr geöffnet.');
   const stream=s.kind==='remote'||s.kind==='stream';
   if(cmd==='ask'){
     const cancel=modal.hidden?'dismiss':'session:show';
     dialog(endLabel(s)+'?',label(s)+' · '+
       (waiting(s)?'ZOCKO gibt den Start frei. Ein inzwischen geöffnetes Cloud-Fenster wird geschlossen. Beim Anbieter kann das Spiel weiterlaufen.':
       stream?'ZOCKO schließt die Verbindung. Das Spiel auf der Konsole oder beim Anbieter kann weiterlaufen.':
       'Ungespeicherter Fortschritt kann verloren gehen.'),
       [[cancel,'Abbrechen'],['session:end:'+id,endLabel(s)]]);
     modal.firstChild.classList.add('local-games');
     return;
   }
   if(!['play','end'].includes(cmd))return;
   if(s===parked){
     if(cmd==='play')return present(s);
     parked=null;
     close();s.end();paint();return;
   }
   busy=true;
   const origin=modal.firstChild;
   try{
     const r=await hostAPI('os',{action:cmd==='end'?'session-end':'session-resume',id,...(cmd==='end'?{confirm:'yes'}:{})});
     const checked=(cmd==='end'||!r?.ok)&&await refresh(false,true);
     if(origin!==modal.firstChild)return;
     if(!r?.ok&&selected())return panel(selected(),r?.error||'Prüfe das Spielfenster.');
     if(!modal.hidden)close();
     if(!r?.ok&&!(cmd==='end'&&r?.closing&&checked&&!selected()))show(r?.error||'Spiel schon beendet.');
     else if(cmd==='end')show(r.released?'Start freigegeben.':stream?'Verbindung geschlossen.':'Spiel beendet.');
   }catch{show('Spiel konnte nicht erreicht werden.')}
   finally{busy=false}
 }
 // Preserve the internal engine and canvas in memory, without a render loop.
 function home(){
   if(window.zockoFamily?.locked()){Retro.active?.key('menu',true);return}
   if(osRollbackPending||testing||portal.game()||busy)return;
   const engine=Retro.active||(window.jetInput&&window.jetSession);
   if(engine){
     if(!engine.park())return show('Bitte warte, bis der Vorgang im Spiel beendet ist.');
     parked=engine;heldGameKeys.clear();$('#frame').inert=false;
     changePage(0);
     return;
   }
   if(!modal.hidden)return close();
   return action('show');
 }
 async function guard(game){
   if(busy||loading||starting)return false;
   loading=true;
   try{
     const origin=modal.firstChild;
     if(!parked&&!await refresh()){
       show('Spielstatus nicht verfügbar. Bitte erneut versuchen.');return false;
     }
     if(origin!==modal.firstChild)return false;
     const s=selected();
     if(!s)return true;
     if(s.game==='waydroid:home'&&/^(waydroid|wayapp):/.test(game)&&!s.closing)return true;
     if(s.game===game&&!s.starting){
       await action('play:'+s.id);return false;
     }
     panel(s,'Beende dieses Spiel, bevor du ein anderes startest.');
     return false;
   }finally{loading=false}
 }
 document.addEventListener('keydown',e=>{
   if(e.key==='F9'&&!e.altKey&&!e.ctrlKey&&!e.metaKey){
     e.preventDefault();e.stopImmediatePropagation();
     if(!e.repeat)home();
   }
 },true);
 return {action,guard,paint,refresh,home,diaryTitle:label,playing:()=>!!(selected()||busy||loading||starting),setLoading:value=>{starting=value}};
})();
