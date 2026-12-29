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
 // Only map known editions to our local package recipes. A Play ID alone
 // cannot authorize an installation or imply that an Android game will run.
 function playOption(game){
   if(game?.id!=='game_openttd'||game.playId!=='org.openttd.sdl')return;
   const installed=!!get('zlocal:native:openttd');
   return {installed,button:installed?['games:play:openttd','Auf ZOCKO spielen']:
     ['games:native:openttd','Auf ZOCKO installieren']};
 }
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
   if(!r?.ok){
     const retry=['games-arm','games-fex','games-status'].includes(data.action)&&!pc();
     return menu(title,r?.error||'Prüfung fehlgeschlagen. Versuche es erneut.',[retry?['games:arm','Neu prüfen']:home,done]);
   }
   handler(r);
 }
 // After a client launch or handoff, rescan once on return. Do not poll
 // Steam or walk the ROM library in the background while someone plays.
 let steamRevision=0, armObserver=0;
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
   const setup=!native&&back==='arm', revision=setup?++armObserver:0;
   const visible=()=>current===modal.firstChild&&!modal.hidden;
   const expired=()=>setup?revision!==armObserver:!visible();
   const check=async()=>{
     if(expired())return;
     if(setup&&!document.hasFocus()){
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
     if(setup){
       // Dismissing progress must not prevent the Steam shortcut from
       // appearing. Never reopen the dialog or launch the client here.
       if(visible())arm(item);
       if(item.arm?.ready&&!item.failed){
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
       item.games?.find(g=>g.id===item.current&&g.installed&&valid(g.id));
     menu(title,item.message||'Vorgang beendet.',[
       ...(installed?[['games:play:'+installed.id,'Jetzt spielen']]:[]),
       ['games:'+back,back.startsWith('native:')?'Zum Spiel':'Zur Liste'],home,done]);
   };
   setTimeout(check,900);
 }
 function running(r,native,back){
   menu('Einrichtung',r.message,[['dismiss','Im Hintergrund laden'],...(native?[['games:cancel','Abbrechen']]:[])],
     '<progress aria-label="Fortschritt" max="100"></progress>');
   observe(native,back);
 }
 function selection(){
   menu(title,'Was möchtest du einrichten?',[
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
     const edition=id==='openttd'?'Linux-Version für dieses ZOCKO-Gerät. Kein Google-Konto nötig.':'';
     menu(game.name,[edition,game.detail,game.reason].filter(Boolean).join(' '),[...actions,back,home],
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
     info='ZOCKO lädt Steam von Valve und die Debian-Laufzeit auf deinen Pi. Die Pi-Version ist experimentell.';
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
 const graphicsKey=a=>steamId(a)?'steam:'+steamId(a):/^(zlocal:(native|exe)|rom|pack):/.test(a?.id)?a.id:'';
 function options(a,internal){
   const list=[];
   if(premium.active()&&premiumSaves.supports(a))list.push(['premium:saves:title:'+a.id,'Spielstandverlauf']);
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
     const buttons=Object.entries(profiles).map(([m,name])=>['games:profile:'+m+':'+id,(!r.proActive&&m===r.mode?'✓ ':'')+name]);
     if(premium.active()&&r.proSupported)buttons.push(['premium:graphics:title:'+id,(r.proActive?'✓ ':'')+'Grafik Pro']);
     if(typeof r.meter==='boolean')buttons.push(['games:meter:'+(r.meter?'off':'on')+':'+id,'FPS '+(r.meter?'ausblenden':'anzeigen')]);
     menu(a.name,custom?'N64 · Spezialprofil aktiv':r.summary,[...buttons,['quality:title:'+id,'Zum Spielprofil'],done],
       facts([['Auswahl',r.proActive?'Grafik Pro':profiles[r.mode]],['Beim Start',custom?'N64 · Bild und Ton':r.label]])+
       '<div class="local-note">'+esc(r.device)+'</div><div class="local-note">'+esc(custom?'Eine neue Grafikauswahl ersetzt das N64-Spezialprofil.':r.note)+'</div>'+
       (r.meter?'<div class="local-note">Ab dem nächsten Start für dieses Spiel bis zum Neustart. Die Anzeige zählt auch wiederholt ausgegebene Spielbilder.</div>':''));
   });
 }
 // The Pi container and the one-shot USB boot use unrelated host actions.
 const androidPi=()=>host==='linux'&&hub.profile().arch==='arm64'&&/Raspberry Pi 5\b/.test(hub.profile().model);
 const droidTitle='Android auf dem Pi 5', droidBack=['games:droid','Zurück'];
 const droidUsb=['games:android','Android per USB'];
 const droidHelp='Android ist hier nicht Google-zertifiziert. Google kann die Anmeldung sperren. Spiele, DRM und Controller funktionieren nicht immer. Halte Maus oder Tastatur bereit.';
 const droidNote=text=>'<div class="local-note">'+esc(text)+'</div>';
 const droidSpace=r=>r.freeMiB.toLocaleString('de-DE')+' MiB frei · '+r.requiredMiB.toLocaleString('de-DE')+' MiB für die Einrichtung nötig';
 function droidFailure(r){
   menu(droidTitle,r?.error||r?.message||'Android-Status nicht erreichbar.',[['games:droid','Neu prüfen'],droidUsb,done]);
 }
 function droidView(r,low){
   let info,extra='',options=[];
   if(!r.available){
     info='Android ohne Neustart ist hier nicht verfügbar. Du kannst weiterhin ein eigenes USB-Laufwerk vorbereiten.';
     options=[['games:droid','Neu prüfen'],droidUsb];
   }else if(['installing','starting','stopping'].includes(r.state)){
     info={installing:'Android wird installiert. Du kannst das Fenster schließen. Starte Android anschließend hier.',
       starting:'Android startet im Hintergrund. Die erste Einrichtung kann einige Minuten dauern.',
       stopping:'Android wird beendet. Deine Daten bleiben auf dem Pi.'}[r.state];
     if(r.state==='installing')extra='<progress aria-label="Android installieren" max="100"></progress>';
   }else if(r.state==='running'){
     info=!r.session?'Android läuft. Warte, bis die Oberfläche bereit ist.':
       'Öffne für die erste Einrichtung Android im Vollbild. Mit Home kommst du zurück zu ZOCKO.';
     if(r.session){
       options.push(['games:droid:show','Android öffnen']);
       if(r.store)options.push(['games:droid:store','Play Store öffnen']);
       else extra=droidNote('Kein Play Store erkannt. Prüfe die Einrichtung direkt in Android.');
       options.push(['games:droid:apps','Installierte Apps'],['games:droid:google','Google-Anmeldung prüfen']);
     }
     extra+=droidNote(droidHelp);
     options.push(['games:droid:stop','Android beenden']);
   }else if(r.installed){
     info='Android startet nur auf Wunsch und läuft neben ZOCKO im Hintergrund.';
     options.push(['games:droid:start',r.state==='error'?'Erneut starten':'Android starten']);
     if(r.state==='error')options.push(['games:droid:stop','Android beenden']);
     extra=droidNote(droidHelp);
   }else{
     info='Mit Waydroid läuft Android im Hintergrund auf deinem Pi. Du brauchst weder einen Neustart noch ein USB-Laufwerk.';
     options=[low?['os:ota-storage','Speicherplatz prüfen']:['games:droid:install','Download prüfen'],droidUsb];
     extra=droidNote(droidHelp);
   }
   menu(droidTitle,info,[...options,done],'<div class="local-note" data-droid-status role="status"></div>'+extra);
 }
 const registration='www.google.com/android/uncertified';
 const gsfNotice='Die GSF-ID kennzeichnet diese Android-Installation. ZOCKO zeigt sie nur lokal an, speichert sie nicht und sendet sie nicht an Google.';
 async function googleHelp(step){
   // The running session exposes only the help screen. Reading the ID needs
   // a second, explicit choice while the privacy notice is still visible.
   if(modal.hidden||!modal.querySelector('[data-action="games:droid:'+step+'"]'))return;
   if(step==='google')return menu('Google-Anmeldung prüfen',
     'Google kann die Anmeldung auf Geräten ohne Zertifizierung ablehnen. Am Handy kannst du die GSF-ID unter '+registration+' in deinem Google-Konto selbst registrieren. Das Gerät erhält dadurch keine Google-Zertifizierung.',
     [droidBack,['games:droid:gsf','Geräte-ID anzeigen']],droidNote(gsfNotice));
   menu('Google-Anmeldung prüfen','Geräte-ID wird lokal gelesen …',[droidBack]);
   const panel=modal.firstChild;
   let result;
   try{result=await hostAPI('os',{action:'droid-gsf',confirm:'yes'})}catch{}
   if(modal.hidden||modal.firstChild!==panel)return;
   if(!result?.ok||typeof result.gsfId!=='string'||!/^\d{1,20}$/.test(result.gsfId))
     return menu('Geräte-ID nicht verfügbar','Öffne zuerst Android und warte, bis die Google-Dienste gestartet sind.',
       [droidBack,['games:droid:gsf','Erneut versuchen']],droidNote(gsfNotice));
   menu('GSF-ID für Google','Öffne die Seite am Handy und trage die ID bei Bedarf selbst in deinem Google-Konto ein.',
     [droidBack,done],'<div class="zp-check"><div><strong class="zp-code"></strong>'+droidNote(registration)+'</div></div>'+
       droidNote('Warte nach der Registrierung ein paar Minuten. Beende Android hier in ZOCKO und starte es erneut.'));
   const box=modal.querySelector('.zp-check');
   box.querySelector('strong').textContent=result.gsfId;
   // The local service encodes only the constant registration page. Never
   // put the ID in a URL, a button, the browser history or local storage.
   if(typeof result.qr==='string'&&/^iVBORw0KGgo[A-Za-z0-9+/]{20,90000}={0,2}$/.test(result.qr)){
     const image=document.createElement('img');
     image.alt='Google-Registrierung ohne Geräte-ID';
     image.style.height='min(29vh,47vw)';
     image.src='data:image/png;base64,'+result.qr;
     box.prepend(image);
     box.querySelector('.local-note').append(document.createElement('br'),'Der QR-Code enthält nur die Adresse.');
   }
 }
 // Keep focus on the same button while progress changes. A dismissed or
 // replaced panel owns no further polls and cannot reopen itself on reply.
 async function droid(step){
   if(!androidPi())return;
   if(step==='google'||step==='gsf')return googleHelp(step);
   if(step==='stop')return menu('Android beenden?','Alle Android-Apps schließen. Speichere zuerst deinen Fortschritt. Installierte Apps und Daten bleiben erhalten.',
     [droidBack,['games:droid:yes-stop','Android beenden']]);
   if(step==='install')return menu('Android herunterladen?','ZOCKO lädt 1,47 GB von Waydroid über SourceForge. Android-Apps und Daten bleiben separat auf der Datenpartition des Pi gespeichert.',
     [droidBack,['games:droid:yes-install','Herunterladen und installieren']],droidNote(droidHelp));
   if(step==='apps'){
     const origin=modal.firstChild;
     await refresh();
     if(origin!==modal.firstChild||modal.hidden)return;
     if(!play.local())return droidFailure({message:'Die App-Liste ist noch nicht verfügbar. Prüfe die Android-Sitzung.'});
     close();
     if(tab!==7)changePage(7);
     return play.action('installed');
   }
   const confirm=step==='yes-install'||step==='yes-stop';
   if(confirm&&!modal.querySelector('[data-action="games:droid:'+step+'"]'))return;
   if(step&&!confirm&&!['start','store','show'].includes(step))return;
   menu(droidTitle,'Android · Experimentell · Bitte warten …',[done]);
   let panel=modal.firstChild,last='';
   const visible=()=>panel===modal.firstChild&&!modal.hidden;
   if(step){
     const body=confirm?{action:'droid-'+step.slice(4),confirm:'yes'}:{action:'droid-'+step};
     let result;
     try{result=await hostAPI('os',body)}catch{}
     if(!visible())return;
     if(!result?.ok)return droidFailure(result);
     if(step==='show'||step==='store')return close();
   }
   async function poll(){
     if(!visible())return;
     let r;
     try{r=await hostAPI('os',{action:'droid-status'})}catch{}
     if(!visible())return;
     if(!r?.ok||!['missing','installing','ready','starting','running','stopping','error'].includes(r.state)||
        !Number.isInteger(r.freeMiB)||!Number.isInteger(r.requiredMiB))return droidFailure(r);
     const busy=['installing','starting','stopping'].includes(r.state);
     const low=r.freeMiB<r.requiredMiB;
     const key=[r.available,r.state,r.installed,r.session,r.store,low].join(':');
     if(key!==last){
       // A session change invalidates both the store tile and the
       // consent-based app list. Never rescan on each progress update.
       if(!busy&&play.local()!==r.session){
         await refresh();
         if(!visible())return;
         if(tab===7)render(true);
       }
       droidView(r,low);
       panel=modal.firstChild;
       last=key;
     }
     const bar=panel.querySelector('progress');
     if(bar)bar.value=r.progress;
     panel.querySelector('[data-droid-status]').textContent=['Waydroid · Experimentell',bar?r.progress+' %':'',r.message,
       r.available&&!r.installed&&!bar?droidSpace(r):''].filter(Boolean).join(' · ');
     if(r.available)setTimeout(poll,busy||r.state==='running'&&!r.session?1300:4500);
   }
   return poll();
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
     [['games:android:check','Android-Laufwerk prüfen'],['games:android:guide','Vorbereitung und erster Start'],
       ...(androidPi()?[['games:droid','Ohne Neustart · Waydroid']]:[]),home,done],
     '<div class="local-note">Experimentell · Pi 5 Model B mit Bootloader ab 14.01.2025. Installiere die ZOCKO-APK unter Android. Google Play und die Wiedergabe geschützter Videos sind dort nicht garantiert. Verwende ein eigenes Laufwerk für Android.</div>');
 }
 function lookup(){
   menu('Steam-Spiel prüfen','Gib die App-ID aus der Steam-Adresse ein. Für store.steampowered.com/app/730/ ist das 730.',
     [['free:hub','Steam in ZOCKO'],done],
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
   if(cmd==='meter'&&['on','off'].includes(id))return graphics(value.slice(7+id.length),undefined,id==='on');
   if(cmd==='profile'&&Object.hasOwn(profiles,id))return graphics(value.slice(9+id.length),id);
   if(cmd==='android')return androidBoot(id);
   if(cmd==='droid')return droid(id);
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
   if(['linux','native'].includes(cmd))return nativeList(cmd,id);
   if(cmd==='arm'||cmd==='arm-details')return request({action:'games-status'},r=>arm(r,cmd==='arm-details'));
   if(cmd==='windows'||cmd==='exe')return request({action:'games-status'},r=>windows(r,cmd==='exe'?id:'',cmd==='windows'&&/^\d+$/.test(id)?+id:0));
   if(cmd==='proton')return menu('Windows mit Proton','Starte Steam und wähle in den Eigenschaften des Spiels unter Kompatibilität eine ARM64-Proton-Version. Für eine eigene EXE wähle zuerst „Steam-fremdes Spiel hinzufügen“. Steam lädt Proton. Grafikleistung, Kopierschutz oder Anti-Cheat können den Start verhindern.',[['games:arm','Steam und Proton prüfen'],home]);
   if(cmd==='steam'||cmd==='steam-library')return startSteam(cmd==='steam-library');
   if(cmd==='setup'&&id==='fex')return menu('FEX herunterladen?',
     'ZOCKO lädt mehrere Gigabyte für Linux-x86-Spiele. Beende Steam vorher.',
     [['games:arm-details','Zurück'],['games:confirm:fex','Herunterladen']]);
   if(cmd==='setup'&&id==='wine')return menu('Download bestätigen',
     'Wine und seine Laufzeiten kommen als Community-Paket von Flathub. Dazu werden mehrere Gigabyte auf dem Startmedium benötigt.',
     [home,['games:confirm:wine','Herunterladen']]);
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
 return {action,entries,open,options,watchSteam,syncSteam,playOption,androidPi};
})();
