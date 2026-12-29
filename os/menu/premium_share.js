// One running cartridge. The guest only receives game media and sends an
// eight-button controller. Signalling has its own short-lived LAN session.
const premiumShare=(()=>{
 const home=['premium:home','Zurück'],back=['premium:share','Zurück'];
 const duel={id:'party:orbit',name:'Orbit-Duell',system:'nes',data:'__ZOCKO_ORBIT_DUEL__',
   description:'Links, rechts, hoch und runter fliegen. Halte A für Schub. Sammle zuerst acht Kristalle. Nach dem Zieleinlauf startet Spieler 1 mit Start eine neue Runde.'};
 const buttons=['a','b','select','start','up','down','left','right'];
 const views=['full','top','bottom','left','right'],labels=['Ganzes Bild','Oben','Unten','Links','Rechts'];
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 const valid=s=>s===session&&s.slot===premiumSlot&&allowed();
 const idle=()=>!session&&!Retro.active&&!window.jetInput&&!osSessions.playing();
 const controller=(k,label)=>['premium:share:'+k,label];
 let session,setup,edit;
 function menu(message=''){
   setup=null;edit=null;
   const title='Party-Stream · '+(allowed()?'2 Geräte':'Vorschau');
   premium.panel(title,message||'Ein NES-Spiel läuft auf Gerät 1. Gerät 2 empfängt das Spielbild und steuert den zweiten Controller. Beide Geräte brauchen Premium im selben vertrauenswürdigen Heimnetz.',
     allowed()?[home,controller('host','Spiel anbieten'),controller('join','Als Spieler 2 beitreten')]:[home],
     '<p><b>Orbit-Duell</b> ist zum Ausprobieren dabei. Eigene kompatible NES-Module brauchen einen lokalen Zweispielermodus. Der Gast erhält das ganze Spielbild, auch bei vergrößerten Ausschnitten, und bei eingeschaltetem Spielton das Audio. Keine ROM-Datei wird übertragen.</p>');
 }
 function choices(n){
   const list=[duel,...all().filter(a=>a.system==='nes'&&!a.port&&a.available!==false&&a.internal!==false&&
     (/^cart:[a-f0-9]{64}$/.test(a.id)||(/^rom:[a-f0-9]{32}$/.test(a.id)&&a.ext==='nes'&&isIntegrated(system('nes'),a))))];
   const pages=Math.max(1,Math.ceil(list.length/6)),page=Math.min(pages-1,Math.max(0,n)),items=list.slice(page*6,page*6+6);
   const actions=[back];
   if(page)actions.push(controller('page:'+(page-1),'Vorige'));
   if(page+1<pages)actions.push(controller('page:'+(page+1),'Weitere'));
   const form=premium.panel('Spiel anbieten · '+(page+1)+' / '+pages,
     'Wähle ein freigegebenes Spiel für zwei Personen. Nur der Gastgeber braucht das Spiel. Ein Einzelspielertitel bleibt ein Einzelspielertitel.',actions,
     '<div class="zp-list zrp-rows">'+items.map((a,i)=>btn('premium:share:pick:'+i,
       '<b>'+esc(a.name)+'</b><span>'+(a===duel?'ZOCKO · 2 Spieler · Geteiltes Bild':'NES · Mehrspielermodus im Spiel wählen')+'</span>','plain')).join('')+'</div>','share');
   setup={form,items,page,slot:premiumSlot};
 }
 function ask(a,page){
   const parent='share:page:'+page;
   const form=premium.panel(a.name,a===duel?'Wer zuerst acht Kristalle sammelt, gewinnt. Fliege mit dem Steuerkreuz. Halte A für Schub. Spieler 1 sieht die obere Hälfte, Spieler 2 automatisch die untere.':
     'Eine zweite Person spielt mit Controller 2. Wähle im Spiel selbst den Mehrspielermodus.',
     [['premium:'+parent,'Abbrechen'],controller('create','Raum öffnen')],
     '<p>Das Spielbild und der aktive Spielton werden nach deiner Bestätigung geteilt. Du kannst mit R den Bildausschnitt wechseln. L öffnet die Spielpause. Nur im eigenen Heimnetz und für zum Teilen freigegebene Inhalte verwenden.</p>',parent);
   setup={form,a,slot:premiumSlot};
 }
 function keypad(address,host=''){
   const chars=address?'1234567890.':'1234567890',parent=address?'share':'share:join';
   const form=premium.panel(address?'Adresse des Gastgebers':'Achtstelliger Stream-Code',
     address?'Gib die lokale IPv4-Adresse von Gerät 1 ein.':'Der Code steht auf Gerät 1 bei '+host+'. Nur für diesen Stream.',
     [controller('next',address?'Weiter':'Prüfen'),controller('del','Löschen'),['premium:'+parent,'Zurück']],
     '<div class="zp-name" aria-live="polite">…</div><div class="zp-keys">'+[...chars].map(k=>btn('premium:share:key:'+k,k,'plain')).join('')+'</div>',parent);
   let value='';
   const slot=premiumSlot;
   edit=(op,k)=>{
     if(!form.isConnected||slot!==premiumSlot)return;
     if(op==='key'&&k?.length===1&&chars.includes(k)&&value.length<(address?15:8))value+=k;
     if(op==='del')value=value.slice(0,-1);
     if(op==='next'){
       if(address){
         const octets=value.split('.');
         if(octets.length!==4||!octets.every(x=>x===String(+x)&&Number.isInteger(+x)&&+x<=255))return show('Bitte die vier Zahlen der Adresse prüfen.');
         return keypad(false,value);
       }
       if(!/^\d{8}$/.test(value))return show('Der Stream-Code hat acht Ziffern.');
       const check=premium.panel('Mit '+host+' verbinden?',
         'Du empfängst Spielbild und optional Ton. Die Konsole sendet nur deine NES-Tasten als Spieler 2. R wechselt den Ausschnitt, L öffnet das Gastmenü.',
         [back,controller('connect','Verbindung anfragen')],'','share');
       setup={slot,form:check,host,code:value};return;
     }
     form.querySelector('.zp-name').textContent=value||'…';
   };
 }
 async function request(data){
   try{return await hostAPI('premium-link',data)}catch{return null}
 }
 function leave(s){
   if(s.token){
     void request({action:'leave',session:s.token});
     s.token=null;
   }
 }
 function finish(s,message='',stop=false){
   if(!s||session!==s)return;
   session=null;
   clearInterval(s.guard);clearTimeout(s.next);clearTimeout(s.timer);clearTimeout(s.hint);
   s.player?.release();
   s.peer?.close();leave(s);
   s.layer?.remove();
   if(s.host){
     if(stop)s.player?.stop();
     else if(s.player){
       if(message)s.player.pause(true);
       s.player.detach();
     }
     if(message)show(message);
   }else{
     $('#frame').inert=false;
     if(!document.hidden&&allowed())menu(message||'Verbindung beendet.');
   }
 }
 function abort(s,note='Party-Stream beendet.'){
   finish(s,note,s.host&&!s.live);
 }
 function overlay(s,title,detail,actions){
   s.layer.dataset.modal='yes';
   s.overlay?.remove();
   const el=document.createElement('section');
   el.className='zshare-panel';el.setAttribute('role','dialog');
   el.innerHTML='<small>ZOCKO · PARTY-STREAM</small><h2>'+esc(title)+'</h2><p>'+esc(detail)+'</p><div></div>';
   const row=el.querySelector('div');
   s.index=0;s.actions=actions;s.overlay=el;
   actions.forEach(([label,fn],i)=>{
     const b=document.createElement('button');b.textContent=label;b.classList.toggle('sel',i===0);
     b.onclick=e=>{e.stopPropagation();if(valid(s)&&s.overlay===el)fn()};
     row.appendChild(b);
   });
   s.layer.appendChild(el);
 }
 const cancel=s=>['Abbrechen',()=>abort(s)];
 function init(host){
   const s=session={host,slot:premiumSlot,index:0,mask:0,layout:0,layer:document.createElement('section')};
   s.layer.className='zshare'+(host?' zshare-host':'');
   s.layer.dataset.role=host?'host':'guest';
   document.body.appendChild(s.layer);
   s.guard=setInterval(()=>{if(!valid(s))abort(s)},500);
   s.timer=setTimeout(()=>abort(s,'Die Einladung ist abgelaufen.'),180000);
   return s;
 }
 function hint(s,text){
   s.badge?.remove();clearTimeout(s.hint);
   s.badge=document.createElement('span');s.badge.textContent=text;s.badge.className='zshare-hint';
   s.layer.appendChild(s.badge);
   s.hint=setTimeout(()=>s.badge.remove(),4800);
 }
 function fit(s){
   const layout=views[s.layout];
   s.layer.dataset.view=layout;
   if(s.host)return s.player.setView(layout);
   const video=s.video,w=video.videoWidth||256,h=video.videoHeight||240;
   const wide=layout==='left'||layout==='right',high=layout==='top'||layout==='bottom';
   const vw=wide?w/2:w,vh=high?h/2:h,scale=Math.min(innerWidth/vw,innerHeight/vh);
   const dx=layout==='right'?vw:0,dy=layout==='bottom'?vh:0;
   Object.assign(video.style,{width:w*scale+'px',height:h*scale+'px',left:(innerWidth-vw*scale)*.5-dx*scale+'px',
     top:(innerHeight-vh*scale)*.5-dy*scale+'px',clipPath:'inset('+[dy?50:0,wide&&!dx?50:0,high&&!dy?50:0,dx?50:0].join('% ')+'%)'});
 }
 function cycle(s){
   s.layout=(s.layout+1)%views.length;fit(s);
   hint(s,'Spieler '+(s.host?1:2)+' · '+labels[s.layout]+' · R wechselt die Ansicht');
 }
 function hide(s){
   s.overlay?.remove();s.overlay=null;s.actions=null;delete s.layer.dataset.modal;
 }
 function resumeVideo(s){
   s.video.play().catch(()=>{
     if(!valid(s))return;
     s.video.muted=true;
     s.video.play().then(()=>hint(s,'Ton gesperrt · L für Optionen')).catch(()=>abort(s,'Das Video lässt sich hier nicht starten.'));
   });
 }
 function state(s,value){
   if(!valid(s))return;
   if(value==='closed')return abort(s,'Verbindung beendet. Controller 2 wurde freigegeben.');
   if(value!=='connected'||s.live)return;
   s.live=true;clearTimeout(s.timer);clearTimeout(s.next);leave(s);hide(s);
   if(s.host)s.player.pause(false);else resumeVideo(s);
   fit(s);s.layer.dataset.live='yes';
   hint(s,'Spieler '+(s.host?1:2)+' · R Bild wechseln · L '+(s.host?'Pause':'Gastmenü'));
 }
 async function poll(s){
   if(!valid(s))return;
   const r=await request({action:'poll',session:s.token});
   if(!valid(s))return;
   if(!r?.ok)return abort(s,r?.error||'Die Einladung ist abgelaufen.');
   if(!r.answer){s.next=setTimeout(()=>poll(s),650);return}
   clearTimeout(s.timer);
   s.timer=setTimeout(()=>abort(s,'Gast hat zu lange gewartet.'),17500);
   overlay(s,'Spieler 2 zulassen?','Bestätige nur, wenn dein Gast gerade den Code eingegeben hat. Danach werden Spielbild und Spielton geteilt.',
     [['Ablehnen',()=>abort(s)],['Zulassen',async()=>{
       overlay(s,'Spieler 2 verbinden','Das Spiel wird vorbereitet.',[cancel(s)]);
       try{
         await s.peer.accept(r.answer);
       }catch{abort(s,'Verbindung fehlgeschlagen.')}
     }]]);
 }
 async function attach(player){
   const s=session;
   if(!s?.host||!valid(s)||s.player)return player.stop();
   s.player=player;
   player.pause(true);
   overlay(s,'Spiel vorbereiten','Es wird nur das Spiel übertragen.',[cancel(s)]);
   try{
     const peer=await premiumPeer.host(player.canvas,await player.audio(),
       {split:s.layout===1,onKeys:mask=>{if(valid(s)&&s.live)player.keys(mask)},onState:v=>state(s,v)});
     if(!valid(s))return peer.close();
     s.peer=peer;
     const r=await request({action:'host',confirm:'yes',offer:peer.offer});
     if(!valid(s)){if(r?.session)void request({action:'leave',session:r.session});return}
     if(!r?.ok)return abort(s,r?.error||'Im Heimnetz ist keine Verbindung verfügbar.');
     s.token=r.session;
     overlay(s,r.host+'  ·  '+r.code,'Spieler 2 öffnet Party-Stream → Beitreten. Teile Adresse und Code nur mit deinem Gast. Der Code gilt bis zu drei Minuten.',[cancel(s)]);
     void poll(s);
   }catch{abort(s,'Kein lokaler Videokanal verfügbar. Prüfe Gerät und Heimnetz.')}
 }
 window.zockoPartyHost={attach,ended(){if(session?.host)finish(session)}};
 async function connect({host,code}){
   close();
   const s=init(false);
   $('#frame').inert=true;
   s.video=document.createElement('video');s.video.autoplay=true;s.video.playsInline=true;
   s.video.onresize=()=>{if(valid(s))fit(s)};
   s.layer.appendChild(s.video);
   overlay(s,'Spieler 2','Verbindung zum Gastgeber …',[cancel(s)]);
   try{
     const r=await request({action:'join',host,code,confirm:'yes'});
     if(!valid(s)){if(r?.session)void request({action:'leave',session:r.session});return}
     if(!r?.ok)return abort(s,r?.error||'Gastgeber nicht erreichbar.');
     s.token=r.session;
     const peer=await premiumPeer.guest(r.offer,s.video,{onSplit:()=>{s.layout=2},onState:v=>state(s,v)});
     if(!valid(s))return peer.close();
     s.peer=peer;
     overlay(s,'Gastgeber muss bestätigen','Warte auf die Freigabe von Spieler 1.',[cancel(s)]);
     const res=await request({action:'answer',session:s.token,answer:peer.answer});
     if(valid(s)&&!s.live&&!res?.ok)abort(s,res?.error||'Keine Freigabe erhalten.');
   }catch{abort(s,'Das Gerät konnte den Stream nicht öffnen.')}
 }
 function release(){
   if(session&&!session.host){session.mask=0;session.peer?.keys(0)}
 }
 function options(s){
   release();
   overlay(s,'Spieler 2 · Gastmenü','Die Partie auf dem Gastgeber läuft weiter. R schaltet zwischen Vollbild und den vier Bildhälften um.',[
     ['Weiter',()=>hide(s)],
     [s.video.muted?'Ton an':'Ton aus',()=>{s.video.muted=!s.video.muted;resumeVideo(s);hide(s)}],
     ['Verlassen',()=>finish(s)]
   ]);
 }
 function down(k){
   const s=session;
   if(!s)return false;
   if(!valid(s)){abort(s);return true}
   if(s.host)s.layer.dataset.pad='yes';
   if(s.overlay){
     if(k==='b'||k==='l'||k==='menu'){if(s.live)hide(s);else abort(s);return true}
     if(k==='a'||k==='start'){s.actions[s.index][1]();return true}
     const delta=['left','up'].includes(k)?-1:['right','down'].includes(k)?1:0;
     s.index=Math.max(0,Math.min(s.actions.length-1,s.index+delta));
     s.overlay.querySelectorAll('button').forEach((b,i)=>b.classList.toggle('sel',i===s.index));
     return true;
   }
   if(!s.live)return true;
   if(k==='r'&&(!s.host||!s.player.paused())){cycle(s);return true}
   if(s.host)return false;
   if(k==='l'||k==='menu'){options(s);return true}
   const i=buttons.indexOf(k);
   if(i>=0){s.mask|=1<<i;s.peer.keys(s.mask)}
   return true;
 }
 function up(k){
   const s=session;
   if(!s||s.host)return false;
   const i=buttons.indexOf(k);
   if(i>=0){s.mask&=~(1<<i);s.peer?.keys(s.mask)}
   return true;
 }
 function homeKey(){
   const s=session;
   if(!s)return false;
   if(!s.live)abort(s);
   else if(!s.host)options(s);
   else {
     s.player.pause(true);
     overlay(s,'Zum Menü zurückkehren?','Spieler 2 wird getrennt. Deine Partie bleibt auf diesem Gerät pausiert.',[
       ['Zur Pause',()=>hide(s)],['Stream beenden',()=>{finish(s);osSessions.home()}]
     ]);
   }
   return true;
 }
 document.addEventListener('pointerdown',()=>{
   if(session?.host&&session.live)delete session.layer.dataset.pad;
 },true);
 window.addEventListener('blur',release);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)release()});
 window.addEventListener('resize',()=>{if(session?.live)fit(session)});
 window.addEventListener('pagehide',()=>{if(session)finish(session,'',true)});
 document.addEventListener('keyup',e=>{if(session&&!session.host)up(map[e.key])});
 async function action(key){
   const [,op,value]=key.split(':');
   if(session)return;
   if(!op||!allowed())return menu();
   if(!idle())return show('Beende zuerst das laufende Spiel.');
   if(op==='host'||op==='page')return choices(Number(value)||0);
   if(op==='join')return keypad(true);
   if(['key','next','del'].includes(op))return edit?.(op,value);
   const pending=setup;
   if(!pending?.form.isConnected||pending.slot!==premiumSlot||modal.hidden)return;
   if(op==='pick'&&pending.items?.[Number(value)])return ask(pending.items[Number(value)],pending.page);
   if(op==='create'&&pending.a){
     setup=null;
     const s=init(true);
     s.layout=pending.a===duel?1:0;
     try{await startCart({...pending.a,partyHost:true},{form:pending.form})}
     finally{if(s===session&&!s.player)finish(s)}
   }
   if(op==='connect'&&pending.code){setup=null;return connect(pending)}
 }
 return {action,down,up,homeKey,playing:()=>!!session,back:()=>!!session&&down('menu')};
})();
