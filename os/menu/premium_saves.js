// Five local checkpoints for the built-in player. The free current save and
// [id, 'previous'] keep their original keys. No ROM bytes are copied.
const premiumSaves=(()=>{
 const tag='zocko-slots-v1',slots=[1,2,3,4,5],home=['premium:home','Zurück'];
 const canUse=()=>premium.active()&&!Retro.active&&!window.jetInput&&!osSessions.playing();
 const prefix='premium:saves:',label=a=>String(a.name).slice(0,40);
 const supports=a=>!!a&&!a.port&&typeof a.id==='string'&&(
   (/^demo:[a-z0-9_-]{1,48}$/.test(a.id)&&['nes','gb'].includes(a.system))||
   (/^cart:[a-f0-9]{64}$/.test(a.id)&&['nes','gb','gbc','gba','sms','sg1000','gamegear'].includes(a.system))
 );
 const identity=a=>window.zockoSaveOwner?.(a.id)||a.id;
 const key=(a,n)=>n==='current'?identity(a):[identity(a),tag,a.system,n];
 const time=v=>Number.isSafeInteger(v?.date)&&v.date>0&&v.date<8640000000000000?
   new Date(v.date).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short'}):'Nicht lesbar';
 const titleKey=a=>'saves:title:'+a.id;
 const pageKey=()=>'saves:page:'+page;
 let page=0,view,confirmation;

 function check(ok){if(!ok)throw Error('Spielstand nicht verfügbar')}
 function validState(a,s){
   if(!s||typeof s!=='object')return false;
   if(a.system==='nes')return !!(s.cpu?.mem&&s.ppu?.vramMem&&s.papu?.sampleRate===48000);
   if(a.system==='gb')return s.version===1&&Array.isArray(s.arrays)&&s.arrays.length===4&&Array.isArray(s.parts);
   return typeof s.format==='string'&&s.format.startsWith(a.system+'-')&&typeof s.data==='string'&&s.data.length>0;
 }
 // Detect accidental corruption and wrong-game copies before touching a save.
 async function checksum(a,date,state){
   check(validState(a,state)&&Number.isSafeInteger(date)&&date>0&&date<8640000000000000);
   const text=JSON.stringify([tag,identity(a),a.system,date,state]);
   check(text.length<=3*1024*1024);
   const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
   return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
 }
 async function wrap(a,state){
   const date=Date.now();
   return {date,state,checksum:await checksum(a,date,state)};
 }
 async function verify(a,v){
   if(v!==undefined)check(v&&v.checksum===await checksum(a,v.date,v.state));
 }
 // Never await a hash inside an IndexedDB transaction. Instead compare the
 // confirmed values inside the write lock before committing both writes.
 async function access(a,keys,owner,expected,updates,allowed=canUse){
   const database=await Retro.premiumDB();
   check(owner.isConnected&&allowed());
   return new Promise((resolve,reject)=>{
     const tx=database.transaction(['states'],updates?'readwrite':'readonly');
     const store=tx.objectStore('states'),rows={};
     tx.onabort=()=>reject(tx.error);
     tx.oncomplete=()=>resolve(rows);
     let remaining=keys.length;
     for(const n of keys){
       const req=store.get(key(a,n));
       req.onsuccess=()=>{
         rows[n]=req.result;
         if(--remaining||!updates)return;
         try{
           check(owner.isConnected&&allowed());
           for(const k of keys)check(JSON.stringify(rows[k])===JSON.stringify(expected[k]));
           for(const [k,v] of updates)store.put(v,key(a,k));
         }catch{tx.abort()}
       };
     }
   });
 }
 // Take the before-image before asking the player. A later load of a verified
 // .zsave must never overwrite a save that changed during the confirmation.
 async function prepareBackup(a,owner){
   check(supports(a)&&a.system!=='nes');
   const allowed=()=>canUse()&&!window.zockoFamily?.locked();
   const keys=['current','undo'],rows=await access(a,keys,owner,null,null,allowed);
   return {current:rows.current,hasUndo:rows.undo!==undefined,async restore(state,form){
     check(validState(a,state)&&allowed());
     const updates=[['current',state]];
     if(rows.current!==undefined){
       await verify(a,rows.undo);
       updates.unshift(['undo',await wrap(a,rows.current)]);
     }
     await access(a,keys,form,rows,updates,allowed);
   }};
 }
 function panel(title,summary,choices,back='home',html=''){
   confirmation=null;
   dialog(title,summary,choices,html);
   const form=modal.firstChild;
   form.classList.add('zp');
   form.dataset.zpBack=back;
   return form;
 }
 function preview(){
   const samples=['Kurz vor dem Ziel','Zweiter Versuch','Freier Platz'];
   panel('Spielstandverlauf · Vorschau',
     'Fünf zusätzliche Plätze pro unterstütztem Spiel im eingebauten GALAXIO-Player. Sichere deinen Fortschritt vor einer schwierigen Stelle. Diese Beispiele speichern nichts.',
     [home],'home','<div class="zp-grid">'+samples.map((s,i)=>'<span class="zp-slot"><b>'+(i+1)+'</b><strong>'+s+'</strong></span>').join('')+'</div>');
 }
 function list(n){
   view=null;
   const titles=all().filter(supports),pages=Math.max(1,Math.ceil(titles.length/6));
   page=Math.min(n,pages-1);
   const actions=[home];
   if(page)actions.push([prefix+'page:'+(page-1),'Vorige']);
   if(page+1<pages)actions.push([prefix+'page:'+(page+1),'Weitere']);
   const items=titles.slice(page*6,page*6+6).map(a=>
     btn(prefix+'title:'+a.id,esc(label(a))+' · '+esc(a.system.toUpperCase()),'plain')).join('');
   panel('Spielstandverlauf · '+(page+1)+' / '+pages,
     'Im GALAXIO-Player über Pause → Speichern sichern und das Spiel beenden. Fünf Plätze je Spiel. Ablage · '+(typeof premiumMulti==='undefined'?'Gemeinsam':premiumMulti.title()),
     actions,'home','<div class="zp-list">'+items+'</div>');
 }
 async function open(a,message=''){
   check(supports(a));
   view=null;
   const form=panel('Spielstandverlauf','Lese lokale Spielstände …',[[prefix+'page:'+page,'Zurück']],pageKey());
   try{
     const rows=await access(a,['current','undo','backup',...slots],form);
     if(!form.isConnected)return;
     check(canUse());
     const controls=slots.map(n=>{
       const detail=rows[n]===undefined?'Freier Platz':time(rows[n]);
       return btn(prefix+'slot:'+n,'<b>'+n+'</b><strong>'+esc(detail)+'</strong>','zp-slot');
     }).join('');
     const choices=[[prefix+'page:'+page,'Zurück']];
     if(rows.undo!==undefined)choices.push([prefix+'undo','Wiederherstellung rückgängig']);
     if(rows.backup!==undefined)choices.push([prefix+'backup','Zuletzt ersetzten Stand laden']);
     const hint=rows.current===undefined?'Noch kein GALAXIO-Spielstand. Im Pausemenü zuerst „Speichern“ wählen.':
       'Wähle einen Platz zum Sichern oder Wiederherstellen. „Vorheriger“ im Spiel bleibt erhalten.';
     view={a,rows};
     panel(label(a),message||hint,choices,pageKey(),'<div class="zp-grid">'+controls+'</div>');
   }catch{
     if(form.isConnected)panel('Spielstandverlauf','Lokaler Speicher nicht verfügbar.',[home]);
   }
 }
 function slot(n){
   const {a,rows}=view;
   view.n=n;
   const options=[['premium:'+titleKey(a),'Zurück']];
   if(rows.current!==undefined)options.push([prefix+'save',rows[n]===undefined?'Hier sichern':'Platz ersetzen']);
   if(rows[n]!==undefined)options.push([prefix+'load','Wiederherstellen']);
   const detail=rows[n]===undefined?'Dieser Platz ist frei.':'Gesichert am '+time(rows[n])+'.';
   panel('Platz '+n+' · '+label(a),detail+(rows.current===undefined?' Es gibt keinen aktuellen Stand.':''),options,titleKey(a));
 }
 function ask(op){
   const {a,n,rows}=view;
   const source=op==='undo'||op==='backup'?op:n;
   const save=op==='save';
   if(save?(!slots.includes(n)||rows.current===undefined):rows[source]===undefined)return;
   const text=save?
     (rows[n]===undefined?'Kopiert deinen gespeicherten Stand auf Platz '+n+'.':
       'Der Stand auf Platz '+n+' vom '+time(rows[n])+' wird ersetzt und als zuletzt ersetzter Stand aufbewahrt.'+
       (rows.backup!==undefined?' Die ältere Kopie vom '+time(rows.backup)+' entfällt.':'')):
     (source==='undo'?'Hol die Sicherung vom '+time(rows.undo)+' zurück.':
       source==='backup'?'Lade den zuletzt ersetzten Stand vom '+time(rows.backup)+'.':'Übernimm Platz '+n+' vom '+time(rows[n])+'.')+
     (rows.current!==undefined?' GALAXIO sichert den jetzigen Stand zum Rückgängigmachen.'+
       (rows.undo!==undefined?' Die bisherige Rückgängig-Kopie wird ersetzt.':''):'')+
     ' Anschließend im Spiel „Laden“ wählen.';
   const back=typeof source==='string'?titleKey(a):'saves:slot:'+n;
   const form=panel(save?'Spielstand sichern?':'Spielstand wiederherstellen?',label(a)+' · '+text,
     [['premium:'+back,'Abbrechen'],[prefix+'confirm',save?'Jetzt sichern':'Jetzt wiederherstellen']],back);
   confirmation={form,op,source};
 }
 async function commit(){
   if(!confirmation?.form.isConnected||!canUse())return;
   const {source,op}=confirmation,{a,rows}=view;
   const form=panel('Spielstandverlauf','Prüfe die Spielstände …',[['premium:'+titleKey(a),'Abbrechen']],titleKey(a));
   const save=op==='save';
   try{
     await verify(a,rows[source]);
     const keys=['current',source],updates=[];
     if(save){
       if(rows[source]!==undefined){
         keys.push('backup');await verify(a,rows.backup);
         updates.push(['backup',rows[source]]);
       }
       updates.push([source,await wrap(a,rows.current)]);
     }else{
       if(rows.current!==undefined){
         if(source!=='undo'){keys.push('undo');await verify(a,rows.undo)}
         updates.push(['undo',await wrap(a,rows.current)]);
       }
       updates.push(['current',rows[source].state]);
     }
     await access(a,keys,form,rows,updates);
     if(form.isConnected)await open(a,save?'Platz '+source+' ist gesichert.':'Stand wiederhergestellt. Starte das Spiel und wähle Pause → Laden.');
   }catch{
     if(form.isConnected)panel('Keine Änderung','Prüfe den freien Speicher. Der Stand kann beschädigt sein oder sich seit der Auswahl geändert haben.',
       [['premium:'+titleKey(a),'Neu laden'],home],titleKey(a));
   }
 }
 function action(value){
   if(!premium.active())return preview();
   if(!canUse())return panel('Spielstandverlauf','Beende zuerst alle laufenden und pausierten Spiele. Warte gegebenenfalls, bis GALAXIO die Sitzung geprüft hat.',[home,['premium:saves','Erneut prüfen']]);
   if(value==='saves')return list(0);
   if(/^saves:page:\d{1,6}$/.test(value))return list(Number(value.slice(11)));
   if(value.startsWith('saves:title:')){
     const a=get(value.slice(12));
     if(supports(a))return open(a);
     return list(0);
   }
   if(!view)return;
   if(/^saves:slot:[1-5]$/.test(value))return slot(Number(value.slice(-1)));
   const key=value.slice(6);
   if(['save','load','undo','backup'].includes(key))return ask(key);
   if(key==='confirm')return commit();
 }
 return {action,supports,prepareBackup};
})();
