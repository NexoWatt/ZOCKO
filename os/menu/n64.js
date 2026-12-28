// A per-game choice for Mupen64Plus-Next, never sent to other emulators.
const osN64=(()=>{
 const core='mupen64plus_next',key='retroarch@'+core;
 const labels={auto:'Standard',video:'Bildhilfe',cpu:'CPU-Test'};
 const supports=a=>host==='linux'&&a?.system==='n64'&&/^rom:[a-f0-9]{32}$/.test(a.id)&&installedCores.has(core);
 const preference=id=>'n64.mode.'+id;
 function mode(id){
   const value=read(preference(id),'auto');
   return Object.hasOwn(labels,value)?value:'auto';
 }
 function settings(a,em){
   return supports(a)&&em.core===core?{n64:mode(a.id)}:{};
 }
 async function archives(id,page=0){
   const back=['os:downloads','Zu Downloads'];
   dialog('N64-Archive',id?'Das Archiv wird geprüft …':'Downloads werden gesucht …',[['dismiss','Schließen']]);
   const panel=modal.firstChild;
   let r;
   try{r=await hostAPI('os',id?{action:'n64-import',id}:{action:'rom-inbox'})}catch{}
   if(r?.ok&&id){await refresh();render(true)}
   if(modal.hidden||modal.firstChild!==panel)return;
   if(!r?.ok)return dialog('N64-Archive',r?.error||'Download konnte nicht geprüft werden.',[back]);
   if(id)return dialog('N64-Spiel hinzugefügt','Das geprüfte Archiv ist jetzt in Retro verfügbar. ZOCKO speichert das Spiel nur einmal.',
     [['os:rom-library','Bibliothek öffnen'],back]);
   const files=r.items.filter(a=>/^inbox:[a-f0-9]{32}$/.test(a.id)&&/\.(?:7z|zip)$/i.test(a.name));
   page=Math.min(Math.max(0,page|0),Math.max(0,Math.ceil(files.length/6)-1));
   dialog('N64-Archive',files.length?'Wähle einen abgeschlossenen Download zum Prüfen und Hinzufügen. Verwende nur eigene, vertrauenswürdige Spiele.':
       'Keine offenen ZIP- oder 7z-Downloads. Bereits erkannte Spiele stehen unter Retro. Externe Spiele legst du am PC in ROMs/n64 ab.',
     [...files.slice(page*6,page*6+6).map(a=>['os:n64:add:'+a.id,a.name]),
       ...(page?[['os:n64:archives:'+(page-1),'Zurück']]:[]),
       ...(files.length>(page+1)*6?[['os:n64:archives:'+(page+1),'Weiter']]:[]),back,['dismiss','Schließen']]);
   modal.firstChild.classList.add('local-games');
 }
 async function action(cmd){
   const [_,part,...parts]=cmd.split(':'),id=parts.join(':'),a=get(id);
   if(part==='archives')return archives(null,Number(id));
   if(part==='add'&&/^inbox:[a-f0-9]{32}$/.test(id))return archives(id);
   if(!supports(a))return show('N64-Spiel nicht verfügbar. Bitte die Bibliothek neu laden.');
   if(Object.hasOwn(labels,part)){
     write(preference(id),part);
     return via(a,key);
   }
   if(part==='probe'){
     dialog('N64-Testbild','ZOCKO zeigt für einige Sekunden drei Farbbalken. Die Spieldatei bleibt dabei geschlossen.',[['dismiss','Schließen']]);
     const waiting=modal.firstChild;
     let test;
     try{test=await hostAPI('rom',{id,emulator:'retroarch',core,n64:'probe'})}catch{}
     if(modal.hidden||modal.firstChild!==waiting)return;
     const retry=['os:n64:check:'+id,'Zur Bildhilfe'];
     if(!test?.ok)return dialog('N64-Testbild',test?.error||'Der Bildtest konnte nicht starten.',[retry]);
     return dialog('N64-Testbild','Drei Farbbalken sichtbar? Die grundlegende Bildausgabe funktioniert. Bleibt auch der Test schwarz, prüfe unter System → Systemdiagnose den letzten Emulator.',[retry,['dismiss','Schließen']]);
   }
   if(part!=='check')return;
   dialog('N64-Bildhilfe','Datei wird geprüft …',[['dismiss','Abbrechen']]);
   const panel=modal.firstChild;
   let r;
   try{r=await hostAPI('rom',{id,emulator:'retroarch',core,n64:'check'})}catch{}
   if(modal.hidden||modal.firstChild!==panel)return;
   const back=['retro:options:'+id,'Zurück'];
   const test=['os:n64:probe:'+id,'Testbild anzeigen'];
   if(!r?.ok)return dialog('N64-Datei prüfen',r?.error||'Prüfung nicht möglich. Prüfe, ob das Laufwerk verbunden ist.',[test,back]);
   const format=(r.archive?a.ext.toUpperCase()+' · ':'')+r.format.toUpperCase()+' · '+(r.size/1048576).toLocaleString('de-DE',{maximumFractionDigits:2})+' MiB';
   dialog('N64-Bildhilfe',a.name+' · '+format+' · Dateikopf erkannt. Aktuell gewählt ist „'+labels[mode(id)]+'“.',
     [['os:n64:video:'+id,'Mit Bildhilfe starten'],['os:n64:cpu:'+id,'CPU-Test starten'],
      ['os:n64:auto:'+id,'Standard starten'],test,back],
     '<div class="local-note">Schwarzes Bild? Beende zuerst das laufende Spiel. Die Bildhilfe nutzt 320 × 240 und eine andere Bildübertragung. Bleibt das Bild schwarz, probiere den langsameren CPU-Test. Die Wahl gilt nur für dieses Spiel und wird beim nächsten Start wiederverwendet.</div>');
   modal.firstChild.classList.add('local-games');
 }
 return {supports,settings,action};
})();
