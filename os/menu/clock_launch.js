// Only the OS kiosk may propose a one-game boot. Re-resolve the catalog
// after boot, passing IDs through normal launchers and their access checks.
const osGameClock=(()=>{
 let pending=null,bypass=null,started=false,clockTest=false,leaving=false;
 const pi=()=>typeof osVideoDriver!=='undefined'&&osVideoDriver.pi(hub.profile());
 const blocked=()=>typeof premiumFamily==='undefined'||premiumFamily.locked();
 const same=(a,b)=>a&&b&&['id','kind','key','n64'].every(k=>a[k]===b[k]);
 const cancel=['dismiss','Abbrechen'],stock=['os:gameclock:stock','Mit Werkstakt'];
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
   if(blocked())return true;
   if(same(plan,bypass)){bypass=null;return false}
   if(bypass||leaving||clockTest)return true;
   const panel=modal.firstChild,wasHidden=modal.hidden;
   const state=await api('oc-status');
   if(blocked()||wasHidden!==modal.hidden||panel!==modal.firstChild)return true;
   if(state?.active){
     dialog('Spieltakt aktiv','Beende zuerst das laufende Spiel. Nach dem Neustart kannst du ein anderes Spiel starten.',
       [['dismiss','Schließen'],['os:gameclock:return','Zurück zum Werkstakt']]);
     return true;
   }
   if(!state?.ok||!state.gameOnly||!state.enabled||!state.canDisable)return false;
   const item=plan.kind==='benchmark'?null:get((plan.kind==='native'?'zlocal:native:':'')+plan.id);
   let allowed=true;
   if(item?.source==='usb'||item?.usbPlayable){
     const usb=await api('rom-usb-status');
     if(blocked()||wasHidden!==modal.hidden||panel!==modal.firstChild)return true;
     allowed=usb?.active===true&&usb.remembered===true;
   }
   const name=item?.name||(plan.kind==='benchmark'?'3D-Test · '+plan.id+'p':'Lokales Spiel');
   const notice=plan.kind==='benchmark'?'Der Pi startet einmal in den 3D-Test. Anschließend kehrt er zum Werkstakt zurück.':
     'Der Pi startet für dieses Spiel neu. Nach Spielende startet er automatisch wieder mit Werkstakt. Speichere vorher offene Daten.';
   dialog(name,allowed?notice+' Ziel 2.800 / 1.050 MHz. Übertakten kann zu Abstürzen und Datenverlust führen.':
      'Dieses USB-Laufwerk wird nach dem Neustart nicht automatisch verbunden. Du kannst mit Werkstakt spielen.',
      allowed?[cancel,stock,['os:gameclock:boost','Mit Spieltakt']]:[cancel,stock]);
   pending={panel:modal.firstChild,plan,allowed};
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
   if(!pending||modal.hidden||modal.firstChild!==pending.panel||blocked())return;
   const {plan,allowed}=pending;
   pending=null;
   if(choice==='stock')return start(plan);
   if(choice!=='boost'||!allowed)return;
   dialog('Spieltakt','Startmedium, Temperatur und Stromversorgung werden geprüft …',[]);
   const r=await api('oc-stage',{confirm:'yes',...plan});
   if(r?.ok&&r.reboot){
     leaving=true;
     return dialog('Spieltakt','ZOCKO startet neu. Lass den Spielespeicher angeschlossen.',[]);
   }
   dialog('Spieltakt nicht verfügbar',r?.error||'Kein Start bestätigt. Bitte mit Werkstakt spielen.',[cancel,stock]);
   pending={panel:modal.firstChild,plan,allowed:false};
 }
 async function afterBoot(){
   // The first hardware inventory may still be reading a slow card when
   // ota-healthy succeeds. Only skip devices already known to be non-Pi.
   // The local service validates board, boot and the single-use token.
   if(started||(host==='linux'&&!pi()))return false;
   started=true;
   let state=await api('oc-startup');
   if(!state)state=await api('oc-startup');
   if(state?.active!==true)return false;
   const plan=state.plan;
   if(!state.ok||!plan||blocked()){
     await back('Spielstart nicht bestätigt. Der Pi kehrt zum Werkstakt zurück.');
     return true;
   }
   try{
     // Bound the catalogue wait. A delayed response may update the
     // library, but must never trigger a launch after the return to stock.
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
   if(!linked?.attached)await back('Das Spiel ließ sich nicht öffnen. Der Pi kehrt zum Werkstakt zurück.');
   return true;
 }
 return {offer,action,afterBoot,inTest:()=>clockTest};
})();
