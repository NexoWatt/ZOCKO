/* One Android package. A PC can provide WebRTC playback through its own web front end. */
window.ZAndroidPC=({host,android,hub,get,read,write,btn,esc,ico,dialog,close,render,show,enter,leave,logged})=>{
 const allowed=()=>hub.profile().os==='android';
 function origin(text){
   if(typeof text!=='string'||text.length>500||!/^https:\/\//i.test(text)||/[?#@\\\s]/.test(text))return '';
   try {
     const u=new URL(text);
     if(u.pathname!=='/'||u.port==='0'||u.username||u.password||u.hostname.endsWith('.')||
         /^(?:127\.|localhost$|\[::1\]$|play\.google\.com$|appassets\.androidplatform\.net$)/i.test(u.hostname))return '';
     return u.origin;
   }catch{return ''}
 }
 const address=()=>origin(read('remoteOrigin',''));
 let packages=[],busy=false;
 function sync(){
   packages=[];busy=false;
   if(!android?.windows)return;
   try{
     const data=JSON.parse(android.windows());
     busy=!!data.busy;
     packages=data.games.filter(g=>/^[a-f0-9]{32}$/.test(g.id)&&Array.isArray(g.files)&&Array.isArray(g.installed))
       .sort((a,b)=>b.time-a.time);
   }catch{packages=[]}
 }
 const games=()=>packages.map(g=>({id:'win32:'+g.id,name:String(g.name).slice(0,128),kind:'Windows · 32 Bit',
    available:true,isGame:true,native:true,icon:'proton',bg:'#193549',hi:'#294582',winCover:g.cover}));
 const pathLabel=s=>String(s).split('/').pop().slice(0,80);
 function local(){
   const items=packages.map(g=>'<button class="win-tile" data-action="apc:game:'+g.id+'">'+
     (window.ZArt.image({id:'win32:'+g.id,winCover:g.cover})||ico('proton'))+'<span><strong>'+esc(g.name)+'</strong><small>'+
     (g.installed.length?'Auf C: · '+g.installed.length+' Programme':'Importiert · EXE auswählen')+'</small></span>'+ico('arrow')+'</button>').join('');
   return '<section class="win-area"><div class="pc-head"><div><strong>Windows lokal</strong><small>'+
     (android?.winAction?'Boxedwine · Wine 11 · Offline':'Vorschau · In der Android-APK verfügbar')+
     '</small></div>'+btn('apc:add',busy?'Import läuft …':'+ EXE oder ZIP','main pc-btn')+'</div>'+
     '<p>Ältere 32-Bit-Spiele für Windows. Importiere ein Setup oder den ganzen Spielordner als ZIP. Bis 128 MiB je Paket.</p>'+
     (items?'<div class="win-titles">'+items+'</div>':'')+'</section>';
 }
 function entry(game){
   const actions=[];
   for(const set of ['installed','files']){
     game[set].forEach((path,i)=>actions.push(['apc:run:'+game.id+':'+set+':'+i,
       (set==='installed'?'Spielen · ':'Öffnen · ')+(game[set].length>1?path:pathLabel(path))]));
   }
   actions.push(['apc:run:'+game.id+':desktop:0','Windows-Desktop'],['apc:delete:'+game.id,'Spiel entfernen'],['dismiss','Zurück']);
   dialog(game.name,'Installiere dein Spiel auf C: und beende Windows über ‹ ZOCKO. Danach kannst du die installierte EXE hier auswählen. Nur vertrauenswürdige Programme starten.',actions);
 }
 function windows(key){
   const [,id,set,n]=key.split(':'),cmd=key.split(':')[0];
   if(!android?.winAction)return dialog('Windows lokal','Auf Android enthält ZOCKO die Laufzeit für ältere 32-Bit-Spiele. Hier siehst du die Vorschau. Die Installation erfolgt in der APK.');
   if(busy)return show('Bitte warte, bis der Import abgeschlossen ist.');
   if(cmd==='add')return dialog('Windows-Spiel importieren','Wähle eine eigene, vertrauenswürdige EXE (x86) oder eine ZIP mit allen Spieldateien. Maximal 128 MiB, entpackt 256 MiB. Kein Windows x64. Es wird keine zusätzliche App installiert.',[['apc:pick','Datei auswählen'],['dismiss','Abbrechen']]);
   if(cmd==='pick'){
     close();
     return show(android.winAction('add','',0)?'Wähle eine EXE oder ZIP.':'Dateiauswahl derzeit nicht verfügbar.');
   }
   const game=packages.find(g=>g.id===id);
   if(!game)return show('Bitte lade die Bibliothek neu.');
   if(cmd==='game')return entry(game);
   if(cmd==='delete')return dialog('Spiel entfernen?',game.name+' und alle zugehörigen lokalen Installationen, Titelbilder und Spielstände werden gelöscht. Die Originaldatei bleibt erhalten.',[['dismiss','Abbrechen'],['apc:remove:'+id,'Löschen']]);
   const remove=cmd==='remove';
   if(!remove&&!(cmd==='run'&&['installed','files','desktop'].includes(set)&&/^\d{1,3}$/.test(n)))return;
   close();
   if(!android.winAction(remove?'remove':set,id,remove?0:Number(n)))return show('Aktion derzeit nicht verfügbar.');
   if(!remove)logged('win32:'+id);
 }
 function view(){
   const site=address();
   const services=['geforcenow','boosteroid','luna','xbox'].map(get);
   return '<div class="section pc-title"><h2>PC-Spiele</h2>'+btn('apc:back','‹ Zurück','pc-back')+'</div>'+
    '<div class="pc-scroll"><div class="pc-wrapper">'+local()+'<div class="stream-head"><div><strong>In ZOCKO streamen</strong>'+
    '<small>'+(android?'Webansicht · Keine Zusatz-Apps':'Vorschau · Keine Verbindung')+'</small></div>'+btn('quality:network','Verbindung prüfen','plain pc-btn')+'</div>'+
    '<section class="quality-remote"><div><h3>Eigener Gaming-PC</h3><p>Trage die HTTPS-Adresse deines Web-Streaming-Servers ein, etwa eines eingerichteten Moonlight-Web-Servers. Sunshine allein genügt nicht.</p></div>'+
    '<div class="apc-fields"><input id="remote-origin" type="url" aria-label="Adresse des eigenen Streaming-Servers" autocapitalize="off" autocomplete="off" maxlength="500" placeholder="https://pc.example.org" value="'+esc(site)+'">'+
    btn('apc:save',site?'Ändern':'Speichern','plain pc-btn')+(site?btn('apc:connect','Verbinden','main pc-btn')+btn('apc:forget','Entfernen','pc-btn plain'):'')+'</div></section>'+
    '<div class="pc-tiles">'+services.map(a=>'<section class="pc-card"><b>'+ico(a.id)+'</b><h3>'+esc(a.name)+'</h3>'+
    btn('apc:web:'+a.id,'Webzugang','plain pc-btn')+'</section>').join('')+'</div>'+
    '<p class="hint">Beim Streaming müssen Anmeldung, Controller und Stream vom Dienst in der Android-Webansicht unterstützt werden.</p></div></div>';
 }
 function action(key){
   const [cmd,arg]=key.split(':');
   if(cmd==='back')return leave();
   if(!allowed())return;
   if(['add','pick','game','run','delete','remove'].includes(cmd))return windows(key);
   if(cmd==='open'){close();return enter()}
   if(cmd==='save'){
     const url=origin(document.querySelector('#remote-origin')?.value.trim());
     if(!url)return show('Nur HTTPS-Adresse mit gültigem Zertifikat, ohne Pfad oder Zugangsdaten.');
     write('remoteOrigin',url);render(true);return show(address()===url?'Server lokal gespeichert.':'Speichern fehlgeschlagen.');
   }
   if(cmd==='forget'){write('remoteOrigin','');render();return}
   if(cmd==='connect'){
     if(!android)return show('Vorschau · Verbinde den PC in der Android-App.');
     if(!address()||!android.remotePC(address()))return show('Serveradresse ist nicht verfügbar.');
   }
   if(cmd==='web'&&['geforcenow','boosteroid','luna','xbox'].includes(arg)){
     if(!android)return show('Vorschau · Öffne den Dienst in der Android-App.');
     return hub.action('web:'+arg);
   }
 }
 return {action,allowed,view,sync,games};
};
