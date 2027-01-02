// The server owns external windows. Never persist or reconstruct a session from history.
const osSessions=(()=>{
 let active=null, parked=null, busy=false, loading=false, generation=0, starting=false, recheck;
 let away=false, running=[], picked=null;
 let discovery, returnCheck, probeIndex=0, lastScan=-Infinity;
 const delays=[180,450,1000,2200,4000,6000];
 window.addEventListener('blur',()=>{away=true;clearTimeout(discovery)});
 // X11 may return focus before Chromium finishes mapping its window. Do not
 // treat the launch token, a remembered page or a video as a live session.
 // Stop after the startup window; no idle desktop polling or hidden scans.
 function discover(returnPage=null){
   clearTimeout(discovery);
   if(probeIndex>=delays.length||parked)return;
   discovery=setTimeout(async()=>{
     if(host!=='linux'||!osFocused()||parked||busy)return;
     // On a delayed Home transition, return to the dashboard if the user
     // has not already navigated elsewhere. Never move focus on launch.
     const ok=await refresh(returnPage===tab&&probeIndex<=3&&modal.hidden);
     if(ok&&active){
       if(active.kind==='stream'&&tab===0)osStreams.refresh();
     }else discover(returnPage);
   },delays[probeIndex++]);
 }
 function cloudStarted(id){
   if(typeof id!=='string'||!id.startsWith('screen:'))return;
   osStreams.clearLive();
   probeIndex=0;discover();
 }
 function homeEntered(){
   if(host!=='linux'||tab!==0||pcOpen||!osFocused()||busy||parked||pending||
      performance.now()-lastScan<350)return;
   refresh();
 }
 // The normal focus route checks for a requested web/Steam dialog first.
 // Recover even when that request fails or X11 only reported visibility.
 window.addEventListener('focus',()=>{
   clearTimeout(returnCheck);
   returnCheck=setTimeout(()=>{if(away&&osFocused()&&!busy&&!parked)refresh(true)},650);
 });
 document.addEventListener('visibilitychange',()=>{
   if(!document.hidden&&osFocused()&&!busy&&!parked&&tab===0)homeEntered();
 });
 const selected=()=>parked||active;
 const waiting=s=>s.starting&&s.kind==='stream'&&s.game.startsWith('screen:');
 const endLabel=s=>s.popup?'Fenster schließen':waiting(s)?'Start freigeben':s.kind==='stream'||s.kind==='remote'?'Verbindung beenden':'Spiel beenden';
 const canEnd=s=>!s.starting&&!s.windowMissing||waiting(s);
 let pending=null;
 const item=s=>get(s.game)||get(s.game.replace(/^screen:/,''))||
    (s.game.startsWith('steam:')&&all().find(a=>a.localId===s.game));
 const provider=s=>({'screen:xbox':'Xbox Cloud','screen:luna':'Amazon Luna','screen:luna-compat':'Luna · Kompatibilitätsmodus',
   'screen:geforcenow':'GeForce NOW','screen:boosteroid':'Boosteroid','screen:shadow':'Shadow','screen:antstream':'Antstream'}[s.game]||'Cloud-Gaming');
 const label=s=>s.kind==='stream'?
   (!s.starting&&!s.popup&&!s.windowMissing&&osStreams.liveTitle(s.game)||provider(s)):
   s.name||item(s)?.name||({chiaki:'PlayStation',moonlight:'Gaming-PC'}[s.game])||
   (s.kind==='remote'?'Remote Play':'Lokales Spiel');
 function describe(s){
   const a=item(s), stream=s.kind==='stream', remote=s.kind==='remote';
   const platform=stream?provider(s):
     remote?'Remote Play':s.game.startsWith('steam:')?'Steam':system(a?.system)?.name||'Lokal';
   const stopBrowser=stream&&s.background&&s.windowMissing&&s.canStop===true;
   return {item:a,title:label(s),minutes:s.minutes,options:canTune(s)?'session:quick:'+s.id:null,platform:s===parked?platform+' · Pausiert':platform,
     status:s.starting?'Spiel startet':s.background?'Cloud-Browser läuft noch':s.closing?'Beenden prüfen':s.popup?'Zusatzfenster offen':'Aktive Sitzung',
     play:s.starting||s.windowMissing?'session:show':'session:play:'+s.id, primary:s.starting||s.windowMissing?'Aktualisieren':s.popup?'Zum Fenster':'Weiterspielen',
     stop:stopBrowser?'session:stopAsk:'+s.id:canEnd(s)&&'session:ask:'+s.id,
     secondary:stopBrowser?'Browser beenden':endLabel(s)};
 }
 function paint(){
   const mark=document.querySelector('#os-playing'),hub=stage.querySelector('.play-hub'),s=selected();
   if(mark)mark.hidden=!s||!!hub;
   if(mark&&s)mark.textContent='▶ '+(s.starting?'Spiel startet':s.background?'Cloud-Browser läuft noch':s.closing?'Spiel prüfen':s.popup?'Zusatzfenster':'Weiterspielen')+' · '+label(s);
   if(s?.kind==='stream'&&modal.firstChild?.matches('.session-panel')&&modal.firstChild.dataset.session===s.id)
     modal.querySelector('#modal-title').textContent=label(s);
   if(hub){
     const state=s&&describe(s);
     const key=state&&JSON.stringify([s.id,state.title,state.status,state.platform,state.play,state.stop,state.options,state.minutes]);
     if((hub.dataset.session||null)!==key){
       const target=hub.contains(selection)&&selection.dataset.action;
       if(key){homeScreen.focus(null);hub.dataset.session=key}else delete hub.dataset.session;
       hub.innerHTML=homeScreen.banner(state);
       if(target&&modal.hidden)choose([...hub.querySelectorAll('button')].find(b=>b.dataset.action===target)||preferred(),false);
     }
   }
   if(mark?.hidden&&selection===mark&&modal.hidden)choose(preferred(),false);
 }
 const countdown=s=>Number.isInteger(s.remaining)&&s.remaining>=0&&s.remaining<=15?
   'Noch kein Cloud-Fenster. Automatische Freigabe in '+s.remaining+(s.remaining===1?' Sekunde.':' Sekunden.'):
   'Noch kein Cloud-Fenster erkannt. Nach spätestens 15 Sekunden wird der Start automatisch freigegeben.';
 function panel(s,info=''){
   const streaming=s.kind==='stream'||s.kind==='remote';
   const hint=s.popup?'Das Hauptfenster ist geschlossen. Ein Zusatzfenster ist noch offen.':
     s.background?'Das Spielfenster ist geschlossen. Der Cloud-Browser läuft noch. Offene Downloads bleiben geschützt.':
     s.windowMissing?'Das Fenster ist geschlossen. Das Spiel oder ein zugehöriger Prozess läuft noch.':
     waiting(s)?countdown(s):streaming?'Online kann die Partie weiterlaufen. Speichere vor dem Trennen im Spiel.':
     s.starting?'Das Spiel startet noch. Warte, bis das Spielfenster bereit ist.':'Speichere deinen Fortschritt vor dem Beenden.';
   const key=s.id;
   const {play,primary}=describe(s);
   const opts=[[play,primary]];
   if(canEnd(s))opts.push(['session:ask:'+key,endLabel(s)]);
   if(canTune(s))opts.push(['session:quick:'+key,'Schnellmenü']);
   if(s.canStop)opts.push(['session:stopAsk:'+key,s.background?'Cloud-Browser beenden …':'Prozess beenden …']);
   if(!parked&&running.length>1)opts.push(['session:next:'+key,'Andere Sitzung ('+running.length+')']);
   dialog(label(s),[info,hint].filter(Boolean).join(' '),[...opts,['dismiss','Zurück zu GALAXIO']]);
   modal.firstChild.classList.add('local-games','session-panel');
   modal.firstChild.dataset.session=key;
 }
 const canTune=s=>!s.starting&&!s.popup&&!s.windowMissing&&!s.background&&!s.closing;
 const soundState=new WeakMap();
 async function quickAudio(s,cmd){
   const root=modal.firstChild, sound=soundState.get(root);
   if(!sound||sound.id!==s.id||sound.pending||modal.hidden)return;
   const state=sound.state;
   const request=!state?{action:'audio-status'}:cmd==='mute'?{action:'audio-mute',muted:!state.muted}:
     {action:'audio-volume',volume:Math.max(0,Math.min(100,state.volume+(cmd==='louder'?10:-10)))};
   sound.pending=true;
   let r;
   try{r=await hostAPI('os',request)}catch{}
   sound.pending=false;
   if(root!==modal.firstChild||modal.hidden||s.id!==selected()?.id)return;
   sound.state=r?.ok&&Number.isInteger(r.volume)&&typeof r.muted==='boolean'?r:null;
   root.querySelector('#quick-level').textContent=sound.state?
     r.volume+' %'+(r.muted?' · Stumm':''):'Nicht verfügbar';
 }
 function quick(s){
   const id=s.id, a=item(s), buttons=[['session:play:'+id,'Weiterspielen'],
     ['session:quieter:'+id,'− 10 %'],['session:louder:'+id,'+ 10 %'],['session:mute:'+id,'Ton an/aus']];
   if(id==='internal'&&a)buttons.push(['quality:setmode:'+s.game,'Grafikprofil']);
   else if(s.kind==='local')buttons.push(...window.zockoGames.tuning(a,s.game));
   else if(s.kind==='stream')buttons.push(['os:audio','Tonausgabe'],['session:ask:'+id,endLabel(s)]);
   buttons.push(['session:show','Zur Sitzung']);
   dialog('Schnellmenü · '+label(s),id==='internal'?'Letzte Messung vor der Pause.':
     'Grafikänderungen gelten beim nächsten Spielstart. FPS erscheinen nur mit Messdaten.',
     buttons,'<div class="game-facts">'+[['level','Ton'],['cpu','CPU'],['ram','RAM frei'],['fps','Bilder/s']]
       .map(([name,label])=>'<div><small>'+label+'</small><strong id="quick-'+name+'">–</strong></div>').join('')+'</div>');
   const root=modal.firstChild;
   root.classList.add('local-games');
   root.dataset.session=id;
   soundState.set(root,{id});
   quickAudio(s,'status');
   osMenuPoll(async()=>{
     if(modal.hidden||selected()?.id!==id)return;
     let r;
     try{r=await hostAPI('os',{action:'graphics-live',id})}catch{}
     if(modal.hidden||root!==modal.firstChild||selected()?.id!==id)return;
     const set=(key,n,unit)=>root.querySelector('#quick-'+key).textContent=Number.isFinite(n)?Math.round(n)+unit:'–';
     set('cpu',r?.cpu,' °C');
     set('ram',r?.available,' MiB');
     set('fps',id==='internal'?window.ZockoQuality?.lastSample?.(s.game)?.fps:r?.fps,' FPS');
   },2000,0,root);
 }
 // Home, the first controller press and launch checks can arrive together.
 // Share one snapshot. A completed close invalidates any older read.
 function refresh(focus=false,force=false){
   const returning=focus&&away;
   if(focus){away=false;picked=null;clearTimeout(returnCheck)}
   if(!pending||force){
     const read=snapshot();
     pending=read;
     const done=()=>{if(pending===read)pending=null};
     read.then(done,done);
   }
   return pending.then(ok=>{
     if(returning&&!parked&&!busy&&(!ok||!active)){probeIndex=0;discover(tab)}
     if(ok&&focus&&selected()&&modal.hidden&&!$('#frame').inert&&document.hasFocus()&&
        !osRollbackPending&&!testing&&!portal.game()&&!document.activeElement?.matches('input,textarea,select')){
       if(tab!==0||pcOpen)changePage(0);
       choose(preferred(),false);
       if(returning&&!busy&&!parked&&!active.starting)panel(active);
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
   lastScan=performance.now();
   if(!r?.ok||!Array.isArray(r.sessions)){
     if(active)recheck=setTimeout(()=>{if(!busy&&document.hasFocus())refresh()},5000);
     return false;
   }
   running=r.sessions.filter(s=>s&&['local','remote','stream'].includes(s.kind)&&
     typeof s.game==='string'&&/^[a-f0-9]{32}$/.test(s.id));
   active=running.find(s=>s.id===picked)||running.find(s=>!s.background)||running[0]||null;
   if(active)clearTimeout(discovery);
   paint();
   if(active&&!parked){
     const fast=active.closing||active.starting;
     recheck=setTimeout(async()=>{
       if(!document.hasFocus()||parked||generation!==gen||busy)return;
       // Only refresh the exact session panel that is still displayed.
       // Never overwrite a confirmation, a save prompt or another dialog.
       const prior=active, origin=modal.firstChild, count=running.length;
       if(!await refresh())return;
       if(origin?.dataset.session===prior.id&&origin===modal.firstChild&&!modal.hidden&&!busy){
         if(!active){
           close();
           if(prior.closing)show(prior.kind==='stream'?'Cloud-Sitzung beendet.':'Spiel beendet.');
         }
         else if(waiting(active)&&prior.id===active.id)origin.querySelector('p').textContent=countdown(active);
         else if(prior.id!==active.id||prior.canStop!==active.canStop||prior.starting!==active.starting||
                 prior.closing!==active.closing||count!==running.length)panel(active);
       }
       if(!fast&&active?.kind==='stream'&&tab===0)osStreams.refresh();
     },fast?1400:5000);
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
 async function action(value,fromHome=false){
   const [cmd,id]=value.split(':');
   if(busy||osRollbackPending)return;
   if(cmd==='show'){
     if(!parked&&!await refresh())return show('Das laufende Spiel konnte nicht geprüft werden.');
     const s=selected();
     if(!s){
       if(!modal.hidden&&modal.querySelector('[data-action="session:show"]'))close();
       return show('Kein Spiel geöffnet. Du kannst jetzt ein Spiel starten.');
     }
     if(fromHome&&s.kind==='stream'&&modal.hidden&&(tab!==0||pcOpen))changePage(0);
     const checked=waiting(s)&&!modal.hidden&&modal.querySelector('[data-action="session:show"]');
     return panel(s,checked?'Gerade geprüft.':'');
   }
   const s=selected();
   if(!s||s.id!==id)return show('Dieses Spiel ist nicht mehr geöffnet.');
   if(cmd==='quick'&&canTune(s))return quick(s);
   if(['louder','quieter','mute'].includes(cmd)&&canTune(s))return quickAudio(s,cmd);
   const stream=s.kind==='remote'||s.kind==='stream';
   if(cmd==='next'&&!parked&&running.length>1){
     active=running[(running.indexOf(s)+1)%running.length];
     picked=active.id;
     paint();
     return panel(active);
   }
   if(cmd==='stopAsk'&&s.canStop){
     dialog(s.background?'Cloud-Browser beenden?':'Spielprozess beenden?',label(s)+' · '+
       (s.background?'Nur den zugehörigen Cloud-Browser auf dieser Konsole schließen. Die Partie beim Anbieter kann weiterlaufen.':
       'Das Spiel läuft ohne Fenster weiter. Ungespeicherter Fortschritt kann verloren gehen.'),
       [[modal.hidden?'dismiss':'session:show','Abbrechen'],['session:stop:'+id,s.background?'Cloud-Browser beenden':'Prozess beenden']]);
     modal.firstChild.classList.add('local-games');
     return;
   }
   if(cmd==='ask'){
     const cancel=modal.hidden?'dismiss':'session:show';
     dialog(endLabel(s)+'?',label(s)+' · '+
       (s.popup?'Nur dieses Zusatzfenster schließen? Eine laufende Anmeldung kann dadurch abbrechen.':
       waiting(s)?'GALAXIO gibt den Start frei. Ein inzwischen geöffnetes Cloud-Fenster wird geschlossen. Beim Anbieter kann das Spiel weiterlaufen.':
       stream?'GALAXIO schließt die Verbindung. Das Spiel auf der Konsole oder beim Anbieter kann weiterlaufen.':
       'Ungespeicherter Fortschritt kann verloren gehen.'),
       [[cancel,'Abbrechen'],['session:end:'+id,endLabel(s)]]);
     modal.firstChild.classList.add('local-games');
     return;
   }
   if(!['play','end'].includes(cmd)&&!(cmd==='stop'&&s.canStop&&!parked))return;
   if(s===parked){
     if(cmd==='play')return present(s);
     parked=null;
     close();s.end();paint();return;
   }
   busy=true;
   const origin=modal.firstChild;
   try{
     const ending=cmd!=='play';
     const confirm=cmd==='stop'?(s.background?'stop-stream':'stop-local'):s.popup?'close-popup':'yes';
     const r=await hostAPI('os',{action:ending?'session-end':'session-resume',id,...(ending?{confirm}:{})});
     const checked=(ending||!r?.ok)&&await refresh(false,true);
     if(origin!==modal.firstChild)return;
     if(ending&&!checked)return panel(s,'Das Schließen konnte noch nicht bestätigt werden. Bitte erneut prüfen.');
     if(ending&&running.some(t=>t.id===id||t.game===s.game)){
       const current=running.find(t=>t.id===id)||running.find(t=>t.game===s.game);
       active=current;picked=current.id;paint();
       return panel(current,r?.error||(current.windowMissing?'':'Die Sitzung läuft noch.'));
     }
     if(!r?.ok&&selected())return panel(selected(),r?.error||'Prüfe das Spielfenster.');
     if(!modal.hidden)close();
     if(!r?.ok&&!(ending&&r?.closing&&checked&&!selected()))show(r?.error||'Spiel schon beendet.');
     else if(ending)show(r.released?'Start freigegeben.':s.background?'Cloud-Sitzung beendet.':s.popup?'Fenster geschlossen.':stream?'Verbindung geschlossen.':'Spiel beendet.');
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
     return panel(parked);
   }
   if(!modal.hidden)return close();
   return action('show',true);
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
     const s=parked||running.find(t=>!t.background);
     if(!s)return true;
     if(!parked&&s!==active){active=s;picked=s.id;paint()}
     if(s.game===game&&!s.starting&&!s.windowMissing){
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
 return {action,guard,paint,refresh,home,homeEntered,cloudStarted,diaryTitle:label,playing:()=>!!(selected()||busy||loading||starting),setLoading:value=>{starting=value}};
})();
