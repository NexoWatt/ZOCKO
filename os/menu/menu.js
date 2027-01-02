// GALAXIO OS controls. Request data stays on this console.
// Chromium may map a small window before X11 applies fullscreen. Let CSS lay
// out the real menu behind the splash. Never wait for focus or remote images.
const osShowMenu=(()=>{
 let started=false,shown=false,frame,width,height;
 let timer=setTimeout(reveal,1500); // also works when /apps or rAF stalls
 function ready(){
   clearTimeout(timer);
   cancelAnimationFrame(frame);
   document.title='GALAXIO';
 }
 function reveal(){
   if(shown)return;
   shown=true;
   clearTimeout(timer);
   cancelAnimationFrame(frame);
   document.documentElement.setAttribute('data-menu-ready','');
   // Signal the X11 cover only after the visible menu had a frame to paint.
   frame=requestAnimationFrame(()=>{frame=requestAnimationFrame(ready)});
   timer=setTimeout(ready,120);
 }
 function measure(){
   if(shown)return;
   const w=innerWidth,h=innerHeight;
   if(w>0&&h>0&&w===width&&h===height&&w>=screen.availWidth-2&&h>=screen.availHeight-2)return reveal();
   width=w;height=h;
   frame=requestAnimationFrame(measure);
 }
 return ()=>{
   const device=hub.profile();
   document.documentElement.toggleAttribute('data-intel-compact',
     host==='linux'&&device.arch==='x86_64'&&(device.intelCompact===true||device.compactGPU===true));
   if(started||shown)return;
   started=true;
   document.fonts.ready.then(()=>{if(!shown)frame=requestAnimationFrame(measure)});
 };
})();

let wifiChoices=[], keyboardPage=0;
const osPower=()=>dialog('Energie','Beende zuerst laufende Spiele und speichere deinen Fortschritt.',[
 ['dismiss','Abbrechen'],['os:reboot','Neu starten'],['os:off','Ausschalten']]);
async function osRequest(payload,title,info,done,retries=[]){
 const rollback=payload.action==='ota-rollback';
 dialog(title,info,rollback?[]:[['dismiss','Ausblenden']]);
 if(rollback)osRollbackPending=true;
 const pending=modal.firstChild;
 let response;
 try{
   const request=hostAPI('os',payload);
   // hostAPI has already serialized the body. Never carry the key into a retry.
   if(payload.action==='connect')delete payload.password;
   response=await request;
 }catch{}finally{if(rollback)osRollbackPending=false}
 if(['ota-install','ota-usb-install','ota-boost-stage','ota-boost-usb-stage'].includes(payload.action)){
   // Once the service accepts the transfer there is nothing to wait for here.
   // Never close another dialog if the user left before the reply arrived.
   if(response?.ok&&(response.busy||response.ready||response.prepared)){
     if(pending===modal.firstChild)close();
     osTask.track(response,payload.action.includes('usb'));
     return
   }
   // A storage preflight can finish before the first response arrives.
   if(response?.ok&&response.storageHelp&&pending!==modal.firstChild)osTask.track(response);
   if(!response)osTask.recover();
   if(!response?.ok&&pending!==modal.firstChild)show('Update-Status prüfen · System → Softwareupdate')
 }
 if(payload.action==='ota-apply'&&response&&!response.ok){
   osTask.track({ok:true,busy:false,ready:false,message:response.error||'Startdateien prüfen.'})
 }
 if(payload.action==='ota-grow'&&response?.ok)osTask.storageExpanded();
 if(pending!==modal.firstChild)return;
 if(!response?.ok)return dialog(retries.length?'WLAN nicht verbunden':'Aktion fehlgeschlagen',
  response?.error||'Systemdienst nicht erreichbar.',[
   ...retries,
   ...(payload.action==='connect'||payload.action==='status'?[['os:wifi','Netzwerk']]:[]),['dismiss','Schließen']]);
 done(response)
}
function osIntro(mode){
 const payload=mode?{action:'intro-set',mode}:{action:'intro-status'};
 osRequest(payload,'Startlogo & Ton',mode?'Einstellung wird gespeichert …':'Einen Moment …',data=>{
   const modes=[['sound','Animation mit Ton'],['silent','Animation ohne Ton'],['static','Standbild ohne Ton']];
   const rows=modes.map(([key,label])=>btn('os:intro:'+key,'<b>'+label+'</b>'+
     (key===data.mode?'<small>Aktiv</small>':''),'plain')).join('');
   dialog('Startlogo & Ton',mode?'Gespeichert. Die Auswahl gilt ab dem nächsten Start.':'Wie soll GALAXIO beim Einschalten starten?',
     [['dismiss','Zurück']],'<div class="os-list">'+rows+'</div>');
   choose(modal.querySelector('.os-list small')?.closest('button'),false);
 });
}
const osAudio=(()=>{
 let commands=[];
 async function open(key='refresh'){
   const command=commands.find(c=>c.key===key);
   const payload=key==='refresh'?{action:'audio-status'}:command?.payload;
   if(!payload)return;
   commands=[];
   const cue=command?.hdmiTest?'HDMI-Test · Beide Lautsprecher, links, rechts, beide …':'Testton wird abgespielt …';
   dialog('Tonausgabe',key==='test'?cue:'Ausgänge werden geprüft …',[['dismiss','Zurück']]);
   const pending=modal.firstChild;
   let state;
   try{state=await hostAPI('os',payload)}catch{}
   if(modal.hidden||pending!==modal.firstChild)return;
   if(!state?.ok)return dialog('Tonausgabe',state?.error||'Audiodienst nicht erreichbar.',
     [['os:audio','Zur Tonausgabe'],['dismiss','Schließen']]);
   const chosen=state.outputs.find(o=>o.id===state.selected);
   const level=state.volume+' %'+(state.muted?' · Stumm':'');
   const list=state.outputs.map((out,i)=>{
     commands.push({key:'out'+i,payload:{action:'audio-select',id:out.id}});
     return btn('os:audio:out'+i,'<b>'+esc(out.name)+'</b><small>'+(out===chosen?'Aktiv':'Wählen')+'</small>','plain');
   }).join('');
   const options=[];
   function add(key,label,payload){
     const hdmiTest=key==='test'&&chosen?.hdmi&&hub.profile().arch==='x86_64';
     commands.push({key,payload,hdmiTest});options.push(['os:audio:'+key,label]);
   }
   if(chosen){
     if(state.volume>0)add('down','− 10 %',{action:'audio-volume',volume:Math.max(state.volume-10,0)});
     if(state.volume<100)add('up','+ 10 %',{action:'audio-volume',volume:Math.min(state.volume+10,100)});
     add('mute',state.muted?'Ton an':'Stumm',{action:'audio-mute',muted:!state.muted});
     if(!state.muted&&state.volume)add('test','Testton',{action:'audio-test'});
   }
   options.push(['os:audio','Neu suchen'],['dismiss','Zurück']);
   dialog('Tonausgabe',[chosen?level:'',state.message].filter(Boolean).join(' · '),options,
     list?'<div class="os-list">'+list+'</div>':'');
   const focus=commands.find(c=>c.key===key);
   choose((focus&&modal.querySelector('[data-action="os:audio:'+focus.key+'"]'))||
          modal.querySelector('[data-action="os:audio:test"]')||modal.querySelector('button'),false);
 }
 return open;
})();
function osDualBand(){
 dialog('5 GHz auswählen','Nur für guten Empfang in der Nähe des Routers. Der gespeicherte Zugang verwendet dann nur 5 GHz. Für die automatische Bandwahl wähle das Netz regulär.',[['os:wifi','Zurück']],'<div class="os-list">'+wifiChoices.map((a,i)=>a.dualBand?btn('os:select:'+i+':a',esc(a.ssid)+' · '+(a.kind==='sae'?'WPA3':a.mixed?'WPA2/3':'WPA2'),'plain'):'').join('')+'</div>');
}
function osLanPolicy(cmd){
 const title='LAN-Vorrang', back=['os:wifi','Netzwerk'];
 if(cmd==='lan-ask')return dialog('Internetprüfung aktivieren?',
   'NetworkManager ruft regelmäßig über aktive Verbindungen eine kleine Testdatei auf nexowatt.github.io ab. GitHub sieht die öffentliche IP-Adresse. Das kostet etwas Datenvolumen und kann eine laufende Partie beim Wechsel unterbrechen.',[
     ['os:lan-status','Abbrechen'],['os:lan-check-on','Aktivieren']]);
 const payload=cmd==='lan-status'?{action:cmd}:{action:cmd,confirm:'yes'};
 return osRequest(payload,title,'Einstellung wird geprüft …',data=>{
    const hint=data.enabled?'Internetprüfung aktiv. Ist nur WLAN online, erhält es Vorrang, bis LAN wieder erreichbar ist.':
       'Internetprüfung aus. Aktiviere sie für den Wechsel bei Internetausfall trotz eingestecktem Kabel.';
    dialog(title,'LAN hat Vorrang. Ein gespeichertes WLAN bleibt als Reserve verbunden. Fällt das Kabel oder Dock aus, übernimmt das verfügbare WLAN. '+hint,[
       back,data.enabled?['os:lan-check-off','Internetprüfung aus']:['os:lan-ask','Internetprüfung ein'],['dismiss','Schließen']]);
 });
}
function osNetworks(data){
 wifiChoices=data.networks;
 const v4=data.routes?.IPv4,v6=data.routes?.IPv6;
 const route=v4&&v6&&v4!==v6?'IPv4 '+v4+' · IPv6 '+v6:v4||v6;
 const via=route?'Aktiv über '+route:'';
 const reserve=data.ethernet&&data.wifi&&route==='LAN';
 const state=[via,data.ethernet&&!via?'LAN verbunden':'',data.wifi?(reserve?'WLAN in Reserve':'WLAN verbunden')+(data.current?' · '+data.current:''):'',data.ip].filter(Boolean).join(' · ')||'Kein Netzwerk verbunden';
 const note=!data.radio?(data.ethernet?'Kein WLAN-Adapter erkannt.':'Kein WLAN-Adapter erkannt. Nutze ein LAN-Kabel.'):
   data.scanDelayed?'WLAN-Suche verzögert. Die Liste zeigt den letzten Stand. Bitte erneut suchen.':
   !wifiChoices.length?'Kein passendes WLAN gefunden. Bitte erneut suchen.':'Wähle ein privates WLAN mit WPA2 oder WPA3.';
 const list=wifiChoices.map((a,i)=>btn('os:select:'+i,ico('wifi')+'<b>'+esc(a.ssid)+'</b><small>'+(a.mixed?'WPA2/3':a.kind==='sae'?'WPA3':'WPA2')+' · '+a.strength+' %</small>','plain')).join('');
 dialog('Netzwerk',state,[['os:lan-status','LAN-Vorrang'],['os:wifi','Neu suchen'],...(wifiChoices.some(n=>n.dualBand)?[['os:dual','Nur 5 GHz']]:[]),['os:boost','Verbindung prüfen'],['dismiss','Zurück']],'<p>'+esc(note)+'</p><div class="os-list">'+list+'</div>');
}
function osKeyboard(){
 const chars=keyboardPage===0?'1234567890qwertzuiopasdfghjklyxcvbnm.-_':
             keyboardPage===1?'1234567890QWERTZUIOPASDFGHJKLYXCVBNM.-_':
             '!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~äöüÄÖÜß';
 const keys=[...chars].map(ch=>btn('os:key:'+ch.codePointAt(0),esc(ch),'plain')).join('');
 $('#os-keys').innerHTML=keys+btn('os:key:32','Leer','plain');
}
function osWifiVisible(visible){
 const field=$('#os-secret');
 if(!field)return;
 field.type=visible?'text':'password';
 const toggle=$('#os-visibility');
 toggle.textContent=visible?'Verbergen':'Anzeigen';
 toggle.setAttribute('aria-pressed',String(visible));
}
function osClearWifi(){
 const field=$('#os-secret');
 if(field){osWifiVisible(false);field.value=''}
}
window.addEventListener('blur',()=>osWifiVisible(false));
document.addEventListener('visibilitychange',()=>{if(document.hidden)osWifiVisible(false)});
window.addEventListener('pagehide',osClearWifi);
function osPassword(index,mode=''){
 const network=wifiChoices[index];
 if(!network||(mode==='wpa2'&&!network.mixed)||(['a','bg'].includes(mode)&&!network.dualBand))return;
 keyboardPage=0;
 const notice=mode==='wpa2'?'GALAXIO nutzt für dieses WLAN nur WPA2 ohne geschützte Management-Frames. Dein Router bleibt unverändert.':
              mode==='a'?'GALAXIO verwendet nur 5 GHz. WPA bleibt unverändert.':mode==='bg'?'GALAXIO nutzt für dieses WLAN nur 2,4 GHz. Die WLAN-Sicherheit bleibt unverändert.':'';
 // On short displays the regular dialog paragraph is hidden to fit the keyboard.
 dialog(network.ssid,notice?'':'Nach dem Verbinden speichert GALAXIO das Passwort auf diesem Gerät.',[
  ['os:connect',mode==='wpa2'?'Mit WPA2 verbinden':mode==='a'?'Mit 5 GHz verbinden':mode==='bg'?'Mit 2,4 GHz verbinden':'Verbinden'],['os:wifi','Zurück']],
  (notice?'<div role="note">'+esc(notice)+'</div>':'')+
  '<div class="os-entry"><input id="os-secret" data-index="'+index+'" data-mode="'+mode+'" type="password" spellcheck="false" autocorrect="off" autocapitalize="off" aria-label="WLAN-Passwort" autocomplete="off" placeholder="WLAN-Passwort">'+
  '<button class="plain" id="os-visibility" aria-controls="os-secret" aria-pressed="false" data-action="os:visible">Anzeigen</button>'+
  '<button class="plain" data-action="os:erase" aria-label="Zeichen löschen">⌫</button></div>'+
  '<div id="os-keys"></div><div class="os-modes">'+[['abc','abc'],['ABC','ABC'],['symbols','#+=']].map(([key,title])=>btn('os:'+key,title,'plain')).join('')+'</div>');
 osKeyboard();choose($('#os-keys button'),false);
}
const osClockGameOpen=()=>osSessions.playing()||Retro.active||window.jetInput||portal.game();
function osAction(cmd){
 if(cmd.startsWith('care-'))return osCare.action(cmd);
 if(cmd==='gameclock:return'){
   if(modal.hidden||document.hidden||!modal.querySelector('[data-action="os:gameclock:return"]'))return;
   if(osClockGameOpen())return show('Beende zuerst das laufende Spiel.');
 }
 if(cmd.startsWith('gameclock:'))return osGameClock.action(cmd.slice(10));
 if(cmd==='boost'||cmd.startsWith('boost-'))return playBoost.action(cmd);
 if(cmd.startsWith('n64:'))return osN64.action(cmd);
 if(cmd==='rom-manage'||cmd.startsWith('rom-manage:')||cmd.startsWith('rom-erase:')||cmd==='rom-remove')return romErase.action(cmd);
 if(cmd==='roms'||cmd.startsWith('rom-'))return romImport.action(cmd);
 if(cmd==='share'||cmd.startsWith('share-'))return romShare.action(cmd);
 if(cmd==='hardware')return osSystem.hardware();
 if(['manager','manager-next','manager-prev'].includes(cmd))return osSystem.manager(cmd);
 if(cmd==='pc-graphics'||cmd==='pc-3d'||cmd.startsWith('pc-3d:'))return osPcGraphics.action(cmd);
 if(cmd==='video-driver'||cmd.startsWith('video-driver:'))return osVideoDriver.action(cmd);
 if(['oc-status','oc-on','oc-off','oc-boost-ask','oc-boost','oc-fixed-ask','oc-fixed'].includes(cmd))return osConsoleClock.action(cmd);
 if(cmd.startsWith('hdmi-'))return osSystem.hdmi(cmd);
 if(cmd==='benchmark')return osSystem.benchmark();
 if(cmd.startsWith('section:'))return osSystem.jump(cmd.slice(8));
 if(cmd==='audio'||cmd.startsWith('audio:'))return osAudio(cmd.split(':')[1]);
 if(cmd.startsWith('downloads'))return transfers.action(cmd);
 if(cmd==='update')return osUpdate('ota-status');
 if(cmd==='power')return osPower();
 if(cmd==='pad-check')return dialog('Stickmessung · Spieler 1',
   'Kreise den linken Stick 3 Sekunden lang. Für die Kamera kreise nur den rechten Stick 2 Sekunden lang weit und lasse ihn auf das Signal hin 1 Sekunde los.',
   [['os:pad-start','Linker Stick'],['os:pad-right','Rechter Stick'],['dismiss','Abbrechen']]);
 if(cmd==='pad-start'||cmd==='pad-right'){
   const right=cmd==='pad-right',title=(right?'Rechter Stick':'Linker Stick')+' · Spieler 1';
   const request=osRequest(right?{action:'pad-measure',stick:'right'}:{action:'pad-measure'},title,
     right?'Jetzt nur den rechten Stick 2 Sekunden lang weit kreisen …':'Jetzt den linken Stick 3 Sekunden lang gleichmäßig kreisen …',data=>{
       const ms=value=>value.toLocaleString('de-DE',{maximumFractionDigits:2})+' ms';
       const pct=value=>value.toLocaleString('de-DE',{maximumFractionDigits:1})+' %';
       const rest=right?'Endwert nach dem Loslassen · X '+pct(data.restX)+' · Y '+pct(data.restY)+
         '. 0 % entspricht der Mitte. Wiederhole die Messung zum Vergleich. ':'';
       const interval=data.link==='USB'&&Number.isFinite(data.usbIntervalMs)&&data.usbIntervalMs>0?
         ' · Geräteintervall '+data.usbIntervalMs.toLocaleString('de-DE',{maximumFractionDigits:3})+' ms':'';
       dialog(title,rest+data.link+interval+' · '+data.rate+' Stickmeldungen/s · Median '+ms(data.medianMs)+
         ' · Längste Pause '+ms(data.maxMs)+'. Nur Änderungen beim Kreisen zählen. Die Eingabelatenz im Spiel wird hier nicht gemessen.',
         [['dismiss','Schließen'],['os:'+cmd,'Erneut messen'],['os:pad-check','Stick wählen']]);
     });
   if(!right)return request;
   const pending=modal.firstChild;
   const cue=setTimeout(()=>{
     if(pending===modal.firstChild)pending.querySelector('p').textContent='Jetzt loslassen und den rechten Stick 1 Sekunde ruhen lassen.';
   },2000);
   return request.finally(()=>clearTimeout(cue));
 }
 if(cmd==='diagnostics')return osRequest({action:'diagnostics'},'Systemdiagnose','Prüfe die Steuerung …',data=>{
   const info=[data.dock?'Browserleiste aktiv · Erkannte Gamepads '+data.pads:'Die Browserleiste meldet sich gerade nicht.'];
   if(Number.isFinite(data.controllers)){
     const other=data.controllers-data.profiles-data.generic;
     info.push('Für Retro-Spiele gefunden · '+data.controllers+' Gamepads ('+data.profiles+' mit Profil, '+data.generic+' mit Standardbelegung'+(other?', '+other+' ungeklärt':'')+')');
   }
   if(data.emulator){
     const {name,code}=data.emulator;
     const status=code==null?'läuft':code===0?'normal beendet':code<0?'beendet durch Signal '+(-code):'Fehlercode '+code;
     // Several consoles can share a backend. Do not guess which one was played.
     const matching=systems.filter(s=>s.cores?.includes(name));
     const platform=({xemu:'Xbox',xenia_edge:'Xbox 360','Xenia Canary':'Xbox 360',PPSSPP:'PSP',Dolphin:'GameCube / Wii'})[name]||
       (matching.length===1?matching[0].name:'Retro');
     info.unshift('Letzter Spielstart · '+platform+' · '+status);
     if(name==='mupen64plus_next')info.push('Bei schwarzem Bild Spiel beenden und in Retro unter den Spieloptionen „N64 · Bild und Ton“ öffnen');
     if(name==='mednafen_snes'&&code!==null&&code!==0)info.unshift('Für Super Nintendo unter Retro → Systeme die automatische Auswahl prüfen');
   }
   if(Number.isFinite(data.ram))info.push(data.ram+' MiB RAM verfügbar');
   if(Number.isFinite(data.cpu))info.push('CPU '+data.cpu+' °C');
   const wait=[['cpuWait','CPU'],['ioWait','Datenträger'],['memoryWait','RAM']].filter(([key])=>Number.isFinite(data[key])).map(([key,title])=>title+' '+data[key].toLocaleString('de-DE')+' %');
   if(wait.length)info.push('Wartezeiten der letzten 10 s ('+wait.join(', ')+')');
   if(Number.isFinite(data.oom))info.push(data.oom===0?'Seit dem Start keine Abbrüche durch RAM-Mangel':'Seit dem Start durch RAM-Mangel beendete Prozesse · '+data.oom);
   dialog('Systemdiagnose',info.join(' · ')+'. Bei blockierter Leiste PS oder Home 2 Sekunden halten und loslassen.',
          [['dismiss','Schließen'],['os:pad-check','Stickmessung'],['os:care-check','Treiber & Fehlerbericht'],['os:diagnostics','Aktualisieren'],['os:audio','Tonausgabe'],['os:bt','Controller']]);
 });
 if(cmd==='intro'||cmd.startsWith('intro:'))return osIntro(cmd.slice(6));
 if(cmd.startsWith('ota-'))return osUpdate(cmd);
 if(cmd==='consoles'||cmd.startsWith('consoles:'))return osConsoles.show(cmd.slice(9));
 if(cmd.startsWith('cores-'))return osCores(cmd);
 const field=$('#os-secret');
 if(['lan-status','lan-ask','lan-check-on','lan-check-off'].includes(cmd))return osLanPolicy(cmd);
 if(cmd==='wifi')return osRequest({action:'status'},'Netzwerk','WLANs werden gesucht …',osNetworks);
 if(cmd==='dual')return osDualBand();
 const choice=/^select:(\d+)(?::(wpa2|bg|a))?$/.exec(cmd);
 if(choice)return osPassword(Number(choice[1]),choice[2]);
 if(cmd==='off'||cmd==='reboot'){
   const label=cmd==='off'?'Ausschalten':'Neu starten';
   return dialog(label+'?','Alle geöffneten Spiele werden geschlossen. Nicht gespeicherte Änderungen gehen verloren.',
     [['dismiss','Abbrechen'],['os:confirm:'+cmd,label]]);
 }
 if(cmd==='confirm:off'||cmd==='confirm:reboot'){
   const message=cmd==='confirm:off'?'GALAXIO wird ausgeschaltet …':'GALAXIO startet neu …';
   return osRequest({action:cmd.slice(8),confirm:'yes'},message,'Bitte warte einen Moment.',()=>dialog(message,'',[]));
 }
 if(!field)return;
 const index=Number(field.dataset.index),network=wifiChoices[index];
 if(!network)return;
 if(cmd==='visible')return osWifiVisible(field.type==='password');
 if(['abc','ABC','symbols'].includes(cmd)){
   keyboardPage=['abc','ABC','symbols'].indexOf(cmd);osKeyboard();return;
 }
 const mode=field.dataset.mode,sae=mode!=='wpa2'&&network.kind==='sae';
 if(cmd==='erase'||cmd.startsWith('key:')){
   let start=field.selectionStart;
   const end=field.selectionEnd;
   const value=cmd==='erase'?'':String.fromCodePoint(Number(cmd.slice(4)));
   if(cmd==='erase'&&start===end&&start)start-=Array.from(field.value.slice(0,start)).pop().length;
   const next=field.value.slice(0,start)+value+field.value.slice(end);
   if(value&&new TextEncoder().encode(next).length>(sae?63:64))return show('Das WLAN-Passwort ist zu lang.');
   field.setRangeText(value,start,end,'end');
   field.scrollLeft=field.scrollWidth;
   return;
 }
 if(cmd==='connect'){
   const bytes=new TextEncoder().encode(field.value).length;
   if(sae&&(!bytes||bytes>63))return show('Für WPA3 bitte 1 bis 63 Byte eingeben.');
   if(!sae&&(bytes<8||bytes>63)&&!/^[0-9a-fA-F]{64}$/.test(field.value))
     return show('Für WPA2 bitte 8 bis 63 Byte oder genau 64 Hexadezimalzeichen eingeben.');
   const {ssid,kind}=network,select='os:select:'+index;
   const retries=[[select,mode?'Standard versuchen':'Erneut versuchen']];
   if(network.mixed)retries.push([select+':wpa2','Mit WPA2 versuchen']);
   if(network.dualBand)retries.push([select+':bg','2,4 GHz versuchen']);
   const body={action:'connect',ssid,kind,password:field.value};
   // Each retry is a new, explicit choice. Never combine radio and security overrides.
   if(mode==='wpa2'&&network.mixed)body.kind='wpa2-only';
   if(['a','bg'].includes(mode)&&network.dualBand)body.band=mode;
   return osRequest(body,'Verbindung wird hergestellt',ssid,data=>{
     clock();dialog('WLAN verbunden',[ssid,data.ip,data.warning].filter(Boolean).join(' · '),[['dismiss','Fertig'],['os:wifi','Netzwerk']]);
   },retries);
 }
}

// Only the privileged OS service selects and verifies packages.
let osUpdateVersion='', osUpdateTarget='', osAnnounced='', osUsbPresent=false;
let osPrevious='', osRollbackPending=false;
// This is display text only. The service chooses the inactive partition.
function osOtherSlot(slot){return slot==='A'?'B':slot==='B'?'A':''}
function osSlotInfo(slot){
 const next=osOtherSlot(slot);
 return next?'System '+slot+' aktiv · Updateziel System '+next:'';
}
function osUpdateSummary(data){
 return ['GALAXIO OS '+data.current,osSlotInfo(data.slot),data.message].filter(Boolean).join(' · ');
}
let osCleanup=null;
function osStorageAmount(bytes){
 if(!Number.isSafeInteger(bytes)||bytes<0)return '';
 const [factor,unit]=bytes&&bytes%1048576===0?[1048576,'MiB']:bytes%1024===0?[1024,'KiB']:[1,'Byte'];
 return (bytes/factor).toLocaleString('de-DE')+' '+unit;
}
function osStorageDialog(data,prefix=''){
 const pc=hub.profile()?.arch==='x86_64';
 const gib=bytes=>(bytes/1073741824).toLocaleString('de-DE',{maximumFractionDigits:1})+' GiB';
 const row=(name,free,total,olderFree,olderTotal)=>{
   const available=Number.isSafeInteger(free)&&Number.isSafeInteger(total)&&total>0&&free>=0&&free<=total;
   const amount=available?(free<1048576?osStorageAmount(free):Math.floor(free/1048576).toLocaleString('de-DE')+' MiB'):olderFree;
   const capacity=available?gib(total):olderTotal;
   const headline=available&&free>=1073741824?gib(free):amount;
   const percentage=available?Math.floor(free/total*100):0;
   const detail=available?'<small>'+esc((!percentage&&free?'Unter 1':percentage)+' % frei'+
      (headline!==amount?' · '+amount:''))+'</small>':'';
   const exact=available?' title="'+free.toLocaleString('de-DE')+' von '+total.toLocaleString('de-DE')+' Byte frei"':'';
   const bar=available?'<progress aria-label="'+esc(name)+' · freier Platz" value="'+free+'" max="'+total+'"></progress>':'';
   return '<div'+exact+'><b>'+esc(name)+'</b><strong>'+esc(headline+' frei'+(capacity?' von '+capacity:''))+'</strong>'+bar+detail+'</div>';
 };
 const slots=osSlotInfo(data.slot);
 const summary=prefix+(slots?slots+'. ':'')+'Die Größe der beiden Systembereiche A und B bleibt fest.';
 const expand=data.expand?(data.expandableBytes>0?'Noch nicht zugeteilt · '+osStorageAmount(data.expandableBytes)+'. ':
    data.expandableBytes===0?'Dateisystem auf die vorhandene Partition erweitern. ':'')+
    'Datenpartition auf bis zu '+data.max.toLocaleString('de-DE')+' GiB erweitern.':
    'Die Datenpartition nutzt bereits den verfügbaren Bereich.';
 osCleanup=data.cleanupBytes>0&&Number.isSafeInteger(data.cleanupBytes)&&/^[a-f0-9]{64}$/.test(data.cleanupToken)?
   {token:data.cleanupToken,amount:osStorageAmount(data.cleanupBytes)}:null;
 const details='<section class="os-storage">'+
   row(pc?'ROMs, Spiele und Daten':'Datenpartition für Spiele und Updates',data.freeBytes,data.totalBytes,
       Number.isInteger(data.freeMiB)?data.freeMiB+' MiB':data.free+' GiB',data.total+' GiB')+
   (Number.isInteger(data.bootFreeMiB)?row(pc?'Startdateien von GALAXIO OS':'Startpartition für Windows und ROMs',data.bootFreeBytes,data.bootTotalBytes,
       data.bootFreeMiB+' MiB',data.bootTotalMiB?gib(data.bootTotalMiB*1048576):''):'')+
   '<small>'+esc(expand)+'</small>'+
   (osCleanup?'<small>Unterbrochener Update-Download · '+esc(osCleanup.amount)+' belegter Speicher</small>':'')+
   '</section>';
 dialog('Speicherplatz',summary,[...(data.expand?[['os:ota-expand','Speicher erweitern']]:[]),
   ...(osCleanup?[['os:ota-clean-ask','Teil-Download löschen']]:[]),
   ['os:rom-drive','USB-Spielespeicher'],['os:roms','Spiele übertragen'],['os:rom-manage','Spiele löschen'],
   ['os:ota-status','Softwareupdate'],['dismiss','Schließen']],details);
}
// This only checks device identities. Reading the stick needs an explicit action.
async function osUsbWatch(){
 try{
   if(document.hidden||!document.hasFocus()||!modal.hidden)return;
   const state=await hostAPI('os',{action:'ota-usb-status'});
   if(typeof state?.usbPresent!=='boolean')return;
   if(state.usbPresent&&!osUsbPresent)show('USB erkannt · Spiele unter USB-Spielespeicher, Updates unter Softwareupdate');
   osUsbPresent=state.usbPresent;
 }catch{}
}
// The service owns the transfer. Display its status without taking focus,
// restarting an interrupted operation or ever sending an apply command.
const osTask=(()=>{
 let state='',phase='',watch=0,notice='',storageHelp=false;
 const badge=document.createElement('button');
 badge.id='os-update';
 badge.dataset.action='os:update';
 badge.setAttribute('aria-haspopup','dialog');
 badge.hidden=true;
 $('#os-power').before(badge);
 function renderStatus(){
   const row=document.querySelector('main [data-action="os:ota-status"] small');
   if(row)row.textContent=state||'Online oder vom USB-Stick aktualisieren';
   const item=modal.querySelector('#dl-update');
   if(item){
     item.hidden=!state;
     item.querySelector('span').textContent=state;
   }
   if(notice&&modal.hidden&&!document.hidden&&document.hasFocus()&&!Retro.active&&!window.jetInput){
     show(notice);
     notice=''
   }
 }
 function update(data,usb){
   const next=data.busy?'busy':data.ready||data.prepared?'ready':'failed';
   storageHelp=next==='failed'&&data.storageHelp;
   if(next!==phase){
     notice=next==='busy'?'Update läuft im Hintergrund'+(usb?' · USB-Stick eingesteckt lassen':''):
       next==='ready'?'Update bereit · Neustart unter System → Softwareupdate':
       data.storageHelp?'Speicherplatz prüfen · System → Softwareupdate':'Update gestoppt · System → Softwareupdate';
   }
   phase=next;
   state=phase==='busy'?'Update läuft · '+data.message:data.prepared?'Version '+data.prepared+' geprüft · Neustart zum Installieren':
      phase==='ready'?'Update bereit · Neustart zum Testen':
      'Update gestoppt · '+data.message;
   const percent=String(data.message).match(/\b(\d{1,3})\s*%/);
   const label=phase==='busy'?(percent?percent[1]+' %':'Update'):phase==='ready'?'Bereit':'Fehler';
   badge.title=state;
   badge.setAttribute('aria-label',state);
   badge.dataset.phase=phase;
   const icon=phase==='ready'?'refresh':phase==='failed'?'info':/^(Download|USB)/.test(data.message)?'download':'gear';
   badge.innerHTML=ico(icon)+'<span>'+label+'</span>';
   badge.hidden=false;
   renderStatus()
 }
 async function follow(id,recovering=false){
   if(id!==watch)return;
   let next;
   try{next=await hostAPI('os',{action:'ota-status'})}catch{}
   if(id!==watch)return;
   if(!next?.ok)return setTimeout(()=>follow(id,recovering),5000);
   // A check for new versions can also be busy. Only follow actual installs.
   if(recovering&&!next.installing&&!next.ready&&!next.prepared&&!next.storageHelp)return;
   update(next);
   if(next.busy)setTimeout(()=>follow(id),1600)
 }
 function track(data,usb=false){
   if(!data?.ok)return;
   const id=++watch;
   update(data,usb);
   if(data.busy)setTimeout(()=>follow(id),1400)
 }
 function recover(){
   if(!phase||phase==='failed')follow(++watch,true)
 }
 function storageExpanded(){
   if(storageHelp)clear()
 }
 function clear(){
   ++watch;
   storageHelp=false;
   state=phase=notice='';
   badge.hidden=true;
   // The gamepad cannot return to a hidden header button.
   if(returnTarget===badge)returnTarget=null;
   if(selection===badge)choose(preferred(),false);
   renderStatus()
 }
 return {track,renderStatus,recover,storageExpanded,clear}
})();
function osUpdate(cmd){
 if(osRollbackPending)return;
 if(cmd.startsWith('ota-boost-')){
   if(!osUpdateVersion||document.hidden||modal.hidden||
      !modal.querySelector('[data-action="os:'+cmd+'"]'))return;
   if(cmd!=='ota-boost-cancel'&&osClockGameOpen())return show('Beende zuerst dein Spiel.');
   if(cmd==='ota-boost-ask'||cmd==='ota-boost-usb-ask'){
     const usb=cmd==='ota-boost-usb-ask';
     return dialog('GALAXIO OS '+osUpdateVersion+' vorbereiten?',
       (usb?'USB-Stick bis zum Ende der Prüfung eingesteckt lassen. ':'GALAXIO lädt das Update im Hintergrund. ')+
       'Der Spieltakt bleibt aktiv. Nach der Prüfung wählst du den Neustart unter Softwareupdate.',
       [['os:ota-status','Zurück'],[usb?'os:ota-boost-usb-stage':'os:ota-boost-stage','Vorbereiten']]);
   }
   if(cmd==='ota-boost-restart')return dialog('GALAXIO OS '+osUpdateVersion+' installieren?',
     'GALAXIO startet mit Werkstakt neu, prüft die Signatur erneut, überschreibt das inaktive System und startet dann automatisch zum Test. Netzteil angeschlossen lassen. Dein Taktprofil bleibt gespeichert und kehrt beim nächsten normalen Start nach dem Test zurück.',
     [['dismiss','Später'],['os:ota-boost-apply','Installieren und neu starten']]);
 }
 if(cmd==='ota-rollback-ask'||cmd==='ota-rollback'){
   // Only the active confirmation dialog can submit a request. The service
   // selects the verified slot; no slot, path or version is sent by the UI.
   if(!osPrevious||modal.hidden||!modal.querySelector('[data-action="os:'+cmd+'"]'))return;
   if(Retro.active||window.jetInput||portal.game()||document.hidden)return show('Beende zuerst dein Spiel.');
   if(cmd==='ota-rollback-ask')return dialog('GALAXIO OS '+osPrevious+' testen?',
     'Speichere und beende zuerst alle Spiele. GALAXIO startet die Vorversion einmal zum Test. Erst wenn die Spieleauswahl geladen ist, wird sie übernommen. Bei einem Fehlstart bleibt das aktuelle System erhalten. Spiele, Spielstände und persönliche Daten bleiben auf dem Gerät.',
     [['dismiss','Abbrechen'],['os:ota-rollback','Jetzt neu starten']]);
   osPrevious='';
   return osRequest({action:cmd,confirm:'yes'},'Zur Vorversion',
     'Vorherige Version wird geprüft. Bei Erfolg startet GALAXIO neu.',
     ()=>dialog('Neustart','Der Teststart der Vorversion wird vorbereitet.',[]));
 }
 if(cmd==='ota-usb-help')return dialog('Update vom USB-Stick',
  'Lege die .ota.zip und die passende .ota.zip.sig unverändert zusammen ins Hauptverzeichnis eines FAT32- oder exFAT-Sticks. Es wird nur nach neueren Versionen für dieses Gerät gesucht.',
  [['os:ota-usb','USB-Stick prüfen'],['os:ota-status','Zurück']]);
 if(cmd==='ota-usb-ask'||cmd==='ota-ask'){
  const usb=cmd==='ota-usb-ask';
  return dialog('GALAXIO OS '+osUpdateVersion+(usb?' vom USB-Stick':'')+' installieren?',
   (usb?'GALAXIO prüft das Paket offline. Auch eine signierte Beta ist möglich. ':'GALAXIO lädt und prüft das Update im Hintergrund. ')+
   'Danach überschreibt GALAXIO '+(osUpdateTarget?'das inaktive System '+osUpdateTarget:'die inaktive Systempartition')+'. '+
   'Nach der Installation wird die Zwischenkopie entfernt. '+
   (usb?'Stick und Netzteil':'Netzteil')+' angeschlossen lassen. Du bestimmst den Neustart.',
   [['os:ota-status','Zurück'],[usb?'os:ota-usb-install':'os:ota-install','Installieren']]);
 }
 if(cmd==='ota-test')return dialog('Neues System testen?',
  'Speichere zuerst deinen Spielstand. Erst wenn die Spieleauswahl geladen ist, wird das neue System übernommen.',
  [['dismiss','Später'],['os:ota-apply','Jetzt neu starten']]);
 if(cmd==='ota-clean-ask'||cmd==='ota-clean'){
   if(!osCleanup||document.hidden||modal.hidden||!modal.querySelector('[data-action="os:'+cmd+'"]'))return;
   if(cmd==='ota-clean-ask')return dialog('Teil-Download löschen?',
     'Der abgebrochene Update-Download belegt '+osCleanup.amount+'. Danach beginnt der Download von vorn. '+
     'Beide Systeme, Spiele und Spielstände bleiben erhalten.',
     [['os:ota-storage','Abbrechen'],['os:ota-clean','Ja, löschen']]);
   const token=osCleanup.token;
   osCleanup=null;
   return osRequest({action:cmd,confirm:'yes',token},'Speicherplatz','Teil-Download wird entfernt …',
     data=>osStorageDialog(data,'Teil-Download entfernt ('+osStorageAmount(data.removedBytes)+'). '));
 }
 if(cmd==='ota-expand')return dialog('Speicher erweitern?',
  'GALAXIO fügt den freien Bereich am Ende des Laufwerks dauerhaft der Datenpartition hinzu. Die Startpartition bleibt gleich groß. Verwende nur ein für GALAXIO reserviertes Medium. Sichere vorher deine Daten und schließe das Netzteil an.',
  [['dismiss','Abbrechen'],['os:ota-grow','Speicher erweitern']]);
 const payload={action:cmd};
 if(['ota-boost-stage','ota-boost-usb-stage','ota-boost-apply','ota-boost-cancel'].includes(cmd)){
   payload.confirm='yes';
   payload.version=osUpdateVersion
 }
 if(['ota-install','ota-usb-install','ota-grow','ota-apply'].includes(cmd))payload.confirm='yes';
 if(cmd==='ota-install'||cmd==='ota-usb-install')payload.version=osUpdateVersion;
 const storage=['ota-storage','ota-grow'].includes(cmd);
 osRequest(payload,storage?'Speicherplatz':'Softwareupdate',
   cmd==='ota-grow'?'Speicher wird erweitert. Nicht ausschalten.':'Einen Moment …',async data=>{
    if(storage)return osStorageDialog(data,cmd==='ota-grow'?'Speicher erweitert. Update erneut prüfen. ':'');
    if(cmd==='ota-boost-apply')return dialog('Neustart','GALAXIO startet mit Werkstakt und setzt das Update fort.',[]);
    if(cmd==='ota-boost-cancel')osTask.clear();
    if(cmd==='ota-apply')return dialog('Neustart','Der Teststart wird vorbereitet.',[]);
    if((cmd==='ota-status'&&(data.ready||data.installing||data.prepared))||data.storageHelp)osTask.track(data);
    if(data.prepared&&!data.busy){
      osPrevious='';
      osUpdateVersion=data.prepared;
      const playing=osClockGameOpen();
      return dialog('GALAXIO OS '+data.prepared+' geprüft',data.message+
        (playing?' Beende zuerst das laufende Spiel.':' GALAXIO wechselt für die Installation automatisch zum Werkstakt.'),
        [['dismiss','Später'],...(playing?[]:[['os:ota-boost-restart','Weiter zur Installation']]),
         ['os:ota-boost-cancel','Vorbereitung aufheben']]);
    }
    // The preference survives a stock boot. Only the current firmware
    // session blocks installation. The daemon still checks each write.
    let active=false,verified=false;
    if(!data.busy&&osVideoDriver.pi(hub.profile())){
      const panel=modal.firstChild;
      let state;
      try{state=await hostAPI('os',{action:'oc-status'})}catch{}
      if(modal.hidden||modal.firstChild!==panel)return;
      active=state?.ok===true&&state.supported===true&&state.active===true;
      verified=active&&state.verified===true&&state.enabled===true&&state.continuous===true;
    }
    osUpdateVersion=data.version;
    osUpdateTarget=osOtherSlot(data.slot);
    const usb=data.source==='usb';
    osPrevious=!active&&!data.busy&&!data.installing&&!data.ready&&data.previous&&
      ['A','B'].includes(data.previousSlot)&&data.previousSlot!==data.slot?
      data.previous+' · System '+data.previousSlot:'';
    const actions=data.busy?[]:data.ready?(active?[]:[['os:ota-test','Neustart zum Testen']]):[
     ...(data.storageHelp?[['os:ota-storage','Speicherplatz prüfen']]:[]),
     ...(!active&&data.version?[[usb?'os:ota-usb-ask':'os:ota-ask',(usb?'USB · ':'Version ')+data.version+(data.resume?' fortsetzen':' installieren')]]:[]),
     ['os:ota-check','Jetzt prüfen'],['os:ota-usb-help',usb?'Erneut vom USB-Stick prüfen':'Update vom USB-Stick'],
     ...(osPrevious?[['os:ota-rollback-ask','Zur Vorversion']]:[]),
     ['os:ota-beta','Kanal · '+(data.beta?'Beta':'Stabil')],
     ['os:ota-auto','Automatisch prüfen · '+(data.auto?'An':'Aus')]];
    let summary=osUpdateSummary(data)+(osPrevious?' Vorversion '+osPrevious+'.':'');
    if(active){
      if(data.version)summary+=' '+(usb?'USB · ':'')+'Version '+data.version+'.';
      summary+=' Spieltakt aktiv. Deine Einstellung bleibt erhalten.';
      if(osClockGameOpen()){
        summary+=' Beende zuerst das laufende Spiel.';
      }else{
        actions.unshift(['os:gameclock:return','Mit Werkstakt neu starten']);
        if(verified&&!data.ready){
          summary+=' Updates lassen sich jetzt vorbereiten. GALAXIO wechselt bei der Installation selbst zum Werkstakt.';
          if(data.version)actions.unshift([usb?'os:ota-boost-usb-ask':'os:ota-boost-ask',
            (usb?'USB · ':'Version ')+data.version+' vorbereiten']);
        }else summary+=' Zum Installieren mit Werkstakt neu starten und das Update erneut wählen.';
      }
      actions.unshift(['dismiss','Schließen']);
    }else actions.push(['dismiss',data.busy?'Im Hintergrund weiter':'Schließen']);
    dialog('Softwareupdate',summary,actions);
    if(data.busy){
     // Keep focus on the same button while copying. Only replace this
     // dialog when the operation completes, never reopen a closed dialog.
     const current=modal.firstChild, label=current.querySelector('p');
     const refresh=async()=>{
       if(modal.firstChild!==current||modal.hidden)return;
       let next;
       try{next=await hostAPI('os',{action:'ota-status'})}catch{}
       if(modal.firstChild!==current||modal.hidden)return;
       if(!next?.busy)return osUpdate('ota-status');
       label.textContent=osUpdateSummary(next);
       setTimeout(refresh,1500);
     };
     setTimeout(refresh,1000);
    }
 });
}
async function osBoot(){
 try{
  if(!document.querySelector('main [data-action]'))return setTimeout(osBoot,3000);
  const healthy=await hostAPI('os',{action:'ota-healthy'});
  if(!healthy?.ok)throw Error();
  if(healthy.clockRestart)return dialog('Übertaktung',healthy.clockRestart,[]);
  if(healthy.usbRestored){await refresh();render(true)}
  if(healthy.updateResumed)osUpdate('ota-status');
  else if(typeof osGameClock!=='undefined'&&await osGameClock.afterBoot())return;
  osTask.recover();
  osCare.boot();
  osMenuPoll(osUsbWatch,4500,0);
  const poll=async()=>{
    try{
     if(document.hidden||!document.hasFocus())return;
     let data=await hostAPI('os',{action:'ota-poll'});
     for(let i=0;i<20&&data?.busy;i++){
      await new Promise(resolve=>setTimeout(resolve,2000));
      data=await hostAPI('os',{action:'ota-status'});
     }
     if(data?.version&&data.source!=='usb'&&data.version!==osAnnounced){
       osAnnounced=data.version;show('GALAXIO OS '+data.version+' verfügbar · System → Softwareupdate');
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
 if(action==='cores-install'||action==='cores-repair')args.confirm='yes';
 if(action==='cores-repair-confirm')return dialog('Von SD-Karte reparieren?',
   'GALAXIO prüft die Archive auf der Startkarte und ersetzt nur fehlende oder beschädigte Dateien. Deine Spiele und Spielstände bleiben erhalten. Es wird keine Internetverbindung benötigt.',
   [['dismiss','Abbrechen'],['os:cores-repair','Offline reparieren']]);
 if(action==='cores-confirm')return dialog('Weitere Konsolen einrichten?',
   'Direktbezug von Libretro für den privaten Gebrauch. Einige Lizenzen beschränken die kommerzielle Nutzung. Hinweise auf der Startpartition unter Retro/NOTICE.md. Es werden keine Spiele oder BIOS-Dateien geladen.',
   [['dismiss','Abbrechen'],['os:cores-install','Herunterladen und prüfen']]);
 osRequest(args,'Retro-Konsolen','Lokale Dateien werden geprüft …',async data=>{
   const title='Retro-Konsolen · '+(data.total-data.missing.length)+' von '+data.total+' Zusatzpaketen';
   if(data.busy){
     dialog(title,(data.offline?'Prüfe von der SD-Karte · ':'Lade und prüfe ')+(data.current||'Dateien')+' … Bereits geprüfte Pakete bleiben gespeichert.',
       [['dismiss','Im Hintergrund'],['os:cores-cancel','Abbrechen']]);
     const busy=modal.firstChild;
     setTimeout(()=>{if(!modal.hidden&&busy===modal.firstChild)osCores('cores-status')},1700);
     return;
   }
   const current=modal.firstChild;
   await refresh();
   if(current!==modal.firstChild||modal.hidden)return;
   const missing=data.missing.length;
   const options=[];
   let info='Alle Zusatzpakete sind geprüft und offline verfügbar. Wähle dein Spiel unter Retro. Einige Systeme benötigen eigene Firmware. Leistung und Kompatibilität hängen vom Spiel und der Hardware ab.';
   if(missing){
     info='Fehlend oder beschädigt · '+data.missing.join(', ')+'.';
     if(data.onCard){
       info+=' Auf der SD-Karte gefunden · '+data.onCard+' von '+missing+' Archiven. GALAXIO kann sie ohne Internet prüfen und installieren.';
       options.push(['os:cores-repair-confirm','Von SD-Karte reparieren']);
     }
     if(data.failed.length)info+=' Zuletzt fehlgeschlagen bei '+data.failed.slice(0,2).join(', ')+'.';
     if(!data.onCard||data.onCard<missing||data.failed.length){
       info+=' Online-Bezug bis zu '+data.mb+' MiB, entpackt '+data.mib+' MiB.';
       options.push(['os:cores-confirm','Online ergänzen'],['os:wifi','Netzwerk'],['os:ota-status','Softwareupdate']);
     }
   }
   dialog(title,info,[...options,['retro:systems','Systeme und Formate'],['dismiss','Schließen']]);
 });
}

// A focused built-in game can renew the same short CPU lease as an external window.
osMenuPoll(()=>{
 if((window.Retro?.active||window.jetInput||portal.game())&&['arm64','x86_64'].includes(hub.profile()?.arch)){
   hostAPI('os',{action:'boost-play'}).catch(()=>{});
 }
},3000);
