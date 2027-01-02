// Three independent, local checkpoints. The PC branch uses only installed
// library entries and never serializes a process or edits desktop save files.
const premiumQuick=(()=>{
 const home=['premium:home','Zurück'],prefix='premium:quick:';
 const preference=i=>i?'player.'+i+'.resumeOn':'resumeOn';
 const permitted=()=>premium.active()&&!premiumFamily.locked();
 const enabled=()=>permitted()&&read(preference(premiumSlot),false)===true;
 const bank=()=>['zocko-resume-v1',premiumSlot,premiumMulti.owner()];
 const same=k=>JSON.stringify(k)===JSON.stringify(bank());
 const valid=row=>row&&Number.isSafeInteger(row.date)&&typeof row.id==='string'&&
   typeof row.file==='string'&&row.file.length<=2*1024*1024;
 const local=id=>{
   const a=get(id),key=a?.localId||a?.id;
   if(a&&/^[a-zA-Z0-9._:-]{1,100}$/.test(a.id)&&(/^steam:[1-9]\d{0,9}$/.test(key)||/^zlocal:(?:exe:[a-f0-9]{32}|native:[a-z0-9_-]{1,48})$/.test(key)))return a;
 };
 let cached=[],cacheKey,queue=Promise.resolve(),pending,view;
 function storage(db,k,edit){
   return new Promise((resolve,reject)=>{
     const tx=db.transaction(['states'],edit?'readwrite':'readonly');
     let rows=[];
     tx.onabort=()=>reject(tx.error||Error());
     tx.oncomplete=()=>resolve(rows);
     const store=tx.objectStore('states'),r=store.get(k);
     r.onsuccess=()=>{
       rows=r.result??[];
       if(!Array.isArray(rows)||rows.length>3||!rows.every(valid))return tx.abort();
       if(edit){
         rows=edit(rows);
         if(rows.length)store.put(rows,k);else store.delete(k);
       }
     };
   });
 }
 function refreshHome(){
   if(tab===0&&!pcOpen&&modal.hidden&&!Retro.active&&!window.jetInput&&!premiumFamily.locked())render(true);
 }
 function remember(k,rows){
   if(!same(k))return;
   cacheKey=k;
   cached=rows.map(({id,date,system})=>({id,date,system}));
   refreshHome();
 }
 async function refresh(){
   cached=[];cacheKey=null;
   if(!enabled())return;
   const k=bank();
   try{
     await queue;
     const rows=await storage(await Retro.premiumDB(),k);
     if(enabled())remember(k,rows);
   }catch{if(same(k))show('Quick Resume konnte nicht gelesen werden.')}
 }
 function finish(a,bytes,snapshot){
   if(!enabled()||!premiumSaves.supports(a))return;
   const k=bank(),date=Date.now();
   let data;
   try{
     // Clone mutable RAM before engine teardown. The local .zsave has a ROM
     // digest and payload checksum, and is never sent to an external target.
     data=Retro.premiumFile(bytes,a.system,structuredClone(snapshot())).catch(()=>null);
   }catch{return show('Quick Resume konnte nicht gesichert werden.')}
   queue=queue.then(async()=>{
     const file=await data;
     if(!file)throw Error();
     const entry={id:a.id,system:a.system,date,file};
     const rows=await storage(await Retro.premiumDB(),k,old=>[entry,...old.filter(r=>r.id!==a.id)].slice(0,3));
     remember(k,rows);
   }).catch(()=>show('Quick Resume fehlgeschlagen. Prüfe den lokalen Speicher.'));
 }
 function latest(){
   if(!enabled()||osSessions.playing())return;
   for(const id of recent){
     const pc=local(id);
     if(pc)return {item:pc,title:pc.name,platform:'PC · Start über die Bibliothek',primary:'Spiel starten',play:prefix+'pc:'+pc.id,status:'Zuletzt am PC'};
     const row=cacheKey&&same(cacheKey)&&cached.find(r=>r.id===id);
     const a=row&&get(id);
     if(a&&premiumSaves.supports(a))return {item:a,title:a.name,platform:'Quick Resume · '+date(row.date),primary:'Weiterspielen',
       play:prefix+'play:'+id,status:'Deine letzte Runde'};
   }
 }
 const date=ms=>new Date(ms).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short'});
 async function open(message=''){
   view=null;pending=null;
   const hint='Beim regulären Beenden merkt sich GALAXIO die letzten drei unterstützten Retro-Spiele. PC-Spiele starten über ihre Bibliothek und laden über das eigene Speichersystem.';
   if(!permitted())return premium.panel('Quick Resume Pro · Vorschau',hint,[home]);
   const form=premium.panel('Quick Resume Pro','Prüfe lokale Spielstände …',[home]);
   const k=bank();
   try{
     await queue;
     const rows=await storage(await Retro.premiumDB(),k);
     if(!form.isConnected||!same(k)||!permitted())return;
     const on=enabled(),pc=recent.map(local).filter(Boolean).slice(0,3);
     const opts=[home,[prefix+(on?'off':'on'),on?'Ausschalten':'Einschalten']];
     if(rows.length)opts.push([prefix+'erase','Fortsetzungen löschen']);
     const entries=rows.map(r=>{
       const a=get(r.id);
       return a&&premiumSaves.supports(a)?btn(prefix+'play:'+r.id,esc(a.name+' · '+date(r.date)),'plain'):
         '<span class="zp-slot">Spiel erneut importieren</span>';
     }).join('');
     const computer=pc.map(a=>btn(prefix+'pc:'+a.id,'Spiel starten · '+esc(a.name),'plain')).join('');
     view=premium.panel('Quick Resume Pro · '+(on?'An':'Aus'),message||hint,opts,
       '<p>'+esc(premiumProfiles.name(premiumSlot))+' · '+rows.length+' / 3 · Interner Spieler mit Speicherfunktion</p>'+
       '<div class="zp-list">'+entries+computer+'</div><p>Beim Beenden wird ein eigener lokaler Stand angelegt. Manuelle Spielstände bleiben erhalten. Bei Stromausfall gibt es keine neue Kopie.</p>');
   }catch{if(form.isConnected)premium.panel('Quick Resume Pro','Speicher nicht lesbar. Deine normalen Spielstände bleiben erhalten.',[home])}
 }
 async function play(id){
   if(!permitted()||premiumFamily.locked())return;
   const a=get(id),k=bank();
   if(!premiumSaves.supports(a))return open('Spiel nicht mehr verfügbar.');
   const form=premium.panel('Quick Resume Pro','Prüfe Spiel und Sicherung …',[['premium:quick','Abbrechen']],'','quick');
   try{
     await queue;
     const row=(await storage(await Retro.premiumDB(),k)).find(r=>r.id===id&&r.system===a.system);
     if(!row)throw Error();
     const state=await Retro.premiumImport(new File([row.file],'resume.zsave'),await Retro.unpack(a),a.system);
     if(!form.isConnected||!permitted()||!same(k))return;
     await startCart(a,{state,form});
   }catch{if(form.isConnected)open('Spiel oder Sicherung nicht lesbar. Dein manueller Stand bleibt erhalten.')}
 }
 function launch(id){
   const a=local(id);
   if(!a||!recent.includes(id))return open('Das Spiel ist nicht mehr verfügbar.');
   if(a.id.startsWith('zlocal:native:'))return window.zockoGames.action('play:'+a.id.slice('zlocal:native:'.length));
   if(a.id.startsWith('zlocal:exe:'))return window.zockoGames.open(a.id);
   return book.start({...a,localId:a.localId||a.id});
 }
 async function action(key){
   const [,cmd,...rest]=key.split(':'),id=rest.join(':');
   if(!cmd||!permitted())return open();
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Bitte das laufende Spiel zuerst beenden oder fortsetzen.');
   if(cmd==='play')return play(id);
   if(cmd==='pc')return launch(id);
   if(cmd==='confirm'&&pending?.isConnected){
     pending=null;
     const k=bank();
     try{
       await queue;
       if(!same(k)||!permitted())return;
       remember(k,await storage(await Retro.premiumDB(),k,()=>[]));
       return open('Fortsetzungen gelöscht. Die normalen Speicherplätze sind unverändert.');
     }catch{return open('Löschen fehlgeschlagen.')}
   }
   if(!view?.isConnected)return;
   if(cmd==='erase'){
     pending=premium.panel('Fortsetzungen löschen?','Entfernt nur die drei Quick-Resume-Plätze dieses Profils in der aktuellen Ablage.',
       [['premium:quick','Abbrechen'],[prefix+'confirm','Löschen']],'','quick');
     return;
   }
   if(['on','off'].includes(cmd)){
     write(preference(premiumSlot),cmd==='on');
     if(enabled()!==(cmd==='on'))return show('Einstellung konnte nicht gespeichert werden.');
     await refresh();
     if(tab===0)render(true);
     return open();
   }
 }
 window.zockoQuick={finish};
 return {action,refresh,latest};
})();
