// One running game, up to three independent connections. Only the host can
// choose seats and publish the game. A watcher has no input channel for play.
const premiumShare=(()=>{
 const home=['premium:home','Zurück'],back=['premium:share','Zurück'];
 const duel={id:'party:orbit',name:'Orbit-Duell',system:'nes',data:'__ZOCKO_ORBIT_DUEL__',
   description:'Links, rechts, hoch und runter fliegen. Halte A für Schub. Sammle zuerst acht Kristalle. Nach dem Zieleinlauf startet Spieler 1 mit Start eine neue Runde.'};
 const arena={id:'party:neonpass',name:'Neonpass'};
 const buttons=['a','b','select','start','up','down','left','right','x','y','lt','rt','l3','r3'];
 const views=['full','top','bottom','left','right','tl','tr','bl','br'];
 const labels=['Ganzes Bild','Oben','Unten','Links','Rechts','Oben links','Oben rechts','Unten links','Unten rechts'];
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 const valid=s=>s===session&&s.slot===premiumSlot&&!premiumFamily.locked()&&(!s.host||allowed());
 const idle=()=>!session&&!Retro.active&&!window.jetInput&&!osSessions.playing();
 const controller=(k,label)=>['premium:share:'+k,label];
 const role=n=>n?'Spieler '+n:'Zuschauer';
 let session,setup,edit;
 function menu(message=''){
   setup=null;edit=null;
   const options=[home];
   if(allowed())options.push(controller('host','Retro-Party'),controller('arena','Neonpass · 4 Spieler'));
   options.push(controller('join','Im Heimnetz beitreten'),controller('internet','Online beitreten'),['premium:pcparty','PC-Party'],['premium:lan','LAN-Party']);
   premium.panel('Party-Stream · bis zu 4 Geräte',message||'Nur der Gastgeber braucht Premium. Gäste spielen kostenlos mit oder schauen zu. Du brauchst den Einladungscode des Gastgebers.',
     options,'<p><b>Neonpass</b> bietet vier eigene Rennansichten. In der <b>Retro-Party</b> läuft ein Spiel beim Gastgeber. Alle empfangen das ganze Spielbild, auch bei vergrößerten Ausschnitten. Die ROM bleibt auf dem Gastgebergerät.</p><p>Die Online-Party benötigt einen eingerichteten Gruppendienst. Für das Heimnetz reicht die direkte Verbindung.</p>');
 }
 function choices(n){
   const list=[duel,...all().filter(a=>!a.port&&a.available!==false&&(
     (a.system==='nes'&&a.internal!==false&&(/^cart:[a-f0-9]{64}$/.test(a.id)||
       (/^rom:[a-f0-9]{32}$/.test(a.id)&&a.ext==='nes'&&isIntegrated(system('nes'),a))))||premiumCore.matches(a)))];
   const pages=Math.max(1,Math.ceil(list.length/6)),page=Math.min(pages-1,Math.max(0,n)),items=list.slice(page*6,page*6+6);
   const actions=[back];
   if(page)actions.push(controller('page:'+(page-1),'Vorige'));
   if(page+1<pages)actions.push(controller('page:'+(page+1),'Weitere'));
   const form=premium.panel('Retro-Party · '+(page+1)+' / '+pages,
     'Wähle ein freigegebenes Spiel. Zum Mitspielen braucht es einen lokalen Mehrspielermodus. Für SNES, PS1 und N64 muss die Konsole eingerichtet sein und Software-Bildausgabe unterstützen.',actions,
     '<div class="zp-list zrp-rows">'+items.map((a,i)=>btn('premium:share:pick:'+i,
       '<b>'+esc(a.name)+'</b><span>'+esc(a===duel?'GALAXIO · 2 Spieler · Geteiltes Bild':a.system==='nes'?'NES · 2 Spieler':premiumCore.label(a))+'</span>','plain')).join('')+'</div>','share');
   setup={form,items,page,slot:premiumSlot};
 }
 function ask(a,page){
   const parent=a===arena?'share':'share:page:'+page;
   const detail=a===arena?'2 bis 4 Fahrer · Lenke mit Links und Rechts, gib mit A Schub und bremse mit B. Sammle Energieringe und weiche Hindernissen aus. Start wiederholt das Rennen nach dem Ziel.':
     a===duel?'Wer zuerst acht Kristalle sammelt, gewinnt. Fliege mit dem Steuerkreuz. Halte A für Schub. Spieler 1 sieht die obere Hälfte, Spieler 2 automatisch die untere.':
     a.system==='nes'?'Wähle im Spiel selbst den Mehrspielermodus.':premiumCore.instructions(a);
   const form=premium.panel(a.name,detail,
     [['premium:'+parent,'Abbrechen'],controller('create','Spieler im Heimnetz'),controller('watch','Zuschauer im Heimnetz'),
      controller('netplay','Spieler online'),controller('netwatch','Zuschauer online')],
     '<p>L öffnet das Partymenü für weitere Einladungen. R wechselt die Ansicht. Nur eigene oder freigegebene Inhalte teilen. Jeder Gast erhält nach deiner Bestätigung Spielbild und ggf. Ton. Online nutzt ihr den eingerichteten Gruppendienst, zu Hause nur euer vertrauenswürdiges Heimnetz.</p>',parent);
   setup={form,a,slot:premiumSlot};
 }
 function keypad(address,host='',online=false){
   const chars=address?'1234567890.':'1234567890',parent=online||address?'share':'share:join',size=online?12:8;
   const form=premium.panel(address?'Adresse des Gastgebers':online?'Online-Party · 12 Ziffern':'Achtstelliger Stream-Code',
     address?'Gib die lokale IPv4-Adresse von Gerät 1 ein.':online?'Der Gastgeber muss denselben privaten Gruppendienst verwenden.':'Der Code steht auf Gerät 1 bei '+host+'. Nur für diesen Stream.',
     [controller('next',address?'Weiter':'Prüfen'),controller('del','Löschen'),['premium:'+parent,'Zurück']],
     '<div class="zp-name" aria-live="polite">…</div><div class="zp-keys">'+[...chars].map(k=>btn('premium:share:key:'+k,k,'plain')).join('')+'</div>',parent);
   let value='';
   const slot=premiumSlot;
   edit=(op,k)=>{
     if(!form.isConnected||slot!==premiumSlot)return;
     if(op==='key'&&k?.length===1&&chars.includes(k)&&value.length<(address?15:size))value+=k;
     if(op==='del')value=value.slice(0,-1);
     if(op==='next'){
       if(address){
         const octets=value.split('.');
         if(octets.length!==4||!octets.every(x=>x===String(+x)&&Number.isInteger(+x)&&+x<=255))return show('Bitte die vier Zahlen der Adresse prüfen.');
         return keypad(false,value);
       }
       if(value.length!==size)return show('Der Code hat '+size+' Ziffern.');
       const check=premium.panel(online?'Online beitreten?':'Mit '+host+' verbinden?',
         'Du empfängst Spielbild und optional Ton. Der Gastgeber lädt dich zum Mitspielen oder Zuschauen ein. R wechselt die Ansicht, L öffnet das Gastmenü.'+
         (online?' Dein Gerät kontaktiert dafür den privaten Gruppendienst und den Weiterleitungsserver.':''),
         [back,controller('connect','Verbindung anfragen')],'','share');
       setup={slot,form:check,host,code:value,online};return;
     }
     form.querySelector('.zp-name').textContent=value||'…';
   };
 }
 async function request(p,data){
   try{return await hostAPI(p.online?'premium-online':'premium-link',data)}catch{return null}
 }
 function leave(p){
   clearTimeout(p.next);clearTimeout(p.timer);
   if(p.token){
     void request(p,{action:'leave',session:p.token});
     p.token=null;
   }
 }
 function closePeer(s,p){
   if(!p||p.closed)return;
   p.closed=true;
   if(s.pending===p)s.pending=null;
   s.peers.delete(p);leave(p);p.peer?.close();
   if(p.seat&&p.live&&s.host)s.player.release(p.seat);
 }
 function finish(s,message='',stop=false){
   if(!s||session!==s)return;
   session=null;
   clearInterval(s.guard);clearTimeout(s.hint);
   closePeer(s,s.pending);
   for(const p of s.peers)closePeer(s,p);
   s.layer.remove();
   if(s.host&&!s.separate){
     if(stop)s.player?.stop();
     else if(s.player){
       if(message)s.player.pause(true);
       s.player.detach();
     }
     if(message)show(message);
   }else{
     s.player?.stop();
     $('#frame').inert=false;
     if(!document.hidden&&!premiumFamily.locked())menu(message||'Verbindung beendet.');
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
   el.innerHTML='<small>GALAXIO · PARTY-STREAM</small><h2>'+esc(title)+'</h2><p>'+esc(detail)+'</p><div></div>';
   const row=el.querySelector('div');
   s.index=0;s.actions=actions;s.overlay=el;
   actions.forEach(([label,fn],i)=>{
     const b=document.createElement('button');b.textContent=label;b.classList.toggle('sel',i===0);
     b.onclick=e=>{e.stopPropagation();if(valid(s)&&s.overlay===el)fn()};
     row.appendChild(b);
   });
   s.layer.appendChild(el);
 }
 function init(host){
   const s=session={host,slot:premiumSlot,index:0,mask:0,layout:0,layer:document.createElement('section'),
     peers:new Set(),seat:host?1:0,max:2};
   s.layer.className='zshare'+(host?' zshare-host':'');
   s.layer.dataset.role=host?'host':'guest';
   document.body.appendChild(s.layer);
   s.guard=setInterval(()=>{if(!valid(s))abort(s)},500);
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
   if(s.host&&!s.separate)return s.player.setView(layout);
   const video=s.host?s.player.canvas:s.video,w=video.videoWidth||video.width||256,h=video.videoHeight||video.height||240;
   const grid=s.layout>=5;
   const wide=grid||layout==='left'||layout==='right',high=grid||layout==='top'||layout==='bottom';
   const vw=wide?w/2:w,vh=high?h/2:h,scale=Math.min(innerWidth/vw,innerHeight/vh);
   const dx=['right','tr','br'].includes(layout)?vw:0,dy=['bottom','bl','br'].includes(layout)?vh:0;
   Object.assign(video.style,{width:w*scale+'px',height:h*scale+'px',left:(innerWidth-vw*scale)*.5-dx*scale+'px',
     top:(innerHeight-vh*scale)*.5-dy*scale+'px',clipPath:'inset('+[dy?50:0,wide&&!dx?50:0,high&&!dy?50:0,dx?50:0].join('% ')+'%)'});
 }
 function cycle(s){
   s.layout=(s.layout+1)%((s.grid||s.wide)?9:5);fit(s);
   hint(s,role(s.seat)+' · '+labels[s.layout]+' · R wechselt die Ansicht');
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
 const seats=s=>[1,...Array.from(s.peers,p=>p.seat).filter(Boolean)];
 function updateSeats(s){
   s.player?.players?.(seats(s));
   s.layer.dataset.guests=String(s.peers.size);
 }
 function resume(s){
   if(!valid(s))return;
   hide(s);s.mask=0;s.player.pause(false);
   hint(s,'Spieler 1 · R Ansicht · L Partymenü');
 }
 function hostMenu(s,note=''){
   if(!valid(s))return;
   s.player.pause(true);s.mask=0;
   const roster=Array.from(s.peers,p=>role(p.seat)).join(' · ');
   const slot=[2,3,4].find(n=>n<=s.max&&!seats(s).includes(n));
   const options=[['Weiterspielen',()=>resume(s)]];
   if(s.peers.size<3){
     if(slot)options.push(['Spieler '+slot+' einladen',()=>chooseNetwork(slot)]);
     options.push(['Zuschauer einladen',()=>chooseNetwork(0)]);
   }
   if(s.peers.size)options.push(['Gäste verwalten',()=>{
     const actions=[['Zurück',()=>hostMenu(s)]];
     let viewers=0;
     for(const p of s.peers)actions.push([(p.seat?role(p.seat):'Zuschauer '+(++viewers))+' trennen',()=>{
       closePeer(s,p);updateSeats(s);hostMenu(s,'Gast getrennt.');
     }]);
     overlay(s,'Gäste verwalten','Der ausgewählte Gast verliert die Verbindung.',actions);
   }]);
   if(!s.separate)options.push(['NES-Pause',()=>hide(s)]);
   options.push(['Party beenden',()=>overlay(s,'Party wirklich beenden?','Alle Gäste werden getrennt.'+(s.separate?' Diese Runde endet.':' Dein Spiel bleibt pausiert.'),
     [['Zurück',()=>hostMenu(s)],['Beenden',()=>finish(s,'Party beendet.')]])]);
   overlay(s,'Party · '+(1+s.peers.size)+' / 4 Geräte',[note,roster||'Noch keine Gäste','Dein Spiel pausiert. Jeder Gast erhält einen eigenen Code.'].filter(Boolean).join(' '),options);
   function chooseNetwork(n){
     overlay(s,role(n)+' einladen','Im Heimnetz direkt verbinden oder den eingerichteten Online-Gruppendienst nutzen.',
       [['Zurück',()=>hostMenu(s)],['Heimnetz',()=>invite(s,n,false)],['Online',()=>invite(s,n,true)]]);
   }
 }
 const current=(s,p)=>valid(s)&&!p.closed&&s.pending===p;
 function fail(s,p,note='Einladung beendet.'){
   if(!current(s,p))return;
   closePeer(s,p);
   if(s.host&&s.live)hostMenu(s,note);else abort(s,note);
 }
 const cancel=(s,p)=>['Abbrechen',()=>fail(s,p)];
 function state(s,p,value){
   if(!valid(s)||p.closed)return;
   if(value==='closed'){
     if(!p.live)return fail(s,p,'Die Kopplung ist fehlgeschlagen oder abgelaufen.');
     closePeer(s,p);
     if(!s.host||!s.peers.size&&!s.separate&&!s.pending)return abort(s,'Verbindung beendet.');
     updateSeats(s);
     if(!s.pending)hostMenu(s,role(p.seat)+' hat die Party verlassen.');
     return;
   }
   if(value!=='connected'||!current(s,p)||p.live)return;
   p.live=true;s.pending=null;s.peers.add(p);leave(p);hide(s);
   const more=s.live;
   s.live=true;s.layer.dataset.live='yes';s.layer.dataset.seat=String(s.seat);fit(s);
   if(s.host){
     updateSeats(s);
     if(more||s.grid)hostMenu(s,role(p.seat)+' ist verbunden.');
     else resume(s);
   }else{
     resumeVideo(s);
     hint(s,role(s.seat)+' · R Ansicht · L Gastmenü');
   }
 }
 async function poll(s,p){
   if(!current(s,p))return;
   const r=await request(p,{action:'poll',session:p.token});
   if(!current(s,p))return;
   if(!r?.ok)return fail(s,p,r?.error||'Die Einladung ist abgelaufen.');
   if(!r.answer){p.next=setTimeout(()=>poll(s,p),p.online?1100:650);return}
   clearTimeout(p.timer);
   p.timer=setTimeout(()=>fail(s,p,'Gast hat zu lange gewartet.'),17500);
   overlay(s,role(p.seat)+' zulassen?','Bestätige nur, wenn dein Gast gerade den Code eingegeben hat. Du teilst das Spielbild und ggf. den Ton.'+(p.seat?'':' Der Zuschauer darf nicht steuern.'),
     [['Ablehnen',()=>fail(s,p)],['Zulassen',async()=>{
       overlay(s,role(p.seat)+' verbinden','Das Spiel wird vorbereitet.',[cancel(s,p)]);
       try{await p.peer.accept(r.answer)}catch{fail(s,p,'Verbindung fehlgeschlagen.')}
     }]]);
 }
 async function openPair(s,p,data){
   const r=await request(p,data);
   if(!current(s,p)){
     if(r?.session)void request(p,{action:'leave',session:r.session});
     return null;
   }
   if(!r?.ok||!r.session){fail(s,p,r?.error||'Verbindung fehlgeschlagen.');return null}
   p.token=r.session;
   return r;
 }
 function pending(s,seat,online){
   const p=s.pending={seat,online};
   p.timer=setTimeout(()=>fail(s,p,'Die Einladung ist abgelaufen.'),180000);
   overlay(s,role(seat)+' · '+(online?'Online':'Heimnetz'),'Verbindung wird vorbereitet …',[cancel(s,p)]);
   return p;
 }
 async function invite(s,seat,online){
   if(!valid(s)||!s.host||s.pending||s.peers.size>=3||seat&&(seats(s).includes(seat)||seat>s.max))return;
   s.player.pause(true);
   const p=pending(s,seat,online);
   try{
     let room;
     if(online){
       room=await openPair(s,p,{action:'prepare',role:'host',confirm:'yes'});
       if(!room)return;
     }
     const audio=await s.player.audio();
     if(!current(s,p))return;
     const peer=await premiumPeer.host(s.player.canvas,audio,{
       slot:seat,split:s.split,grid:s.grid,wide:s.wide,fps:s.separate?30:60,online,
       iceServers:online?room.iceServers||null:undefined,
       onKeys:mask=>{if(valid(s)&&seat&&p.live&&!p.closed&&!s.overlay)s.player.keys(mask,seat)},
       onState:v=>state(s,p,v)});
     if(!current(s,p))return peer.close();
     p.peer=peer;
     if(online){
       const r=await request(p,{action:'offer',session:p.token,offer:peer.offer});
       if(!r?.ok)return fail(s,p,r?.error||'Der Online-Code ist nicht verfügbar.');
     }else{
       room=await openPair(s,p,{action:'host',confirm:'yes',offer:peer.offer});
     }
     if(!current(s,p)||!room)return;
     overlay(s,online?room.code:room.host+'  ·  '+room.code,role(seat)+' wählt Party-Stream → '+(online?'Online beitreten':'Im Heimnetz beitreten')+
       '. Teile die Daten nur mit deinem Gast. Der Code gilt bis zu drei Minuten.',[cancel(s,p)]);
     void poll(s,p);
   }catch{fail(s,p,'Kein Videokanal verfügbar. Prüfe Gerät und Verbindung.')}
 }
 async function attach(player){
   const s=session;
   if(!s?.host||!valid(s)||s.player)return player.stop();
   s.player=player;
   if(s.separate){
     s.layer.classList.add('zshare-local');
     s.layer.prepend(player.canvas);fit(s);
   }
   return invite(s,s.firstSeat,s.online);
 }
 window.zockoPartyHost={attach,ended(){if(session?.host&&!session.separate)finish(session)}};
 async function connect({host,code,online}){
   close();
   const s=init(false);
   $('#frame').inert=true;
   s.video=document.createElement('video');s.video.autoplay=true;s.video.playsInline=true;
   s.video.onresize=()=>{if(valid(s))fit(s)};
   s.layer.appendChild(s.video);
   const p=pending(s,0,online);
   try{
     const r=await openPair(s,p,online?{action:'prepare',role:'guest',code,confirm:'yes'}:{action:'join',host,code,confirm:'yes'});
     if(!r)return;
     const peer=await premiumPeer.guest(r.offer,s.video,{online,iceServers:online?r.iceServers||null:undefined,
       onSlot:n=>{s.seat=p.seat=n},onWide:v=>{s.wide=v},onSplit:()=>{s.layout=2},
       onGrid:()=>{s.grid=true;s.layout=4+s.seat},onState:v=>state(s,p,v)});
     if(!current(s,p))return peer.close();
     p.peer=s.peer=peer;
     overlay(s,'Gastgeber muss bestätigen','Warte auf die Freigabe von Spieler 1.',[cancel(s,p)]);
     const res=await request(p,{action:'answer',session:p.token,answer:peer.answer});
     if(current(s,p)&&!res?.ok)fail(s,p,res?.error||'Keine Freigabe erhalten.');
   }catch{fail(s,p,'Das Gerät konnte den Stream nicht öffnen.')}
 }
 function release(){
   const s=session;
   if(!s)return;
   s.mask=0;
   if(!s.host)s.peer?.keys(0);
   else if(s.separate)s.player?.release(1);
 }
 function options(s){
   release();
   overlay(s,role(s.seat)+' · Gastmenü','Die Partie auf dem Gastgeber läuft weiter. R wechselt die Ansicht.'+(s.seat?'':' Du schaust ohne Steuerung zu.'),[
     ['Weiter',()=>hide(s)],
     [s.video.muted?'Ton an':'Ton aus',()=>{s.video.muted=!s.video.muted;resumeVideo(s);hide(s)}],
     ['Verlassen',()=>finish(s)]
   ]);
 }
 function input(s,k,pressed){
   const i=buttons.indexOf(k);
   if(i<0||!s.seat||!s.wide&&i>7)return;
   s.mask=pressed?s.mask|(1<<i):s.mask&~(1<<i);
   if(s.host)s.player.keys(s.mask,1);else s.peer.keys(s.mask);
 }
 function down(k){
   const s=session;
   if(!s)return false;
   if(!valid(s)){abort(s);return true}
   if(s.host)s.layer.dataset.pad='yes';
   if(s.overlay){
     if(k==='b'||k==='l'||k==='menu'){
       if(s.pending)fail(s,s.pending);
       else if(s.f9){s.f9=false;hide(s)}
       else if(s.live){if(s.host)resume(s);else hide(s)}
       else abort(s);
       return true;
     }
     if(k==='a'||k==='start'){s.actions[s.index][1]();return true}
     const delta=['left','up'].includes(k)?-1:['right','down'].includes(k)?1:0;
     s.index=Math.max(0,Math.min(s.actions.length-1,s.index+delta));
     s.overlay.querySelectorAll('button').forEach((b,i)=>{
       b.classList.toggle('sel',i===s.index);
       if(i===s.index)b.scrollIntoView({block:'nearest'});
     });
     return true;
   }
   if(!s.live)return true;
   if(k==='r'&&(!s.host||!s.player.paused())){cycle(s);return true}
   if(k==='l'||k==='menu'){
     if(s.host)hostMenu(s);else options(s);
     return true;
   }
   if(s.host&&!s.separate)return false;
   input(s,k,true);return true;
 }
 function up(k){
   const s=session;
   if(!s||s.host&&!s.separate)return false;
   if(s.live&&!s.overlay)input(s,k,false);
   return true;
 }
 function homeKey(){
   const s=session;
   if(!s)return false;
   if(s.pending)fail(s,s.pending);
   else if(!s.live)abort(s);
   else if(!s.host)options(s);
   else if(s.separate)hostMenu(s);
   else{
     s.player.pause(true);s.f9=true;
     overlay(s,'Zum Menü zurückkehren?','Alle Gäste werden getrennt. Deine Partie bleibt auf diesem Gerät pausiert.',[
       ['Zur Pause',()=>{s.f9=false;hide(s)}],['Stream beenden',()=>{finish(s);osSessions.home()}]
     ]);
   }
   return true;
 }
 document.addEventListener('pointerdown',()=>{
   if(session?.host&&session.live)delete session.layer.dataset.pad;
 },true);
 function blur(){
   release();
   if(session?.host&&session.live&&session.separate&&!session.overlay)hostMenu(session);
 }
 window.addEventListener('blur',blur);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)blur()});
 window.addEventListener('resize',()=>{if(session?.live)fit(session)});
 window.addEventListener('pagehide',()=>{if(session)finish(session,'',true)});
 document.addEventListener('keyup',e=>{if(session&&(!session.host||session.separate))up(map[e.key])});
 async function action(key){
   const [,op,value]=key.split(':');
   if(session||premiumFamily.locked())return;
   if(!op)return menu();
   if(!idle())return show('Beende zuerst das laufende Spiel.');
   if(op==='join')return keypad(true);
   if(['internet','netplay','netwatch'].includes(op)){
     const form=modal.firstChild;
     const status=await request({online:true},{action:'status'});
     if(!form?.isConnected||modal.hidden||premiumFamily.locked()||!idle())return;
     if(!status?.ok||!status.enabled)return premium.panel('Online-Party einrichten',
       'Auf dieser Konsole fehlt der Zugang zu einem privaten Gruppendienst. Beide Geräte müssen dort registriert sein. Für den Gast bleibt das Mitspielen kostenlos.',
       [back,controller('join','Im Heimnetz beitreten')],'<p>Für die Einrichtung benötigt der Betreiber einen HTTPS-Dienst und einen TURN-Server für die Übertragung. Im selben Heimnetz spielt ihr ohne Server.</p>','share');
     if(op==='internet')return keypad(false,'',true);
   }
   if(['key','next','del'].includes(op))return edit?.(op,value);
   const chosen=setup;
   if(op==='connect'&&chosen?.code&&chosen.form.isConnected&&chosen.slot===premiumSlot&&!modal.hidden){
     setup=null;return connect(chosen);
   }
   if(!allowed())return menu();
   if(op==='host'||op==='page')return choices(Number(value)||0);
   if(op==='arena')return ask(arena);
   if(!chosen?.form.isConnected||chosen.slot!==premiumSlot||modal.hidden)return;
   if(op==='pick'&&chosen.items?.[Number(value)])return ask(chosen.items[Number(value)],chosen.page);
   if(['create','watch','netplay','netwatch'].includes(op)&&chosen.a){
     setup=null;
     const a=chosen.a;
     const s=init(true);
     s.online=op.startsWith('net');
     s.firstSeat=op.endsWith('watch')?0:2;
     s.grid=a===arena;s.wide=premiumCore.matches(a);s.separate=s.grid||s.wide;
     s.max=s.grid||a.system==='n64'?4:2;
     s.split=a===duel;
     s.layout=s.grid?5:s.split?1:0;
     if(s.separate){
       close();$('#frame').inert=true;
       overlay(s,'Spiel wird geladen',a.name,[['Abbrechen',()=>abort(s)]]);
       try{
         const player=s.grid?premiumArena.start():await premiumCore.start(a,msg=>abort(s,msg));
         if(valid(s))return attach(player);
         player.stop();
       }catch(error){abort(s,error.message||'Das Spiel konnte nicht starten.')}
       return;
     }
     try{await startCart({...a,partyHost:true},{form:chosen.form})}
     finally{if(s===session&&!s.player)finish(s)}
   }
 }
 return {action,down,up,homeKey,playing:()=>!!session,back:()=>!!session&&down('menu')};
})();
