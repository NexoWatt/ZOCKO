// LAN Party coordinates readiness. Only the local player's A button can launch
// an installed game. The game's own multiplayer mode makes the actual match.
const premiumLan=(()=>{
 const prefix='premium:lan:',home=['premium:home','Zurück'],back=['premium:lan','Zurück'];
 const opt=(key,label)=>[prefix+key,label];
 const permitted=()=>!premiumFamily.locked();
 const valid=/^(?:zlocal:native:(?:supertuxkart|openttd|wesnoth|luanti)|steam:[1-9][0-9]{0,9})$/;
 const names={supertuxkart:'SuperTuxKart',openttd:'OpenTTD',wesnoth:'The Battle for Wesnoth',luanti:'Luanti'};
 const details='Alle brauchen eine eigene spielberechtigte Installation, passende Versionen und das gleiche Heimnetz. GALAXIO prüft die Spiel-ID. Spielmodus, Anmeldung und Beitritt laufen im Spiel.';
 let slot, draft, rows, selected, keyboard, room, confirm;
 const owns=panel=>permitted()&&slot===premiumSlot&&panel?.isConnected&&!modal.hidden&&panel===modal.firstChild;
 const gameName=id=>names[id.slice('zlocal:native:'.length)]||'Steam · App '+id.slice(6);
 function games(){
   const list=new Map();
   for(const game of all()){
     const id=game.localId||game.id;
     if(valid.test(id))list.set(id,game);
   }
   return list;
 }
 async function request(data){
   try{return await hostAPI('premium-lan',data)}catch{return null}
 }
 function leave(active){
   if(!active)return;
   clearTimeout(active.timer);
   if(active===room)room=null;
   if(!active.closed){
     active.closed=true;
     request({action:'leave',session:active.data.session});
   }
 }
 function overview(message=''){
   leave(room);
   confirm=null;draft={host:'',code:''};slot=premiumSlot;
   if(!premium.active())return premium.panel('LAN-Party · Kostenlos beitreten',
     'Verabredet euch an zwei bis acht GALAXIO-Geräten im Heimnetz. Die Gruppe prüft dasselbe installierte Spiel und meldet sich startklar.',
     [home,opt('address','Beitreten'),['premium:share','Party-Stream']],'<p>Nur der Gastgeber braucht Premium. '+details+'</p>');
   premium.panel('LAN-Party',message||'Ein Gerät eröffnet den Raum. Die anderen geben die angezeigte Adresse und den sechsstelligen Raumcode ein.',
     [opt('pick:0','Raum erstellen'),opt('address','Beitreten'),['premium:share','Ein Spiel streamen'],home],
     '<p>'+details+'</p><p>Für vertrauenswürdige Heimnetze. Nur Spiel-ID, zufällige Raumkennungen und Bereitschaft werden ausgetauscht. Keine Kontodaten oder Spieldateien.</p>');
 }
 function list(n){
   const items=[...games()].sort((a,b)=>a[1].name.localeCompare(b[1].name,'de'));
   const total=Math.max(1,Math.ceil(items.length/8)),i=Math.max(0,Math.min(n,total-1));
   rows=items.slice(i*8,i*8+8);
   const actions=[back,['premium:install','Eigene Spiele installieren']];
   if(i>0)actions.push(opt('pick:'+(i-1),'Vorige'));
   if(i+1<total)actions.push(opt('pick:'+(i+1),'Weitere'));
   const buttons=rows.map(([id,g],j)=>btn(prefix+'select:'+j,esc(g.name)+' · '+(id.startsWith('steam:')?'Steam':'Linux'),'plain')).join('');
   premium.panel('Spiel wählen · '+(i+1)+' / '+total,buttons?
     'Wähle ein installiertes Spiel mit LAN- oder Online-Modus. Bei Steam werden auch Einzelspielertitel angezeigt. Prüfe den Modus vorher.':
     'Installiere zuerst SuperTuxKart, OpenTTD, Wesnoth, Luanti oder einen Steam-Titel mit Mehrspielermodus.',
     actions,buttons?'<div class="zp-list">'+buttons+'</div>':'','lan');
 }
 function input(field){
   const address=field==='host',keys=address?'1234567890.':'1234567890';
   const parent=address?'lan':'lan:address';
   const panel=premium.panel(address?'Adresse des Gastgebers':'Raumcode',address?
     'Gib die auf dem anderen GALAXIO-Gerät angezeigte IPv4-Adresse ein.':'Gib den sechsstelligen Code für '+draft.host+' ein.',
     [opt('next',address?'Weiter':'Prüfen'),opt('erase','Löschen'),opt('clear','Leeren'),['premium:'+parent,'Zurück']],
     '<div class="zp-name" role="status"></div><div class="zp-keys">'+Array.from(keys,k=>btn(prefix+'key:'+k,k,'plain')).join('')+'</div>',parent);
   const render=()=>{panel.querySelector('.zp-name').textContent=draft[field]||'…'};
   render();
   keyboard=(op,k)=>{
     if(!owns(panel))return;
     if(op==='key'&&k?.length===1&&keys.includes(k)&&draft[field].length<(address?15:6))draft[field]+=k;
     if(op==='erase')draft[field]=draft[field].slice(0,-1);
     if(op==='clear')draft[field]='';
     if(op==='next'){
       if(address){
         if(!/^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/.test(draft.host)||draft.host.split('.').some(v=>+v>255||String(+v)!==v))return show('Prüfe die IPv4-Adresse.');
         return input('code');
       }
       if(draft.code.length!==6)return show('Der Raumcode hat sechs Ziffern.');
       return ask(false);
     }
     render();
   };
 }
 function ask(host){
   const game=host&&games().get(selected);
   if(host&&!game)return list(0);
   const parent=host?'lan:pick:0':'lan:code';
   const panel=premium.panel(host?'Raum erstellen?':'Raum beitreten?',host?
     game.name+' · Für bis zu zehn Minuten einen Raum im Heimnetz öffnen? Nach der Freigabe bleibt eine Minute für den Spielstart.':
     'An '+draft.host+' eine Anfrage senden? Dein Gerät meldet sich erst auf Knopfdruck bereit.',
     [['premium:'+parent,'Abbrechen'],opt('confirm',host?'Raum öffnen':'Beitreten')],
     '<p>Nur in einem vertrauten Netz verwenden. Die Spiel-ID und der Bereitschaftsstatus bleiben in diesem Raum. Kein automatischer Spielstart.</p>',parent);
   confirm=()=>{
     if(!owns(panel)||(host&&!premium.active()))return;
     confirm=null;
     return open(host?{action:'host',game:selected,confirm:'yes'}:{action:'join',...draft,confirm:'yes'});
   };
 }
 async function open(query){
   const panel=premium.panel('LAN-Party','Raum wird geprüft …',[back],'','lan');
   const data=await request(query);
   if(!owns(panel)){
     if(data?.ok)leave({data});
     return;
   }
   if(!data?.ok)return overview(data?.error||'Raum nicht erreichbar.');
   room={data,host:query.action==='host',busy:false,failures:0};
   render(room);
   schedule(room);
 }
 function render(r){
   const data=r.data,game=games().get(data.game),found=!!game;
   const options=[opt('leave',r.host?'Raum beenden':'Verlassen')];
   let hint;
   if(!found)hint='Hier fehlt '+gameName(data.game)+'. Verlasse den Raum und installiere zuerst das gewählte Spiel.';
   else if(data.started){
     hint=r.host?'Starte jetzt lokal und eröffne im Spiel eine Partie. Die anderen Geräte starten separat.':
       'Starte jetzt lokal und tritt im Spiel der Partie bei. Bei direktem LAN-Beitritt ist die Host-Adresse '+data.host+'.';
     options.push(opt('play','Hier starten'));
   }else{
     options.push(opt('ready',data.mine?'Bereit zurücknehmen':'Bereit melden'));
     if(r.host&&data.ready===data.count&&data.count>1)options.push(opt('start','Start freigeben'));
     hint=r.host?'Teile Adresse und Code direkt mit deinen Gästen. Sobald alle bereit sind, gibst du den Start frei.':
      'Warte auf die Startfreigabe. Jedes Gerät startet sein eigenes Spiel.';
   }
   const state=[data.mine,data.started,options.length,found].join(':');
   if(state!==r.state){
     const key=r.panel?.querySelector('button.sel')?.dataset.action;
     r.state=state;
     const body='<div class="zp-modes"><div>Gastgeber<strong>'+esc(data.host)+'</strong></div>'+
       (r.host&&!data.started?'<div>Raumcode<strong>'+esc(data.code)+'</strong></div>':'')+
       '<div>Bereit<strong data-ready></strong></div></div><p role="status" data-clock></p>'+
       '<p>'+esc(hint)+'</p><p>'+details+'</p>';
     r.panel=premium.panel(game?.name||gameName(data.game),
       data.started?'Start freigegeben':!found?'Spiel fehlt':data.mine?'Du bist bereit':'Du bist noch nicht bereit',
       options,body,'lan:leave');
     if(key&&options.some(([k])=>k===key))premium.focus(key);
     else if(options.length>1&&!data.started)premium.focus(options[1][0]);
   }
   r.panel.querySelector('[data-ready]').textContent=data.ready+' / '+data.count;
   r.panel.querySelector('[data-clock]').textContent='Raum endet in '+Math.floor(data.seconds/60)+':'+String(data.seconds%60).padStart(2,'0')+' min';
 }
 function schedule(r,delay=1500,op='poll'){
   clearTimeout(r.timer);
   r.timer=setTimeout(()=>update(r,op),delay);
 }
 async function update(r,op){
   if(!r||r!==room||r.closed)return;
   if(!owns(r.panel))return leave(r);
   if(r.busy){
     if(op!=='poll')r.pending=op;
     return;
   }
   r.busy=true;
   clearTimeout(r.timer);
   const data=await request({action:op,session:r.data.session});
   r.busy=false;
   if(r!==room||r.closed)return;
   if(!owns(r.panel))return leave(r);
   if(data?.retry)return schedule(r,175,op);
   if(!data?.ok){
     if(++r.failures>=3)return overview(data?.error||'Verbindung beendet.');
     r.panel.querySelector('[data-clock]').textContent='Keine Antwort. Prüfe Verbindung …';
   }else{
     r.failures=0;
     r.data=data;
     render(r);
   }
   const pending=r.pending;
   r.pending=null;
   schedule(r,pending?175:1500,pending||'poll');
 }
 function play(r){
   if(!r.data.started||r.failures||!document.hasFocus()||document.hidden)return;
   const id=r.data.game,game=games().get(id);
   if(!game)return show('Spiel nicht mehr installiert.');
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Beende zuerst dein laufendes Spiel.');
   clearTimeout(r.timer);
   room=null; // Released host stays available to peers until its short deadline.
   if(id.startsWith('steam:'))return book.start({...game,localId:id});
   return window.zockoGames.action('play:'+id.slice('zlocal:native:'.length));
 }
 function action(key){
   const [,op,value]=key.split(':');
   if(premiumFamily.locked()){leave(room);return}
   if(!op||!permitted()||premiumSlot!==slot)return overview();
   if(!premium.active()&&(['select','pick','start'].includes(op)||room?.host))return overview();
   if(op==='leave')return overview();
   if(room&&owns(room.panel)){
     if(op==='play')return play(room);
     if(op==='start'&&room.host)return update(room,'start');
     if(op==='ready'&&games().has(room.data.game))return update(room,room.data.mine?'off':'on');
     return;
   }
   if(op==='pick')return list(Number(value)||0);
   if(op==='select'&&rows?.[Number(value)]){selected=rows[Number(value)][0];return ask(true)}
   if(op==='address')return input('host');
   if(op==='code')return input('code');
   if(op==='confirm')return confirm?.();
   if(['key','erase','clear','next'].includes(op))return keyboard?.(op,value);
 }
 return {action};
})();
