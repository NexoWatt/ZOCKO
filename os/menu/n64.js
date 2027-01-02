// A per-game choice for Mupen64Plus-Next, never sent to other emulators.
const osN64=(()=>{
 const core='mupen64plus_next',key='retroarch@'+core;
 const labels={auto:'Standard',video:'Bildhilfe',cpu:'CPU-Test'};
 const piLabels={smooth:'Ton stabilisieren',quality:'Schärfer · 640 × 480'};
 const pi=()=>hub.profile().arch==='arm64';
 const allowed=value=>Object.hasOwn(labels,value)||(pi()&&Object.hasOwn(piLabels,value));
 const supports=a=>host==='linux'&&a?.system==='n64'&&/^rom:[a-f0-9]{32}$/.test(a.id)&&installedCores.has(core);
 const preference=id=>'n64.mode.'+id;
 function mode(id){
   const value=read(preference(id),'auto');
   return allowed(value)?value:'auto';
 }
 function settings(a,em,choice){
   return supports(a)&&em.core===core?{n64:allowed(choice)?choice:mode(a.id)}:{};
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
   if(id)return dialog('N64-Spiel hinzugefügt','Das geprüfte Archiv ist jetzt in Retro verfügbar. GALAXIO speichert das Spiel nur einmal.',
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
   if(allowed(part)){
     if(await via(a,key,part))write(preference(id),part);
     return;
   }
   if(part==='probe'){
     dialog('N64-Testbild','GALAXIO zeigt für einige Sekunden drei Farbbalken. Die Spieldatei bleibt dabei geschlossen.',[['dismiss','Schließen']]);
     const waiting=modal.firstChild;
     let test;
     try{test=await hostAPI('rom',{id,emulator:'retroarch',core,n64:'probe'})}catch{}
     if(modal.hidden||modal.firstChild!==waiting)return;
     const retry=['os:n64:check:'+id,'Zu Bild und Ton'];
     if(!test?.ok)return dialog('N64-Testbild',test?.error||'Der Bildtest konnte nicht starten.',[retry]);
     return dialog('N64-Testbild','Drei Farbbalken sichtbar? Die grundlegende Bildausgabe funktioniert. Bleibt auch der Test schwarz, prüfe unter System → Systemdiagnose den letzten Spielstart.',[retry,['dismiss','Schließen']]);
   }
   if(part!=='check')return;
   dialog('N64 · Bild und Ton','Datei wird geprüft …',[['dismiss','Abbrechen']]);
   const panel=modal.firstChild;
   let r;
   try{r=await hostAPI('rom',{id,emulator:'retroarch',core,n64:'check'})}catch{}
   if(modal.hidden||modal.firstChild!==panel)return;
   const back=['retro:options:'+id,'Zurück'];
   const test=['os:n64:probe:'+id,'Testbild anzeigen'];
   if(!r?.ok)return dialog('N64-Datei prüfen',r?.error||'Prüfung nicht möglich. Prüfe, ob das Laufwerk verbunden ist.',[test,back]);
   const format=(r.archive?a.ext.toUpperCase()+' · ':'')+r.format.toUpperCase()+' · '+(r.size/1048576).toLocaleString('de-DE',{maximumFractionDigits:2})+' MiB';
   const current=mode(id);
   const profiles=pi()?Object.entries(piLabels).map(([m,label])=>['os:n64:'+m+':'+id,label]):[];
   const sound=pi()?'Bei Tonaussetzern probiere „Ton stabilisieren“. Der größere Puffer kann den Ton leicht verzögern. ':'';
   const check=r.cartridge&&({
     short:'Die Datei ist kürzer als 32 MiB. Prüfe, ob die Kopie vollständig ist.',
     match:'Die Prüfsumme stimmt mit der bekannten Fassung überein.',
     different:'Die Datei weicht von der bekannten Fassung ab. Sie kann verändert oder beschädigt sein.'
   })[r.integrity];
   const status=check?r.cartridge+' · '+format+' · '+check:a.name+' · '+format+' · Dateikopf erkannt.';
   dialog('N64 · Bild und Ton',status+' Gewählt ist „'+(labels[current]||piLabels[current])+'“.',
     [['os:n64:auto:'+id,'Standard starten'],...profiles,test,
      ['os:n64:video:'+id,'Mit Bildhilfe starten'],['os:n64:cpu:'+id,'CPU-Test starten'],back],
     '<div class="local-note">Beende zuerst das laufende Spiel. '+sound+
     'Bei schwarzem Bild helfen die Bildhilfe und der langsamere CPU-Test. GALAXIO merkt sich die Wahl für dieses Spiel.</div>');
   modal.firstChild.classList.add('local-games');
 }
 function reset(id){write(preference(id),'auto')}
 return {supports,settings,action,reset,mode};
})();
