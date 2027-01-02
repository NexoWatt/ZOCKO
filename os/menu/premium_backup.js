// Device-wide, per-title opt-in. The OS owns all paths, mounts and filenames.
// JSNES snapshots can contain mapped ROM banks. Never send them to a target.
const premiumBackup=(()=>{
 const ids=['local','usb','nas','cloud'],limit=2*1024*1024;
 const names={local:'Dieses Gerät',usb:'USB',nas:'NAS',cloud:'Sync-Ordner'};
 const prefix='premium:vault:',home=['premium:home','Zurück'];
 const allowed=()=>premium.active()&&!window.zockoFamily?.locked();
 const supported=a=>premiumSaves.supports(a)&&(
   (a.id==='demo:lichtspur'&&a.system==='gb')||
   (a.id.startsWith('cart:')&&['gb','gbc','gba','sms','sg1000','gamegear'].includes(a.system))
 );
 const pref=a=>'zocko.backup.v1.'+a.system+'.'+premiumMulti.scope(a.id);
 const title=a=>String(a.name).slice(0,40);
 const date=v=>new Date(v.date).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'medium'});
 const titleKey=a=>'vault:title:'+a.id;
 const ask=new WeakMap();
 let targets=[],target,game,items=[],page=0,pending=0,queue=Promise.resolve(),last='';
 function check(ok){if(!ok)throw Error()}
 function selected(a){
   const value=localStorage.getItem(pref(a));
   return ids.includes(value)?value:'';
 }
 class Offline extends Error{}
 const failure=e=>e instanceof Offline?e.message:'Prüfe Speicher, Verbindung und Spielversion. Der lokale Stand bleibt erhalten.';
 async function api(op,data={}){
   check(allowed());
   const reply=await hostAPI('premium-backup',{action:'backup-'+op,...data});
   if(!reply?.ok)throw new Offline(typeof reply?.error==='string'?reply.error.slice(0,180):'Sicherungsziel nicht erreichbar.');
   return reply;
 }
 const payload=(a,dest)=>({target:dest,id:a.id,system:a.system,...(premiumMulti.owner()?{player:String(premiumMulti.owner())}:{})});
 function encode(text){
   check(typeof text==='string'&&text.length>0&&text.length<=limit);
   const raw=new TextEncoder().encode(text);
   check(raw.length<=limit);
   let data='';
   for(let i=0;i<raw.length;i+=8192)data+=String.fromCharCode(...raw.subarray(i,i+8192));
   return btoa(data);
 }
 function decode(reply,row){
   check(reply.token===row.token&&reply.date===row.date&&reply.size===row.size&&
     typeof reply.file==='string'&&reply.file.length===Math.ceil(row.size/3)*4);
   const data=atob(reply.file);
   check(data.length===row.size&&btoa(data)===reply.file);
   return new File([Uint8Array.from(data,c=>c.charCodeAt(0))],'ZOCKO.zsave');
 }
 async function write(a,dest,text){
   const reply=await api('write',{...payload(a,dest),file:encode(text)});
   return reply.unchanged?'Dieser Stand ist bereits gesichert.':'Stand gesichert.';
 }
 function report(message){
   last=message;
   if(allowed())show(message);
 }
 // Capture the engine synchronously, before it releases memory. Queue at most
 // three transfers, in order, and never retry on a different destination.
 function capture(a,bytes,snapshot){
   try{
     if(!allowed()||!supported(a))return;
     const dest=selected(a),bank=premiumMulti.owner();
     if(!dest)return;
     if(pending>=3)return report('Backup ausgelastet. Dieser Stand wurde nicht zusätzlich gesichert.');
     const state=snapshot();
     const encoded=Retro.premiumFile(bytes,a.system,state).catch(()=>null);
     pending++;
     queue=queue.then(async()=>{
       const text=await encoded;
       if(!allowed()||premiumMulti.owner()!==bank||selected(a)!==dest)return;
       const result=await write(a,dest,text);
       report('Backup · '+names[dest]+' · '+result);
     }).catch(e=>report('Backup nicht bestätigt · '+failure(e))).finally(()=>{pending--});
   }catch{report('Backup nicht möglich. Prüfe den lokalen Speicher.')}
 }
 window.zockoPremiumBackup=capture;

 function panel(name,hint,options,back='home',body=''){
   return premium.panel(name,hint,options,body,back);
 }
 const backTo=key=>['premium:'+key,'Zurück'];
 function wait(back){
   return panel('GALAXIO Backup','Daten werden geprüft …',[backTo(back)],back);
 }
 function failed(owner,e,back){
   if(owner.isConnected&&allowed())panel('Backup nicht verfügbar',failure(e),[backTo(back)],back);
 }
 function confirm(name,text,back,button,fn){
   const form=panel(name,text,[['premium:'+back,'Abbrechen'],[prefix+'confirm',button]],back);
   ask.set(form,{fn,back});
 }
 async function commit(){
   const form=modal.firstChild,step=ask.get(form);
   if(!step||!form.isConnected)return;
   ask.delete(form);
   const owner=wait(step.back);
   try{await step.fn(owner)}catch(e){failed(owner,e,step.back)}
 }
 function preview(message=''){
   panel('GALAXIO Backup · Vorschau',
     'Bis zu fünf Versionen pro Spiel und Ziel. Nach deiner Freigabe sichert GALAXIO beim Speichern und Beenden. Geeignet für Lichtspur und unterstützte interne Module. Kein Zugriff in der Vorschau.',
     [home,[prefix+'remove','Sicherungsstick auswerfen']],'home','<div class="zp-list">'+ids.map(id=>'<span class="zp-slot"><strong>'+names[id]+'</strong></span>').join('')+
     '</div><p>'+esc(message||'USB und NAS benötigen eigenen Speicher. Für die Übertragung aus dem Sync-Ordner brauchst du einen eigenen Dienst.')+'</p>');
 }
 async function removeStick(){
   if(pending)return preview('Warte, bis die laufende Sicherung beendet ist.');
   const form=wait('vault');
   try{
     const r=await hostAPI('premium-backup',{action:'backup-usb-eject'});
     if(form.isConnected)preview(r?.ok?'Kein Sicherungsstick mehr in GALAXIO eingebunden.':r?.error||'Auswerfen fehlgeschlagen.');
   }catch{if(form.isConnected)preview('Auswerfen fehlgeschlagen.')}
 }
 async function overview(message=''){
   const owner=wait('home');
   try{
     const r=await api('targets');
     if(!owner.isConnected||!allowed())return;
     check(Array.isArray(r.targets));
     targets=ids.map(id=>r.targets.find(t=>t.id===id)).filter(Boolean);
     const usb=targets.find(t=>t.id==='usb');
     const actions=[home,['premium:vault','Aktualisieren']];
     if(usb?.managed)actions.push([prefix+'usb-eject','USB auswerfen']);
     else if(usb&&!usb.available)actions.push([prefix+'usb-open','USB einbinden']);
     const cards=targets.map(t=>btn(prefix+'target:'+t.id,esc(names[t.id]+' · '+(t.available?'Bereit':'Nicht bereit')),'plain')).join('');
     const status=message||(pending?'Sicherung läuft …':last);
     panel('GALAXIO Backup','Wähle ein Ziel und dann ein Spiel. Die Sicherung ist je Spiel ausgeschaltet, bis du sie freigibst. Fünf Versionen je Ziel. Ablage · '+premiumMulti.title(),
       actions,'home','<div class="zp-list">'+cards+'</div><p>Spielstände sind unverschlüsselt. Verwende nur vertrauenswürdige Ziele.</p>'+
       (status?'<p role="status">'+esc(status)+'</p>':''));
   }catch(e){failed(owner,e,'home')}
 }
 function usb(eject){
   const device=targets.find(t=>t.id==='usb');
   if(!device||(eject?!device.managed:device.available))return;
   confirm(eject?'USB auswerfen?':'USB für Backups einbinden?',eject?
     'Warte auf die Bestätigung, bevor du den Stick entfernst. Automatische USB-Backups pausieren, solange der Stick fehlt.':
     'Nutze einen separaten FAT32- oder exFAT-Stick mit dem Ordner ZOCKO-BACKUP und ohne andere Daten. GALAXIO bindet ihn beschreibbar ein. Er wird nicht formatiert.',
     'vault',eject?'Jetzt auswerfen':'USB einbinden',async owner=>{
       if(pending)throw new Offline('Warte, bis die laufende Sicherung beendet ist.');
       const r=await api(eject?'usb-eject':'usb-open',eject?{}:{confirm:'yes'});
       if(owner.isConnected&&allowed())await overview(r.active?'USB wurde eingebunden.':'USB wurde ausgeworfen.');
     });
 }
 const pageKey=()=>'vault:page:'+page;
 function titles(n){
   if(!target)return overview();
   const list=all().filter(supported),pages=Math.max(1,Math.ceil(list.length/6));
   page=Math.min(n,pages-1);
   const options=[backTo('vault')];
   if(page)options.push([prefix+'page:'+(page-1),'Vorige']);
   if(page+1<pages)options.push([prefix+'page:'+(page+1),'Weitere']);
   const body=list.slice(page*6,page*6+6).map(a=>btn(prefix+'title:'+a.id,
     esc(title(a)+' · '+a.system.toUpperCase()),'plain')).join('');
   panel(names[target.id]+' · '+(page+1)+' / '+pages,String(target.detail||'')+
     ' Nur Lichtspur sowie interne GB-, GBC-, GBA-, SMS-, Game-Gear- und SG-1000-Module. Keine NES-, Steam- oder Cloud-Spiele.',
     options,'vault','<div class="zp-list">'+body+'</div>');
 }
 function validRow(r){
   return r&&typeof r.token==='string'&&/^[0-9]{13}-[a-f0-9]{64}$/.test(r.token)&&
     Number.isSafeInteger(r.date)&&String(r.date)===r.token.slice(0,13)&&
     Number.isSafeInteger(r.size)&&r.size>0&&r.size<=limit;
 }
 async function history(a,message=''){
   if(!target||!supported(a))return overview();
   const owner=wait(pageKey()),dest=target.id;
   game=a;items=[];
   try{
     let ready=target.available,info=target.detail;
     if(ready){
       try{
         const r=await api('list',payload(a,dest));
         check(Array.isArray(r.items)&&r.items.length<=5&&r.items.every(validRow));
         if(!owner.isConnected||!allowed())return;
         items=r.items;
       }catch(e){ready=false;info=failure(e)}
     }
     if(!owner.isConnected||!allowed())return;
     const active=selected(a),actions=[backTo(pageKey())];
     if(active===dest)actions.push([prefix+'disable','Automatik aus']);
     else if(ready)actions.push([prefix+'enable',active?'Ziel wechseln':'Automatik ein']);
     if(ready)actions.push([prefix+'copy','Gespeicherten Stand sichern']);
     if(message==='Stand wiederhergestellt.')actions.push(['premium:'+titleKey(a).replace('vault:','saves:'),'Spielstandverlauf']);
     const rows=items.map((v,i)=>btn(prefix+'version:'+i,esc(date(v)+' · '+Math.ceil(v.size/1024)+' KiB'),'plain')).join('');
     const status='Automatik · '+(active?names[active]:'Aus')+' · '+(ready?items.length+' von 5 Versionen':String(info||'Ziel nicht erreichbar.'));
     panel(title(a)+' · '+names[dest],status,actions,pageKey(),
       (rows?'<div class="zp-list">'+rows+'</div>':'')+
       (message?'<p role="status">'+esc(message)+(message==='Stand wiederhergestellt.'?' Öffne das Spiel und wähle Pause → Laden.':'')+'</p>':''));
   }catch(e){failed(owner,e,pageKey())}
 }
 function toggle(on){
   const a=game,dest=target.id,before=selected(a);
   if(on?!target.available||before===dest:before!==dest)return;
   const note=on?'Beim Speichern und regulären Beenden schreibt GALAXIO den Stand unverschlüsselt nach „'+names[dest]+'“. '+
     'Nach fünf Versionen ersetzt eine neue die älteste. Kein Ausweichziel. Im gesperrten Kinderprofil ist die Sicherung aus.'+
     (before?' Das ersetzt die Automatik für „'+names[before]+'“.':'')+
     (dest==='cloud'?' Dein eigener Dienst kann die Dateien übertragen.':''):
     'Bisherige Sicherungen auf „'+names[dest]+'“ bleiben erhalten. Laufende Kopien können noch fertig werden.';
   confirm(on?'Automatisch sichern?':'Automatik ausschalten?',title(a)+' · '+note,titleKey(a),on?'Einschalten':'Ausschalten',async owner=>{
     check(selected(a)===before);
     if(on)localStorage.setItem(pref(a),dest);else localStorage.removeItem(pref(a));
     check(selected(a)===(on?dest:''));
     if(owner.isConnected)await history(a,on?'Automatik aktiviert.':'Automatik ausgeschaltet.');
   });
 }
 function manual(){
   const a=game,dest=target.id;
   if(!target.available)return;
   confirm('Jetzt eine Kopie sichern?',title(a)+' · Kopiert den zuletzt im Spiel gespeicherten Stand unverschlüsselt nach „'+names[dest]+'“. Bei fünf Versionen entfällt die älteste. Die Automatik bleibt unverändert.',
     titleKey(a),'Kopie sichern',async owner=>{
       if(pending)throw new Offline('Warte, bis die laufende Sicherung beendet ist.');
       if(osSessions.playing())throw new Offline('Beende zuerst alle laufenden und pausierten Spiele.');
       const {current}=await premiumSaves.prepareBackup(a,owner);
       if(current===undefined)throw new Offline('Es gibt noch keinen Spielstand. Wähle im Spiel Pause → Speichern.');
       const text=await Retro.premiumFile(await Retro.unpack(a),a.system,current);
       if(!owner.isConnected||!allowed())return;
       const result=await write(a,dest,text);
       if(owner.isConnected&&allowed())await history(a,result);
     });
 }
 async function recover(row){
   if(!row)return;
   const a=game,dest=target.id,back=titleKey(a),owner=wait(back);
   try{
     if(osSessions.playing())throw new Offline('Beende zuerst alle laufenden und pausierten Spiele.');
     const before=await premiumSaves.prepareBackup(a,owner);
     const r=await api('read',{...payload(a,dest),token:row.token});
     const state=await Retro.premiumImport(decode(r,row),await Retro.unpack(a),a.system);
     if(!owner.isConnected||!allowed())return;
     const warning=before.current===undefined?'Aktuell ist kein Spielstand vorhanden.':
       'Der aktuelle Stand wird für „Rückgängig“ gesichert.'+(before.hasUndo?' Dabei wird die ältere Rückgängig-Kopie ersetzt.':'');
     confirm('Spielstand wiederherstellen?',title(a)+' · '+names[dest]+' · '+date(row)+' · '+warning+' Die fünf Zusatzplätze bleiben erhalten.',
       back,'Jetzt wiederherstellen',async form=>{
         await before.restore(state,form);
         if(form.isConnected&&allowed())await history(a,'Stand wiederhergestellt.');
       });
   }catch(e){failed(owner,e,back)}
 }
 function action(key){
   if(window.zockoFamily?.locked())return;
   if(!premium.active()&&key==='vault:remove')return panel('Sicherungsstick auswerfen?',
     'Nur für einen zuvor in GALAXIO Backup eingebundenen Stick. Warte vor dem Entfernen auf die Bestätigung.',
     [['premium:vault','Abbrechen'],[prefix+'remove-now','Auswerfen']],'vault');
   if(!premium.active()&&key==='vault:remove-now'&&modal.querySelector('[data-action="premium:vault:remove-now"]'))return removeStick();
   if(!premium.active())return preview();
   if(!allowed())return;
   const [,op,value]=key.split(':');
   try{
     if(key==='vault')return overview();
     if(key==='vault:confirm')return commit();
     if(key==='vault:usb-open'||key==='vault:usb-eject')return usb(op==='usb-eject');
     if(op==='target'){
       target=targets.find(t=>t.id===value);
       return titles(0);
     }
     if(!target)return;
     if(op==='page'&&/^\d{1,6}$/.test(value))return titles(Number(value));
     if(op==='title')return history(get(key.slice(12)));
     if(!game)return;
     if(op==='version'&&/^[0-4]$/.test(value))return recover(items[Number(value)]);
     if(op==='enable'||op==='disable')return toggle(op==='enable');
     if(op==='copy')return manual();
   }catch{panel('Backup nicht verfügbar','Prüfe den lokalen Speicher.',[home])}
 }
 return {action};
})();
