// The server owns external windows. Never persist or reconstruct a session from history.
const osSessions=(()=>{
 let active=null, parked=null, busy=false, loading=false, generation=0, starting=false, recheck;
 const selected=()=>parked||active;
 const label=s=>s.name||get(s.game)?.name||get(s.game.replace(/^screen:/,''))?.name||
    ({chiaki:'PlayStation',moonlight:'Gaming-PC','screen:xbox':'Xbox Cloud','screen:luna':'Amazon Luna'}[s.game])||
    ({stream:'Cloud-Spiel',remote:'Remote Play'}[s.kind])||'Lokales Spiel';
 function paint(){
   const mark=document.querySelector('#os-playing'),s=selected();
   if(!mark)return;
   mark.hidden=!s;
   if(s)mark.textContent='▶ '+(s.starting?'Spiel startet':s.closing?'Spiel prüfen':'Weiterspielen')+' · '+label(s);
   if(!s&&selection===mark&&modal.hidden)choose(preferred(),false);
 }
 function panel(s,info=''){
   const streaming=s.kind==='stream'||s.kind==='remote';
   const hint=streaming?'Online kann die Partie weiterlaufen. Speichere vor dem Trennen im Spiel.':
     s.starting?'Das Spiel startet noch. Warte, bis das Spielfenster bereit ist.':'Speichere deinen Fortschritt vor dem Beenden.';
   const key=s.id;
   const opts=s.starting?[['session:show','Aktualisieren']]:
     [['session:play:'+key,'Weiterspielen'],['session:ask:'+key,streaming?'Verbindung beenden':'Spiel beenden']];
   dialog(label(s),[info,hint].filter(Boolean).join(' '),[...opts,['dismiss','Zurück zu ZOCKO']]);
   modal.firstChild.classList.add('local-games');
 }
 async function refresh(focus=false){
   clearTimeout(recheck);
   const gen=++generation;
   let r;
   try{r=await hostAPI('os',{action:'sessions'})}catch{}
   if(gen!==generation)return false;
   if(!r?.ok||!Array.isArray(r.sessions))return false;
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
         else if(!active.starting&&!active.closing)panel(active);
       }
     },1400);
   }
   if(focus&&selected()&&modal.hidden&&!$('#frame').inert&&document.hasFocus()&&
      !document.activeElement?.matches('input,textarea,select'))choose($('#os-playing'),false);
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
     if(!s)return show('Kein Spiel geöffnet.');
     return panel(s);
   }
   const s=selected();
   if(!s||s.id!==id)return show('Dieses Spiel ist nicht mehr geöffnet.');
   const stream=s.kind==='remote'||s.kind==='stream';
   if(cmd==='ask'){
     dialog(stream?'Verbindung beenden?':'Spiel beenden?',label(s)+' · '+
       (stream?'ZOCKO schließt die Verbindung. Das Spiel auf der Konsole oder beim Anbieter kann weiterlaufen.':
       'Ungespeicherter Fortschritt kann verloren gehen.'),
       [['session:show','Abbrechen'],['session:end:'+id,stream?'Verbindung beenden':'Spiel beenden']]);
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
     if(cmd==='end'||!r?.ok)await refresh();
     if(origin!==modal.firstChild)return;
     if(!r?.ok&&selected())return panel(selected(),r?.error||'Prüfe das Spielfenster.');
     if(!modal.hidden)close();
     if(!r?.ok)show(r?.error||'Spiel schon beendet.');
     else if(cmd==='end')show(stream?'Verbindung geschlossen.':'Spiel beendet.');
   }catch{show('Spiel konnte nicht erreicht werden.')}
   finally{busy=false}
 }
 // Preserve the internal engine and canvas in memory, without a render loop.
 function home(){
   if(osRollbackPending||testing||portal.game()||busy)return;
   const engine=Retro.active||(window.jetInput&&window.jetSession);
   if(engine){
     if(!engine.park())return show('Bitte warte, bis der Vorgang im Spiel beendet ist.');
     parked=engine;heldGameKeys.clear();$('#frame').inert=false;
     changePage(0);paint();choose($('#os-playing'),false);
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
 return {action,guard,paint,refresh,home,setLoading:value=>{starting=value}};
})();
