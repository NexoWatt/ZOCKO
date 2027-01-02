// Only the OS kiosk may request a clock session. Resolve the first launch
// again after boot, passing IDs through normal launchers and their access checks.
const osGameClock=(()=>{
 let pending=null,bypass=null,started=false,clockTest=false,leaving=false,checking=false;
 let resuming=false,session=false;
 const pi=()=>typeof osVideoDriver!=='undefined'&&osVideoDriver.pi(hub.profile());
 const blocked=()=>typeof premiumFamily==='undefined'||premiumFamily.locked();
 const same=(a,b)=>a&&b&&['id','kind','key','n64'].every(k=>a[k]===b[k]);
 const cancel=['dismiss','Abbrechen'],stock=['os:gameclock:stock','Mit Werkstakt'];
 const duration='Der Spieltakt bleibt bis zum nächsten normalen Neustart oder Ausschalten aktiv.';
 const readyForGames=(state,active)=>state?.ok===true&&state.supported===true&&state.gameOnly===true&&
   state.enabled===true&&state.canEnable===false&&state.canDisable===true&&
   state.active===active&&state.verified===active&&
   (state.fixed===true?active&&state.continuous===true&&state.bootProfile==='fixed2800-v3d1050':
     (state.fixed===false||state.fixed===undefined)&&state.bootProfile===(active?'cpu2800-v3d1050':'werk'));
 function manualReturn(reason){
   dialog('Spieltakt prüfen',reason+' Speichere offene Daten, bevor du zum Werkstakt zurückkehrst.',
     [['dismiss','Schließen'],['os:gameclock:return','Zurück zum Werkstakt']]);
 }
 async function api(action,args={}){
   try{return await hostAPI('os',{action,...args})}catch{return null}
 }
 async function start(plan){
   if(blocked())return;
   if(plan.kind==='benchmark'){
     if(['720','1080'].includes(plan.id))return osVideoDriver.runTest(plan.id);
     return;
   }
   bypass=plan;
   try{
     if(plan.kind==='native')return await window.zockoGames.action('play:'+plan.id);
     const a=plan.kind==='rom'&&get(plan.id);
     if(a&&a.available!==false&&premiumFamily.allowed(a)&&
         emulators(system(a.system),a).some(em=>em.key===plan.key&&em.id!=='internal')){
       if(plan.key==='retroarch@mupen64plus_next'&&osN64.supports(a))
         return await osN64.action('n64:'+plan.n64+':'+plan.id);
       return await via(a,plan.key,plan.n64);
     }
   }finally{bypass=null}
 }
 async function offer(plan){
   if(!pi())return false;
   if(blocked()||leaving||clockTest||checking)return true;
   if(same(plan,bypass)){bypass=null;return false}
   if(bypass)return true;
   if(resuming){
     manualReturn('Spielstart nicht bestätigt.');
     return true;
   }
   checking=true;
   try{return await check(plan)}finally{checking=false}
 }
 async function check(plan){
   const panel=modal.firstChild,wasHidden=modal.hidden,origin=tab,desktop=pcOpen;
   const stale=()=>blocked()||leaving||origin!==tab||desktop!==pcOpen||
     wasHidden!==modal.hidden||panel!==modal.firstChild;
   const state=await api('oc-status');
   if(stale())return true;
   if(resuming||osSessions.playing()){
     show('Beende zuerst das laufende Spiel.');
     return true;
   }
   // A continuous profile at stock speed can be in maintenance or a
   // safety fallback. Never replace that decision with a one-shot boot.
   if((state?.continuous===true||state?.fixed===true)&&state.active===false){
     const name=state.fixed===true?'Festtakt':'Dauerboost';
     if(plan.kind==='benchmark'){
       dialog(name+' nicht aktiv','Prüfe System → Konsole → Übertaktung. Den normalen 3D-Test kannst du direkt starten.',
         [cancel,['os:oc-status','Einstellung öffnen']]);
       return true;
     }
     show(name+' ist nicht aktiv. Start ohne Neustart.');
     return false;
   }
   const active=session||state?.active===true;
   if(active){
     if(!readyForGames(state,true)){
       manualReturn('Der aktive Spieltakt ist nicht bestätigt.');
       return true;
     }
     session=true;
   }
   if(plan.kind==='benchmark'){
     // Only a separate benchmark boot returns to stock automatically.
     // Inside a live game session use the ordinary test and its poller.
     if(!active&&(state?.ok!==true||state.supported!==true||state.active!==false||state.gameOnly!==true||
        state.enabled!==true||state.canDisable!==true)){
       const off=state?.ok===true&&state.enabled===false;
       dialog(off?'Spieltakt ausgeschaltet':'Spieltakt nicht verfügbar',
         (off?'Für diesen Test zuerst „Ab erstem Spiel“ einschalten. ':'')+
         'Prüfe System → Konsole → Übertaktung. Für den Test mit Spieltakt sind zwei Neustarts nötig.',
         [cancel,['os:oc-status','Einstellung öffnen']]);
       return true;
     }
     if(!plan.id){
       const note=state.fixed===true?'Das Festtaktprofil bleibt nach dem Test eingestellt.':duration;
       dialog('3D-Test mit Spieltakt',active?'Der Test startet ohne Neustart. '+note:
         'Zwei Neustarts sind nötig. Nach deiner Bestätigung startet der Pi in den Test und danach mit Werkstakt. Speichere vorher offene Daten.',
         [['os:gameclock:1080','1080p wählen'],['os:gameclock:720','720p optional'],cancel]);
       pending={panel:modal.firstChild,plan,allowed:false};
       return true;
     }
     if(active){
       await start(plan);
       return true;
     }
     dialog('3D-Test · '+plan.id+'p',
       'Mit Spieltakt startet der Pi zweimal neu. Zuerst für den 3D-Test, danach mit Werkstakt.'+
       ' Ziel 2.800 / 1.050 MHz. Übertakten kann zu Abstürzen und Datenverlust führen.',
       [cancel,stock,['os:gameclock:boost','Mit Spieltakt']]);
     pending={panel:modal.firstChild,plan,allowed:true};
     return true;
   }

   // Only the saved, explicitly enabled preference can authorize a game
   // reboot. An update or an incomplete reply leaves the normal launcher in control.
   if(state?.ok===true&&state.enabled===false)return false;
   if(!active&&state?.ok===true&&state.dynamicGames===true){
     show('Dynamisch · Start ohne Neustart.');
     return false;
   }
   if(!active&&!readyForGames(state,false)){
     const reason=typeof state?.message==='string'&&state.canDisable===false&&state.message;
     show((reason||'Spieltakt nicht bestätigt.')+' Start ohne Neustart.');
     return false;
   }
   const item=plan.kind==='native'?get('zlocal:native:'+plan.id):plan.kind==='rom'&&get(plan.id);
   if(!item){
     show('Spiel für den Spieltakt nicht gefunden. Start ohne Neustart.');
     return false;
   }
   if(item.available===false||!premiumFamily.allowed(item)){
     show('Dieses Spiel ist nicht verfügbar oder nicht freigeschaltet.');
     return true;
   }
   if(active)return false;
   if(item.source==='usb'||item.usbPlayable){
     const usb=await api('rom-usb-status');
     if(stale())return true;
     if(usb?.ok!==true||usb.active!==true||usb.remembered!==true){
       show('USB-Wiederverbindung nicht bestätigt. Start ohne Neustart.');
       return false;
     }
   }
   if(resuming||session||osSessions.playing()||!osFocused())return true;
   await stage(plan);
   return true;
 }
 async function back(message=''){
   if(leaving)return;
   leaving=true;
   dialog('Zurück zum Werkstakt',message||'Der Pi startet normal neu. Die Einstellung für Spiele bleibt erhalten.',[]);
   const r=await api('oc-return',{confirm:'yes'});
   if(r?.ok&&r.reboot)return;
   leaving=false;
   dialog('Werkstakt',r?.error||'Beende laufende Spiele und starte den Pi normal neu.',
     [['dismiss','Schließen'],['os:gameclock:return','Erneut versuchen']]);
 }
 async function action(choice){
   if(choice==='return')return back();
   if(leaving||!pending||modal.hidden||modal.firstChild!==pending.panel||blocked())return;
   const {plan,allowed}=pending;
   pending=null;
   if(plan.kind==='benchmark'&&!plan.id){
     if(['1080','720'].includes(choice))return offer({kind:'benchmark',id:choice});
     return;
   }
   if(choice==='stock')return start(plan);
   if(choice!=='boost'||!allowed)return;
   return stage(plan);
 }
 async function stage(plan){
   leaving=true;
   pending=null;
   dialog('Spieltakt','Startmedium, Temperatur und Stromversorgung werden geprüft …',[]);
   const r=await api('oc-stage',{confirm:'yes',...plan});
   if(r?.ok===true&&r.reboot===true){
     return dialog('Spieltakt','GALAXIO startet neu. Lass den Spielespeicher angeschlossen.'+
       (plan.kind==='benchmark'?'':' '+duration),[]);
   }
   // A lost response may mean a reboot is already in progress. Never
   // submit a second request or start a different title while uncertain.
   if(r?.ok!==false||r.reboot){
     return dialog('Spieltakt','Neustart nicht bestätigt. Bitte warte und starte den Pi bei Bedarf normal neu.',[['dismiss','Schließen']]);
   }
   leaving=false;
   dialog('Spieltakt nicht verfügbar',r.error||'Kein Start bestätigt. Bitte mit Werkstakt spielen.',
     [cancel,plan.kind==='benchmark'?stock:['os:gameclock:stock','Ohne Neustart spielen']]);
   pending={panel:modal.firstChild,plan,allowed:false};
 }
 function clearForResult(){
   return host==='linux'&&pi()&&!blocked()&&osFocused()&&modal.hidden&&tab===0&&!pcOpen&&
     !osRollbackPending&&!testing&&!Retro.active&&!window.jetInput&&!portal.game()&&
     !osSessions.playing()&&!$('#frame').inert&&$('#toast').hidden&&$('#os-update').hidden;
 }
 async function afterBoot(){
   // The first hardware inventory may still be reading a slow card when
   // ota-healthy succeeds. Only skip devices already known to be non-Pi.
   // The local service validates board, boot and the single-use token.
   if(started||(host==='linux'&&!pi()))return false;
   started=true;
   let state=await api('oc-startup');
   if(!state)state=await api('oc-startup');
   if(state?.active!==true){
     // Only show a saved, finished run on an idle home screen. A busy
     // session or warning keeps priority. Status retains the result.
     const r=state?.result;
     if(state?.ok===true&&state.active===false&&r?.restored===true&&r.running===false&&
        r.stress===false&&['720','1080'].includes(String(r.height))&&Array.isArray(r.lines)&&
        r.lines.length&&r.lines.every(line=>typeof line==='string')&&
        clearForResult()&&await osSessions.refresh()&&clearForResult())
       osVideoDriver.summary(r,true);
     return false;
   }
   const plan=state.plan;
   // A kiosk reload must never replay the initial launch or end a session.
   if(state.ok===true&&state.session===true&&!plan){
     session=true;
     return false;
   }
   resuming=true;
   if(state.ok!==true||!plan||blocked()){
     manualReturn('Spielstart nicht bestätigt.');
     return true;
   }
   try{
     // Bound the catalogue wait. A delayed response may update the
     // library, but must never trigger a launch after the timeout.
     let timer;
     const ready=await Promise.race([
       refresh().then(()=>host==='linux'&&pi()),
       new Promise(resolve=>{timer=setTimeout(()=>resolve(false),30000)})
     ]).finally(()=>clearTimeout(timer));
     if(ready&&!blocked()){
       if(plan.kind==='benchmark'){
         clockTest=true;
         await start(plan);
         // One status stream updates the visible test and supervises the
         // clock even after the panel has closed. Never restart a test.
         osVideoDriver.watch(s=>{
           if(leaving)return;
           if(!s){
             // The launcher holds its shared lock until the worker exits.
             // Give it time to release the lock before requesting stock.
             dialog('3D-Test','Keine Statusmeldung. Der Test wird gestoppt. Anschließend kehrt der Pi zum Werkstakt zurück.',[]);
             api('video-driver-benchmark',{task:'stop'});
             return setTimeout(()=>back('Teststatus fehlt. Der Pi kehrt zum Werkstakt zurück.'),10000);
           }
           if(!s.lines?.length)return back('Kein Ergebnis. Der Pi kehrt zum Werkstakt zurück.');
           osVideoDriver.summary(s);
           setTimeout(()=>back(),45000);
         });
         return true;
       }
       await start(plan);
     }
   }catch{}
   const linked=await api('oc-attached');
   if(linked?.ok===true&&linked.attached===true){
     session=true;
     resuming=false;
     return false;
   }
   manualReturn('Das Spiel ließ sich nicht öffnen.');
   return true;
 }
 return {offer,action,afterBoot,inTest:()=>clockTest};
})();
