// Shortcuts only. Moonlight keeps its pairing keys, launches through the
// existing local client and participates in the same one-game session guard.
const premiumRemotePro=(()=>{
 const prefix='premium:remotepro:', home=['premium:home','Zurück'], back=['premium:remotepro','Zurück'];
 const delays=[15,30,60,90], slots=6, key=i=>'player.'+i+'.remotePro';
 const permit=()=>premium.active()&&!window.zockoFamily?.locked();
 const store=i=>read(key(i),[]);
 const macText=value=>(value.match(/.{1,2}/g)||[]).join(':');
 const quality=p=>p.profile==='eco'?'720p · 30 FPS':'Automatisch';
 const title=p=>p.app+' · '+p.host;
 const describe=p=>quality(p)+(p.mac?' · '+p.wait+' s Startzeit':' · Ohne Wecken');
 const opt=(op,label)=>[prefix+op,label];
 const fields=p=>({host:p.host,app:p.app,mac:p.mac,profile:p.profile});
 const configured=p=>p&&typeof p.host==='string'&&p.host.length<=15&&typeof p.app==='string'&&
   p.app.length<=96&&typeof p.mac==='string'&&/^(?:[A-F0-9]{12})?$/.test(p.mac)&&
   delays.includes(p.wait)&&['auto','eco'].includes(p.profile);
 const allSlots=()=>{
   const stored=store(premiumSlot);
   return Array.from({length:slots},(_,i)=>configured(stored?.[i])?stored[i]:null);
 };
 let index, draft, pad, countdown, editorSlot;
 const owner=el=>permit()&&editorSlot===premiumSlot&&el===modal.firstChild&&!modal.hidden;
 const secure=new WeakMap();
 function panel(name,info,actions,body='',parent='remotepro'){
   const el=premium.panel(name,info,actions,body,parent);
   el.classList.add('zrp');
   return el;
 }
 function preview(){
   const data=[0,1,2,3,4].some(i=>Array.isArray(store(i))&&store(i).some(Boolean));
   const options=[home];
   if(data)options.push(opt('clear','Gespeicherte Verknüpfungen löschen'));
   panel('Remote Play Pro · Vorschau',
     'Wähle eines von sechs PC-Spielen pro Profil. GALAXIO kann deinen Gaming-PC im Heimnetz aufwecken und das Spiel nach der eingestellten Wartezeit über Moonlight starten.',
     options,'<p>Du brauchst einen gekoppelten PC mit Sunshine. Für den Weckruf muss die Netzwerkkarte Wake-on-LAN unterstützen. Das normale Remote Play bleibt kostenlos.</p>','home');
 }
 function overview(info='',focus){
   if(!permit())return preview();
   index=-1;draft=null;pad=null;editorSlot=premiumSlot;
   const rows=allSlots(),empty=rows.indexOf(null);
   const options=[home,['room:open:moonlight','PC koppeln']];
   if(empty>=0)options.push(opt('new','Spiel hinzufügen'));
   const body=rows.map((p,i)=>p?btn(prefix+'pick:'+i,
     '<b>'+esc(p.app)+'</b><span>'+esc(p.host+' · '+describe(p))+'</span>','plain'):'').join('');
   panel('Remote Play Pro · '+premiumProfiles.name(premiumSlot),
     info||'Bis zu sechs Spiele pro Profil. Kopple deinen PC einmal über Moonlight und bestätige die PIN in Sunshine auf dem PC.',
     options,(body?'<div class="zp-list zrp-rows">'+body+'</div>':'')+
     '<p>Für Wake-on-LAN den PC per Kabel anschließen und Wecken in der Firmware und am Netzwerkadapter aktivieren. IP und MAC bleiben lokal gespeichert.</p>','home');
   if(focus||!body)premium.focus(prefix+(focus||'new'));
 }
 function details(i,message=''){
   const p=allSlots()[i];
   if(!p)return overview();
   index=i;draft={...p};
   const options=[];
   if(p.mac)options.push(opt('ask-wake','Wecken und spielen'));
   options.push(opt('ask-now','Direkt verbinden'),opt('edit','Bearbeiten'),opt('ask-delete','Entfernen'),back);
   panel(p.app,message||'„Direkt verbinden“ startet Moonlight sofort, wenn dein PC schon eingeschaltet ist.',
     options,'<p>'+esc(p.host+' · '+describe(p))+'</p>');
 }
 function persist(p){
   if(editorSlot!==premiumSlot||index<0||index>=slots)return;
   const entries=allSlots();
   entries[index]=p;
   write(key(premiumSlot),entries);
   if(JSON.stringify(store(premiumSlot))!==JSON.stringify(entries))return show('Lokaler Speicher nicht verfügbar.');
   overview(p?'Verknüpfung gespeichert.':'Verknüpfung entfernt.',p?'pick:'+index:undefined);
 }
 async function create(){
   const next=allSlots().indexOf(null);if(next<0)return;
   const el=panel('PC-Spiel hinzufügen','Lade dein zuletzt gespeichertes Moonlight-Ziel …',[back]);
   let result;
   try{result=await hostAPI('os',{action:'remote-status',client:'moonlight'})}catch{}
   if(!owner(el))return;
   const p=result?.ok?result.profile:null;
   index=next;
   draft={host:typeof p?.host==='string'?p.host.slice(0,15):'',app:typeof p?.app==='string'?p.app.slice(0,96):'',
     profile:p?.profile==='eco'||(!p?.profile&&hub.profile().arch==='arm64')?'eco':'auto',mac:'',wait:30};
   form();
 }
 function form(focus='host',message=''){
   if(!draft)return overview();
   pad=null;
   const field=(k,name,value)=>btn(prefix+k,'<span>'+name+'</span><b>'+esc(value)+'</b>','plain');
   const body=field('host','IPv4 im Heimnetz',draft.host||'Adresse eingeben')+
     field('app','Titel aus Sunshine',draft.app||'Namen eingeben')+
     field('mac','MAC für Wake-on-LAN',macText(draft.mac)||'Optional')+
     field('profile','Übertragung',quality(draft))+(draft.mac?field('wait','Zeit bis zum Start',draft.wait+' Sekunden'):'');
   const parent=allSlots()[index]?'remotepro:pick:'+index:'remotepro';
   panel('Verknüpfung einrichten',message||'Übernimm den exakten Programmnamen aus Sunshine. Speichern startet das Spiel noch nicht.',
     [['premium:'+parent,'Abbrechen'],opt('save','Speichern')],'<div class="zp-list zrp-rows">'+body+'</div>',parent);
   premium.focus(prefix+focus);
 }
 const keyboard={
   host:['IPv4-Adresse','Zum Beispiel 192.168.1.25. Nur die private Adresse deines eigenen PCs.',15],
   mac:['MAC der Netzwerkkarte','Zwölf Zeichen aus 0–9 und A–F. Für einen reinen Direktstart leer lassen.',12],
   app:['Spiel in Sunshine','Gib den angezeigten Programmnamen einschließlich Großschreibung ein.',96]
 };
 function keys(field,upper=false,previous){
   if(!draft)return;
   const [label,hint,max]=keyboard[field];
   const chars=field==='host'?'123456789.0':field==='mac'?'0123456789ABCDEF':
     '1234567890'+(upper?'QWERTZUIOPASDFGHJKLYXCVBNMÄÖÜ':'qwertzuiopasdfghjklyxcvbnmäöü')+"ß.-_,:'’–—!+&()[]®™";
   const options=[opt('accept','Übernehmen'),opt('erase','Löschen'),opt('empty','Leeren')];
   if(field==='app')options.push(opt('shift',upper?'abc':'ABC'),opt('space','Leertaste'));
   options.push(opt('edit','Zurück'));
   const buttons=Array.from(chars,(v,j)=>btn(prefix+'letter:'+j,esc(v),'plain')).join('');
   const el=panel(label,hint,options,'<div class="zrp-entry" aria-live="polite"></div>'+
     '<div class="zp-keys zrp-'+field+'">'+buttons+'</div>','remotepro:edit');
   const entry=el.querySelector('.zrp-entry');
   let value=previous??draft[field];
   const paint=()=>{entry.textContent=(field==='mac'?macText(value):value)||'…'};
   paint();
   pad=(cmd,v)=>{
     if(!owner(el))return;
     if(cmd==='accept'){draft[field]=value.trim();return form(field)}
     if(cmd==='empty')value='';
     if(cmd==='erase')value=value.slice(0,-1);
     if(field==='app'&&cmd==='shift')return keys(field,!upper,value);
     if(cmd==='letter'&&chars[v]&&value.length<max)value+=chars[v];
     if(field==='app'&&cmd==='space'&&value.length<max)value+=' ';
     paint();
   };
 }
 async function save(){
   if(!draft)return;
   const p={...draft};
   if(!p.host||!p.app)return form(!p.host?'host':'app','Adresse und Spielname sind erforderlich.');
   if(!configured(p))return form('mac','Gib zwölf Zeichen für die MAC-Adresse ein oder leere das Feld.');
   const el=panel('Verknüpfung prüfen',title(p),[opt('edit','Abbrechen')],'','remotepro:edit');
   let result;
   try{result=await hostAPI('premium-remote-pro',{action:'check',...fields(p)})}catch{}
   if(!owner(el))return;
   if(result?.ok)return persist(p);
   form('host',result?.error||'Prüfung nicht verfügbar.');
 }
 function ask(op){
   const p=allSlots()[index];
   if(!p||op==='wake'&&!p.mac)return;
   const parent='remotepro:pick:'+index;
   const name=op==='delete'?'Verknüpfung entfernen?':op==='wake'?'PC wecken und spielen?':'Jetzt verbinden?';
   const action=op==='delete'?'Entfernen':op==='wake'?'Wecken und spielen':'Verbinden';
   const message=op==='delete'?'Die Kopplung in Moonlight bleibt erhalten.':op==='wake'?
     'Ein Wecksignal geht an '+macText(p.mac)+' im Heimnetz. Nach '+p.wait+' Sekunden startet Moonlight. Der Start lässt sich bis dahin abbrechen.':
     'Moonlight öffnet das Spiel auf deinem bereits gekoppelten PC.';
   const el=panel(name,title(p)+' · '+message,[['premium:'+parent,'Abbrechen'],opt('confirm',action)],'',parent);
   secure.set(el,()=>op==='delete'?persist(null):connect(p,op==='wake'));
 }
 function stop(){
   if(countdown)clearTimeout(countdown);
   countdown=null;
 }
 function wait(p){
   const el=panel('Wecksignal gesendet',title(p),
     [opt('cancel','Start abbrechen'),opt('now','Jetzt verbinden')],
     '<div class="zrp-clock" role="status"></div><p>Die Uhr zeigt die Wartezeit, keine Rückmeldung vom PC. Abbrechen stoppt den Spielstart. Das Wecksignal wurde bereits gesendet.</p>','remotepro:cancel');
   const end=performance.now()+p.wait*1000;
   secure.set(el,()=>connect(p,false));
   const tick=()=>{
     if(!owner(el))return;
     const seconds=Math.ceil((end-performance.now())/1000);
     if(seconds<=0){
       if(seconds < -3||document.hidden||!document.hasFocus())return details(index,'Start pausiert. Wähle bei Bedarf „Direkt verbinden“.');
       return confirm(el);
     }
     el.querySelector('.zrp-clock').textContent='Start in '+seconds+' s';
     countdown=setTimeout(tick,500);
   };
   tick();
 }
 function confirm(el){
   const next=secure.get(el);
   if(!next||!el.isConnected)return;
   secure.delete(el);stop();return next();
 }
 async function connect(p,wake){
   const el=panel('Verbindung vorbereiten',title(p),[opt('cancel','Abbrechen')],'','remotepro:cancel');
   let phase=el;
   const timeout=setTimeout(()=>{
     if(owner(phase))details(index,'Zeitüberschreitung. Prüfe den Sitzungsstatus, bevor du es erneut versuchst.');
   },10000);
   try{
     if(!await osSessions.refresh(false,true)||!owner(el)){
       if(owner(el))details(index,'Der Spielstatus ist noch nicht verfügbar.');
       return;
     }
     const status=await hostAPI('os',{action:'remote-status',client:'moonlight'});
     if(!owner(el))return;
     if(!status?.ok||status.active||osSessions.playing())return details(index,'Beende zuerst laufende Spiele und Remote-Sitzungen.');
     if(!await osSessions.guard('moonlight')||!owner(el)){
       if(owner(el))details(index,'Bitte prüfe die laufende Sitzung.');
       return;
     }
     if(document.hidden||!document.hasFocus())return details(index,'Start unterbrochen. Versuche es erneut.');
     const pending=panel(wake?'Wecksignal senden':'Moonlight startet',title(p),
       [opt('cancel',wake?'Folgestart abbrechen':'Zurück')],'','remotepro:cancel');
     phase=pending;
     const reply=wake?await hostAPI('premium-remote-pro',{action:'wake',confirm:'yes',...fields(p)}):
       await hostAPI('os',{action:'remote-stream',host:p.host,app:p.app,profile:p.profile});
     if(!owner(pending))return;
     if(!reply?.ok||wake&&!reply.sent)return details(index,reply?.error||'Prüfe PC, Netzwerk und die Moonlight-Kopplung.');
     if(wake)return wait(p);
     logged('moonlight');close();osSessions.refresh();
   }catch{
     if(owner(phase))details(index,'Verbindung nicht verfügbar. Prüfe PC und Heimnetz.');
   }finally{clearTimeout(timeout)}
 }
 function action(keyName){
   const [,op,value]=keyName.split(':');
   if(window.zockoFamily?.locked())return;
   if(op==='confirm'||op==='now')return confirm(modal.firstChild);
   if(!premium.active()){
     if(op==='clear'){
       const el=panel('Alle Verknüpfungen löschen?','Lokale Verknüpfungen aller Profile werden entfernt. Moonlight bleibt gekoppelt.',
         [back,opt('confirm','Alle entfernen')]);
       secure.set(el,()=>{
         for(let i=0;i<=4;i++)write(key(i),[]);
         if([0,1,2,3,4].some(i=>store(i)?.length))show('Nicht alle Verknüpfungen konnten gelöscht werden.');
         preview();
       });
       return;
     }
     return preview();
   }
   if(!op)return overview();
   if(premiumSlot!==editorSlot)return overview();
   if(op==='new')return create();
   if(op==='pick')return details(Number(value));
   if(op==='cancel'){stop();return details(index)}
   if(op==='edit')return form();
   if(op==='save')return save();
   if(['host','app','mac'].includes(op))return keys(op);
   if(op==='wait'){draft.wait=delays[(delays.indexOf(draft.wait)+1)%delays.length];return form('wait')}
   if(op==='profile'){draft.profile=draft.profile==='eco'?'auto':'eco';return form('profile')}
   if(['accept','letter','empty','shift','erase','space'].includes(op))return pad?.(op,Number(value));
   if(['ask-wake','ask-now','ask-delete'].includes(op))return ask(op.slice(4));
 }
 // Only expose a display target. Smart Play never receives a MAC, pairing
 // secret or launch command. Recheck the target before using this shortcut.
 function destinations(){
   return permit()?allSlots().flatMap((p,i)=>p?[{i,host:p.host,app:p.app}]:[]):[];
 }
 function shortcut(target,direct){
   if(!destinations().some(p=>p.i===target.i&&p.host===target.host&&p.app===target.app))return overview();
   editorSlot=premiumSlot;
   details(target.i);
   if(direct)ask('now');
 }
 return {action,destinations,shortcut};
})();
