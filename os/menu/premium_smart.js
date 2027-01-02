// OS-only shortcuts. Never pass a browser URL, login, executable path or
// launcher command between devices. The original clients handle each start.
const premiumSmart=(()=>{
 const home=['premium:home','Zurück'];
 const names={smart:'Smart Play',anywhere:'Play Anywhere',night:'Nachtmodus',doctor:'Game Doctor'};
 const hints={
   smart:'Vergleiche installierte Spiele, deinen Gaming-PC und Spielseiten bei Xbox oder Luna. Verknüpfe die passenden Ausgaben selbst.',
   anywhere:'Wechsle im Heimnetz zwischen zwei mit demselben Sunshine-PC gekoppelten Moonlight-Geräten.',
   night:'Senke die Lautstärke und wähle für ein unterstütztes PC-Spiel ein sparsameres Grafikziel. Beides kannst du wieder zurückstellen.',
   doctor:'Erfasse die letzten 30 Sekunden der Systemwerte. Aktuelle Cloud-Hinweise erscheinen separat. Die Auswertung bleibt auf dieser Konsole.'
 };
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 const os=data=>hostAPI('os',data).catch(()=>null);
 const back=id=>['premium:'+id,'Zurück'];
 const owners=new WeakMap();
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 function menu(id,title,info,buttons,rows=[],parent='home',more=''){
   const callbacks=new Map(),slot=premiumSlot;
   const control=([cmd,label,fn])=>{
     if(!fn)return [cmd,label];
     callbacks.set(cmd,fn);
     return ['premium:'+id+':'+cmd,label];
   };
   const body=rows.length?'<div class="zp-list zrp-rows">'+rows.map(([cmd,label,note,fn])=>
     btn(control([cmd,label,fn])[0],'<b>'+esc(label)+'</b><span>'+esc(note)+'</span>','plain')).join('')+'</div>':'';
   const form=premium.panel(title,info,buttons.map(control),body+more,parent);
   owners.set(form,{slot,id,callbacks});
   return (undo=false)=>form.isConnected&&!modal.hidden&&slot===premiumSlot&&!premiumFamily.locked()&&(undo||premium.active());
 }
 function list(id,title,info,items,buttons,page=0,parent='home'){
   const pages=Math.max(1,Math.ceil(items.length/8));
   const subtitle=pages>1?info+' Seite '+(page+1)+' von '+pages+'.':info;
   const go=n=>()=>list(id,title,info,items,buttons,n,parent);
   const options=buttons.slice();
   if(page)options.push(['prev','Vorige',go(page-1)]);
   if(page<pages-1)options.push(['next','Weitere',go(page+1)]);
   menu(id,title,subtitle,options,items.slice(page*8,page*8+8),parent);
 }

 // Prefer an installed copy when no compatibility warning is available.
 // A store listing, cloud page or saved PC target is never proof of ownership.
 const localKey=/^(?:steam:[1-9]\d{0,9}|zlocal:(?:exe:[a-f0-9]{32}|native:[a-z0-9_-]{1,48}))$/;
 function installed(){
   const games=new Map();
   for(const a of all()){
     const key=a.localId||a.id;
     if(localKey.test(key)&&(a.localId||a.available!==false))games.set(key,{key,name:a.name,source:a});
   }
   return [...games.values()].sort((a,b)=>a.name.localeCompare(b.name,'de'));
 }
 const linksKey=()=> 'player.'+premiumSlot+'.smartLinks';
 function links(){
   const data=read(linksKey(),[]);
   return Array.isArray(data)?data.filter(v=>v&&typeof v.id==='string'&&
     (localKey.test(v.id)||/^remote:[0-5]$/.test(v.id))).slice(0,128):[];
 }
 function cloudTitles(snapshot){
   const history=(Array.isArray(snapshot?.played)?snapshot.played:[]).filter(a=>a&&
     ['luna','xbox'].includes(a.provider)&&/^[a-f0-9]{24}$/.test(a.id)&&typeof a.name==='string')
     .map(a=>({provider:a.provider,id:'recent-'+a.id,name:a.name.slice(0,120)}));
   return [...history,...xboxPicks,...lunaPicks];
 }
 const brand=p=>p.provider==='xbox'?'Xbox Cloud':'Amazon Luna';
 function cloudPage(p){
   menu('smart',p.name,'Spielseite bei '+brand(p)+'. Prüfe dort das angemeldete Konto, den Zugang und den Spielstand.',
     [back('smart'),['open','Zum Anbieter',()=>{
       if(!navigator.onLine)return show('Keine Internetverbindung erkannt.');
       close();return osStreams.open(p.id);
     }]],[],'smart');
 }
 async function smart(){
   const ready=menu('smart',names.smart,'Bibliothek prüfen …',[home]);
   const snapshot=await os({action:'stream-library'});
   if(!ready())return;
   const clouds=cloudTitles(snapshot),pcs=premiumRemotePro.destinations(),games=installed();
   const cloudList=onPick=>list('smart','Cloud-Spielseiten','Zuletzt gespielt und ausgewählte Titel. Verfügbarkeit und Spielstände hängen vom Anbieter ab.',
     clouds.map((p,i)=>['cloud-'+i,p.name,brand(p),()=>onPick(p)]),[back('smart')],0,'smart');
   const options=[home,['premium:anywhere','Gaming-PC'],['cloud','Cloud-Spiele',()=>cloudList(cloudPage)],['games:home','Lokal spielen']];
   const known=links();
   // A handheld can have a Sunshine and cloud edition without any local
   // installation. Keep these actionable even if the PC games list is empty.
   for(const p of pcs)games.push({key:'remote:'+p.i,name:p.app,remote:p});
   list('smart',names.smart,games.length?'Wähle ein lokales Spiel oder ein gespeichertes PC-Ziel. Ordne weitere Startwege selbst zu.':
     'Noch kein PC-Spiel hinterlegt. Richte deinen Gaming-PC ein oder wähle eine Cloud-Spielseite.',
     games.map((game,i)=>{
       const n=known.find(v=>v.id===game.key&&(!game.remote||v.app===game.name));
       const label=game.remote?'Gaming-PC · '+game.remote.host:game.key.startsWith('steam:')?'Steam':game.source.kind;
       return ['game-'+i,game.name,label+(n?' · Verknüpft':''),
         ()=>routes(game,pcs,clouds,cloudList)];
     }),options);
 }
 function local(game){
   const a=installed().find(g=>g.key===game.key)?.source;
   if(!a)return smart();
   if(game.key.startsWith('steam:'))return book.start({...a,localId:game.key});
   if(game.key.startsWith('zlocal:native:'))return window.zockoGames.action('play:'+game.key.split(':')[2]);
   return window.zockoGames.open(game.key);
 }
 function routes(game,pcs,clouds,cloudList){
   const entry=links().find(v=>v.id===game.key&&(!game.remote||v.app===game.name));
   const pc=game.remote||pcs.find(v=>v.i===entry?.slot&&v.app===entry.app);
   const cloud=clouds.find(v=>v.id===entry?.cloud);
   const warning=game.source&&window.zockoCompatibility?.(game.source,hub.profile())?.warning;
   const recommendation=pc&&(warning||game.remote)?'pc':warning&&cloud&&navigator.onLine?'service':'local';
   const reason=game.remote?'Der eigene PC kann ohne Cloud-Dienst übertragen. Prüfe Kopplung und Erreichbarkeit im Heimnetz.':
     warning?'Steam-Hinweis · '+warning+'. Andere Startwege sind möglich, wenn du dort Zugriff hast.':
     'Lokal installiert. So sparst du die Videoübertragung. Eine Installation garantiert keine flüssige Wiedergabe.';
   const stale=entry&&((entry.app&&!pc)||(entry.cloud&&!cloud));
   const launch=game.remote?[]:[['local','Lokal starten',game.name,()=>local(game)]];
   if(pc)launch.push(['pc','Gaming-PC · '+pc.host,pc.app,()=>premiumRemotePro.shortcut(pc,false)]);
   if(cloud)launch.push(['service',brand(cloud),cloud.name,()=>cloudPage(cloud)]);
   launch.sort((a,b)=>Number(b[0]===recommendation)-Number(a[0]===recommendation));
   launch[0][1]='Empfehlung · '+launch[0][1];
   const draw=()=>routes(game,premiumRemotePro.destinations(),clouds,cloudList);
   function save(update){
     const rows=links().filter(v=>v.id!==game.key);
     if(update){
       if(rows.length>=128)return show('Bis zu 128 Spiele. Löse zuerst eine Zuordnung.');
       rows.push({...entry,id:game.key,...(game.remote?{app:game.name}:{}),...update});
     }
     write(linksKey(),rows);
     if(!same(links(),rows))return show('Die Zuordnung konnte nicht gespeichert werden.');
     draw();
   }
   const buttons=[back('smart')];
   if(!game.remote)buttons.push(['link-pc','PC zuordnen',()=>{
     const choose=pcs.map(p=>['target-'+p.i,p.app,p.host,()=>save({slot:p.i,app:p.app})]);
     menu('smart','Verknüpfen · '+game.name,choose.length?'Wähle das passende Sunshine-Ziel.':'Richte zuerst ein Ziel ein.',
       [back('smart'),['premium:remotepro','Remote Play Pro']],choose,'smart');
   }]);
   buttons.push(['link-cloud','Cloud zuordnen',()=>cloudList(p=>save({cloud:p.id}))]);
   if(entry)buttons.push(['unlink','Zuordnung lösen',()=>save(null)]);
   menu('smart',game.name,reason+(stale?' Ziel geändert oder entfernt. Bitte neu zuordnen.':''),buttons,launch,'smart',
     '<p>Verknüpfungen gelten für dein lokales Profil. Die Spielstände der Ausgaben können verschieden sein.</p>');
 }

 // The client is already launched with --no-quit-after. Switching devices
 // requires both clients to be paired and the application to remain running.
 async function anywhere(){
   const ready=menu('anywhere',names.anywhere,'Laufende Sitzung prüfen …',[home]);
   const status=await os({action:'sessions'});
   if(!ready())return;
   if(!status?.ok||!Array.isArray(status.sessions))return menu('anywhere',names.anywhere,
     'Spielstatus nicht verfügbar.',[home,['premium:anywhere','Neu prüfen']]);
   const pending=status.sessions.find(s=>['local','remote','stream'].includes(s?.kind));
   if(pending){
     const canLeave=pending.kind==='remote'&&pending.game==='moonlight'&&/^[a-f0-9]{32}$/.test(pending.id);
     const options=[home,['session:show','Aktive Sitzung']];
     if(canLeave)options.push(['leave','Gerätewechsel vorbereiten',async()=>{
       // A stale device-switch screen may not dismiss a different session.
       const current=menu('anywhere',names.anywhere,'Verbindung prüfen …',[home]);
       const ok=await osSessions.refresh(false,true);
       if(!current())return;
       if(!ok)return anywhere();
       return osSessions.action('ask:'+pending.id);
     }]);
     return menu('anywhere',names.anywhere,canLeave?
       'Speichere zuerst im Spiel. Trenne dann den Stream und lasse das Spiel am PC laufen. Wähle auf dem zweiten Gerät dasselbe Sunshine-Ziel.':
       'Eine andere Sitzung ist bereits offen. Eine direkte Übergabe von lokalen Spielen oder Cloud-Sitzungen ist hier nicht verfügbar.',
       options,[],'home',canLeave?'<p>Nach deiner Bestätigung endet die Verbindung dieses Geräts. Ob der Host die Partie fortsetzt, hängt von seiner Konfiguration ab.</p>':'');
   }
   const targets=premiumRemotePro.destinations();
   const rows=targets.map(p=>['connect-'+p.i,p.app,p.host+' · Verbinden',()=>premiumRemotePro.shortcut(p,true)]);
   menu('anywhere',names.anywhere,'Am ersten Gerät nur den Stream trennen. Wähle hier dieselbe Adresse und dasselbe Programm auf dem laufenden PC.',
     [home,['room:open:moonlight','PC koppeln'],['premium:remotepro','Ziele verwalten']],rows,'home',
     '<p>Die Geräte müssen mit demselben Sunshine-PC gekoppelt sein. Moonlight kann das Programm neu starten, falls die Sitzung beendet wurde. Zugangsdaten und Speicherstände bleiben auf dem PC.</p>');
 }
 // Night choices apply to this device, like the underlying OS controls.
 // Persist the previous values *before* changing anything. When restoring,
 // never overwrite a later setting or a different audio output.
 const nightKey=part=>'premiumNight.'+part;
 const resolutions=['off','1080p','1440p','2160p','native'];
 const rates=[30,60,90,120,144,165,180,240,360];
 const validMode=v=>v&&resolutions.includes(v.resolution)&&rates.includes(v.fps);
 const validSound=v=>v&&/^[a-f0-9]{24}$/.test(v.selected)&&Number.isInteger(v.volume)&&v.volume>=0&&v.volume<=100;
 const graphics=v=>({resolution:v.resolution,fps:v.fps});
 const sound=v=>({selected:v.selected,volume:v.volume});
 const cap={resolution:'1080p',fps:30};
 function saved(part){
   const value=read(nightKey(part),null);
   return (part==='sound'?validSound(value)&&value.volume>20:
     value&&validMode(value)&&localKey.test(value.id))?value:null;
 }
 function mark(part,value){
   write(nightKey(part),value);
   return same(saved(part),value);
 }
 let applying=false;
 function night(note=''){
   const audio=saved('sound'),game=saved('game');
   const options=[home], rows=[];
   if(allowed()||audio)rows.push(['sound',audio?'Ton zurückstellen':'Ton leiser stellen',
     audio?'Vorher · '+audio.volume+' %':'Bis zu 20 % · keine Änderung bei leiserem Ton',()=>inspect('sound')]);
   if(allowed()){
     rows.push(['game',game?'Grafik zurückstellen':'Sparsamer starten',game?
       installed().find(g=>g.key===game.id)?.name||'Letztes Spiel':'Full HD · 30 FPS als Ziel',()=>{
         if(game)return inspect('game',game.id);
         const games=installed();
         list('night','Spiel wählen',games.length?'Prüfe das Grafikziel eines lokal installierten Spiels.':'Kein passendes PC-Spiel installiert.',
           games.map((g,i)=>['game-'+i,g.name,g.source.kind,()=>inspect('game',g.key)]),[back('night')],0,'night');
       }]);
   }
   if(audio||game)options.push(['forget','Rückstellung verwerfen',()=>menu('night','Rückstellung verwerfen?',
     'Die vorherigen Werte für Ton und Grafik werden vergessen. Die aktuellen Einstellungen bleiben erhalten.',
     [back('night'),['erase','Verwerfen',()=>{
       if(!mark('sound',null)||!mark('game',null))return night('Lokalen Speicher prüfen.');
       night();
     }]],[],'night')]);
   menu('night',names.night+(allowed()?'':' · Vorschau'),note||hints.night,options,rows,'home',
     '<p>Beide Änderungen gelten auf diesem Gerät für alle Profile, bis du sie hier zurückstellst. Das Grafikziel gilt ab dem nächsten Start für ein Spiel. Die tatsächliche Leistung hängt von Spiel und Treiber ab.</p>');
 }
 async function inspect(part,id){
   if(applying)return;
   const audio=part==='sound',old=saved(part);
   if(!allowed()&&!(audio&&old))return;
   const request=()=>os(audio?{action:'audio-status'}:{action:'graphics-pro-status',id});
   const ready=menu('night',names.night,'Einstellungen prüfen …',[back('night')],[],'night');
   const previous=await request();
   if(!ready(audio&&!!old))return;
   const valid=v=>v?.ok&&(audio?validSound(v):v.supported&&v.fpsSupported&&validMode(v)&&v.rates?.includes(30));
   const snapshot=audio?sound:graphics;
   if(!valid(previous))return night(previous?.error||(audio?'Kein Tonausgang erkannt.':'Dieses Spiel unterstützt das FPS-Ziel hier nicht.'));
   const prior=snapshot(previous);
   if(old&&!(audio?old.selected===prior.selected&&prior.volume===20:old.id===id&&same(cap,prior)))
     return night('Ausgabe oder Einstellung hat sich geändert. Prüfe das Gerät oder verwirf die Rückstellung.');
   if(!old&&(audio?prior.volume<=20:same(prior,cap)))return night('Diese Einstellung ist bereits aktiv oder sparsamer.');
   const next=old?snapshot(old):audio?{...prior,volume:20}:cap;
   const change=audio?'Lautstärke von '+prior.volume+' auf '+next.volume+' %. Stummschaltung bleibt erhalten.':
      (installed().find(g=>g.key===id)?.name||'PC-Spiel')+' · '+(next.resolution==='off'?'Bisheriges Standardprofil':
      next.resolution+' · Ziel '+next.fps+' FPS')+(previous.backend==='wine'?' · Benötigt kompatibles DXVK.':'');
   const go=async()=>{
     if(applying)return;
     const check=menu('night',names.night,'Prüfe aktuelle Werte …',[back('night')],[],'night');
     const now=await request();
     if(!check(audio&&!!old))return;
     if(!same(saved(part),old)||!valid(now)||!same(snapshot(now),prior))return night('Einstellung hat sich geändert. Prüfe sie erneut.');
     if(!old&&!mark(part,audio?prior:{id,...prior}))return night('Vorheriger Wert konnte nicht gespeichert werden.');
     applying=true;
     const result=await os(audio?{action:'audio-volume',volume:next.volume}:{action:'graphics-pro-set',id,...next});
     applying=false;
     let note='Änderung nicht bestätigt. Bitte die Einstellungen prüfen.';
     if(valid(result)&&same(snapshot(result),next)){
       note=old?(mark(part,null)?'Bisheriger Wert wiederhergestellt.':'Lokalen Speicher prüfen.'):
         'Nachtmodus übernommen. Du kannst diese Einstellung hier zurückstellen.';
     }
     if(check(audio&&!!old))night(note);
   };
   menu('night',old?'Zurückstellen?':'Nachtmodus aktivieren?',change,
     [back('night'),['apply',old?'Zurückstellen':'Übernehmen',go]],[],'night');
 }
 // The rolling window runs in the local launcher so background timer
 // throttling cannot turn a half-hour stream into a single data point.
 let tracking=null;
 async function recorder(op,id){
   if(!allowed())return;
   const data={action:'monitor-doctor-'+op};
   if(id)data.id=id;
   try{return await hostAPI('premium-monitor',data)}catch{return null}
 }
 function freeze(){
   if(!tracking||!allowed())return;
   const id=tracking;
   tracking=null;
   recorder('stop',id);
 }
 window.addEventListener('focus',freeze);
 window.addEventListener('keydown',e=>{if(e.key==='F9'&&!e.repeat)freeze()},true);
 function diagnosis(r){
   const s=r.system,notes=[];
   const reading=(key,label,unit='%')=>{
     const v=s[key];
     return '<div><small>'+label+' · Ø / Spitze</small><strong>'+(v?Math.round(v.avg)+' / '+Math.round(v.peak)+' '+unit:'–')+'</strong></div>';
   };
   const rows=reading('cpu','CPU')+reading('ram','RAM')+reading('temp','CPU','°C')+reading('gpu_load','GPU')+
     reading('gpu_vram','VRAM')+reading('gpu_temp','GPU','°C');
   if(r.count<3)notes.push('Noch zu wenige Messwerte für eine Einschätzung.');
   else{
     if(s.ram?.peak>=90)notes.push('RAM stark belegt. Schließe ungenutzte Programme und vergleiche die Szene erneut.');
     if(s.cpu?.avg>=90)notes.push('Hohe CPU-Last. Reduziere probeweise die Sichtweite oder begrenze die Bildrate.');
     if(s.gpu_vram?.peak>=95)notes.push('Grafikspeicher fast voll. Probiere eine niedrigere Texturqualität.');
     if(s.gpu_load?.avg>=95)notes.push('Hohe GPU-Last. Bei Rucklern teste eine niedrigere Auflösung in Grafik Pro.');
     if(s.temp?.peak>=85||s.gpu_temp?.peak>=85)notes.push('Prüfe Temperatur und Taktraten unter Last. Der Grenzwert hängt vom jeweiligen Chip ab.');
     if(!notes.length)notes.push('Keine klare Ursache in den verfügbaren Systemwerten. Vergleiche dieselbe Szene mit einer anderen Einstellung.');
   }
   return '<div class="pm-live">'+rows+'</div>'+notes.map(n=>'<p>'+esc(n)+'</p>').join('')+
     '<p>Menü und Ladezeiten zählen mit. Bei mehreren GPUs zählt je Wert die höchste Auslastung bzw. Temperatur. Ein Strich bedeutet, dass ein Sensor fehlt.</p>';
 }
 function cloudAdvice(data){
   const rows=[];
   for(const p of ['luna','xbox']){
     const v=data?.networkHealth?.[p];
     if(!Array.isArray(v)||v.length<6||!v.every(Number.isSafeInteger))continue;
     const [jitter,loss,decode,,,fps]=v;
     const advice=[];
     if(jitter>15||loss>=10)advice.push('Teste LAN und pausiere Downloads.');
     if(fps>0&&decode*fps>1000)advice.push('Teste für die Dekodierung eine kleinere Streaming-Auflösung.');
     const line=(p==='luna'?'Luna':'Xbox')+' · Schwankung '+jitter+' ms · Verlust '+(loss/10).toLocaleString('de-DE')+
       ' % · Dekodierung '+decode+' ms/Bild. '+advice.join(' ');
     rows.push('<p>'+esc(line)+'</p>');
   }
   return rows.length?'<p><b>Separater Cloud-Status beim Öffnen · bis zu 60 Sekunden alt</b></p>'+rows.join(''):'';
 }
 async function doctor(op='summary',id){
   const ready=menu('doctor',names.doctor,'Messung prüfen …',[home]);
   const result=await recorder(op,id),r=result?.report;
   if(op==='start'&&r?.running)tracking=r.id;
   if(result?.ok&&!r?.running)tracking=null;
   if(!ready())return;
   if(!result?.ok)return menu('doctor',names.doctor,result?.error||'Messung nicht verfügbar.',[home,back('doctor')]);
   if(!r)return menu('doctor',names.doctor,hints.doctor,
     [home,['start','Messung starten',()=>doctor('start')]],
     [],'home','<p>Nach deiner Freigabe erfasst der Launcher alle zwei Sekunden verfügbare Sensoren. Nur die letzten 30 Sekunden bleiben im Arbeitsspeicher. Bei der Rückkehr ins Menü oder spätestens nach 30 Minuten stoppt die Messung. Der Bericht ist bis zum Löschen oder Neustart für alle Profile sichtbar.</p>');
   if(r.running)tracking=r.id;
   const buttons=[home];
   if(r.running)buttons.push(osSessions.playing()?['session:show','Aktive Sitzung']:
     ['play','Zur Bibliothek',()=>{close();changePage(1)}],['stop','Jetzt auswerten',()=>doctor('stop',r.id)]);
   else buttons.push(['premium:graphics','Grafik Pro'],['premium:monitor:plan','Vergleichen'],['cloud:buffer','Streaming']);
   buttons.push(['clear','Löschen',()=>menu('doctor','Messung löschen?',
     'Die Messung endet und alle gesammelten Werte dieses Berichts werden entfernt.',
     [back('doctor'),['confirm','Löschen',()=>doctor('clear',r.id)]],[],'doctor')]);
   const title=r.running?'Game Doctor · Messung läuft':'Game Doctor · Ergebnis';
   const message=r.running?'Starte jetzt dein Spiel. Bei Rückkehr mit Home oder zum GALAXIO-Fenster findest du den Bericht hier.':
     r.count+' Messpunkte aus den letzten '+r.window+' Sekunden der Messung. Das sind Hinweise für das gesamte System.';
   const extra=r.running?'':diagnosis(r)+cloudAdvice(await os({action:'stream-library'}));
   if(ready())menu('doctor',title,message,buttons,[],'home',extra);
 }

 function action(key){
   const [id,cmd]=key.split(':');
   if(premiumFamily.locked()||!Object.hasOwn(names,id))return;
   if(!allowed()&&!(id==='night'&&saved('sound')))return menu(id,names[id]+' · Vorschau',hints[id],[home]);
   if(cmd){
     const owner=owners.get(modal.firstChild);
     if(!modal.hidden&&owner?.slot===premiumSlot&&owner.id===id)return owner.callbacks.get(cmd)?.();
     return;
   }
   return {smart,anywhere,doctor,night}[id]();
 }
 return {action};
})();
