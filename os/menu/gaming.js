// GALAXIO OS only. Keep the existing modal, gamepad navigation and return focus.
window.zockoGames=(()=>{
 const home=['games:home','Zurück zur Auswahl'], done=['dismiss','Schließen'];
 const pc=()=>hub.profile().arch==='x86_64';
 const title='Lokal spielen';
 const valid=s=>typeof s==='string'&&/^[a-z0-9_-]{1,48}$/.test(s);
 // Local signed OS art and signed package thumbnails. Never use a catalogue URL.
 const covers=__ZOCKO_GAME_COVERS__, packageCovers=new Map();
 function learnCovers(items){
   for(const g of items){
     if(!g||typeof g.id!=='string')continue;
     const id=g.id.replace(/^native:/,'');
     if(!packageID(id))continue;
     const b=g.gameCover;
     if(typeof b==='string'&&b.length>=40&&b.length<=533336&&/^[A-Za-z0-9+/]+=*$/.test(b))
       packageCovers.set(id,'data:image/webp;base64,'+b);
     else packageCovers.delete(id);
   }
 }
 function cover(id){
   const key=/^zlocal:native:([a-z0-9_-]{1,48})$/.exec(id)?.[1];
   if(!key)return '';
   const source=packageCovers.get(key)||(Object.hasOwnProperty.call(covers,key)?covers[key]:'');
   if(!source)return '';
   return '<img class="zocko-cover" alt="" width="1280" height="720" src="'+source+'">';
 }
 function coverList(){
   for(const button of modal.querySelectorAll('button[data-action^="games:native:"]')){
     const id=button.dataset.action.slice('games:native:'.length);
     button.insertAdjacentHTML('afterbegin',cover('zlocal:native:'+id));
   }
 }
 function titlePanel(id){
   const image=cover('zlocal:native:'+id);
   if(!image)return;
   const box=modal.firstChild,hero=document.createElement('div'),text=document.createElement('div');
   hero.className='zocko-title';
   hero.innerHTML=image;
   text.append(box.querySelector('h2'),box.querySelector('p'));
   hero.append(text);
   box.prepend(hero);
 }
 const dev=g=>g.developerRequired===true||g.channel==='dev';
 const locked=g=>(g.premiumRequired===true||dev(g))&&g.entitled!==true;
 const access=g=>g.freeTest===true?'Beta':dev(g)?'Entwicklertest':g.premiumRequired===true?'Premium':g.freeGame?'Kostenlos':'';
 const usbTitle=g=>g?.source==='ZOCKO'&&g.id==='aschorbit'&&g.sourceMode==='usb';
 const usbState=g=>!g.installed&&!g.packageAvailable?'USB-Paket erforderlich':locked(g)?'Premium erforderlich':
   g.updateAvailable?'Update auf '+g.version:g.installed?'Installiert':g.usbPlayable?'USB · Spielen oder installieren':'USB prüfen';
 // Only game IDs and the digest from the native catalogue travel back to the OS.
 // Never put a package path, executable, URL or the digest in a button action.
 const packageID=id=>valid(id)&&/^(?:zg-[a-z][a-z0-9_-]{1,34}|kipu|aschorbit)$/.test(id);
 const packageTitle=g=>g?.source==='ZOCKO'&&g.usbGame===true&&g.sourceMode==='package'&&packageID(g.id)&&
   typeof g.name==='string'&&g.name.trim()!==''&&typeof g.version==='string'&&/^\d+[.]\d+[.]\d+$/.test(g.version);
 const packageToken=g=>typeof g?.packageToken==='string'&&/^[a-f0-9]{64}$/.test(g.packageToken);
 const packageReady=g=>packageTitle(g)&&g.packageAvailable===true&&g.available===true&&g.installSpace!==false&&
   !locked(g)&&(!g.installed||g.updateAvailable===true)&&packageToken(g);
 const packageState=g=>locked(g)?(dev(g)?'Entwicklertest erforderlich':'Premium erforderlich'):g.installed&&!g.updateAvailable?'Installiert':
   !g.packageAvailable?'USB prüfen':g.installSpace===false?'Speicherplatz prüfen':
   !packageReady(g)?'Details':g.updateAvailable?'Update auf '+g.version:'Installieren · '+g.version;
 const approval=new WeakMap();
 const drive=['os:rom-drive','USB-Spielespeicher'];
 function absent(){
   menu('Spielpaket nicht verfügbar','Prüfe, ob der richtige Spielestick verbunden ist. Suche anschließend erneut nach Spielen.',[drive,done]);
 }
 const onlinePackage=g=>g.source==='ZOCKO'&&g.sourceMode==='cloud';
 const entries=data=>{
   learnCovers(data.localTitles||[]);
   return (data.localTitles||[]).filter(g=>/^(native|exe):[a-z0-9_-]{1,48}$/.test(g.id))
   .sort((a,b)=>Number(b.source==='ZOCKO')-Number(a.source==='ZOCKO'))
   .map(g=>({id:'zlocal:'+g.id,name:String(g.name).slice(0,100),kind:g.source==='Alpine Linux'?'Linux':g.source,
     note:locked(g)?(dev(g)?'Aktiviere den Entwicklertest.':'Für dieses Spiel brauchst du Premium.'):g.detail,available:!locked(g),native:true,isGame:true,
     zockoLocal:true,usbPlayable:g.usbPlayable===true,updateAvailable:g.updateAvailable===true,icon:'pad',hi:'#1f827f',bg:'#102b39'}));
 };
 // Installed GALAXIO titles start from their library tile. Manage them in Lokal spielen.
 function open(id){
   const game=get(id);
   if(id.startsWith('zlocal:native:')&&game?.kind==='ZOCKO'&&game.available&&!game.updateAvailable)return action('play:'+id.split(':')[2]);
   return action(id.slice(7));
 }
 // Only offer the native package for its matching catalog entry.
 function linuxOption(game){
   if(game?.id!=='game_openttd')return;
   const installed=!!get('zlocal:native:openttd');
   return {installed,button:installed?['games:play:openttd','Auf GALAXIO spielen']:
     ['games:native:openttd','Auf GALAXIO installieren']};
 }
 const facts=rows=>'<div class="game-facts">'+rows.map(([name,value])=>'<div><small>'+esc(name)+'</small><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>';
 function menu(name,info,options,extra=''){
   dialog(name,info,options,extra);
   modal.firstChild.classList.add('local-games');
 }
 async function request(data,handler){
   if(['native-play','games-exe'].includes(data.action)&&
      !await osSessions.guard('zlocal:'+(data.action==='native-play'?'native':'exe')+':'+data.id))return;
   if(data.action==='native-play'&&typeof osGameClock!=='undefined'&&
      await osGameClock.offer({kind:'native',id:data.id}))return;
   menu(title,data.action==='native-play'&&data.id==='aschorbit'?'ASCHORBIT wird geprüft und gestartet …':'Gerät wird geprüft …',[done]);
   const panel=modal.firstChild;
   let r;
   try{r=await hostAPI('os',data)}catch{}
   if(r?.ok&&['native-play','games-exe'].includes(data.action))logged('zlocal:'+(data.action==='native-play'?'native':'exe')+':'+data.id);
   if(panel!==modal.firstChild||modal.hidden)return;
   if(!r?.ok){
     if((data.token&&data.action==='native-install')||(valid(data.id)&&data.id.startsWith('zg-')))
       return menu('GALAXIO-Spiele',r?.error||'Prüfe das Spielpaket und die Verbindung zum Stick.',[drive,home,done]);
     if(data.id==='aschorbit'&&data.action==='native-play')
       return menu('ASCHORBIT',r?.error||'Prüfe den USB-Spielestick und die Premium-Freischaltung.',[['games:native:aschorbit','Zum Spiel'],done]);
     const retry=['games-arm','games-fex','games-status'].includes(data.action)&&!pc();
     return menu(title,r?.error||'Prüfung fehlgeschlagen. Versuche es erneut.',[retry?['games:arm','Neu prüfen']:home,done]);
   }
   handler(r);
 }
 // After a client launch or handoff, rescan once on return. Do not poll
 // Steam or walk the ROM library in the background while someone plays.
 let steamRevision=0, armObserver=0, nativeObserver=0;
 function watchSteam(){
   ++steamRevision;
   window.addEventListener('focus',steamReturn,{once:true});
 }
 async function syncSteam(){
   const revision=steamRevision;
   if(!hub.native(get('app_steam')))return false;
   let r;
   try{r=await hostAPI('steam-library')}catch{}
   if(revision!==steamRevision||!r?.ok||!Array.isArray(r.steamGames))return false;
   book.syncSteam(r.steamGames);
   return true;
 }
 async function steamReturn(){
   if(!await syncSteam())return;
   if(document.hasFocus()&&[0,1].includes(tab)&&!pcOpen&&!osRollbackPending&&!testing&&
      !Retro.active&&!window.jetInput&&!portal.game()&&!document.activeElement?.matches('input,textarea,select'))render(true);
 }
 function observe(native,back){
   const current=modal.firstChild;
   const setup=!native&&back==='arm', revision=setup?++armObserver:native?++nativeObserver:0;
   const visible=()=>current===modal.firstChild&&!modal.hidden;
   const expired=()=>setup?revision!==armObserver:native?revision!==nativeObserver:!visible();
   const check=async()=>{
     if(expired())return;
     if((setup||native)&&!document.hasFocus()){
       window.addEventListener('focus',check,{once:true});
       return;
     }
     let item;
     try{item=await hostAPI('os',{action:native?'native-status':'games-status'})}catch{}
     if(expired())return;
     if(!visible()&&!item?.ok)return;
     if(!item?.ok)return menu(title,'Status nicht erreichbar.',[['games:'+back,'Neu prüfen'],done]);
     if(item.busy){
       if(!visible()){setTimeout(check,4500);return}
       current.querySelector('p').textContent=item.message;
       const bar=current.querySelector('progress');
       if(bar&&item.progress)bar.value=item.progress;
       setTimeout(check,1200);return;
     }
     if(setup||(native&&!visible())){
       // Refresh the library even if the user closed the progress indicator.
       // Never reopen the dialog or launch a game from a background job.
       if(visible())arm(item);
       if(native||(item.arm?.ready&&!item.failed)){
         await refresh();
         if(!expired()&&document.hasFocus()&&!Retro.active&&!window.jetInput&&!testing&&!portal.game()&&
            !document.activeElement?.matches('input,textarea,select'))render(true);
       }
       return;
     }
     await refresh();
     if(current!==modal.firstChild||modal.hidden)return;
     render(true);
     const installed=native&&back==='native:'+item.current&&item.progress===100&&
       item.games?.find(g=>g.id===item.current&&g.installed&&!locked(g)&&valid(g.id));
     menu(title,item.message||'Vorgang beendet.',[
       ...(installed?[['games:play:'+installed.id,'Jetzt spielen']]:[]),
       ['games:'+back,back.startsWith('native:')?'Zum Spiel':'Zur Liste'],home,done]);
   };
   setTimeout(check,900);
 }
 function running(r,native,back){
   menu('Einrichtung',r.message,[['dismiss',native?'Im Hintergrund fortsetzen':'Im Hintergrund laden'],...(native?[['games:cancel','Abbrechen']]:[])],
     '<progress aria-label="Fortschritt" max="100"></progress>');
   observe(native,back);
 }
 function selection(){
   menu(title,'Was möchtest du einrichten?',[
     ['games:zocko','GALAXIO-Spiele'],
     pc()?['deck:status','Steam und Proton']:['games:arm','Steam für ARM64'],
     ['games:linux','Linux-Spiele'],['games:ports','PortMaster'],['os:cores-status','Retro-Konsolen'],
     ...(pc()?[['games:windows','Windows mit Wine']]:[]),['games:more','Weitere Optionen'],done]);
 }
 function more(){
   menu('Weitere Optionen','Spiele und Kompatibilität',[
     ['quality:list','Spielprofile'],['free:home','Free-to-Play'],['book:steam','Steam-Konto'],
     ['games:lookup','Steam-Spiel prüfen'],
     ...(!pc()?[['games:proton','Windows mit Proton'],['games:android','Android auf dem Pi 5']]:[]),
     home,done]);
 }
 const collection=g=>g.source==='ZOCKO'?'zocko':g.source==='PortMaster'?'ports':'linux';
 const removal=g=>g.source==='ZOCKO'?'Spiel vom Gerät entfernen? Deine Spielstände bleiben erhalten.':
   'Spiel und zugehörige Installationsdateien auf diesem Gerät entfernen?';
 // Native play prefers a verified local copy. With no installation, USB
 // play and permanent installation are two distinct, deliberate actions.
 function usbPanel(game,intro,back){
   const actions=[], id=game.id;
   const check=['games:native:'+id,'Erneut prüfen'];
   const attach=['games:usb:'+id,'USB-Spielestick verbinden'];
   const missing=!game.installed&&!game.packageAvailable;
   const test='Im Spiel unter Einstellungen → Boss-Stresstest starten. Jede Messung bleibt auf diesem Gerät gespeichert.';
   let note;
   if(missing){
     note='Kopiere die ZIP-Datei unverändert auf einen FAT32- oder exFAT-Stick. Schließe ihn an und wähle „USB-Spielestick verbinden“.';
     actions.push(attach,check);
   }else if(locked(game)){
     note='Zum Spielen brauchst du eine aktive Premium-Freischaltung.';
     actions.push(['games:native:'+id,'Freischaltung prüfen'],['premium:home','Premium ansehen']);
   }else{
     if(game.installed){
       actions.push(['games:play:'+id,'Vom Gerät spielen']);
       note='Installiert. Der USB-Stick ist zum Spielen nicht mehr nötig. '+test;
     }else if(game.usbPlayable){
       actions.push(['games:play:'+id,'Vom USB-Stick spielen']);
       note='Lass den Stick beim Spielen angeschlossen. '+test;
     }else{
       note=game.reason||'Dieses USB-Paket ist derzeit nicht spielbar.';
       actions.push(check);
     }
     if(!game.installed||game.updateAvailable){
       if(!game.packageAvailable)actions.push(attach);
       else if(game.installSpace&&game.available)
         actions.push(['games:install:'+id,game.updateAvailable?'Vom USB-Stick aktualisieren':'Auf Gerät installieren']);
       else if(!game.installSpace)actions.push(['os:ota-storage','Speicherplatz prüfen']);
     }
   }
   if(!locked(game)&&(game.installed||game.usbPlayable))actions.push(boostButton('zlocal:native:'+id));
   if(game.installed||game.removable)actions.push(['games:remove:'+id,game.installed?'Deinstallieren':'Reste entfernen']);
   const path=missing?'<div class="local-package">'+esc('ROMs/ZOCKO-Spiele/'+game.packageName)+'</div>':'';
   const last=game.lastArena?'<div class="local-package">'+esc(game.lastArena)+'</div>':'';
   menu(game.name,intro,[...actions,back,done],'<div class="local-note">'+esc(note)+'</div>'+path+last);
   titlePanel(id);
 }
 function kipuNote(){
   const {arch,model}=hub.profile();
   return arch==='arm64'&&model?.startsWith('Raspberry Pi 5')?
     'Das Spiel startet immer mit festen 1080p. Änderungen unter Pause → Bildqualität gelten bis zum nächsten Start.':
     'Auf dem Gerät installiert. Die Auflösung änderst du im Spiel unter Pause → Bildqualität.';
 }
 function packagePanel(game,r,back){
   const actions=[], id=game.id;
   const update=game.installed&&game.updateAvailable;
   const version=update?game.installedVersion+' → '+game.version:game.version;
   let note;
   if(locked(game)){
     note=dev(game)?'Für diese Testfassung brauchst du einen aktiven Entwicklertest. Öffne danach das Spiel erneut.':
       'Für dieses Spiel brauchst du eine aktive Premium-Freischaltung.';
     actions.push(['premium:home',dev(game)?'Entwicklertest aktivieren':'Premium ansehen'],['games:native:'+id,'Freischaltung prüfen']);
   }else if(game.installed&&!update){
     note=id==='kipu'?kipuNote():'Auf dem Gerät installiert. Du kannst den Stick sicher auswerfen und das Spiel aus der Bibliothek starten.';
     actions.push(['games:play:'+id,'Spielen']);
   }else if(packageReady(game)){
     note='Das Spiel bleibt nach der Installation ohne Stick spielbar. Lass den Stick bis zum Abschluss angeschlossen.';
     actions.push(['games:install:'+id,update?'Aktualisieren':'Auf Gerät installieren']);
   }else if(game.installSpace===false){
     note='Für dieses Spiel brauchst du '+game.mb+' MiB freien Speicher auf dem Gerät.';
     actions.push(['os:ota-storage','Speicherplatz prüfen']);
   }else{
     note=game.reason||'Dieses Paket ist nicht verfügbar. Prüfe den Stick und die passende Spielversion.';
   }
   if(game.freeTest===true&&!locked(game))note+=' Kostenlos in dieser Beta. Die Freigabe endet mit dem nächsten Systemupdate.';
   if(!locked(game)&&update)actions.push(['games:play:'+id,'Mit '+game.installedVersion+' weiterspielen']);
   if(!locked(game)&&game.installed)actions.push(boostButton('zlocal:native:'+id));
   if(game.removable||game.installed)actions.push(['games:remove:'+id,game.installed?'Deinstallieren':'Reste entfernen']);
   const extra=(game.installed&&!update?'':facts([['Paket benötigt',game.mb+' MiB'],['Auf Gerät frei',r.free+' MiB']]))+
     '<div class="local-note">'+esc(note)+'</div>'+
     (game.lastArena?'<div class="local-package">'+esc(game.lastArena)+'</div>':'');
   menu(game.name,[access(game),version,game.detail].filter(Boolean).join(' · '),
     [...actions,drive,back,done],extra);
   titlePanel(id);
 }
 function zockoTitle(game,r,back){
   const id=game.id, actions=[];
   const cloud=onlinePackage(game);
   const missing=!locked(game)&&!cloud&&!game.packageAvailable&&(!game.removable||game.updateAvailable);
   const version=game.updateAvailable?game.installedVersion+' → '+game.version:game.version;
   const intro=[access(game),version,game.detail].filter(Boolean).join(' · ');
   if(packageTitle(game))return packagePanel(game,r,back);
   if(usbTitle(game))return usbPanel(game,intro,back);
   let note=game.reason||'';
   if(locked(game)){
     actions.push(['games:native:'+id,'Freischaltung prüfen']);
     note='Für dieses Spiel brauchst du eine aktive Premium-Freischaltung.';
   }else if(game.installed&&!game.updateAvailable){
     actions.push(['games:play:'+id,'Spielen']);
     if(id!=='kipu')actions.push(['games:graphics:zlocal:native:'+id,'Grafik für dieses Spiel']);
     actions.push(boostButton('zlocal:native:'+id));
     note=id==='kipu'?kipuNote():
       'Auf diesem Gerät installiert. Du kannst direkt aus der Bibliothek spielen.';
   }else if(game.available&&(game.packageAvailable||cloud)){
     actions.push(['games:install:'+id,game.updateAvailable?'Aktualisieren':cloud?'Herunterladen und installieren':'Auf Gerät installieren']);
     note=(cloud?'Download aus dem Internet':game.packageName)+' · '+game.mb+' MiB nötig · '+r.free+' MiB frei';
   }else if(r.free<game.mb){
     actions.push(['os:ota-storage','Speicherplatz prüfen']);
   }else if(missing){
     actions.push(['games:usb:'+id,'USB-Spielestick verbinden'],['games:native:'+id,'Erneut suchen']);
     note=[game.reason,'Lege die ZIP-Datei unverändert auf einem FAT32- oder exFAT-Stick ab.'].filter(Boolean).join(' ');
   }
   if(!locked(game)&&game.installed&&game.updateAvailable)
     actions.push(['games:play:'+id,'Mit '+game.installedVersion+' weiterspielen']);
   if(game.removable||game.installed)actions.push(['games:remove:'+id,game.installed||game.updateAvailable?'Deinstallieren':'Reste entfernen']);
   menu(game.name,intro,[...actions,back,home],
     '<div class="local-note">'+esc(note)+'</div>'+
     (missing&&r.free>=game.mb?'<div class="local-package">'+esc('ROMs/ZOCKO-Spiele/'+game.packageName)+'</div>':''));
   titlePanel(id);
 }
 function nativeList(group,id){
   request({action:'native-status'},async r=>{
     const items=r.games.filter(g=>valid(g?.id)&&(!g.usbGame||packageTitle(g)));
     learnCovers(items);
     const game=items.find(g=>g.id===id);
     const section=game?collection(game):group==='zocko'?'zocko':'linux',back=['games:'+section,'Zur Liste'];
     if(r.busy)return running(r,true,section);
     if(!game&&valid(id)&&id.startsWith('zg-'))return absent();
     if(usbTitle(game)){
       const tile=get('zlocal:native:'+game.id);
       if(!!tile!==!!(game.installed||game.usbPlayable)||(tile&&tile.available===locked(game))){
         // Refresh the library once after a stick or entitlement change.
         // Do not reopen a dismissed dialog or poll while the game runs.
         const current=modal.firstChild;
         await refresh();
         if(modal.hidden||modal.firstChild!==current)return;
         if(tab===1)render(true);
       }
     }
     const titles=items.filter(g=>collection(g)===section);
     if(!game&&section==='zocko'){
       menu('GALAXIO-Spiele','Auf diesem Gerät · '+r.free+' MiB frei',
         [...titles.map(g=>['games:native:'+g.id,[g.name,access(g),packageTitle(g)?packageState(g):usbTitle(g)?(g.installed?'Installiert':g.packageAvailable?'USB':'USB-Paket erforderlich'):g.updateAvailable?'Update auf '+g.version:g.installed?'Installiert':''].filter(Boolean).join(' · ')]),home,done]);
       return coverList();
     }
     if(!game)return menu('Linux-Spiele',r.free+' MiB frei · Passend zur Prozessorarchitektur',
       [...titles.map(g=>['games:native:'+g.id,g.name+' · '+
         (g.installed?'Installiert':g.available?g.mb+' MiB':'Prüfen')]),home,done],
       '<div class="local-note">Die Größen geben den benötigten freien Platz an.</div>');
     if(section==='zocko')return zockoTitle(game,r,back);
     const actions=game.installed?[
       ['games:play:'+id,'Spielen'],['games:graphics:zlocal:native:'+id,'Grafik für dieses Spiel'],['games:remove:'+id,'Deinstallieren']]:
       game.removable?[['games:remove:'+id,'Reste entfernen']]:game.available?[['games:install:'+id,'Installation prüfen']]:
       [['os:ota-storage','Speicherplatz prüfen']];
     menu(game.name,[game.detail,game.reason].filter(Boolean).join(' '),[...actions,back,home],
       facts([['Quelle',game.source],['Gerät',r.arch],['Platzbedarf',game.mb+' MiB'],['Status',game.installed?'Installiert':game.available?'Installierbar':'Gesperrt']]));
   });
 }
 function arm(r,details=false){
   const s=r.arm;
   if(!s)return selection();
   if(r.busy)return running(r,false,'arm');
   const low=r.free<r.minimum;
   const failed=r.failed&&r.message&&((r.job==='arm'&&!s.ready)||(r.job==='fex'&&s.ready&&!s.fex));
   const space=r.free+' GiB frei · Mindestens '+r.minimum+' GiB für die Einrichtung';
   if(details){
     const choices=[['games:arm','Zurück']];
     if(s.ready&&!s.fex)choices.push(low?['os:ota-storage','Speicherplatz prüfen']:['games:setup:fex','FEX-Gastsystem laden']);
     if(s.ready)choices.push(['games:proton','Windows-Spiele']);
     return menu('Steam · Details','Für die Anmeldung brauchst du weder FEX noch Proton.',choices,
       facts([['Speicher',r.free+' GiB frei'],['Speicherseiten',s.pagesize/1024+' KiB'],
         ['FEX für Linux-x86',s.fex?'Erkannt':'Optional'],['Proton für Windows',s.proton?'Erkannt':'Über Steam']])+
       '<div class="local-note">FEX ist für Linux-Spiele mit x86-Prozessor gedacht. Für Windows-Spiele wählst du in Steam eine passende Proton-Version.</div>');
   }
   let primary,info;
   if(s.ready){
     primary=['games:steam','Steam starten'];
     info='Melde dich in Steam an. Mit Home kommst du zurück. Unter Bibliothek → Steam findest du deine installierten Spiele.';
   }else if(!s.canInstall){
     primary=['games:arm','Neu prüfen'];
     info=s.message;
   }else if(low){
     primary=['os:ota-storage','Speicherplatz prüfen'];
     info=space+'.';
   }else{
     // This explicit action is the confirmation. Never start a download on entry.
     primary=['games:confirm:arm',failed?'Erneut herunterladen':'Steam herunterladen'];
     info='GALAXIO lädt Steam von Valve und die Debian-Laufzeit auf deinen Pi. Die Pi-Version ist experimentell.';
   }
   const note=failed?'<p role="alert" class="steam-failure">'+esc(r.message)+'</p>':'';
   menu('Steam für ARM64',info,[primary,...(s.ready?[['games:steam-library','Installierte Spiele']]:[]),['games:arm-details','Details'],done],
     note+(s.canInstall&&!low?'<div class="local-note">'+esc(space)+'</div>':''));
 }
 async function startSteam(library=false){
   if(!hub.native(get('app_steam'))){
     // A completed installation need not wait for a full library scan.
     // Only refresh when launching a client we haven't seen before.
     menu('Steam für ARM64','Steam wird gesucht …',[done]);
     const panel=modal.firstChild;
     await refresh();
     if(modal.hidden||modal.firstChild!==panel)return;
     if(!hub.native(get('app_steam')))return menu('Steam für ARM64','Steam wurde noch nicht erkannt.',
       [['games:arm','Neu prüfen'],done]);
   }
   if(!modal.hidden)close();
   if(library){pcOpen=false;tab=1;filter=6;book.reset();render();$('#frame').scrollTop=0;return}
   try{
     if(await openExternal('app_steam',null))return logged('app_steam');
   }catch(error){return menu('Steam',error.message||'Start fehlgeschlagen.',[['free:hub','Zurück zu Steam'],done])}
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
 const graphicsKey=a=>['zlocal:native:kipu','zlocal:native:aschorbit'].includes(a?.id)?'':steamId(a)?'steam:'+steamId(a):/^(zlocal:(native|exe)|rom|pack):/.test(a?.id)?a.id:'';
 const canBoost=id=>/^(zlocal:native:[a-z0-9_-]{1,48}|rom:[a-f0-9]{32}|pack:[a-z0-9_-]{1,48})$/.test(id);
 const boostButton=id=>['games:boost:'+id,'Spiele-Boost für diesen Titel'];
 function tuning(a,id){
   const list=[];
   const supported=!a?.system||emulatorChoice(a)?.armEngine||['retroarch','dolphin','ppsspp','mednafen'].includes(emulatorChoice(a)?.id);
   if(supported&&graphicsKey(a)&&!a.id.startsWith('zlocal:native:zg-'))list.push(['games:graphics:'+a.id,'Grafik für dieses Spiel']);
   if(canBoost(id))list.push(boostButton(id));
   return list;
 }
 const changes={system:{scope:'system'},cpu:{scope:'cpu'},off:{scope:'off'},
   automatic:{limit:'auto'},normal:{limit:0},cap30:{limit:30},cap60:{limit:60},hide:{meter:false},show:{meter:true},inherit:{meter:null}};
 function tune(id,change={}){
   if(!canBoost(id))return;
   return request({action:'graphics-play',id,...change},r=>{
     const option=(key,name)=>['games:tune:'+key+':'+id,name];
     const choices=[['system','Gerätestandard'],...(!pc()?[['cpu','Nur CPU']]:[]),['off','Aus']];
     const buttons=choices.map(([key,label])=>option(key,(r.scope===key?'✓ ':'')+'Boost · '+label));
     if(r.canLimit){
       const next=r.limit===30?'cap60':r.limit===60?'normal':r.limit===0?'automatic':'cap30';
       const label=r.limit==='auto'?'Automatisch · '+(r.effectiveLimit||'Spielvorgabe'):
         r.limit||(r.scope==='off'?'Auto (30)':'Spielvorgabe');
       buttons.push(option(next,'FPS-Limit · '+label));
     }
     if(r.canMeter)buttons.push(option(r.meter===null?'show':r.meter?'hide':'inherit',
       'FPS im Spiel · '+(r.meter===null?'Standard':r.meter?'Ein':'Aus')));
     if(osSessions.playing())buttons.push(['session:show','Zur Sitzung']);
     if(get(id))buttons.push(['quality:title:'+id,'Zum Spielprofil']);
     buttons.push(done);
     menu(get(id)?.name||'Spiele-Boost','Ab dem nächsten Start. Der globale Spiele-Boost und der Temperaturschutz haben Vorrang.'+
       (r.limit==='auto'?' Der Hardware Manager prüft Gerät, RAM und Temperatur beim Start.':'')+
       (r.canMeter?' FPS-Anzeige mit kompatiblen Mesa-Treibern.':''),buttons);
   });
 }
 function options(a,internal){
   const list=[];
   if(premium.active()&&premiumSaves.supports(a))list.push(['premium:saves:title:'+a.id,'Spielstandverlauf']);
   if(!internal)list.push(...tuning(a,a.id));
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
     const buttons=Object.entries(profiles).map(([m,name])=>['games:profile:'+m+':'+id,(!r.proActive&&m===r.mode?'✓ ':'')+name]);
     if(premium.active()&&r.proSupported)buttons.push(['premium:graphics:title:'+id,(r.proActive?'✓ ':'')+'Grafik Pro']);
     if(typeof r.meter==='boolean')buttons.push(['games:meter:'+(r.meter?'off':'on')+':'+id,'FPS '+(r.meter?'ausblenden':'anzeigen')]);
     if(canBoost(id))buttons.push(boostButton(id));
     menu(a.name,custom?'N64 · Spezialprofil aktiv':r.summary,[...buttons,['quality:title:'+id,'Zum Spielprofil'],done],
       facts([['Auswahl',r.proActive?'Grafik Pro':profiles[r.mode]],['Beim Start',custom?'N64 · Bild und Ton':r.label]])+
       '<div class="local-note">'+esc(r.device)+'</div><div class="local-note">'+esc(custom?'Eine neue Grafikauswahl ersetzt das N64-Spezialprofil.':r.note)+'</div>'+
       (r.meter?'<div class="local-note">Ab dem nächsten Start für dieses Spiel bis zum Neustart. Die Anzeige zählt auch wiederholt ausgegebene Spielbilder.</div>':''));
   });
 }
 let androidToken='';
 function androidBoot(step){
   if(pc())return selection();
   const back=['games:android','Zurück'];
   if(step==='check')return request({action:'android-check'},r=>{
     if(!r.token)return menu('Android','Bitte erneut prüfen.',[back,done]);
     androidToken=r.token;
     menu('Jetzt zu Android wechseln?','GALAXIO startet den Pi einmal vom USB-Laufwerk. Speichere vorher deine Spiele. Android kann auf die SD-Karte zugreifen. Verwende nur ein selbst geprüftes Medium.',
       [back,['games:android:start','Ich vertraue dem Medium · neu starten']],
       '<div class="local-note">Für die Rückkehr Android ausschalten, das Laufwerk abziehen und den Pi mit der GALAXIO-Karte starten.</div>');
   });
   if(step==='start'&&androidToken){
     const token=androidToken;
     androidToken='';
     return request({action:'android-boot',confirm:'yes',token},()=>menu('Android','Der Pi startet neu. Lass das Android-Laufwerk angeschlossen.',[done]));
   }
   androidToken='';
   if(step==='guide')return menu('Android vorbereiten','1. Sichere deine Daten. Verwende ein eigenes USB-Laufwerk mit einem passenden Android für den Pi 5. Das Schreiben des Abbilds löscht dieses Laufwerk.',
     [back,done],'<div class="local-note">2. Aktiviere in der config.txt des Android-Laufwerks dtoverlay=android-usb. Teste den ersten Start ohne SD-Karte. Schalte den Pi anschließend ganz aus.</div>'+
     '<div class="local-note">3. Starte GALAXIO von der microSD. Schließe nur das Android-Laufwerk als USB-Speicher an. Die Anleitung und das Prüfprogramm findest du unter github.com/NexoWatt/ZOCKO im Ordner os/android.</div>');
   menu('Android auf dem Pi 5','Android läuft als eigenes Betriebssystem direkt auf dem Pi 5. Du brauchst ein vorbereitetes Android-USB-Laufwerk und GALAXIO auf der microSD.',
     [['games:android:check','Android-Laufwerk prüfen'],['games:android:guide','Vorbereitung und erster Start'],home,done],
     '<div class="local-note">Experimentell · Pi 5 Model B mit Bootloader ab 14.01.2025. Installiere die GALAXIO-APK unter Android. Die Wiedergabe geschützter Videos ist dort nicht garantiert. Verwende ein eigenes Laufwerk für Android.</div>');
 }
 function lookup(){
   menu('Steam-Spiel prüfen','Gib die App-ID aus der Steam-Adresse ein. Für store.steampowered.com/app/730/ ist das 730.',
     [['free:hub','Steam in GALAXIO'],done],
     '<input type="text" inputmode="numeric" id="steam-game-id" maxlength="10" aria-label="Steam-App-ID" placeholder="Steam-App-ID" autocomplete="off">'+
     '<div class="game-numbers">'+[1,2,3,4,5,6,7,8,9,0].map(n=>btn('games:digit:'+n,n+'','plain')).join('')+
     btn('games:find','OK','main')+btn('games:digit:⌫','⌫','plain')+'</div>');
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
   if(cmd==='more')return more();
   if(cmd==='ports')return window.zockoPorts.action(value);
   if(cmd==='graphics')return graphics(value.slice(9));
   if(cmd==='boost')return tune(value.slice(6));
   if(cmd==='tune'&&Object.hasOwn(changes,id))return tune(value.slice(6+id.length),changes[id]);
   if(cmd==='meter'&&['on','off'].includes(id))return graphics(value.slice(7+id.length),undefined,id==='on');
   if(cmd==='profile'&&Object.hasOwn(profiles,id))return graphics(value.slice(9+id.length),id);
   if(cmd==='android')return androidBoot(id);
   if(cmd==='lookup')return lookup();
   if(cmd==='digit'||cmd==='find'){
     const input=modal.querySelector('#steam-game-id');
     if(!input)return lookup();
     if(cmd==='find'){
       const value=input.value.trim();
       if(!/^[1-9]\d{0,9}$/.test(value)||Number(value)>=4294967295)return show('Bitte eine gültige Steam-App-ID eingeben.');
       return requirements(value,false);
     }
     if(id==='⌫')input.value=input.value.slice(0,-1);
     else if(/^\d$/.test(id)&&input.value.length<10)input.value+=id;
     return;
   }
   if(cmd==='requirements'||cmd==='fetch')return requirements(id,cmd==='fetch');
   if(['linux','zocko','native'].includes(cmd))return nativeList(cmd,id);
   if(cmd==='arm'||cmd==='arm-details')return request({action:'games-status'},r=>arm(r,cmd==='arm-details'));
   if(cmd==='windows'||cmd==='exe')return request({action:'games-status'},r=>windows(r,cmd==='exe'?id:'',cmd==='windows'&&/^\d+$/.test(id)?+id:0));
   if(cmd==='proton')return menu('Windows mit Proton','Starte Steam und wähle in den Eigenschaften des Spiels unter Kompatibilität eine ARM64-Proton-Version. Für eine eigene EXE wähle zuerst „Steam-fremdes Spiel hinzufügen“. Steam lädt Proton. Grafikleistung, Kopierschutz oder Anti-Cheat können den Start verhindern.',[['games:arm','Steam und Proton prüfen'],home]);
   if(cmd==='steam'||cmd==='steam-library')return startSteam(cmd==='steam-library');
   if(cmd==='setup'&&id==='fex')return menu('FEX herunterladen?',
     'GALAXIO lädt mehrere Gigabyte für Linux-x86-Spiele. Beende Steam vorher.',
     [['games:arm-details','Zurück'],['games:confirm:fex','Herunterladen']]);
   if(cmd==='setup'&&id==='wine')return menu('Download bestätigen',
     'Wine und seine Laufzeiten kommen als Community-Paket von Flathub. Dazu werden mehrere Gigabyte auf dem Startmedium benötigt.',
     [home,['games:confirm:wine','Herunterladen']]);
   if(cmd==='confirm'&&['arm','wine','fex'].includes(id))return request({action:'games-'+id,confirm:'yes'},r=>running(r,false,id==='wine'?'windows':'arm'));
   if(cmd==='cancel')return request({action:'native-cancel'},()=>menu(title,'Abbruch angefordert.',[home,done]));
   if(valid(id)){
     if(cmd==='usb')return request({action:'rom-usb-open'},()=>nativeList('zocko',id));
     if(cmd==='play'||cmd==='run')return request(cmd==='play'?{action:'native-play',id}:{action:'games-exe',id,confirm:'yes'},()=>{
       close();
     });
     if(cmd==='uninstall')return request({action:'native-status'},r=>{
       const game=r.games.find(g=>g.id===id&&g.installed);
       if(id==='aschorbit'&&!game&&!r.busy)return nativeList('zocko',id);
       if(r.busy||!game)return menu('Löschen nicht möglich','Bitte die Bibliothek neu laden und erneut versuchen.',[done]);
       menu(game.name,removal(game),
         [['dismiss','Abbrechen'],['games:yes-remove:'+id,'Deinstallieren']]);
     });
     if(cmd==='install'||cmd==='remove')return request({action:'native-status'},r=>{
       const game=r.games.find(g=>g.id===id);
       if(!game)return id.startsWith('zg-')?absent():selection();
       const remove=cmd==='remove',cloud=!remove&&onlinePackage(game);
       if(!remove&&game.usbGame&&!packageReady(game))return nativeList('zocko',id);
       if(usbTitle(game)&&!remove&&!game.installSpace)return nativeList('zocko',id);
       if(game.source==='ZOCKO'&&!remove&&(locked(game)||!game.available||(!game.packageAvailable&&!cloud)||(game.installed&&!game.updateAvailable)))return nativeList('zocko',id);
       const install=game.source==='ZOCKO'?
         (cloud?'GALAXIO lädt das Spielpaket aus dem Internet, prüft es':'GALAXIO prüft das Spielpaket')+
           ' und installiert Version '+game.version+' auf dem Datenlaufwerk. Du brauchst '+game.mb+' MiB freien Platz. Deine Spielstände bleiben erhalten.':
         game.source+' · '+game.mb+' MiB freier Platz nötig. Das Spiel und seine Laufzeit werden aus dem Internet geladen.';
       const label=remove?'Entfernen':game.updateAvailable?(cloud?'Herunterladen und aktualisieren':'Aktualisieren'):
         cloud?'Herunterladen und installieren':'Installieren';
       const packageInstall=!remove&&packageTitle(game);
       const details=packageInstall?(game.freeTest===true?'Kostenlose Testfassung für diese Beta. ':'')+
           'GALAXIO prüft das Spielpaket und '+(game.updateAvailable?
           'aktualisiert '+game.installedVersion+' auf '+game.version:'installiert Version '+game.version)+
           ' auf deinem Gerät. Du brauchst '+game.mb+' MiB freien Platz. Deine Spielstände bleiben erhalten.':'';
       menu(game.name,remove?removal(game):details||install,
         [['games:native:'+id,'Zurück'],['games:yes-'+(cloud?'download':cmd)+':'+id,label]]);
       if(!remove&&!cloud)approval.set(modal.firstChild,{id,token:packageInstall?game.packageToken:null});
     });
     if(cmd==='yes-download')return request({action:'native-install',id,confirm:'download'},r=>running(r,true,'native:'+id));
     if(cmd==='yes-install'){
       const pending=approval.get(modal.firstChild);
       if(modal.hidden||!pending||pending.id!==id||(!pending.token&&id.startsWith('zg-')))return;
       approval.delete(modal.firstChild);
       return request({action:'native-install',id,confirm:'yes',...(pending.token?{token:pending.token}:{})},r=>running(r,true,'native:'+id));
     }
     if(cmd==='yes-remove')return request({action:'native-remove',id,confirm:'yes'},r=>running(r,true,'native:'+id));
   }
   selection();
 }
 return {action,entries,open,options,tuning,watchSteam,syncSteam,linuxOption,cover,coverList,learnCovers,usbTitle,usbState,packageTitle,packageReady,packageState};
})();
