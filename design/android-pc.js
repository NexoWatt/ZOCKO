/* One Android package. A PC can provide WebRTC playback through its own web front end. */
window.ZAndroidPC=({host,android,hub,get,read,write,btn,esc,ico,dialog,close,render,refresh,show,enter,leave,logged})=>{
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
 const hasAndroidGames=()=>!!(android?.androidGames&&android.showAndroidGames&&android.playAndroidGame);
 let installed=new Map(),enabled=false,scanFailed=false;
 function syncAndroid(){
   installed.clear();enabled=false;scanFailed=false;
   if(!hasAndroidGames())return;
   try{
     const data=JSON.parse(android.androidGames());
     enabled=data.enabled===true;
     if(!Array.isArray(data.games)){scanFailed=true;return}
     if(!enabled)return;
     for(const g of data.games){
       if(!window.ZAndroidPC.validPackage(g?.id)||
          typeof g.name!=='string'||installed.has(g.id))continue;
       const name=g.name.replace(/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g,' ').trim().slice(0,120);
       installed.set(g.id,{id:'droid:'+g.id,name:name||g.id,kind:'Android · Installiert',
         available:true,isGame:true,native:true,icon:'pad',bg:'#102d34',hi:'#13614f'});
     }
   }catch{installed.clear();scanFailed=true}
 }
 async function androidLibrary(cmd,id){
   if(!hasAndroidGames())return;
   if(cmd==='installed'){
     const info=scanFailed?'Android konnte die Spieleliste nicht laden.':enabled?
       (installed.size?installed.size+' in der Bibliothek unter „Lokal“.':'Keine startbaren Apps mit Android-Spielkategorie gefunden.'):
       'GALAXIO durchsucht die Startmenü-Einträge dieses Profils nach installierten Spielen. Die Liste bleibt auf diesem Gerät. Spiele öffnen in ihrer eigenen App.';
     return dialog('Android-Spiele',info,[
       ...(enabled||scanFailed?[['apc:rescan','Neu suchen'],['apc:disable','Ausblenden und Suche abschalten']]:
         [['apc:enable','Spiele in der Bibliothek anzeigen']]),['dismiss','Zurück']]);
   }
   if(['enable','disable','rescan'].includes(cmd)){
     close();
     if(cmd!=='rescan'&&!android.showAndroidGames(cmd==='enable'))return show('Einstellung konnte nicht gespeichert werden.');
     await refresh();render(true);
     if(scanFailed)return show('Android konnte die Spieleliste nicht laden.');
     if(!enabled)return show('Die Suche nach Android-Spielen ist ausgeschaltet.');
     return show(installed.size?'Android-Spiele in „Bibliothek → Lokal“ · '+installed.size:'Keine als Spiel gekennzeichnete App gefunden.');
   }
   const game=installed.get(id);
   if(!enabled||!game)return show('Spiel nicht mehr verfügbar. Bitte neu suchen.');
   if(cmd==='android')return dialog(game.name,'Öffnet die installierte Android-App '+id+'. Zurück zu GALAXIO über die App-Übersicht.',
     [['apc:playandroid:'+id,'Spiel starten'],['dismiss','Zurück']]);
   close();
   if(android.playAndroidGame(id))return logged(game.id);
   await refresh();render(true);
   show('Android konnte das Spiel nicht öffnen. Prüfe, ob es noch installiert und aktiviert ist.');
 }
 let packages=[],busy=false,x64=false;
 function sync(){
   syncAndroid();
   packages=[];busy=false;x64=false;
   if(!android?.windows)return;
   try{
     const data=JSON.parse(android.windows());
     busy=!!data.busy;x64=data.x64Available===true;
     packages=data.games.filter(g=>/^[a-f0-9]{32}$/.test(g.id)&&Array.isArray(g.files)&&Array.isArray(g.installed))
       .sort((a,b)=>b.time-a.time);
   }catch{packages=[]}
 }
 const edition=g=>g.nativeMode?(g.x64?'Windows · x64':'Windows · WoW64'):'Windows · 32 Bit';
 const size=bytes=>bytes>=1073741824?(bytes/1073741824).toFixed(1)+' GiB':Math.ceil(bytes/1048576)+' MiB';
 const games=()=>Array.from(installed.values()).sort((a,b)=>a.name.localeCompare(b.name,'de')).concat(
   packages.map(g=>({id:'win32:'+g.id,name:String(g.name).slice(0,128),kind:edition(g),
    available:true,isGame:true,native:true,icon:'proton',bg:'#193549',hi:'#294582',winCover:g.cover})));
 const pathLabel=s=>String(s).split('/').pop().slice(0,80);
 function local(){
   const items=packages.map(g=>'<button class="win-tile" data-action="apc:game:'+g.id+'">'+
     (window.ZArt.image({id:'win32:'+g.id,winCover:g.cover})||ico('proton'))+'<span><strong>'+esc(g.name)+'</strong><small>'+
     edition(g)+(g.bytes?' · '+size(g.bytes):'')+(g.installed.length?' · Auf C:':' · Importiert')+'</small></span>'+ico('arrow')+'</button>').join('');
   return '<section class="win-area"><div class="pc-head"><div><strong>Windows lokal</strong><small>'+
     (android?.winAction?(x64?'x86 + x64 · Box64 und Wine 11':'32 Bit · Boxedwine und Wine 11'):'Vorschau · Android-APK für ARM64')+
     '</small></div>'+btn('apc:add',busy?'Import läuft …':'+ EXE oder ZIP','main pc-btn')+'</div>'+
     '<p>'+(x64||!android?'Importiere eine EXE oder den ganzen Spielordner als ZIP. Große Spiele und x64 starten über Box64 und Wine. Der freie Speicher bestimmt die Größe bis 256 GiB. Kompatibilität je nach Spiel.':'Kleine x86-Spiele bis 256 MiB. Für x64 und große Spiele brauchst du ARM64, Android 12 oder neuer und 4-KiB-Speicherseiten.')+'</p>'+
     (items?'<div class="win-titles">'+items+'</div>':'')+'</section>';
 }
 function entry(game){
   const actions=[];
   for(const set of ['installed','files']){
     game[set].forEach((path,i)=>actions.push(['apc:run:'+game.id+':'+set+':'+i,
       (set==='installed'?'Spielen · ':'Öffnen · ')+(game[set].length>1?path:pathLabel(path))]));
   }
   if(game.nativeMode)actions.push(['apc:scan:'+game.id,'Laufwerk C neu einlesen']);
   actions.push(['apc:run:'+game.id+':desktop:0','Windows-Desktop'],['apc:delete:'+game.id,'Spiel entfernen'],['dismiss','Zurück']);
   dialog(game.name,edition(game)+(game.nativeMode?' · Experimentell. Die importierten Dateien liegen auf D:. ':' · ')+'Installiere dein Spiel auf C: und beende Windows über ‹ GALAXIO. Danach kannst du die installierte EXE hier auswählen. Nur vertrauenswürdige Programme starten.',actions);
 }
 function windows(key){
   const [,id,set,n]=key.split(':'),cmd=key.split(':')[0];
   if(!android?.winAction)return dialog('Windows lokal','Auf Android kannst du 32- und 64-Bit-Spiele aus eigenen Dateien installieren. x64 benötigt ein unterstütztes ARM64-Gerät. Diese Vorschau startet keine Windows-Programme.');
   if(busy)return show('Bitte warte, bis der Vorgang abgeschlossen ist.');
   if(cmd==='add')return dialog('Windows-Spiel importieren',
     'Nur vertrauenswürdige EXE oder ZIP öffnen. Im Box64-Modus können Programme auf App-Daten und Netzwerk zugreifen. '+
     (x64?'Automatisch erkennt x64 und große Pakete. Für eine 64-Bit-Installation mit kleinem 32-Bit-Setup wähle „Box64 verwenden“. Mindestens 1,75 GiB Reserve plus Platz für die Installation einplanen.':'Auf diesem Gerät sind nur 32-Bit-Pakete bis 256 MiB verfügbar.'),
     [['apc:pick','Datei auswählen'],...(x64?[['apc:pick64','Box64 verwenden']]:[]),['dismiss','Abbrechen']]);
   if(cmd==='pick'||cmd==='pick64'&&x64){
     close();
     return show(android.winAction(cmd==='pick64'?'add64':'add','',0)?'Wähle eine EXE oder ZIP.':'Dateiauswahl derzeit nicht verfügbar.');
   }
   const game=packages.find(g=>g.id===id);
   if(!game)return show('Bitte lade die Bibliothek neu.');
   if(cmd==='game')return entry(game);
   if(cmd==='scan'&&game.nativeMode){close();if(!android.winAction('scan',id,0))show('Einlesen nicht möglich.');return}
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
    '<div class="pc-scroll"><div class="pc-wrapper">'+local()+'<div class="stream-head"><div><strong>In GALAXIO streamen</strong>'+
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
   if(['installed','enable','disable','rescan','android','playandroid'].includes(cmd))return androidLibrary(cmd,arg);
   if(['add','pick','pick64','game','run','scan','delete','remove'].includes(cmd))return windows(key);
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
 return {action,allowed,view,sync,games,hasAndroidGames};
};
// Apply the same exclusions as the native launcher to older inventories and saved IDs.
window.ZAndroidPC.validPackage=id=>typeof id==='string'&&id.length<=255&&
 /^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$/i.test(id)&&
 !/^com\.(?:android\.vending$|google\.android\.(?:play\.|gms$|gsf$)|nintendo\.)/i.test(id);
