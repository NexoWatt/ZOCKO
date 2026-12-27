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
