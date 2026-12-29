// ZOCKO OS only. The host rechecks each disc and its emulator on launch.
const osConsoles=(()=>{
 let devices={};
 const names={xbox:'Xbox',xbox360:'Xbox 360'};
 const engine=id=>devices[id]?.engine||(id==='xbox'?'xemu':'Xenia Canary');
 const title=id=>names[id]+' · '+engine(id);
 const isXbox=id=>Object.hasOwn(names,id);
 const choice=id=>{
   if(!isXbox(id)||!devices[id]?.ready)return [];
   const key=id==='xbox'?'xemu':'xenia';
   return [{id:key,key,name:title(id),armEngine:devices[id].arm?(id==='xbox'?'xemu':'xenia_edge'):null}];
 };
 function status(id){
   const d=devices[id];
   if(!d)return 'Prüfen';
   if(!d.available)return 'Auf diesem Gerät gesperrt';
   if(d.ready)return engine(id)+' · Bereit';
   if(d.arm)return d.installed?'Startdateien prüfen':'Systemupdate prüfen';
   return d.installed?'Einrichtung prüfen':'Einrichten';
 }
 function list(){
   const ps1=installedCores.has('pcsx_rearmed'),ps2=installedCores.has('play');
   const labels=['PS1 · '+(ps1?'Direkt spielen':'Kern prüfen'),'PS2 · '+(ps2?'Direkt spielen':'Kern prüfen')];
   return dialog('PlayStation und Xbox','Wähle die Konsole, um deine Spiele zu starten. '+(ps1&&ps2?'PCSX ReARMed für PS1 und Play! für PS2 sind integriert. ':'')+
     'Je nach Spiel können eigene Systemdateien nötig sein.',[
     ['retro:system:psx',labels[0]],['retro:system:ps2',labels[1]],
     ['os:consoles:xbox','Xbox · '+status('xbox')],['os:consoles:xbox360','Xbox 360 · '+status('xbox360')],
     ['os:consoles:sony','PS4 / PS5 · Store und Bibliothek'],
     ['os:consoles:microsoft','Xbox One / Series · Store und Cloud'],
     ['os:roms','Spiele übertragen'],['dismiss','Schließen']]);
 }
 // Purchases and sign-in stay in the provider's browser session. Never
 // infer ownership or mark a catalog visit as an installed local ROM.
 const sites=new Map([
   ['shop_ps','https://store.playstation.com/de-de/'],
   ['ps_library','https://library.playstation.com/recently-purchased'],
   ['ps_download','https://www.playstation.com/de-de/support/games/find-download-games-ps-store/'],
   ['shop_xbox','https://www.xbox.com/de-DE/games/browse'],
   ['xbox_owned','https://play.xbox.com/de-de/gallery/buy-and-stream'],
   ['xbox_compat','https://www.xbox.com/de-de/games/backward-compatibility']
 ]);
 const back=[['os:consoles','Konsolen'],['dismiss','Schließen']];
 function store(sony){
   if(sony)return dialog('PlayStation · PS4 und PS5',
     'Du brauchst eine eigene passende Konsole. Kaufe die richtige Version bei Sony. Wähle unter „Gekauft“ die Konsole für den Download. Das Spiel läuft dort. Auf ZOCKO spielst du per Chiaki, einem unabhängigen Remote-Play-Client. Der Kauf liefert keine PS1- oder PS2-Datei.',[
       ['os:consoles:web:shop_ps','1 · PlayStation Store öffnen'],
       ['os:consoles:web:ps_library','2 · Gekauft · Auf Konsole laden'],
       ['remote:start:chiaki','3 · Remote Play starten'],
       ['remote:help:chiaki','Konsole koppeln'],
       ['os:consoles:web:ps_download','Download-Hilfe von Sony'],...back]);
   return dialog('Xbox · One und Series',
     'Prüfe zuerst die Edition, das unterstützte Gerät und ein mögliches Abo. Ausgewählte Käufe lassen sich über die Cloud spielen. Für Remote Play brauchst du deine eigene Xbox. Der Xbox-360-Store ist geschlossen. Ein Store-Kauf liefert keine ISO für xemu oder Xenia.',[
       ['os:consoles:web:xbox_owned','Vor dem Kauf · Streambare Spiele'],
       ['os:consoles:web:xbox_compat','Abwärtskompatibilität prüfen'],
       ['os:consoles:web:shop_xbox','Xbox Store öffnen'],
       ['os:consoles:cloud','Xbox Cloud Gaming starten'],
       ['remote:start:xboxremote','Eigene Xbox · Remote Play'],
       ['remote:help:xboxremote','Konsole koppeln'],...back]);
 }
 async function startSite(step,subject){
   const web=step==='web', dashboard=step==='dashboard';
   if(web&&!sites.has(subject))return;
   if(dashboard&&!devices.xbox?.ready)return show('xbox');
   if(!dashboard&&!online)return dialog('Keine Verbindung','Verbinde ZOCKO mit dem Internet.',back);
   try{
     if(!web&&!await osSessions.guard(dashboard?'console:xbox':'screen:xbox'))return;
     const res=web?await hostAPI('browser',{url:sites.get(subject)}):
       await hostAPI('launch',{id:dashboard?'console:xbox':'screen:xbox'});
     if(!res.ok)throw Error(res.error);
     // Keep the next step visible when the player returns from a store.
     if(dashboard)close();
   }catch(e){dialog('Start fehlgeschlagen',e.message||'Prüfe deine Einrichtung.',back)}
 }
 function detail(id,data){
   const d=devices[id];
   if(!d)return dialog(names[id],data.error||'Einrichtung konnte nicht geprüft werden.');
   const original=id==='xbox', games=nativeGames.filter(a=>a.system===id);
   const actions=[];
   if(d.ready){
     for(const a of games.slice(0,4))actions.push(['retro:launch:'+a.id,a.name+' spielen']);
     if(games.length>4)actions.push(['retro:select:'+id,'Alle Spiele']);
     if(original)actions.push(['os:consoles:dashboard','Xbox ohne Disc starten']);
   }
   if(d.available&&!d.arm)actions.push(['os:consoles:confirm:'+id,d.installed?'Einrichtung erneuern':'Emulator einrichten']);
   if(d.arm&&d.available&&!d.installed)actions.push(['os:ota-status','Softwareupdate prüfen']);
   const files=original?'Eigene XISO-Datei (.iso) in ROMs/xbox/. '+(d.arm?
     'Für den ersten Start brauchst du deine eigenen Dateien mcpx_1.0.bin und bios.bin in BIOS/xbox/ auf der Karte. Ohne xbox_hdd.qcow2 legt xemu eine Festplatte mit freiem Dashboard an.':
     d.ready?'':'Kopiere mcpx_1.0.bin, bios.bin und xbox_hdd.qcow2 nach BIOS/xbox/ auf der Karte.'):'Eigene ISO-Datei in ROMs/xbox360/.';
   const message=[data.message,d.arm&&d.installed?engine(id)+' ist integriert.':'',d.detail,d.available?files:'',
                  d.ready&&!games.length?'Noch keine Spiele gefunden.':''].filter(Boolean).join(' ');
   if(d.ready&&games.length&&d.arm)actions.push(['room:games:'+id,'Grafik und Spieloptionen']);
   if(d.available)actions.push(['os:bt','Controller'],['os:audio','Ton'],['os:roms','Spiele übertragen'],['os:rom-drive','USB-Spielespeicher']);
   actions.push(['os:consoles:microsoft','Xbox Store und Cloud'],['os:consoles:'+id,'Neu prüfen'],...back);
   dialog(title(id),message,actions);
 }
 function show(cmd){
   const [step,subject]=cmd.split(':');
   if(step==='sony'||step==='microsoft')return store(step==='sony');
   if(['web','dashboard','cloud'].includes(step))return startSite(step,subject);
   const start=step==='install', ask=step==='confirm';
   const id=(ask||start)?subject:step;
   if((id||start||ask)&&!isXbox(id))return;
   if((start||ask)&&(!devices[id]?.available||devices[id].arm))return show(id);
   if(ask){
     const what=id==='xbox'?'ZOCKO lädt xemu von Flathub und übernimmt die eigene Festplattenkopie bei der ersten Einrichtung.':'ZOCKO lädt die Laufzeit von Flathub und Xenia Canary von GitHub.';
     return dialog(title(id)+' einrichten?',what+' Spiele und Firmware sind nicht enthalten. Die Emulation ist experimentell.',
       [['dismiss','Abbrechen'],['os:consoles:install:'+id,'Herunterladen und einrichten']]);
   }
   const req=start?{action:'xbox-install',system:id,confirm:'yes'}:{action:'xbox-status'};
   return osRequest(req,names[id]||'PlayStation und Xbox','Konsolen und Dateien werden geprüft …',async data=>{
     if(data.busy){
       dialog('Emulator einrichten',data.message||'Installation läuft …',[['dismiss','Im Hintergrund']]);
       const pending=modal.firstChild;
       setTimeout(()=>{if(!modal.hidden&&modal.firstChild===pending)show(id||'')},2000);
       return;
     }
     devices=data.devices||{};
     const current=modal.firstChild;
     if(id&&devices[id]?.ready)await refresh();
     if(!modal.hidden&&current===modal.firstChild)id?detail(id,data):list();
   });
 }
 return {isXbox,choice,status,show,sync(data){devices=data||{}}};
})();
