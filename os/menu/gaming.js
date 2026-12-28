// ZOCKO OS only. Keep the existing modal, gamepad navigation and return focus.
window.zockoGames=(()=>{
 const home=['games:home','Zurück zur Auswahl'], done=['dismiss','Schließen'];
 const pc=()=>hub.profile().arch==='x86_64';
 const title='Lokal spielen';
 const valid=s=>typeof s==='string'&&/^[a-z0-9_-]{1,48}$/.test(s);
 const entries=data=>(data.localTitles||[]).filter(g=>/^(native|exe):[a-z0-9_-]{1,48}$/.test(g.id))
   .map(g=>({id:'zlocal:'+g.id,name:String(g.name).slice(0,100),kind:g.source==='Alpine Linux'?'Linux':g.source,
     note:g.detail,available:true,native:true,isGame:true,zockoLocal:true,icon:'pad',hi:'#1f827f',bg:'#102b39'}));
 const open=id=>action(id.slice(7));
 const facts=rows=>'<div class="game-facts">'+rows.map(([name,value])=>'<div><small>'+esc(name)+'</small><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>';
 function menu(name,info,options,extra=''){
   dialog(name,info,options,extra);
   modal.firstChild.classList.add('local-games');
 }
 async function request(data,handler){
   if(['native-play','games-exe'].includes(data.action)&&
      !await osSessions.guard('zlocal:'+(data.action==='native-play'?'native':'exe')+':'+data.id))return;
   menu(title,'Gerät wird geprüft …',[done]);
   const panel=modal.firstChild;
   let r;
   try{r=await hostAPI('os',data)}catch{}
   if(r?.ok&&['native-play','games-exe'].includes(data.action))logged('zlocal:'+(data.action==='native-play'?'native':'exe')+':'+data.id);
   if(panel!==modal.firstChild||modal.hidden)return;
   if(!r?.ok)return menu(title,r?.error||'Prüfung fehlgeschlagen. Versuche es erneut.',[home,done]);
   handler(r);
 }
 async function observe(native,back){
   const current=modal.firstChild;
   const check=async()=>{
     if(current!==modal.firstChild||modal.hidden)return;
     let item;
     try{item=await hostAPI('os',{action:native?'native-status':'games-status'})}catch{}
     if(current!==modal.firstChild||modal.hidden)return;
     if(!item?.ok)return menu(title,'Status nicht erreichbar.',[home,done]);
     if(item.busy){
       current.querySelector('p').textContent=item.message;
       const bar=current.querySelector('progress');
       if(bar&&item.progress)bar.value=item.progress;
       setTimeout(check,1200);return;
     }
     await refresh();
     if(current!==modal.firstChild||modal.hidden)return;
     render(true);
     menu(title,item.message||'Vorgang beendet.',[['games:'+back,'Zur Liste'],home,done]);
   };
   setTimeout(check,900);
 }
 function running(r,native,back){
   menu('Einrichtung',r.message,[['dismiss','Im Hintergrund laden'],...(native?[['games:cancel','Abbrechen']]:[])],
     '<progress aria-label="Fortschritt" max="100"></progress>');
   observe(native,back);
 }
 function selection(){
   const arch=pc()?'x86-64':'ARM64',model=hub.profile().model||'ZOCKO';
   menu(title,model+' · '+arch,[
     ['games:linux','Linux-Spiele'],['games:ports','PortMaster'],
     pc()?['deck:status','Steam und Proton']:['games:arm','Steam für ARM64'],
     pc()?['games:windows','Windows mit Wine']:['games:proton','Windows mit Proton'],
     ...(!pc()?[['games:android','Android auf dem Pi 5']]:[]),['os:cores-status','Retro-Emulatoren'],
     ['free:home','Free-to-Play'],['quality:list','Spielprofile'],['games:lookup','Steam-Spiel prüfen'],done],
     '<div class="local-note">Wähle eine Quelle. ZOCKO prüft den Startweg und den freien Platz vor der Einrichtung.</div>');
 }
 function nativeList(group,id){
   request({action:'native-status'},r=>{
     const items=r.games.filter(g=>valid(g.id));
     const game=items.find(g=>g.id===id);
     const ports=game?game.source==='PortMaster':group==='ports';
     const section=ports?'ports':'linux',back=['games:'+section,'Zur Liste'];
     if(r.busy)return running(r,true,section);
     if(!game)return menu(ports?'PortMaster':'Linux-Spiele',r.free+' MiB frei · '+(ports?'Ausgewählte Ports mit LÖVE':'Passend zur Prozessorarchitektur'),
       [...items.filter(g=>(g.source==='PortMaster')===ports).map(g=>['games:native:'+g.id,g.name+' · '+
         (g.installed?'Installiert':g.available?g.mb+' MiB':'Prüfen')]),home,done],
       '<div class="local-note">Die Größen geben den benötigten freien Platz an.</div>');
     const actions=game.installed?[
       ['games:play:'+id,'Spielen'],['games:graphics:zlocal:native:'+id,'Grafik für dieses Spiel'],['games:remove:'+id,'Deinstallieren']]:
       game.removable?[['games:remove:'+id,'Reste entfernen']]:game.available?[['games:install:'+id,'Installation prüfen']]:
       [['os:ota-storage','Speicherplatz prüfen']];
     menu(game.name,[game.detail,game.reason].filter(Boolean).join(' '),[...actions,back,home],
       facts([['Quelle',game.source],['Gerät',r.arch],['Platzbedarf',game.mb+' MiB'],['Status',game.installed?'Installiert':game.available?'Installierbar':'Gesperrt']]));
   });
 }
 function arm(r){
   const s=r.arm;
   if(!s)return selection();
   if(r.busy)return running(r,false,'arm');
   const low=r.free<r.minimum;
   const choices=[];
   if(s.ready)choices.push(['games:steam','Steam starten'],['games:proton','Windows-Spiele']);
   if(s.canInstall&&!low)choices.push(['games:setup:arm','Steam einrichten']);
   if(s.ready&&!s.fex&&!low)choices.push(['games:setup:fex','FEX-Gastsystem laden']);
   if(low&&(s.canInstall||s.ready&&!s.fex))choices.push(['os:ota-storage','Speicher erweitern']);
   menu('Steam für ARM64',s.message+' '+(low&&(s.canInstall||s.ready&&!s.fex)?'Für weitere Downloads werden mindestens '+r.minimum+' GiB frei benötigt.':''),
     [...choices,['free:home','Free-to-Play'],['games:arm','Neu prüfen'],home,done],facts([['Speicher',r.free+' GiB frei'],['Speicherseiten',s.pagesize/1024+' KiB'],
       ['FEX-Gastsystem',s.fex?'Erkannt':'Fehlt'],['ARM64-Proton',s.proton?'Erkannt':'Nicht erkannt']])+
       '<div class="local-note">Experimentell · Linux-x86-Spiele benötigen ein FEX-Gastsystem. Windows-Spiele verwenden die Übersetzung von ARM64-Proton.</div>');
 }
 function windows(r,id,page){
   if(r.busy)return running(r,false,'windows');
   const game=r.games?.find(g=>g.id===id);
   if(game&&r.wine)return menu(game.name,game.detail+'. Starte nur Dateien aus vertrauenswürdiger Quelle. Das Spiel hat Zugriff auf seinen Ordner und das Wine-Profil.',
     [['games:windows','Zurück'],['games:run:'+id,'Mit Wine starten'],['games:graphics:zlocal:exe:'+id,'Grafik für dieses Spiel']]);
   const games=r.games||[],start=page*6;
   const tools=r.wine?[...games.slice(start,start+6).map(g=>['games:exe:'+g.id,g.name]),
     ...(page?[['games:windows:'+(page-1),'‹ Vorherige']]:[]),...(games.length>start+6?[['games:windows:'+(page+1),'Weitere ›']]:[]),
     ['games:setup:wine','Wine aktualisieren']]:r.free>=r.minimum?[['games:setup:wine','Wine einrichten']]:[['os:ota-storage','Speicher erweitern']];
   menu('Windows mit Wine',(r.wine?'Wine installiert':r.minimum+' GiB für Wine erforderlich')+' · '+r.free+' GiB frei · '+games.length+' EXE-Dateien',
     [...tools,['games:windows','Neu suchen'],home,done],
     '<div class="local-note">Lege deine entpackten, portablen Spiele in ZOCKO/Windows oder ZOCKO/Downloads/Windows ab. Verwende pro Spiel einen eigenen Ordner. Installationsprogramme und Kopierschutz können Probleme verursachen.</div>');
 }
 const steamId=a=>a?.steamId||a?.id?.match(/^steam:(\d+)$/)?.[1];
 const graphicsKey=a=>steamId(a)?'steam:'+steamId(a):/^(zlocal:(native|exe)|rom|pack):/.test(a?.id)?a.id:'';
 function options(a,internal){
   const list=[];
   const supported=!a.system||emulatorChoice(a)?.armEngine||['retroarch','dolphin','ppsspp','mednafen'].includes(emulatorChoice(a)?.id);
   if(!internal&&supported&&graphicsKey(a))list.push(['games:graphics:'+a.id,'Grafik für dieses Spiel']);
   if(steamId(a))list.push(['games:requirements:'+steamId(a),'Steam-Anforderungen']);
   return list;
 }
 const profiles={auto:'Automatisch',performance:'Leistung',balanced:'Ausgewogen',quality:'Qualität',off:'Spielvorgabe'};
 function graphics(id,mode,meter){
   const a=get(id),key=graphicsKey(a);
   if(!key)return menu('Grafik','Lade die Spielebibliothek neu.',[home,done]);
   const choice=a.system?emulatorChoice(a):null;
   const special=['play','mupen64plus_next','pcsx_rearmed','flycast','melonds','desmume','bsnes'];
   const emulator=choice?.id==='retroarch'&&special.includes(choice.core)?choice.core:choice?.armEngine||choice?.id;
   const em=[...special,'xemu','xenia_edge','retroarch','dolphin','ppsspp','mednafen'].includes(emulator)?{emulator}:{};
   const action=meter!==undefined?'graphics-meter':mode?'graphics-set':'graphics-status';
   request({action,id:key,...em,...(mode?{mode}:{}),...(meter!==undefined?{enabled:meter}:{})},r=>{
     const n64=emulator==='mupen64plus_next'&&osN64.supports(a);
     if(mode&&n64)osN64.reset(id);
     const custom=n64&&osN64.mode(id)!=='auto';
     const buttons=Object.entries(profiles).map(([m,name])=>['games:profile:'+m+':'+id,(m===r.mode?'✓ ':'')+name]);
     if(typeof r.meter==='boolean')buttons.push(['games:meter:'+(r.meter?'off':'on')+':'+id,'RetroArch-FPS '+(r.meter?'ausblenden':'anzeigen')]);
     menu(a.name,custom?'N64 · Spezialprofil aktiv':r.summary,[...buttons,['quality:title:'+id,'Zum Spielprofil'],done],
       facts([['Auswahl',profiles[r.mode]],['Beim Start',custom?'N64 · Bild und Ton':r.label]])+
       '<div class="local-note">'+esc(r.device)+'</div><div class="local-note">'+esc(custom?'Eine neue Grafikauswahl ersetzt das N64-Spezialprofil.':r.note)+'</div>'+
       (r.meter?'<div class="local-note">Ab dem nächsten Start für dieses Spiel bis zum Neustart. Die Anzeige zählt die Ausgabe von RetroArch, auch bei wiederholten Spielbildern.</div>':''));
   });
 }
 let androidToken='';
 function androidBoot(step){
   if(pc())return selection();
   const back=['games:android','Zurück'];
   if(step==='check')return request({action:'android-check'},r=>{
     if(!r.token)return menu('Android','Bitte erneut prüfen.',[back,done]);
     androidToken=r.token;
     menu('Jetzt zu Android wechseln?','ZOCKO startet den Pi einmal vom USB-Laufwerk. Speichere vorher deine Spiele. Android kann auf die SD-Karte zugreifen. Verwende nur ein selbst geprüftes Medium.',
       [back,['games:android:start','Ich vertraue dem Medium · neu starten']],
       '<div class="local-note">Für die Rückkehr Android ausschalten, das Laufwerk abziehen und den Pi mit der ZOCKO-Karte starten.</div>');
   });
   if(step==='start'&&androidToken){
     const token=androidToken;
     androidToken='';
     return request({action:'android-boot',confirm:'yes',token},()=>menu('Android','Der Pi startet neu. Lass das Android-Laufwerk angeschlossen.',[done]));
   }
   androidToken='';
   if(step==='guide')return menu('Android vorbereiten','1. Sichere deine Daten. Verwende ein eigenes USB-Laufwerk mit einem passenden Android für den Pi 5. Das Schreiben des Abbilds löscht dieses Laufwerk.',
     [back,done],'<div class="local-note">2. Aktiviere in der config.txt des Android-Laufwerks dtoverlay=android-usb. Teste den ersten Start ohne SD-Karte. Schalte den Pi anschließend ganz aus.</div>'+
     '<div class="local-note">3. Starte ZOCKO von der microSD. Schließe nur das Android-Laufwerk als USB-Speicher an. Die Anleitung und das Prüfprogramm findest du unter github.com/NexoWatt/ZOCKO im Ordner os/android.</div>');
   menu('Android auf dem Pi 5','Android läuft als eigenes Betriebssystem direkt auf dem Pi 5. Du brauchst ein vorbereitetes Android-USB-Laufwerk und ZOCKO auf der microSD.',
     [['games:android:check','Android-Laufwerk prüfen'],['games:android:guide','Vorbereitung und erster Start'],home,done],
     '<div class="local-note">Experimentell · Pi 5 Model B mit Bootloader ab 14.01.2025. Installiere die ZOCKO-APK bei Bedarf unter Android. Dein USB-Stick für Softwareupdates dient nur zum Aktualisieren.</div>');
 }
 function lookup(){
   menu('Steam-Spiel prüfen','Gib die App-ID aus der Steam-Adresse ein. Für store.steampowered.com/app/730/ ist das 730.',
     [['games:find','Spiel auswählen'],home,done],
     '<input type="text" inputmode="numeric" id="steam-game-id" maxlength="10" aria-label="Steam-App-ID" placeholder="Steam-App-ID" autocomplete="off">'+
     '<div class="game-numbers">'+[1,2,3,4,5,6,7,8,9,0,'⌫'].map(n=>btn('games:digit:'+n,n+'','plain')).join('')+'</div>');
 }
 function requirements(id,load){
   if(!/^[1-9]\d{0,9}$/.test(id))return lookup();
   const action=load?'requirements-refresh':'requirements-status';
   request({action,id,...(load?{confirm:'yes'}:{})},async r=>{
     const current=modal.firstChild;
     if(load){
       await refresh();
       if(modal.hidden||current!==modal.firstChild)return;
       render(true);
     }
     const g=r.item, a=all().find(a=>steamId(a)===id);
     const profile=hub.profile();
     const fit=window.zockoCompatibility(a||{steamId:id},{...profile,requirements:{[id]:g}});
     const info=g?[['Minimum',g.source],['Stand',g.date],['Prozessor',g.processor||'Keine Angabe'],['Grafik',g.graphics||'Keine Angabe'],
       ['Linux-Version',g.linux?'Auf Steam gelistet':'Nicht gelistet'],['Steam Deck',['Ungeprüft','Nicht unterstützt','Spielbar','Verifiziert'][g.deck]||'Keine Angabe']]:[];
     menu(g?.name||a?.name||'Steam · '+id,fit?.note||'Für diese App-ID sind keine Anforderungen gespeichert.',
       [['free:title:'+id,'Steam-Spiel öffnen'],['games:fetch:'+id,g?'Bei Steam aktualisieren':'Bei Steam abrufen'],...(a?[['quality:title:'+a.id,'Zum Spielprofil']]:[]),
         ['games:lookup','Andere App-ID'],home,done],(info.length?facts(info):'')+
       '<div class="local-note">Beim Abruf erhält Steam die App-ID '+esc(id)+' und deine IP-Adresse. Das Ergebnis bleibt auf diesem Gerät. Die Bewertung für Steam Deck gilt für SteamOS.</div>');
   });
 }
 function action(value){
   const [cmd,id]=value.split(':');
   if(cmd==='ports')return window.zockoPorts.action(value);
   if(cmd==='graphics')return graphics(value.slice(9));
   if(cmd==='meter'&&['on','off'].includes(id))return graphics(value.slice(7+id.length),undefined,id==='on');
   if(cmd==='profile'&&Object.hasOwn(profiles,id))return graphics(value.slice(9+id.length),id);
   if(cmd==='android')return androidBoot(id);
   if(cmd==='lookup')return lookup();
   if(cmd==='digit'||cmd==='find'){
     const input=modal.querySelector('#steam-game-id');
     if(!input)return lookup();
     if(cmd==='find')return requirements(input.value.trim(),false);
     if(id==='⌫')input.value=input.value.slice(0,-1);
     else if(/^\d$/.test(id)&&input.value.length<10)input.value+=id;
     return;
   }
   if(cmd==='requirements'||cmd==='fetch')return requirements(id,cmd==='fetch');
   if(['linux','native'].includes(cmd))return nativeList(cmd,id);
   if(cmd==='arm')return request({action:'games-status'},arm);
   if(cmd==='windows'||cmd==='exe')return request({action:'games-status'},r=>windows(r,cmd==='exe'?id:'',cmd==='windows'&&/^\d+$/.test(id)?+id:0));
   if(cmd==='proton')return menu('Windows mit Proton','Starte Steam und wähle in den Eigenschaften des Spiels unter Kompatibilität eine ARM64-Proton-Version. Für eine eigene EXE wähle zuerst „Steam-fremdes Spiel hinzufügen“. Steam lädt Proton. Grafikleistung, Kopierschutz oder Anti-Cheat können den Start verhindern.',[['games:arm','Steam und Proton prüfen'],home]);
   if(cmd==='steam'){close();return refresh().then(()=>{render(true);return run('app_steam')})}
   if(cmd==='setup'){
     const note={wine:'Wine und seine Laufzeiten kommen als Community-Paket von Flathub.',arm:'ZOCKO lädt die experimentelle Steam-Version von Valve und eine Debian-Laufzeit.',fex:'ZOCKO lädt das Arch-Linux-Gastsystem von FEX für x86-Spiele.'}[id];
     if(note)return menu('Download bestätigen',note+' Dazu werden mehrere Gigabyte auf dem Startmedium benötigt.',[home,['games:confirm:'+id,'Herunterladen']]);
   }
   if(cmd==='confirm'&&['arm','wine','fex'].includes(id))return request({action:'games-'+id,confirm:'yes'},r=>running(r,false,id==='wine'?'windows':'arm'));
   if(cmd==='cancel')return request({action:'native-cancel'},()=>menu(title,'Abbruch angefordert.',[home,done]));
   if(valid(id)){
     if(cmd==='play'||cmd==='run')return request(cmd==='play'?{action:'native-play',id}:{action:'games-exe',id,confirm:'yes'},()=>{
       close();
     });
     if(cmd==='uninstall')return request({action:'native-status'},r=>{
       const game=r.games.find(g=>g.id===id&&g.installed);
       if(r.busy||!game)return menu('Löschen nicht möglich','Bitte die Bibliothek neu laden und erneut versuchen.',[done]);
       menu(game.name,'Spiel und zugehörige Installationsdateien auf diesem Gerät entfernen?',
         [['dismiss','Abbrechen'],['games:yes-remove:'+id,'Deinstallieren']]);
     });
     if(cmd==='install'||cmd==='remove')return request({action:'native-status'},r=>{
       const game=r.games.find(g=>g.id===id);
       if(!game)return selection();
       const remove=cmd==='remove';
       menu(game.name,remove?'Spiel und zugehörige Installationsdateien auf diesem Gerät entfernen?':
         game.source+' · '+game.mb+' MiB freier Platz nötig. Das Spiel und seine Laufzeit werden aus dem Internet geladen.',
         [['games:native:'+id,'Zurück'],['games:yes-'+cmd+':'+id,remove?'Entfernen':'Installieren']]);
     });
     if(cmd==='yes-install'||cmd==='yes-remove')return request({action:'native-'+cmd.slice(4),id,confirm:'yes'},r=>running(r,true,'native:'+id));
   }
   selection();
 }
 return {action,entries,open,options};
})();
