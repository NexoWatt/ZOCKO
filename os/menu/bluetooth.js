// OS-only input setup. No discovery, radio changes or pairing on first boot.
const osInputs=(()=>{
 const saved='osPadReady';
 const labels={pad:'Gamepad',keyboard:'Tastatur',mouse:'Maus',other:'Gerät'};
 const icons={
  usb:'<path d="M12 19V3m-3 3 3-3 3 3m-3 11-6-5V9m6 5 6-4V8"/><circle cx="12" cy="20" r="2"/><circle cx="6" cy="8" r="1"/><path d="M17 6h2v2h-2z"/>',
  radio:'<path d="m5 6 13 12-6 4V2l6 4L5 18"/>',
  mouse:'<rect x="5" y="2" width="14" height="20" rx="7"/><path d="M12 6v4"/>',
  keyboard:'<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 9h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M6 12h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M8 15h8"/>'
 };
 const icon=type=>Object.hasOwn(icons,type)?'<svg aria-hidden="true" class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+icons[type]+'</svg>':ico('pad');
 const button=(key,label,style='plain')=>btn('os:bt:'+esc(key),label,style);
 const caption=d=>esc(d.name||labels[d.kind]||'Gerät');
 let current=null;
 function open(first=false){
   if(current)return;
   dialog('Controller & Bluetooth','',[]);
   modal.innerHTML='<section id="bt-panel" role="dialog" aria-modal="true" aria-labelledby="modal-title">'+
    '<div class="bt-title"><div><small>'+(first?'Willkommen bei ZOCKO':'ZOCKO OS · System')+'</small>'+
      '<h2 id="modal-title">Controller &amp; Bluetooth</h2></div><div class="bt-input" id="bt-live"></div></div>'+
    '<div id="bt-body"></div><div class="bt-foot">'+
     '<div><span class="bt-hint"><kbd>A</kbd> Wählen</span><span class="bt-hint"><kbd>B</kbd> Zurück</span></div>'+
     button('done',(first?'Weiter zu ZOCKO':'Zurück zu System')+ico('arrow'),'main')+'</div></section>';
   const s=current={first,root:$('#bt-panel'),body:$('#bt-body'),data:null,seq:0,waiting:false,writing:false,
     device:null,forget:false,order:[],activity:new Map(),events:new AbortController()};
   const activity=kind=>s.activity.set(kind,performance.now()+1400);
   const options={signal:s.events.signal,capture:true,passive:true};
   document.addEventListener('keydown',()=>activity('keyboard'),options);
   for(const event of ['pointermove','pointerdown']){
     document.addEventListener(event,e=>activity(e.pointerType==='touch'?'touch':'mouse'),options);
   }
   renderPanel(s);
   live(s);
   s.monitor=setInterval(()=>live(s),150);
   s.timer=setInterval(()=>{if(!s.waiting&&!document.hidden)request(s,'status')},1500);
   request(s,'status');
 }
 function live(s){
   if(!s.root.isConnected)return end();
   let pads=[];
   try{pads=Array.from(navigator.getGamepads?.()||[]).filter(p=>p?.connected)}catch{}
   if(pads.some(p=>p.buttons.some(b=>b.pressed)||p.axes.some(x=>Math.abs(x)>.3))){
     s.activity.set('pad',performance.now()+900);
   }
   const inputs=s.data?.inputs||[];
   const badges=['pad','keyboard','mouse'].map(kind=>{
     const list=inputs.filter(d=>d.kind===kind);
     const on=performance.now()<s.activity.get(kind);
     const count=Math.max(list.length,kind==='pad'?pads.length:0);
     return '<span title="'+labels[kind]+'" class="'+(on?'active':count?'present':'')+'">'+icon(kind)+
       '<span>'+labels[kind]+'</span><b>'+(on?'Aktiv':count||'–')+'</b></span>';
   }).join('');
   if(s.badges!==badges){$('#bt-live').innerHTML=badges;s.badges=badges}
 }
 function overview(s,data){
   const ready=data.available&&data.powered;
   const state=!s.data?'Status wird geprüft …':!data.available?(s.error||data.message?'':'Kein Bluetooth-Adapter erkannt.'):
      !data.powered?'Bluetooth ist ausgeschaltet.':data.scanning?'Suche läuft …':'';
   const inputs=(data.inputs||[]).filter(d=>d.bus==='usb');
   const usb=inputs.map(d=>'<li>'+icon(d.kind)+'<span dir="auto">'+caption(d)+'</span></li>').join('');
   const devices=data.devices||[];
   // Discovery results can change order on every poll. Preserve device identity.
   s.order=s.order.filter(id=>devices.some(d=>d.id===id));
   for(const d of devices)if(!s.order.includes(d.id))s.order.push(d.id);
   const list=s.order.map(id=>{
     const d=devices.find(item=>item.id===id);
     return button('device:'+id,icon(d.kind)+'<span><strong dir="auto">'+caption(d)+'</strong><small>'+
       (d.connected?'Verbunden':d.paired?'Gekoppelt':'Zum Koppeln wählen')+' · '+esc(id)+'</small></span>'+ico('arrow'),'bt-device');
   }).join('');
   const scan=ready?(data.scanning||data.busy?button('stop','Vorgang stoppen'):button('scan','Geräte suchen','bt-scan')):
     s.data?button('enable',data.available?'Bluetooth einschalten':'Erneut prüfen'):'';
   return '<div class="bt-columns"><section><h3>'+icon('usb')+' USB</h3>'+
    '<p>Schließe Gamepad, Tastatur oder Maus direkt an. Drücke eine Taste oder bewege die Maus.</p>'+
    (usb?'<ul class="bt-wired">'+usb+'</ul>':'')+
    (ready?'<p>Sixaxis, DualShock 3 und DualShock 4 unterstützen je nach Modell die Bluetooth-Kopplung per USB-Datenkabel.</p>'+
      (data.usbReady?'<p class="bt-on">USB-Kopplung bereit. Schließe den Controller bei Bedarf erneut an und bestätige die Anfrage.</p>'+
         (!data.scanning&&!data.busy?button('stop','USB-Kopplung beenden'):''):button('usb','USB-Kopplung starten')):'')+
    '</section><section><h3>'+icon('radio')+' Bluetooth</h3>'+
    '<p>Aktiviere den Kopplungsmodus am Gerät und starte die Suche. Halte beim DualSense Create + PS gedrückt, bis er blinkt. Nutze bei Xbox-Controllern mit Bluetooth die Kopplungstaste.</p>'+
    (state?'<p class="bt-state">'+state+'</p>':'')+scan+list+'</section></div>';
 }
 function confirmation(s,d){
   const actions=s.forget?button('forget','Kopplung entfernen'):
    button(d.connected?'disconnect':d.paired?'connect':'pair',d.connected?'Trennen':d.paired?'Verbinden':'Koppeln','main')+
    (d.paired?button('ask','Kopplung entfernen'):'');
   return '<section class="bt-question"><h3 dir="auto">'+caption(d)+'</h3><p>'+esc(d.id)+'</p><p>'+
    (s.forget?'Kopplung entfernen? Du musst dieses Gerät danach erneut koppeln.':
     d.connected?'Das Gerät ist verbunden. Zum Trennen brauchst du eine andere Steuerung.':
     d.paired?'Dieses Gerät ist bereits gekoppelt.':'Kopple nur Geräte, die du erkennst.')+
    '</p><div>'+button('cancel','Zurück')+actions+'</div></section>';
 }
 function passkey(prompt){
   const display=prompt.mode==='display',usb=prompt.mode==='usb';
   const code=prompt.code==null?'':String(prompt.code);
   const valid=/^\d{6}$/.test(code);
   const accept=usb||prompt.mode==='confirm'&&(!code||valid);
   const info=display&&valid?'Gib den Code auf der neuen Tastatur ein und drücke dort Enter.':
    usb?'Möchtest du diesen per USB angeschlossenen Controller für Bluetooth zulassen?':
    !accept?'Unlesbare Kopplungsanfrage. Brich ab und starte die Kopplung erneut.':
    valid?'Stimmt der Code auf beiden Geräten überein?':'Erkennst du dieses Gerät und möchtest es koppeln?';
   return '<section class="bt-question"><h3 dir="auto">'+caption(prompt)+'</h3><p>'+info+'</p>'+
    (valid?'<strong class="bt-code">'+code+'</strong>':'')+'<div>'+
    button('reject',display?'Abbrechen':'Ablehnen')+
    (accept?button('accept',valid?'Code stimmt überein':'Kopplung bestätigen','main'):'')+'</div></section>';
 }
 function renderPanel(s,preferred){
   if(current!==s||!s.root.isConnected)return;
   const data=s.data||{},prompt=data.prompt;
   const d=(data.devices||[]).find(d=>d.id===s.device);
   if(!d||prompt){s.device=null;s.forget=false}
   const previous=s.screen;
   s.screen=prompt?'prompt:'+prompt.token:d?'device:'+d.id+':'+s.forget:'overview';
   const content=prompt?passkey(prompt):d?confirmation(s,d):overview(s,data);
   const message=s.error||data.message||(data.busy?'Verbindung wird hergestellt …':'');
   const html=(message?'<p role="status" class="bt-message'+(s.error?' bt-error':'')+'">'+esc(message)+'</p>':'')+content;
   if(html===s.html&&previous===s.screen)return;
   const old=selection?.dataset.action,focused=s.root.contains(document.activeElement);
   const scroll=s.body.scrollTop;
   s.body.innerHTML=html;s.html=html;
   const choices=[...s.root.querySelectorAll('button')];
   const same=previous===s.screen;
   const keep=preferred||(same&&old);
   const item=choices.find(b=>b.dataset.action===keep)||choices[0];
   if(same)s.body.scrollTop=scroll;
   else s.body.scrollTop=0;
   choose(item,false);
   if(focused)item.focus({preventScroll:true});
   if(s.error)s.body.scrollTop=0;
   else if(previous&&item.closest('#bt-body'))item.scrollIntoView({block:'nearest'});
 }
 async function request(s,cmd,payload={}){
   if(current!==s||s.writing)return;
   const seq=++s.seq;
   s.waiting=true;s.writing=cmd!=='status';
   let data;
   try{data=await hostAPI('os',{action:'bt-'+cmd,...payload})}catch{}
   if(current!==s||seq!==s.seq||!s.root.isConnected)return;
   s.waiting=false;s.writing=false;
   if(!data?.ok){
     s.error=data?.error||'Bluetooth-Dienst nicht erreichbar. USB-Geräte kannst du weiterhin nutzen.';
     s.errorUntil=performance.now()+5000;
     s.data={available:false,powered:false,devices:[],inputs:s.data?.inputs||[]};
   }else{
     s.data=data;
     // Keep a failed operation readable across successful background polls.
     if(cmd!=='status'||data.prompt||performance.now()>=s.errorUntil)s.error='';
   }
   const previous=s.device;
   if(cmd!=='status'){s.device=null;s.forget=false}
   renderPanel(s,previous&&cmd!=='status'?'os:bt:device:'+previous:null);
   live(s);
 }
 function action(cmd){
   if(!cmd)return open();
   const s=current;
   if(!s)return;
   if(cmd==='done')return close();
   if(s.writing)return;
   const prompt=s.data?.prompt;
   if(prompt){
     if(cmd==='reject'||cmd==='accept'&&prompt.mode!=='display')return request(s,cmd,{token:prompt.token});
     return;
   }
   if(cmd.startsWith('device:')){
     s.device=cmd.slice(7);s.forget=false;return renderPanel(s);
   }
   if(cmd==='cancel'){
     const id=s.device;
     if(!s.forget)s.device=null;
     s.forget=false;return renderPanel(s,s.device?null:'os:bt:device:'+id);
   }
   if(cmd==='ask'&&s.device){s.forget=true;return renderPanel(s)}
   if(s.device&&(['connect','disconnect','pair'].includes(cmd)||cmd==='forget'&&s.forget)){
     return request(s,cmd,{id:s.device});
   }
   if(['enable','scan','usb','stop'].includes(cmd))return request(s,cmd);
 }
 function move(key){
   if(!current)return false;
   const choices=buttons(),index=choices.indexOf(selection);
   const step=['left','up'].includes(key)?-1:1;
   choose(choices[(index+step+choices.length)%choices.length]);
   return true;
 }
 function back(){
   if(!current)return false;
   if(current.data?.prompt)action('reject');
   else if(current.device)action('cancel');
   else close();
   return true;
 }
 function end(){
   if(!current)return;
   clearInterval(current.timer);clearInterval(current.monitor);current.events.abort();
   if(current.first)write(saved,true);
   current=null;
   hostAPI('os',{action:'bt-stop'}).catch(()=>{});
 }
 function boot(){if(!read(saved,false)&&modal.hidden)open(true)}
 return {boot,end,move,back,action};
})();
