// ZOCKO OS controls. Request data stays on this console.
let wifiChoices=[], selectedWifi=null, keyboardPage=0;
const osPower=()=>dialog('Energie','Beende zuerst laufende Spiele und speichere deinen Fortschritt.',[
 ['dismiss','Abbrechen'],['os:reboot','Neu starten'],['os:off','Ausschalten']]);
async function osRequest(payload,title,info,done){
 dialog(title,info,[['dismiss','Ausblenden']]);
 const pending=modal.firstChild;
 let response;
 try{response=await hostAPI('os',payload)}catch{}
 if(pending!==modal.firstChild)return;
 if(!response?.ok)return dialog('Aktion fehlgeschlagen',response?.error||'Systemdienst nicht erreichbar.',[
  ...(payload.action==='connect'||payload.action==='status'?[['os:wifi','Netzwerk']]:[]),['dismiss','Schließen']]);
 done(response)
}
function osIntro(mode){
 const payload=mode?{action:'intro-set',mode}:{action:'intro-status'};
 osRequest(payload,'Startlogo & Ton',mode?'Einstellung wird gespeichert …':'Einen Moment …',data=>{
   const modes=[['sound','Animation mit Ton'],['silent','Animation ohne Ton'],['static','Standbild ohne Ton']];
   const rows=modes.map(([key,label])=>btn('os:intro:'+key,'<b>'+label+'</b>'+
     (key===data.mode?'<small>Aktiv</small>':''),'plain')).join('');
   dialog('Startlogo & Ton',mode?'Gespeichert. Die Auswahl gilt ab dem nächsten Start.':'Wie soll ZOCKO beim Einschalten starten?',
     [['dismiss','Zurück']],'<div class="os-list">'+rows+'</div>');
   choose(modal.querySelector('.os-list small')?.closest('button'),false);
 });
}
function osNetworks(data){
 wifiChoices=data.networks;
 const state=[data.ethernet?'LAN verbunden':'',data.wifi?'WLAN verbunden'+(data.current?' · '+data.current:''):''].filter(Boolean).join('   /   ')||'Kein Netzwerk verbunden';
 const note=!data.radio?'Kein WLAN-Adapter erkannt. Nutze ein LAN-Kabel.':
   !wifiChoices.length?'Kein passendes WLAN gefunden. Bitte erneut suchen.':'Wähle ein privates WLAN mit WPA2 oder WPA3.';
 const list=wifiChoices.map((a,i)=>btn('os:select:'+i,ico('wifi')+'<b>'+esc(a.ssid)+'</b><small>'+(a.kind==='sae'?'WPA3':'WPA2')+' · '+a.strength+' %</small>','plain')).join('');
 dialog('Netzwerk',state,[['os:wifi','Neu suchen'],['dismiss','Zurück']],'<p>'+esc(note)+'</p><div class="os-list">'+list+'</div>');
}
function osKeyboard(){
 const chars=keyboardPage===0?'1234567890qwertzuiopasdfghjklyxcvbnm.-_':
             keyboardPage===1?'1234567890QWERTZUIOPASDFGHJKLYXCVBNM.-_':
             '!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~äöüÄÖÜß';
 const keys=[...chars].map(ch=>btn('os:key:'+ch.codePointAt(0),esc(ch),'plain')).join('');
 $('#os-keys').innerHTML=keys+btn('os:key:32','Leer','plain');
}
function osPassword(network){
 if(!network)return;
 selectedWifi=network;keyboardPage=0;
 dialog(network.ssid,'Dein WLAN-Passwort wird auf diesem Gerät gespeichert.',[
  ['os:connect','Verbinden'],['os:wifi','Zurück']],
  '<div class="os-entry"><input id="os-secret" type="password" maxlength="63" spellcheck="false" aria-label="WLAN-Passwort" autocomplete="off" placeholder="WLAN-Passwort"><button class="plain" data-action="os:erase" aria-label="Zeichen löschen">⌫</button></div>'+
  '<div id="os-keys"></div><div class="os-modes">'+[['abc','abc'],['ABC','ABC'],['symbols','#+=']].map(([key,title])=>btn('os:'+key,title,'plain')).join('')+'</div>');
 osKeyboard();choose($('#os-keys button'),false);
}
function osAction(cmd){
 if(cmd==='intro'||cmd.startsWith('intro:'))return osIntro(cmd.slice(6));
 if(cmd.startsWith('ota-'))return osUpdate(cmd);
 if(cmd.startsWith('cores-'))return osCores(cmd);
 const field=$('#os-secret');
 if(cmd==='wifi')return osRequest({action:'status'},'Netzwerk','WLANs werden gesucht …',osNetworks);
 if(cmd.startsWith('select:'))return osPassword(wifiChoices[Number(cmd.slice(7))]);
 if(cmd==='off'||cmd==='reboot'){
   const label=cmd==='off'?'Ausschalten':'Neu starten';
   return dialog(label+'?','Alle geöffneten Spiele werden geschlossen. Nicht gespeicherte Änderungen gehen verloren.',
     [['dismiss','Abbrechen'],['os:confirm:'+cmd,label]]);
 }
 if(cmd==='confirm:off'||cmd==='confirm:reboot'){
   const message=cmd==='confirm:off'?'ZOCKO wird ausgeschaltet …':'ZOCKO startet neu …';
   return osRequest({action:cmd.slice(8),confirm:'yes'},message,'Bitte warte einen Moment.',()=>dialog(message,'',[]));
 }
 if(!field||!selectedWifi)return;
 if(['abc','ABC','symbols'].includes(cmd)){
   keyboardPage=['abc','ABC','symbols'].indexOf(cmd);osKeyboard();return;
 }
 if(cmd==='erase'){field.value=Array.from(field.value).slice(0,-1).join('');return}
 if(cmd.startsWith('key:')){
   const next=field.value+String.fromCodePoint(Number(cmd.slice(4)));
   if(new TextEncoder().encode(next).length<=63)field.value=next;
   return;
 }
 if(cmd==='connect'){
   const bytes=new TextEncoder().encode(field.value).length;
   if(bytes<8||bytes>63)return show('Bitte 8 bis 63 Byte eingeben.');
   const {ssid,kind}=selectedWifi;
   const body={action:'connect',ssid,kind,password:field.value};
   field.value='';selectedWifi=null;
   return osRequest(body,'Verbindung wird hergestellt',ssid,()=>{
     clock();dialog('WLAN verbunden',ssid,[['dismiss','Fertig'],['os:wifi','Netzwerk']]);
   });
 }
}

// Only the privileged OS service selects and verifies packages.
let osUpdateVersion='', osAnnounced='';
function osUpdate(cmd){
 if(cmd==='ota-ask')return dialog('ZOCKO OS '+osUpdateVersion+' installieren?',
  'Schließe alle Spiele und schließe das Netzteil an. Der Download wird geprüft und auf die zweite Systempartition geschrieben. Du bestimmst den Neustart.',
  [['os:ota-status','Zurück'],['os:ota-install','Installieren']]);
 if(cmd==='ota-test')return dialog('Neues System testen?',
  'Speichere zuerst deinen Spielstand. Erst wenn die Spieleauswahl geladen ist, wird das neue System übernommen.',
  [['dismiss','Später'],['os:ota-apply','Jetzt neu starten']]);
 if(cmd==='ota-expand')return dialog('Speicher erweitern?',
  'Der freie Bereich am Ende des ZOCKO-Startmediums wird dauerhaft der Spielepartition hinzugefügt. Nur auf einem für ZOCKO reservierten Medium durchführen. Vorher sichern und Stromversorgung anschließen.',
  [['dismiss','Abbrechen'],['os:ota-grow','Speicher erweitern']]);
 const payload={action:cmd};
 if(['ota-install','ota-grow','ota-apply'].includes(cmd))payload.confirm='yes';
 if(cmd==='ota-install')payload.version=osUpdateVersion;
 const storage=['ota-storage','ota-grow'].includes(cmd);
 osRequest(payload,storage?'Speicherplatz':'Softwareupdate',
   cmd==='ota-grow'?'Speicher wird erweitert. Nicht ausschalten.':'Einen Moment …',data=>{
    if(storage)return dialog('Speicherplatz',data.free+' von '+data.total+' GiB frei für Profile, Spielstände und installierte Spiele. '+
      (data.expand?'Auf dem Startmedium sind bis zu '+data.max+' GiB nutzbar.':'Der verfügbare Platz wird genutzt.'),
      [...(data.expand?[['os:ota-expand','Speicher erweitern']]:[]),['dismiss','Schließen']]);
    if(cmd==='ota-apply')return dialog('Neustart','Der Teststart wird vorbereitet.',[]);
    osUpdateVersion=data.version;
    const actions=data.ready?[['os:ota-test','Neustart zum Testen']]:data.busy?[]:[
     ...(data.version?[['os:ota-ask','Version '+data.version+' installieren']]:[]),
     ['os:ota-check','Jetzt prüfen'],['os:ota-beta','Kanal · '+(data.beta?'Beta':'Stabil')],
     ['os:ota-auto','Automatisch prüfen · '+(data.auto?'An':'Aus')]];
    dialog('Softwareupdate','ZOCKO OS '+data.current+' · System '+data.slot+' · '+data.message,
       [...actions,['dismiss','Schließen']]);
    if(data.busy){
     const current=modal.firstChild;
     setTimeout(()=>{if(modal.firstChild===current&&!modal.hidden)osUpdate('ota-status')},1700);
    }
 });
}
async function osBoot(){
 try{
  if(!document.querySelector('main [data-action]'))return setTimeout(osBoot,3000);
  const healthy=await hostAPI('os',{action:'ota-healthy'});
  if(!healthy?.ok)throw Error();
  const poll=async()=>{
    try{
     if(document.hidden)return;
     let data=await hostAPI('os',{action:'ota-poll'});
     for(let i=0;i<20&&data?.busy;i++){
      await new Promise(resolve=>setTimeout(resolve,2000));
      data=await hostAPI('os',{action:'ota-status'});
     }
     if(data?.version&&data.version!==osAnnounced){
       osAnnounced=data.version;show('ZOCKO OS '+data.version+' verfügbar · System → Softwareupdate');
     }
    }catch{}
  };
  setTimeout(poll,12000);setInterval(poll,300000);
 }catch{setTimeout(osBoot,6000)}
}
setTimeout(osBoot,3500);

// Runs in the unprivileged kiosk only. No user-supplied paths or URLs.
function osCores(action){
 const args={action};
 if(action==='cores-install')args.confirm='yes';
 if(action==='cores-confirm')return dialog('Zusätzliche Kerne installieren?',
   'Direktbezug von Libretro für den privaten Gebrauch. Einige Lizenzen beschränken die kommerzielle Nutzung. Hinweise auf der Startpartition unter Retro/NOTICE.md. Es werden keine Spiele oder BIOS-Dateien geladen.',
   [['dismiss','Abbrechen'],['os:cores-install','Herunterladen und prüfen']]);
 osRequest(args,'Retro-Emulatoren','Lokale Kerne werden geprüft …',async data=>{
   const title='Retro-Emulatoren · '+(data.total-data.missing.length)+' von '+data.total+' Zusatzkernen';
   if(data.busy){
     dialog(title,'Lade und prüfe '+(data.current||'Dateien')+' … Bereits geprüfte Kerne bleiben gespeichert.',
       [['dismiss','Im Hintergrund'],['os:cores-cancel','Abbrechen']]);
     const busy=modal.firstChild;
     setTimeout(()=>{if(!modal.hidden&&busy===modal.firstChild)osCores('cores-status')},1700);
     return;
   }
   const current=modal.firstChild;
   await refresh();
   if(current!==modal.firstChild||modal.hidden)return;
   const missing=data.missing.length;
   let info=missing?'Es fehlen '+data.missing.join(', ')+'. Download ca. '+data.mb+' MiB, entpackt '+data.mib+' MiB.':
     'Alle vorgesehenen Zusatzkerne sind lokal vorhanden. Wähle dein Spiel unter Retro. Einige Systeme benötigen eigene Firmware. Leistung und Kompatibilität hängen vom Spiel und der Hardware ab.';
   if(missing&&data.failed.length)info+=' Zuletzt fehlgeschlagen bei '+data.failed.slice(0,2).join(', ')+'. Prüfe Netzwerk, Speicher und Softwareupdate.';
   dialog(title,info,[...(missing?[['os:cores-confirm','Fehlende ergänzen'],['os:wifi','Netzwerk'],['os:ota-status','Softwareupdate']]:[]),
     ['retro:systems','Systeme und Formate'],['dismiss','Schließen']]);
 });
}
