// OS-only input setup. No discovery, radio changes or pairing on first boot.
const osInputs=(()=>{
 const saved='osPadReady';
 const labels={pad:'Gamepad',keyboard:'Tastatur',mouse:'Maus',other:'Gerät'};
 const icons={
  usb:'<path d="M12 19V3m-3 3 3-3 3 3m-3 11-6-5V9m6 5 6-4V8"/><circle cx="12" cy="20" r="2"/><circle cx="6" cy="8" r="1"/><path d="M17 6h2v2h-2z"/>',
  radio:'<path d="m5 6 13 12-6 4V2l6 4L5 18"/>',
  joy:'<path d="M10 3H7a4 4 0 0 0-4 4v10a4 4 0 0 0 4 4h3zm4 0h3a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4h-3z"/><circle cx="6.5" cy="8" r="1"/><circle cx="17.5" cy="15" r="1"/>',
  wii:'<rect x="3" y="2" width="8" height="20" rx="2"/><path d="M5.5 6h3M7 4.5v3M7 11h0m0 5h0m0 3h0m10-9c-1-3 5-4 4 1l-1 6c-.3 2-3 2-3 0zm2 9c0 3-5 4-6 1"/>',
  mouse:'<rect x="5" y="2" width="14" height="20" rx="7"/><path d="M12 6v4"/>',
  keyboard:'<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 9h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M6 12h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M8 15h8"/>'
 };
 const icon=type=>Object.hasOwn(icons,type)?'<svg aria-hidden="true" class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+icons[type]+'</svg>':ico('pad');
 const button=(key,label,style='plain')=>btn('os:bt:'+esc(key),label,style);
 const caption=d=>esc(d.name||labels[d.kind]||'Gerät');
 const wired=p=>p.bus===3&&!p.wireless;
 const waiting=d=>d.connected&&d.kind==='pad'&&d.playerId===null;
 const rejected=d=>waiting(d)&&(d.inputAction==='auth'||d.inputReply==='auth');
 const ds4=d=>/^054C:(05C4|09CC)$/.test(d.padModel||'');
 // A temporary link can leave a "paired" record even after the pad has
 // gone away. Only the service can tell us when it is safe to pair again.
 const pairHere=d=>d.canPair===true||waiting(d)&&(!d.paired||['unpaired','temporary'].includes(d.inputAction));
 const trustHere=d=>d.connected&&d.kind==='pad'&&d.bonded===true&&d.trusted===false;
 const ps4=d=>d?.kind==='pad'&&(ds4(d)||/acegamer|dualshock ?4|ps[- ]?4|^wireless controller$/i.test(d.name||''));
 const pairingTip='PS4 / ACEGAMER · Bei ausgeschaltetem Pad SHARE + PS (bzw. SHARE + Home) bis zum schnellen Blinken halten.';
 const detachTip='Wähle am bisherigen Gerät (z. B. AK1) nur bei diesem Pad „Trennen“.';
 const canRescan=(data,d)=>d?.kind==='pad'&&d.paired&&!d.connected&&!d.playerId&&!d.temporary&&
   d.autoLink!=='wired'&&data.powered&&!data.busy&&(!data.usbReady||data.scanning);
 function automatic(d,details=false){
   if(d.connected||d.kind!=='pad'||!d.paired||d.temporary)return '';
   switch(d.autoLink){
    case 'lost':{
      const by={local:'Konsole hat getrennt',remote:'Pad hat getrennt',timeout:'Funkantwort fehlt'};
      const who=Object.hasOwn(by,d.linkReason)?by[d.linkReason]:'Grund unbekannt';
      return details?'Die Verbindung hielt nur kurz. '+who+'. GALAXIO versucht es erneut. Lass das Pad eingeschaltet.':'Kurz verbunden · '+who;
    }
    case 'auth':return details?'Die gespeicherte Kopplung wurde abgewiesen.':'Kopplung abgewiesen';
    case 'permission':return details?'Wähle „Verbinden“, um dein eigenes Pad für die automatische Verbindung freizugeben.':'Freigabe fehlt';
    case 'paused':return details?'Die Automatik pausiert nach dem Trennen. Wähle „Verbinden“, um sie fortzusetzen.':'Automatik pausiert';
    case 'wired':return details?'Dieses Pad ist über USB aktiv. Ziehe das Kabel ab und schalte das Pad ein.':'Über USB aktiv';
    case 'trying':return details?'GALAXIO verbindet das Pad. Lass es eingeschaltet.':'Verbindung läuft …';
    case 'ready':return details?'Schalte den Controller normal ein. GALAXIO verbindet ihn automatisch, auch bei geschlossenem Menü.':'Automatik aktiv';
    case 'pending':return details?'GALAXIO wartet auf den Funkadapter oder die Gerätedaten.':'Automatik wartet';
    default:return '';
   }
 }
 function bondLabel(d){
   if(d.kind!=='pad'||rejected(d))return '';
   if(d.bonded===true)return d.trusted?' · Kopplung gespeichert':' · Kopplung gespeichert · Freigabe fehlt';
   if(d.bonded===false&&d.paired&&d.inputAction!=='unpaired')return ' · Dauerhafte Kopplung unbestätigt';
   return '';
 }
 const retryInput=d=>waiting(d)&&!rejected(d)&&!pairHere(d)&&d.paired&&(d.canRelink||
   d.inputStatus==='missing'&&['failed','untrusted','paused'].includes(d.inputAction));
 function diagnostic(d){
   const model=/^[0-9A-F]{4}:[0-9A-F]{4}$/.test(d.padModel||'')?d.padModel:'';
   if(!waiting(d))return '';
   const replies={accepted:'Profil bestätigt',busy:'Profil belegt',timeout:'Antwort fehlt',
     channel:'Eingabekanal nicht geöffnet',services:'Dienstsuche fehlgeschlagen',
     pending:'Bluetooth schließt die Verbindung ab …',socket:'Eingabekanal blockiert',
     refused:'Verbindungsversuch abgelehnt',interrupted:'Eingabekanal unterbrochen',
     unknown:'Profilaufbau fehlgeschlagen',
     error:'Profilfehler',unavailable:'Profil fehlt',discovery:'Suche läuft'};
   const reply=Object.hasOwn(replies,d.inputReply)?replies[d.inputReply]:'';
   const info=[model,reply].filter(Boolean).join(' · ');
   return info?' · '+esc(info):'';
 }
 function reason(d){
   if(rejected(d))return 'Kopplung abgewiesen. Bitte neu koppeln.';
   if(trustHere(d))return 'Wähle „Pad freigeben“ für die automatische Verbindung.';
   if(d.inputAction==='temporary')return 'Nur vorübergehend gekoppelt. Wähle „Jetzt koppeln“.';
   if(pairHere(d))return 'Kopplung fehlt. Wähle „Jetzt koppeln“.';
   if(d.canRelink)return (d.inputStatus==='driver'?'Controller-Treiber noch nicht bereit.':'Keine Eingabe erkannt.')+
     ' Wähle „Pad neu verbinden“.';
   if(d.inputAction==='settling')return d.inputReply==='pending'?'Lass das Pad eingeschaltet.':'Bluetooth schließt die Verbindung ab …';
   switch(d.inputStatus){
     case 'driver':return d.inputAction==='reset'?'GALAXIO verbindet den Controller-Treiber erneut.':
       d.inputAction==='failed'?'Controller-Treiber fehlt. USB-Datenkabel testen.':
       'Controller-Treiber noch nicht bereit.';
     case 'permission':return 'Kein Zugriff auf die Spieleingabe.';
     case 'unsupported':return 'Das Gerät meldet keine nutzbaren Gamepad-Tasten.';
     case 'missing':
       switch(d.inputAction){
         case 'request':return 'GALAXIO verbindet die Tasten …';
         case 'retry':return 'GALAXIO fordert die Spieleingabe erneut an …';
         case 'reset':return 'GALAXIO baut die Verbindung neu auf …';
         case 'failed':return 'Keine Eingabe erkannt. Wähle „Eingabe verbinden“.';
         case 'untrusted':return 'Wähle „Eingabe verbinden“ für dein eigenes Pad.';
         case 'no-hid':return 'Das Pad meldet noch kein Eingabeprofil.';
         case 'le':return 'Bluetooth LE wartet auf Tasten. Prüfe den Modus am Pad und schalte es bei Bedarf aus und wieder ein.';
         case 'paused':return 'Automatik pausiert. Wähle „Eingabe verbinden“.';
         default:return 'Noch kein Bluetooth-Eingabeprofil.';
       }
     default:return 'Warte kurz und drücke eine Taste.';
   }
 }
 // Only usable inputs are counted. A device still starting up may show
 // the next free number, but cannot take the menu away from a working pad.
 function pendingSlots(devices){
   const free=[1,2,3,4].filter(n=>!osPlayers.players().some(p=>p.slot===n));
   const slots=new Map();
   for(const d of devices.filter(waiting).sort((a,b)=>(a.connectedOrder||0)-(b.connectedOrder||0))){
     if(!free.length)break;
     slots.set(free.shift(),d);
   }
   return slots;
 }
 function statusOf(d){
   if(!d.connected&&pairHere(d))return 'Kopplung nicht gespeichert · Zum Koppeln wählen';
   if(automatic(d))return 'Gekoppelt · '+automatic(d);
   if(!d.connected)return d.paired?(bondLabel(d).slice(3)||'Gekoppelt'):unnamed(d)?'Adresse prüfen':'Zum Koppeln wählen';
   if(waiting(d))return 'Verbunden · Noch keine Spieleingabe · '+reason(d)+diagnostic(d)+bondLabel(d);
   const player=d.playerId&&osPlayers.players().find(p=>p.id===d.playerId);
   if(!player)return 'Verbunden'+bondLabel(d);
   return 'Verbunden · <b class="bt-seat">'+(player.slot?'Spieler '+esc(player.slot):'Wartet auf freien Platz')+'</b>'+bondLabel(d);
 }
 let current=null;
 function open(first=false){
   if(current)return;
   dialog('Controller & Bluetooth','',[]);
   modal.innerHTML='<section id="bt-panel" role="dialog" aria-modal="true" aria-labelledby="modal-title">'+
    '<div class="bt-title"><div><small>'+(first?'Willkommen bei GALAXIO':'GALAXIO OS · System')+'</small>'+
      '<h2 id="modal-title">Controller &amp; Bluetooth</h2></div><div class="bt-input" id="bt-live"></div></div>'+
    '<div id="bt-feedback" role="status" hidden></div><div id="bt-body"></div><div class="bt-foot">'+
     '<div><span class="bt-hint"><kbd>A</kbd> Wählen</span><span class="bt-hint"><kbd>B</kbd> Zurück</span></div>'+
     button('done',(first?'Weiter zu GALAXIO':'Zurück zu System')+ico('arrow'),'main')+'</div></section>';
   const s=current={first,root:$('#bt-panel'),body:$('#bt-body'),data:null,seq:0,waiting:false,writing:false,
     device:null,forget:false,guide:null,order:[],activity:new Map(),events:new AbortController()};
   // The gamepad and Enter activate the selection via click(). A second
   // press when the prompt appears must not immediately reject it. Direct
   // pointer clicks and an explicit Back still work without a delay.
   s.root.addEventListener('click',e=>{
     if(!e.isTrusted&&e.target.closest('[data-action="os:bt:reject"]')&&performance.now()<s.rejectAfter)
       e.stopPropagation();
   },{signal:s.events.signal});
   const activity=kind=>s.activity.set(kind,performance.now()+1400);
   const options={signal:s.events.signal,capture:true,passive:true};
   document.addEventListener('keydown',()=>activity('keyboard'),options);
   for(const event of ['pointermove','pointerdown']){
     document.addEventListener(event,e=>activity(e.pointerType==='touch'?'touch':'mouse'),options);
   }
   // The old scroll offset can put a selected device outside the list
   // when HDMI changes to a higher resolution while the dialog is open.
   window.addEventListener('resize',()=>{
     if(s.body.contains(selection))selection.scrollIntoView({block:'nearest',inline:'nearest'});
   },options);
   renderPanel(s,'os:bt:done');
   function monitor(){
     if(!osFocused()){
       clearInterval(s.monitor);
       s.monitor=null;
     }else if(s.monitor==null){
       s.monitor=setInterval(()=>live(s),150);
       live(s);
       if(!s.waiting)request(s,'status');
     }
   }
   const listener={signal:s.events.signal};
   window.addEventListener('blur',monitor,listener);
   window.addEventListener('focus',monitor,listener);
   document.addEventListener('visibilitychange',monitor,listener);
   s.timer=setInterval(()=>{
     if(!s.root.isConnected)return end();
     // Keep an explicit scan or pairing attempt and its confirmation alive.
     const data=s.data;
     if(!s.waiting&&(osFocused()||data?.scanning||data?.busy||data?.prompt||data?.usbReady))request(s,'status');
   },1500);
   monitor();
 }
 function live(s){
   if(!s.root.isConnected)return end();
   if(!osFocused())return;
   let pads=[];
   try{pads=Array.from(navigator.getGamepads?.()||[]).filter(p=>p?.connected&&!osPlayers.output(p))}catch{}
   if(pads.some(p=>p.buttons.some(b=>b.pressed)||p.axes.some(x=>Math.abs(x)>.3))){
     s.activity.set('pad',performance.now()+900);
   }
   const inputs=s.data?.inputs||[];
   const badges=['pad','keyboard','mouse'].map(kind=>{
     const list=inputs.filter(d=>d.kind===kind);
     const on=performance.now()<s.activity.get(kind);
     const count=kind==='pad'?(osPlayers.known()?osPlayers.players().length:Math.max(list.length,pads.length)):list.length;
     return '<span title="'+labels[kind]+'" class="'+(on?'active':count?'present':'')+'">'+icon(kind)+
       '<span>'+labels[kind]+'</span><b>'+(on?'Aktiv':count||'–')+'</b></span>';
   }).join('');
   if(s.badges!==badges){$('#bt-live').innerHTML=badges;s.badges=badges}
   if(s.guide==='players'&&!s.player){
     const active=osPlayers.activeIds(pads);
     for(const row of s.body.querySelectorAll('.bt-slot[data-action^="os:bt:player:"]')){
       const held=active.has(row.dataset.action.slice('os:bt:player:'.length));
       const signal=row.querySelector('.bt-held');
       if(signal&&signal.hidden===held)signal.hidden=!held;
     }
   }
 }
 // Keep discovery and pairing explicit even when the guide recognizes a device.
 const joySide=d=>/^(?:Nintendo )?Joy-Con \(([LR])\)$/i.exec(d.name||'')?.[1].toUpperCase();
 const isRemote=d=>/^(?:Nintendo )?RVL-CNT-01(?:-TR)?$|^Wii Remote(?: Plus)?$/i.test(d.name||'');
 const unnamed=d=>!d.name||d.name==='Eingabegerät'||/^(?:[\da-f]{2}[:-]){5}[\da-f]{2}$/i.test(d.name);
 function guideView(guide,devices,controls){
   if(guide==='pro'){
     return '<div class="bt-columns bt-guide"><section><h3>'+icon('pad')+'Pro Controller · Switch & PC</h3>'+
       '<ol><li><span>Wähle am Pad den gewünschten Modus. Beim <b>GGiking</b> im Switch-Modus <b>Home 3 Sekunden</b> halten, bis die LEDs blinken.</span></li>'+
       '<li><span>Geräte suchen und die Pads einzeln koppeln. Je nach Modus erscheint ein <b>Pro Controller</b> oder ein Xbox-Pad. Beim Einschalten denselben Modus wählen.</span></li>'+
       '<li><span>Später genügt Einschalten. USB hat Vorrang. Spieler 1 steuert das Menü.</span></li></ol></section>'+
       '<section><h3>'+icon('radio')+' Bluetooth</h3><p>Beim GGiking sollte für Spieler 1 die erste LED dauerhaft leuchten. Zum Test Turbo ausschalten. Alternativ den PC-Modus per USB testen.</p>'+
       '<div class="bt-tools">'+controls.scan+button('players','Spielerplätze')+button('overview','Alle Geräte')+'</div>'+
       controls.list+'</section></div>';
   }
   const joy=guide==='joy';
   const sides=new Set(devices.filter(d=>d.connected).map(joySide));
   const steps=joy?[
    'Nimm einen Joy-Con von der Switch ab. Halte <b>SYNC</b> an der Schiene zwischen SL und SR gedrückt, bis die LEDs blinken.',
    'Starte die Suche. Wähle <b>Joy-Con (L)</b> oder <b>Joy-Con (R)</b> und dann „Koppeln“.',
    'Kopple jede Seite einzeln. Für ein Paar wiederholst du die Schritte mit dem zweiten Joy-Con.'
   ]:[
    'Starte die Suche. Drücke kurz den roten <b>SYNC</b>-Knopf am oder im Batteriefach.',
    'Wähle <b>Nintendo RVL-CNT-01</b> oder <b>-01-TR</b> und „Koppeln“. Gib keine PIN ein.',
    'Stecke den <b>Nunchuk</b> unten an die Wii Remote. Er braucht keine eigene Kopplung.'
   ];
   const hint=joy?'<div class="bt-sides">'+['L','R'].map(side=>'<span class="'+(sides.has(side)?'bt-paired':'')+'">'+
    side+' · '+(sides.has(side)?'Verbunden':'Offen')+'</span>').join('')+'</div>'+
    '<p>Einzeln mit SL und SR oben halten. L und R bilden ein Paar. Nur für die erste Switch, ohne Joy-Con 2.</p>':
    '<p>Für Wii-Spiele benötigt Spieler 1 eine kompatible Sensorleiste mit Bluetooth-Adapter oder direkten Bluetooth-Zugriff. Die Menükopplung allein reicht nicht.</p>'+
    '<p>IR-Zeiger mit aktiver Sensorleiste.</p>';
   const real=joy?'':button('real-wii','Real Wii Remote · '+(controls.realWii?'Ein':'Aus'),'bt-help');
   return '<div class="bt-columns bt-guide"><section><h3>'+icon(guide)+(joy?'Joy-Con':'Wii Remote / Plus')+'</h3>'+
     '<ol>'+steps.map(text=>'<li><span>'+text+'</span></li>').join('')+'</ol></section>'+
     '<section><h3>'+icon('radio')+' Bluetooth</h3>'+hint+'<div class="bt-tools">'+controls.scan+
     button('overview','Alle Geräte')+real+'</div>'+controls.list+'</section></div>';
 }
 function playerView(s){
   const list=osPlayers.players();
   const starting=pendingSlots(s.data?.devices||[]);
   const selected=list.find(p=>p.id===s.player);
   const occupant=slot=>list.find(p=>p.slot===slot);
   const name=p=>{
     if(!p)return 'Frei';
     const label=p.kind==='wii'?'Wii Remote':caption(p);
     // Keep the same short local identifier when seats are exchanged. This
     // uses the existing local token, never a serial or Bluetooth address.
     const twins=list.filter(other=>other!==p&&other.kind===p.kind&&other.name===p.name);
     if(!twins.length||!/^[a-f0-9]{32}$/.test(p.id))return label;
     let n=4;
     while(n<8&&twins.some(other=>other.id.startsWith(p.id.slice(0,n))))n++;
     return label+' · '+p.id.slice(0,n).toUpperCase();
   };
   const usb=list.filter(wired).length, mixed=usb>0&&usb<list.length;
   const transport=p=>p.bus===5||p.wireless?'Bluetooth':wired(p)?'USB':'Gamepad';
   const title=n=>'Controller '+n+(n===1?' · Master':'');
   const row=n=>{
     const p=occupant(n);
     if(!p&&!selected&&starting.has(n)){
       const d=starting.get(n);
       const details='<b class="bt-slot-num">'+n+'</b>'+
         '<span><strong>'+caption(d)+' · Eingabe ausstehend</strong><small>'+reason(d)+diagnostic(d)+'</small></span>';
       // Keep the seat provisional. Let another pad open the targeted
       // retry dialog here, without having to leave the player overview.
       if(retryInput(d)||pairHere(d)||trustHere(d)||rejected(d))return button('device:'+d.id,details+ico('arrow'),'bt-device bt-slot');
       return '<div class="bt-device bt-slot" aria-disabled="true">'+details+'</div>';
     }
     const signal=p&&!selected&&p.kind!=='wii'?'<b class="bt-held" hidden> · Aktiv</b>':'';
     const body='<b class="bt-slot-num">'+n+'</b><span><strong>'+title(n)+signal+'</strong><small>'+
       name(p)+(p?' · '+transport(p):'')+'</small></span>';
     // Keep unavailable seats visible, but out of the focus order.
     if(selected&&mixed&&wired(selected)!==(n<=usb))
       return '<div class="bt-device bt-slot vacant" aria-disabled="true">'+body+'</div>';
     if(selected)return button('place:'+n,body+(p===selected?'✓':ico('arrow')),'bt-device bt-slot'+(p===selected?' current':''));
     return p?button('player:'+p.id,body+ico('arrow'),'bt-device bt-slot'+(n===1?' current':'')):'<div class="bt-device bt-slot vacant">'+body+'</div>';
   };
   const more=selected?'':list.filter(p=>!p.slot).map(p=>button('player:'+p.id,
     icon('pad')+'<span><strong>'+name(p)+'</strong><small>Wartet · '+transport(p)+'</small></span>'+ico('arrow'),'bt-device')).join('');
   const manual=list.some(p=>p.manual);
   let hint='USB hat Vorrang. Controller 1 steuert das Menü. '+
     (manual?'Eigene Reihenfolge aktiv. ':'Weitere Controller erhalten automatisch den nächsten Platz, auch in unterstützten Spielen. ')+
     'Pro Controller und Wii Remote zeigen die Nummer per LED, wenn der Treiber das unterstützt.';
   if(selected){
     hint=mixed&&usb>=4&&!wired(selected)?'Alle vier Plätze sind durch USB-Controller belegt.':
       'Wähle die Nummer für <b>'+name(selected)+'</b>. '+(mixed?'USB hat Vorrang. Du kannst innerhalb derselben Gruppe tauschen.':
         'Ist der Platz belegt, tauschen die Controller.');
   }
   const pending=(s.data?.devices||[]).filter(waiting);
   return '<div class="bt-players"><h3>'+icon('pad')+(selected?'Nummer wählen':'Spielerplätze')+'</h3><p>'+hint+'</p>'+
      '<div class="bt-grid">'+[1,2,3,4].map(row).join('')+more+'</div>'+
      (pending.length?'<p role="status">'+pending.map(caption).join(', ')+' · Verbunden, noch keine Spieleingabe.</p>':'')+
      '<div class="bt-tools">'+(manual&&!selected?button('players-auto','Automatisch zuordnen'):'')+
      (s.data?.busy?button('stop','Vorgang stoppen'):'')+
      button(selected?'players':'overview',selected?'Abbrechen':'Zurück zur Geräteübersicht')+'</div></div>';
 }
 async function assignPlayer(s,slot){
   const auto=slot===null,id=s.player;
   if(s.writing||(!auto&&!id))return;
   ++s.seq;s.writing=true;s.waiting=true;
   let response;
   try{response=await hostAPI('os',auto?{action:'players-auto'}:{action:'assign-player',id,slot})}catch{}
   if(s!==current||!s.root.isConnected)return;
   s.writing=false;s.waiting=false;
   if(response?.ok){
     osPlayers.set(response.players);
     s.player=null;s.error='';
     show(auto?'Automatische Zuordnung aktiv':'Spielerplätze gespeichert');
   }else{
     s.error=response?.error||'Zuordnung fehlgeschlagen. Prüfe die Verbindung.';
     s.errorUntil=performance.now()+5000;
   }
   const target=auto?osPlayers.players().find(p=>p.slot===1)?.id:id;
   renderPanel(s,response?.ok&&target?'os:bt:player:'+target:null);
 }
 function overview(s,data){
   if(s.guide==="players")return playerView(s);
   const ready=data.available&&data.powered;
   const state=!s.data?'Status wird geprüft …':!data.available?(s.error||data.message?'':'Kein Bluetooth-Adapter erkannt.'):
      !data.powered?'Bluetooth ist ausgeschaltet.':data.scanning?'Suche läuft …':'';
   // Virtual XInput pads also advertise bus 3. Use their real transport.
   const inputs=(data.inputs||[]).filter(d=>d.bus==='usb'&&(d.kind!=='pad'||!osPlayers.known()));
   const pads=osPlayers.players().filter(wired);
   const usb=[...pads,...inputs].map(d=>'<li>'+icon(d.kind)+'<span dir="auto">'+caption(d)+
     (d.slot?' · Spieler '+esc(d.slot):'')+'</span></li>').join('');
   const devices=data.devices||[];
   // Discovery results can change order on every poll. Preserve device identity.
   s.order=s.order.filter(id=>devices.some(d=>d.id===id));
   for(const d of devices)if(!s.order.includes(d.id))s.order.push(d.id);
   const list=s.order.map(id=>{
     const d=devices.find(item=>item.id===id),side=joySide(d),wii=isRemote(d);
     if(s.guide&&!unnamed(d)&&!(s.guide==='pro'?d.kind==='pad'||d.kind==='other':s.guide==='joy'?side:wii))return '';
     const name=unnamed(d)?'Name noch unbekannt':caption(d);
     return button('device:'+id,icon(side?'joy':wii?'wii':d.kind)+'<span><strong dir="auto">'+name+'</strong><small>'+
       statusOf(d)+
       ' · '+esc(id)+'</small></span>'+ico('arrow'),'bt-device');
   }).join('');
   const second=s.guide==='joy'&&devices.filter(d=>d.connected&&joySide(d)).length===1;
   const scan=ready?(data.scanning||data.busy?button('stop','Vorgang stoppen'):button('scan',second?'Zweiten Joy-Con suchen':'Geräte suchen','bt-scan')):
     s.data?button('enable',data.available?'Bluetooth einschalten':'Erneut prüfen'):'';
   const status=state?'<p class="bt-state">'+state+'</p>':'';
   if(s.guide)return guideView(s.guide,devices,{scan,list:status+list,realWii:s.realWii});
   const master=osPlayers.players().find(p=>p.slot===1);
   const summary=master?'Controller 1 · Master · '+(master.kind==='wii'?'Wii Remote':caption(master)):'Automatische Zuordnung · USB zuerst';
   return button('players',icon('pad')+'<span><strong>Spielerplätze</strong><small>'+summary+'</small></span>'+ico('arrow'),'bt-device bt-players-open')+
    '<div class="bt-columns"><section><h3>'+icon('usb')+' USB</h3>'+
    '<p>Schließe Gamepad, Tastatur oder Maus direkt an. Drücke eine Taste oder bewege die Maus.</p>'+
    (usb?'<ul class="bt-wired">'+usb+'</ul>':'')+
    (ready?'<p>Sixaxis, DualShock 3 und DualShock 4 unterstützen je nach Modell die Bluetooth-Kopplung per USB-Datenkabel.</p>'+
      (data.usbReady?'<p class="bt-on">USB-Kopplung bereit. Schließe den Controller bei Bedarf erneut an und bestätige die Anfrage.</p>'+
         (!data.scanning&&!data.busy?button('stop','USB-Kopplung beenden'):''):button('usb','USB-Kopplung starten')):'')+
    '</section><section><h3>'+icon('radio')+' Bluetooth</h3>'+
    '<p>Schon gekoppelt? Normal einschalten. Zum Koppeln das Pad am bisherigen Gerät trennen. '+pairingTip+' DualSense · Create + PS, Xbox · Kopplungstaste.</p>'+
    status+scan+'<div class="bt-guides">'+button('joy',icon('joy')+'Joy-Con','bt-help')+
    button('wii',icon('wii')+'Wii Remote + Nunchuk','bt-help')+
    button('pro',icon('pad')+'Pro Controller','bt-help')+'</div>'+list+'</section></div>';
 }
 function confirmation(s,d){
   const auth=rejected(d);
   const retry=retryInput(d);
   const pair=!auth&&pairHere(d);
   const trust=!auth&&trustHere(d);
   const partial=d.kind==='pad'&&!d.connected&&d.paired&&d.bonded===false;
   const scan=partial&&!pair&&s.data.powered&&!s.data.busy&&!s.data.scanning;
   const rescan=canRescan(s.data,d);
   const actions=s.forget?(s.forget==='rescan'?
     button('forget-scan','Entfernen und suchen')+button('forget','Nur entfernen'):button('forget','Kopplung entfernen')):
    (trust?button('trust','Pad freigeben','main'):
     retry?(d.canRelink?button('relink','Pad neu verbinden','main'):button('connect','Eingabe verbinden','main')):
     pair?button('pair','Jetzt koppeln','main'):scan?button('scan','Geräte suchen','main'):'')+
    (d.connected?button('disconnect','Trennen',retry||pair||trust?'plain':'main'):
     pair||d.temporary?'':d.paired?button('connect','Verbinden',scan?'plain':'main'):button('pair','Koppeln','main'))+
    (d.paired?button('ask','Kopplung entfernen'):'');
   return '<section class="bt-question"><h3 dir="auto">'+caption(d)+'</h3><p>'+esc(d.id)+'</p><p>'+
    (s.forget==='rescan'?'Nur die Kopplung dieses Pads auf dieser Konsole löschen? Nach der Suche wählst du dein Pad selbst aus.':
     s.forget?'Kopplung entfernen? Du musst dieses Gerät danach erneut koppeln.':
     trust?'Kopplung gespeichert. Gib nur dein eigenes Pad für die automatische Verbindung frei. Die aktuelle Verbindung bleibt bestehen.':
     pair?(d.connected?'Bluetooth verbunden. ':'')+'Die Kopplung ist noch nicht gespeichert. Starte den Kopplungsmodus am Pad und wähle „Jetzt koppeln“.'+
       (d.restartPair?' GALAXIO baut die vorübergehende Verbindung zu diesem Pad kurz neu auf.':''):
     partial?'Die dauerhafte Kopplung ist noch nicht bestätigt.'+(scan?' Starte den Kopplungsmodus am Pad und wähle „Geräte suchen“.':''):
     auth?reason(d)+' Wähle „Kopplung entfernen“ und bestätige. '+pairingTip+' Wähle dann „Geräte suchen“ und kopple das Pad erneut.'+diagnostic(d):
     waiting(d)?'Bluetooth verbunden. '+reason(d)+(d.canRelink?
       ' GALAXIO trennt nur dieses Pad kurz. Die Kopplung bleibt erhalten.'+(ps4(d)?' Falls das Pad ausgeht, drücke kurz die PS-Taste.':''):
       ' Der Spielerplatz wird aktiv, sobald GALAXIO die Tasten erkennt.')+diagnostic(d)+bondLabel(d):
     d.connected?statusOf(d)+'. Zum Trennen brauchst du eine andere Steuerung.':
     d.paired?(automatic(d,true)||'Dieses Gerät ist bereits gekoppelt.'):unnamed(d)?'Warte auf den Namen. Kopple nur, wenn du die Adresse sicher erkennst.':'Kopple nur Geräte, die du erkennst.')+
    '</p>'+(!s.forget&&rescan&&(d.autoLink==='auth'||ps4(d))?
      '<p>'+(d.autoLink==='auth'?'':'Falls „Verbinden“ scheitert, starte die Kopplung neu. ')+
      detachTip+' Wähle hier „Kopplung entfernen“ und dann „Entfernen und suchen“.</p>':'')+
    (!s.forget&&ps4(d)&&(pair||!d.paired||partial)?'<p>'+detachTip+' '+pairingTip+'</p>':'')+
    '<div>'+button('cancel','Zurück')+actions+'</div></section>';
 }
 function pairing(data){
   const d=data.devices?.find(d=>d.id===data.pairingId);
   return '<section class="bt-question bt-pairing"><h3 dir="auto">'+(d?caption(d):'Bluetooth-Kopplung')+'</h3>'+
    '<p>'+esc(data.pairingId)+'</p><div>'+button('stop','Kopplung abbrechen')+'</div></section>';
 }
 function passkey(prompt){
   const display=prompt.mode==='display',usb=prompt.mode==='usb';
   const code=prompt.code==null?'':String(prompt.code);
   const valid=/^\d{6}$/.test(code);
   const accept=usb||prompt.mode==='confirm'&&(!code||valid);
   const pad=prompt.mode==='confirm'&&prompt.pad===true&&code==='000000';
   const info=display&&valid?'Gib den Code auf der neuen Tastatur ein und drücke dort Enter.':
    usb?'Möchtest du diesen per USB angeschlossenen Controller für Bluetooth zulassen?':
    !accept?'Unlesbare Kopplungsanfrage. Brich ab und starte die Kopplung erneut.':
    pad?'Vergleiche den Code, falls das Pad ihn anzeigt. Ohne Anzeige nur bestätigen, wenn du dein eigenes Pad gerade zum Koppeln ausgewählt hast.':
    valid?'Stimmt der Code auf beiden Geräten überein?':'Erkennst du dieses Gerät und möchtest es koppeln?';
   return '<section class="bt-question"><h3 dir="auto">'+caption(prompt)+'</h3><p>'+info+
    (accept?' Zum Bestätigen nach rechts oder unten wechseln und A drücken.':'')+'</p>'+
    (valid?'<strong class="bt-code">'+code+'</strong>':'')+'<div>'+
    button('reject',display?'Abbrechen':'Ablehnen')+
    (accept?button('accept',valid&&!pad?'Code stimmt überein':'Kopplung bestätigen','main'):'')+'</div></section>';
 }
 function renderPanel(s,preferred){
   if(current!==s||!s.root.isConnected)return;
   const data=s.data||{},prompt=data.prompt;
   const d=(data.devices||[]).find(d=>d.id===s.device);
   const pairingId=data.busy&&data.pairingId;
   if(!d||prompt||pairingId){s.device=null;s.forget=false}
   // A saved pad may reconnect over Bluetooth or USB during confirmation.
   if(s.forget==='rescan'&&!canRescan(data,d))s.forget=false;
   if(pairingId)s.pairingId=pairingId;
   else if(s.pairingId&&!prompt){
     const target=data.devices?.find(d=>d.id===s.pairingId);
     preferred=s.guide==='players'&&target?.playerId?'os:bt:player:'+target.playerId:'os:bt:device:'+s.pairingId;
     s.pairingId=null;
   }
   if(s.player&&!osPlayers.players().some(p=>p.id===s.player))s.player=null;
   const previous=s.screen;
   s.screen=prompt?'prompt:'+prompt.token:pairingId?'pairing:'+pairingId:d?'device:'+d.id+':'+s.forget:(s.guide==='players'&&s.player?'select:'+s.player:s.guide)||'overview';
   if(prompt&&previous!==s.screen)s.rejectAfter=performance.now()+600;
   const html=prompt?passkey(prompt):pairingId?pairing(data):d?confirmation(s,d):overview(s,data);
   let message=s.error||data.message||(data.pairError?'Kopplung fehlgeschlagen.':data.busy?'Verbindung wird hergestellt …':'');
   // A successful radio connection does not confirm a usable controller.
   if(!s.error&&['Verbunden.','Bluetooth verbunden.'].includes(message)&&
      data.devices?.some(p=>waiting(p)&&ds4(p)))message='';
   if(!data.scanning)s.rescanId=null;
   if(!s.error&&s.screen==='overview'&&!data.busy){
     if(data.pairError&&s.ps4Pair)message+=' Pad am bisherigen Gerät trennen, SHARE + PS bis zum schnellen Blinken halten und „Geräte suchen“ wählen.';
     else if(s.rescanId)message='Kopplung gelöscht. '+(s.ps4Pair?pairingTip:'Aktiviere den Kopplungsmodus am Pad.')+
       ' Wähle das Pad mit der Adresse '+s.rescanId+' und dann „Koppeln“.';
   }
   // Async completion often arrives while the last controller in a long
   // discovery list is selected. Keep the result outside that scroll area.
   const feedback=message?'<p class="bt-message'+(s.error||data.pairError?' bt-error':'')+'">'+esc(message)+'</p>':'';
   const changed=s.feedback!==feedback;
   if(changed){
     const box=s.root.querySelector('#bt-feedback');
     box.hidden=!feedback;
     box.innerHTML=feedback;
     s.feedback=feedback;
   }
   if(html===s.html&&previous===s.screen){
     if(changed&&s.body.contains(selection))selection.scrollIntoView({block:'nearest'});
     return;
   }
   const old=selection?.dataset.action,focused=s.root.contains(document.activeElement);
   const scroll=s.body.scrollTop;
   s.body.innerHTML=html;s.html=html;
   const choices=[...s.root.querySelectorAll('button')];
   const same=previous===s.screen;
   // An additional A press must not cancel a pairing that just started.
   const keep=pairingId&&!prompt&&!same?'os:bt:done':preferred||(same&&old);
   const item=choices.find(b=>b.dataset.action===keep)||choices[0];
   if(same)s.body.scrollTop=scroll;
   else s.body.scrollTop=0;
   choose(item,false);
   if(focused)item.focus({preventScroll:true});
   // Start with step 1 even when a narrow screen pushes the scan button below the fold.
   if(previous==='overview'&&s.screen===s.guide)s.body.scrollTop=0;
   else if(previous&&item.closest('#bt-body'))item.scrollIntoView({block:'nearest'});
 }
 async function request(s,cmd,payload={},rescan=false){
   if(current!==s||s.writing)return;
   const seq=++s.seq;
   s.waiting=true;s.writing=cmd!=='status';
   let data;
   try{data=await hostAPI('os',{action:'bt-'+cmd,...payload})}catch{}
   if(current!==s||seq!==s.seq||!s.root.isConnected)return;
   s.waiting=false;s.writing=false;
   if(data?.players)osPlayers.set(data.players);
   if(typeof data?.realWii==='boolean')s.realWii=data.realWii;
   if(!data?.ok){
     s.error=data?.error||'Bluetooth-Dienst nicht erreichbar. USB-Geräte kannst du weiterhin nutzen.';
     s.errorUntil=performance.now()+5000;
     if(cmd!=='real-wii'&&cmd!=='forget')s.data={available:false,powered:false,devices:[],inputs:s.data?.inputs||[]};
   }else{
     if(cmd!=='real-wii')s.data=data;
     // Keep a failed operation readable across successful background polls.
     if(cmd!=='status'||data.prompt||performance.now()>=s.errorUntil)s.error='';
   }
   if(rescan&&data?.ok&&data.powered&&!data.busy&&!data.prompt&&
      data.devices?.every(d=>d.id!==payload.id||(!d.paired||d.temporary)&&!d.connected)){
     s.rescanId=payload.id;s.device=null;s.forget=false;s.guide=null;
     return request(s,'scan');
   }
   const previous=s.device;
   // A selected temporary record can become eligible while searching. Keep
   // only that address open and require a second, explicit choice to pair.
   const searching=cmd==='scan'&&previous&&data?.ok&&data.devices?.some(d=>d.id===previous);
   if(cmd!=='status'&&!searching){s.device=null;s.forget=false}
   renderPanel(s,searching?'os:bt:cancel':previous&&cmd!=='status'?'os:bt:device:'+previous:null);
   live(s);
 }
 function action(cmd){
   if(!cmd)return open();
   const s=current;
   if(!s)return;
   if(cmd==='done'){
     if(s.writing||s.data?.busy||s.data?.prompt)return show('Bitte Kopplung abschließen oder den Vorgang stoppen.');
     return close()
   }
   if(s.writing)return;
   const prompt=s.data?.prompt;
   if(prompt){
     if(cmd==='reject'||cmd==='accept'&&prompt.mode!=='display')return request(s,cmd,{token:prompt.token});
     return;
   }
   if(s.data?.busy&&s.data.pairingId){
     if(cmd==='stop')return request(s,cmd);
     return;
   }
   if(cmd==='real-wii'&&s.guide==='wii')return request(s,cmd,{enabled:!s.realWii});
   if(cmd==='players'||cmd==='joy'||cmd==='wii'||cmd==='pro'||cmd==='overview'){
     s.player=null;
     const old=s.guide;
     s.guide=cmd==='overview'?null:cmd;
     return renderPanel(s,old?'os:bt:'+old:null);
   }
   if(s.guide==='players'&&cmd==='players-auto'&&!s.player&&osPlayers.players().some(p=>p.manual))return assignPlayer(s,null);
   if(s.guide==='players'&&cmd.startsWith('player:')){
     s.player=cmd.slice(7);
     const p=osPlayers.players().find(p=>p.id===s.player);
     return renderPanel(s,'os:bt:place:'+(p?.slot||1));
   }
   if(s.guide==='players'&&/^place:[1-4]$/.test(cmd))return assignPlayer(s,Number(cmd.slice(-1)));
   if(cmd.startsWith('device:')){
     s.device=cmd.slice(7);s.forget=false;return renderPanel(s);
   }
   if(cmd==='cancel'){
     const id=s.device;
     if(!s.forget)s.device=null;
     s.forget=false;return renderPanel(s,s.device?null:'os:bt:device:'+id);
   }
   const d=s.data?.devices?.find(d=>d.id===s.device);
   if(d&&rejected(d)&&['trust','connect','relink','pair'].includes(cmd))return;
   if(cmd==='ask'&&d?.paired){s.forget=canRescan(s.data,d)?'rescan':true;return renderPanel(s)}
   if(cmd==='forget-scan'&&s.forget==='rescan'&&canRescan(s.data,d)){
     s.ps4Pair=ps4(d);
     return request(s,'forget',{id:d.id},true);
   }
   if(cmd==='trust'&&d&&!s.forget&&trustHere(d))
     return request(s,cmd,{id:s.device});
   if(cmd==='relink'&&d&&!s.forget&&waiting(d)&&d.canRelink)
     return request(s,cmd,{id:s.device});
   if(s.device&&(['connect','disconnect','pair'].includes(cmd)||cmd==='forget'&&s.forget)){
     if(cmd==='pair')s.ps4Pair=ps4(d);
     return request(s,cmd,{id:s.device});
   }
   if(['enable','scan','usb','stop'].includes(cmd))return request(s,cmd);
 }
 // Use the shared spatial navigator for the two columns, device list and
 // player grid. The fixed footer must not wrap back to the first control.
 function move(){return false}
 function back(){
   if(!current)return false;
   if(current.writing)return true;
   if(current.data?.prompt)action('reject');
   else if(current.data?.busy)show('Bitte Verbindung abwarten oder den Vorgang stoppen.');
   else if(current.device)action('cancel');
   else if(current.player)action('players');
   else if(current.guide)action('overview');
   else close();
   return true;
 }
 function end(){
   if(!current)return;
   clearInterval(current.timer);clearInterval(current.monitor);current.events.abort();
   if(current.first)remember();
   current=null;
   hostAPI('os',{action:'bt-close'}).catch(()=>{});
 }
 function remember(){
   write(saved,true);
   hostAPI('os',{action:'input-done'}).catch(()=>{});
 }
 async function boot(){
   // Recover the setup flag after a browser profile reset. Migrate both
   // older local flags and existing paired controllers without pairing.
   const old=read(saved,false)===true;
   try{
     const marker=await hostAPI('os',{action:'input-status'});
     if(marker?.ready){write(saved,true);return}
     if(old){remember();return}
     const devices=(await hostAPI('os',{action:'bt-status'}))?.devices||[];
     if(devices.some(d=>d.paired&&!d.temporary&&d.kind==='pad')){remember();return}
   }catch{}
   if(!old&&modal.hidden&&!current)open(true)
 }
 return {boot,end,move,back,action};
})();
