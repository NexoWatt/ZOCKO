// ZOCKO OS only. Installation and actual disc starts are always rechecked by the host.
const osConsoles=(()=>{
 let devices={};
 const names={xbox:'Xbox · xemu',xbox360:'Xbox 360 · Xenia Canary'};
 const isXbox=id=>Object.hasOwn(names,id);
 const choice=id=>{
   if(!isXbox(id)||!devices[id]?.ready)return [];
   const key=id==='xbox'?'xemu':'xenia';
   return [{id:key,key,name:names[id]}];
 };
 function status(id){
   const d=devices[id];
   if(!d)return 'Prüfen';
   if(!d.available)return 'Auf diesem Gerät gesperrt';
   if(d.ready)return id==='xbox'?'xemu · Test':'Xenia Canary · Test';
   return d.installed?'Einrichtung prüfen':'Einrichten';
 }
 function list(){
   const ps1=installedCores.has('pcsx_rearmed'),ps2=installedCores.has('play');
   const labels=['PS1 · '+(ps1?'PCSX-ReARMed':'Kern prüfen'),'PS2 · '+(ps2?'Play!':'Kern prüfen')];
   return dialog('PlayStation und Xbox','Wähle die Konsole. Die Anzeige prüft die Einrichtung auf diesem Gerät. Die Geschwindigkeit hängt vom Spiel ab.',[
     ['retro:system:psx',labels[0]],['retro:system:ps2',labels[1]],
     ['os:consoles:xbox','Xbox · '+status('xbox')],['os:consoles:xbox360','Xbox 360 · '+status('xbox360')],
     ['os:roms','Spiele übertragen'],['dismiss','Schließen']]);
 }
 function detail(id,data){
   const d=devices[id];
   if(!d)return dialog(names[id],data.error||'Einrichtung konnte nicht geprüft werden.');
   const original=id==='xbox', games=nativeGames.filter(a=>a.system===id);
   const actions=[];
   if(d.ready){
     for(const a of games.slice(0,4))actions.push(['retro:launch:'+a.id,a.name+' spielen']);
     if(games.length>4)actions.push(['retro:tab:0','Alle Spiele']);
   }
   if(d.available)actions.push(['os:consoles:confirm:'+id,d.installed?'Einrichtung erneuern':'Emulator einrichten']);
   const files=original?' Eigene XISO-Datei (.iso) in ROMs/xbox/. Für die erste Einrichtung kopiere mcpx_1.0.bin, bios.bin und xbox_hdd.qcow2 nach BIOS/xbox/ auf der ZOCKO-Karte.':' Eigene ISO-Datei in ROMs/xbox360/.';
   const message=[data.message,d.detail,d.available?files:'',d.ready&&!games.length?'Noch keine Spiele gefunden.':''].filter(Boolean).join(' ');
   if(d.available)actions.push(['os:roms','Spiele übertragen']);
   actions.push(['os:consoles:'+id,'Neu prüfen'],['os:consoles','Konsolen'],['dismiss','Zurück']);
   dialog(names[id],message,actions);
 }
 function show(cmd){
   const [step,subject]=cmd.split(':');
   const start=step==='install', ask=step==='confirm';
   const id=(ask||start)?subject:step;
   if(id&&!isXbox(id))return;
   if(ask){
     const pi=hub.profile().arch==='arm64';
     const what=id==='xbox'?'ZOCKO lädt xemu von Flathub und übernimmt die eigene Festplattenkopie bei der ersten Einrichtung.':'ZOCKO lädt die Laufzeit von Flathub und Xenia Canary von GitHub.';
     return dialog(names[id]+' einrichten?',what+' Die Einrichtung braucht Internet und freien Speicher. Spiele und Firmware sind nicht enthalten.'+
       (pi?' Auf dem Pi 5 ist xemu ein Versuch mit CPU-Grafik. Rechne mit sehr langsamer Wiedergabe.':' Die Emulation ist experimentell.'),
       [['dismiss','Abbrechen'],['os:consoles:install:'+id,'Herunterladen und einrichten']]);
   }
   const req=start?{action:'xbox-install',system:id,confirm:'yes'}:{action:'xbox-status'};
   return osRequest(req,names[id]||'PlayStation und Xbox','Einrichtung wird geprüft …',async data=>{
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
