// Device-local parental controls for the embedded player. No external launcher,
// account, file picker or parked session is accessible from the children's room.
const premiumFamily=(()=>{
 const key='family.v1', limits=[15,30,45,60,90,120], slots=[1,2,3,4];
 const back=['premium:home','Zurück'], prefix='premium:family:';
 const name=i=>premiumProfiles.name(i), today=()=>new Date().toDateString();
 const games=()=>[...bundled,...carts.filter(a=>/^cart:[a-f0-9]{64}$/.test(a.id)&&
   ['nes','gb','gbc','gba','sms','sg1000','gamegear','chip8','schip'].includes(a.system))];
 const config=read(key,null);
 let state=config?.pin&&config?.rules?config:{pin:null,rules:{},child:0};
 let owner, gate, launch, choices=[], fault=false, observing=false;
 const configured=i=>slots.includes(i)&&!!state.rules[i];
 const locked=()=>configured(state.child);
 const rule=()=>state.rules[state.child];
 const time=r=>Math.max(0,r.minutes*60000-(r.day===today()?r.spent:0));
 const remaining=r=>Math.ceil(time(r)/60000);
 const lim=r=>remaining(r)+' von '+r.minutes+' Min. übrig';
 function save(next){
   write(key,next);
   if(JSON.stringify(read(key,null))!==JSON.stringify(next)){
     show('Lokaler Speicher voll. Änderung nicht übernommen.');
     return false;
   }
   state=next;
   return true;
 }
 function panel(...args){
   owner=premium.panel(...args);
   if(locked())owner.classList.add('zf-room');
   return owner;
 }
 function open(){
   gate=null;
   const opts=[back];
   if(premium.active()||state.pin)opts.push([prefix+'gate',state.pin?'Elternbereich':'Eltern-PIN anlegen']);
   if(premium.active())for(const i of slots)if(configured(i))opts.push([prefix+'enter:'+i,name(i)+' starten']);
   panel('GALAXIO Family'+(premium.active()?'':' · Vorschau'),
     'Wähle für jedes Kind Spiele und ein Tageslimit. In der Kinderansicht laufen nur freigegebene Titel im internen Spieler. Die Eltern-PIN führt zurück.',
     opts,'<p>Eigene Spielstände über Multi-Save aktivieren. Die Kinderansicht gilt nur in GALAXIO und schützt weder andere Programme noch das Betriebssystem.</p>');
 }
 function offer(i){
   if(!configured(i)||!premium.active())return;
   panel(name(i)+' · Kinderansicht',lim(state.rules[i]),
     [['premium:profiles','Zurück'],[prefix+'enter:'+i,'Kinderansicht starten'],['premium:family','Elternbereich']],'','profiles');
 }
 async function derive(pin,salt){
   const material=await crypto.subtle.importKey('raw',new TextEncoder().encode(pin),'PBKDF2',false,['deriveBits']);
   const bytes=await crypto.subtle.deriveBits({name:'PBKDF2',salt:new Uint8Array(salt),iterations:600000,hash:'SHA-256'},material,256);
   return btoa(String.fromCharCode(...new Uint8Array(bytes)));
 }
 function keypad(mode,confirm='',message=''){
   const setup=mode==='new'||mode==='change';
   const hint=message||(setup?'Sechs Ziffern mit A wählen. PIN sicher aufbewahren. Es gibt keine Wiederherstellung im Menü.':
     'Wähle die sechs Ziffern mit dem Steuerkreuz und A.');
   const exit=locked()?'family:room':mode==='change'?'family:admin':'family';
   const buttons=[1,2,3,4,5,6,7,8,9,'del',0,'cancel'].map(v=>btn(prefix+'key:'+v,
     v==='del'?'Löschen':v==='cancel'?'Zurück':String(v),'plain')).join('');
   panel(confirm?'PIN wiederholen':setup?'Neue Eltern-PIN':'Eltern-PIN',hint,[],
     '<div class="zf-dots" aria-live="polite"></div><div class="zf-numbers">'+buttons+'</div>',exit);
   if(mode==='change')owner.classList.add('zf-admin');
   gate={mode,confirm,entry:'',owner,busy:false,exit};
   dots();
 }
 function dots(){
   gate.owner.querySelector('.zf-dots').textContent=gate.busy?'Prüfe …':'●'.repeat(gate.entry.length)+'○'.repeat(6-gate.entry.length);
 }
 async function digit(v){
   const g=gate;
   if(!g||!g.owner.isConnected||g.busy||owner!==g.owner)return;
   if(v==='cancel')return action(g.exit);
   if(v==='del')g.entry=g.entry.slice(0,-1);
   if(/^\d$/.test(v)&&g.entry.length<6)g.entry+=v;
   dots();
   if(g.entry.length!==6)return;
   const setup=['new','change'].includes(g.mode);
   if(setup&&!g.confirm)return keypad(g.mode,g.entry);
   if(setup&&g.entry!==g.confirm)return keypad(g.mode,'','Die PINs stimmen nicht überein. Bitte neu wählen.');
   if(!setup&&state.until>Date.now())return keypad(g.mode,'','Bitte noch '+Math.ceil((state.until-Date.now())/1000)+' Sekunden warten.');
   g.busy=true;dots();
   try{
     const salt=setup?[...crypto.getRandomValues(new Uint8Array(16))]:state.pin.salt;
     const hash=await derive(g.entry,salt);
     if(g!==gate||!g.owner.isConnected||owner!==g.owner)return;
     if(!setup&&hash!==state.pin.hash){
       const failed=(state.failed||0)+1;
       const until=failed>=5?Date.now()+60000:0;
       save({...state,failed:until?0:failed,until});
       return keypad(g.mode,'',until?'Zu viele Versuche. Eine Minute Pause.':'Falsche PIN. Bitte erneut versuchen.');
     }
     if(!save({...state,failed:0,until:0,pin:{salt,hash},child:0}))return keypad(g.mode,'','Speicher prüfen und erneut versuchen.');
     gate=null;
     if(g.mode==='leave'){
       document.body.classList.remove('zf-locked');
       premium.switchPlayer(premium.active()?premiumProfiles.saved():0);
       close();changePage(0);
       return;
     }
     admin();
   }catch{if(g===gate&&g.owner.isConnected)keypad(g.mode,'','PIN-Prüfung nicht verfügbar.')}
 }
 function admin(){
   gate=null;
   const opts=[back,[prefix+'change','PIN ändern'],[prefix+'reset','Family zurücksetzen']];
   const tiles=slots.map(i=>btn(prefix+'edit:'+i,'<b>'+esc(name(i))+'</b><span>'+
     (configured(i)?lim(state.rules[i]):'Noch nicht eingerichtet')+'</span>','plain')).join('');
   panel('Elternbereich',premium.active()?'Profil zum Einrichten wählen. Der Tag wechselt um Mitternacht nach Gerätezeit.':
     'Ohne Premium kannst du die Family-Daten weiterhin entfernen.',opts,
     premium.active()?'<div class="zp-list zf-profiles">'+tiles+'</div>':'');
   owner.classList.add('zf-admin');
 }
 function editor(i,focus){
   const r=state.rules[i]||{minutes:30,allow:[]},cmd='family:edit:'+i;
   const opts=[[prefix+'admin','Zurück'],[prefix+'list:'+i,'Spiele auswählen']];
   if(configured(i))opts.push([prefix+'enter:'+i,'Kinderansicht starten'],[prefix+'remove:'+i,'Regeln entfernen']);
   const times=limits.map(m=>btn(prefix+'limit:'+i+':'+m,m+' Min.',m===r.minutes?'main':'plain')).join('');
   panel(name(i)+' · Tageslimit',configured(i)?lim(r)+' · '+r.allow.length+' Spiele freigegeben. Pausen zählen nicht mit.':
     'Wähle eine Spielzeit und gib mindestens ein Spiel frei. Die Auswahl wird beim Freigeben gespeichert.',
     opts,'<div class="zf-limits">'+times+'</div>','family:admin');
   owner.classList.add('zf-admin');
   premium.focus(focus||prefix+'limit:'+i+':'+r.minutes);
 }
 function list(i,focus){
   const r=state.rules[i];
   choices=games();
   const tiles=choices.map((a,j)=>btn(prefix+'toggle:'+i+':'+j,(r?.allow.includes(a.id)?'✓ ':'+ ')+esc(a.name),
     r?.allow.includes(a.id)?'main':'plain')).join('');
   panel('Freigaben · '+name(i),'Mit A freigeben oder entfernen. Maximal 128 Spiele. B übernimmt die Auswahl.',
     [[prefix+'edit:'+i,'Fertig']],'<div class="zp-list">'+tiles+'</div>','family:edit:'+i);
   owner.classList.add('zf-admin');
   if(focus)premium.focus(focus);
 }
 function update(i,r){
   return save({...state,rules:{...state.rules,[i]:r}});
 }
 function enter(i){
   if(!premium.active()||!configured(i)||locked())return;
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Bitte zuerst das laufende Spiel beenden.');
   if(!state.rules[i].allow.length)return show('Bitte zuerst Spiele freigeben.');
   if(!save({...state,child:i}))return;
   premium.switchPlayer(i);
   boot();
 }
 function room(message=''){
   if(!locked()||launch||Retro.active)return;
   gate=null;
   const r=rule(),allowed=new Set(r.allow);
   choices=games().filter(a=>allowed.has(a.id));
   const canPlay=!fault&&time(r)>0;
   const tiles=canPlay?choices.map((a,j)=>btn(prefix+'play:'+j,ico('pad')+' '+esc(a.name),'plain')).join(''):'';
   const hint=fault?'Speicherproblem. Bitte die Eltern rufen.':!canPlay?'Deine Zeit ist heute aufgebraucht. Morgen geht es weiter.':
     !choices.length?'Kein freigegebenes Spiel verfügbar.':lim(r)+' · A startet ein Spiel. L öffnet die Pause.';
   panel(name(state.child)+' · Meine Spiele',message||hint,[[prefix+'room','Aktualisieren'],[prefix+'leave','Eltern-PIN']],
     tiles?'<div class="zp-list">'+tiles+'</div>':'','family:room');
 }
 function boot(){
   if(!locked())return;
   document.body.classList.add('zf-locked');
   document.body.classList.add('keys');
   if(!observing){
     observing=true;
     const observer=new MutationObserver(()=>{
       if(locked()&&!launch&&!Retro.active&&(modal.hidden||!owner?.isConnected))room();
     });
     observer.observe(modal,{childList:true,attributes:true,attributeFilter:['hidden']});
   }
   room();
 }
 // Ignore stale dialogs and navigation events while locked. Home cannot park
 // the game. A refresh or a missing receipt still leaves the PIN exit available.
 function control(k){
   if(!locked()||Retro.active)return false;
   document.body.classList.add('keys');
   if(launch)return true;
   if(modal.hidden||!owner?.isConnected){room();return true}
   if(!owner.contains(selection))choose(owner.querySelector('button'));
   if(k==='b')room();
   if(k==='a'){prevent=false;selection?.click()}
   if(['up','down','right','left'].includes(k))move(k);
   return true;
 }
 function childAction(cmd,el){
   return !launch&&!Retro.active&&owner?.contains(el)&&typeof cmd==='string'&&
     /^premium:family:(room|leave|play:\d+|key:(?:\d|del|cancel))$/.test(cmd);
 }
 function allowed(item){
   return !locked()||(launch===item&&!fault&&time(rule())>0&&rule().allow.includes(item.id));
 }
 async function play(j){
   const a=choices[j];
   if(!locked()||!a||launch||Retro.active)return;
   launch=a;
   try{if(allowed(a))await startCart(a)}
   finally{
     launch=null;
     if(!Retro.active)room('Spiel konnte nicht gestartet werden. Bitte erneut versuchen.');
   }
 }
 function attach(panel,notice,pause){
   if(!locked())return null;
   panel.querySelectorAll('[data-fn=import],[data-fn=export],[data-fn=cover]').forEach(b=>b.remove());
   const label=document.createElement('div');
   label.className='zf-time';
   panel.querySelector('.actions').before(label);
   let last=performance.now(),saved=last,dirty=false;
   const r=rule();
   function tick(force=false){
     const now=performance.now();
     if(r.day!==today()){r.day=today();r.spent=0;dirty=true}
     if(panel.hidden&&!fault&&time(r)>0){
       r.spent=Math.min(r.minutes*60000,r.spent+Math.max(0,now-last));
       dirty=true;
     }
     last=now;
     label.textContent=lim(r);
     if(dirty&&(force||now-saved>=2000||!time(r))){
       if(!fault&&!save(state))fault=true;
       saved=now;dirty=false;
     }
   }
   const expired=()=>fault||time(r)<=0;
   const timer=setInterval(()=>{
     const playing=panel.hidden;
     tick();
     if(playing&&expired()){
       pause();
       notice(fault?'Speicherproblem. Bitte zum Menü zurückkehren.':'Zeit für heute verbraucht. Du kannst noch speichern und das Spiel beenden.');
     }
   },250);
   const flush=()=>tick(true);
   window.addEventListener('pagehide',flush);
   return {tick,expired,dispose(){clearInterval(timer);window.removeEventListener('pagehide',flush);flush()}};
 }
 function returned(error){
   if(locked())room(error?'Das Spiel wurde beendet. Bitte erneut versuchen.':'');
 }
 function action(cmd){
   const [,op,x,y]=cmd.split(':'),i=Number(x),n=Number(y);
   if(op==='key')return digit(x);
   if(locked()){
     if(op==='room')return room();
     if(op==='leave')return keypad('leave');
     if(op==='play')return play(i);
     return;
   }
   if(!op)return open();
   if(op==='gate'&&(state.pin||premium.active()))return keypad(state.pin?'verify':'new');
   if(op==='enter')return enter(i);
   if(!owner?.isConnected||!owner.classList.contains('zf-admin'))return;
   if(op==='admin')return admin();
   if(op==='change')return keypad('change');
   if(op==='reset'||(op==='remove'&&configured(i))){
     const clear=op==='reset';
     const parent=clear?'family:admin':'family:edit:'+i;
     panel(clear?'Family zurücksetzen?':name(i)+' freigeben?',
       clear?'Alle Freigaben, Tageszeiten und die Eltern-PIN werden entfernt. Spielstände bleiben erhalten.':'Die Regeln für dieses Profil werden gelöscht. Es ist wieder frei nutzbar.',
       [['premium:'+parent,'Abbrechen'],[prefix+'clear:'+(clear?0:i),'Entfernen']],'',parent).classList.add('zf-admin');
     return;
   }
   if(op==='clear'&&owner.querySelector('[data-action="'+prefix+'clear:'+i+'"]')){
     if(!i){if(save({pin:null,rules:{},child:0}))open();return}
     const rules={...state.rules};delete rules[i];
     if(save({...state,rules}))admin();
     return;
   }
   if(!premium.active()||!slots.includes(i))return;
   if(op==='edit')return editor(i);
   if(op==='list')return list(i);
   const r=state.rules[i]||{minutes:30,allow:[],spent:0,day:today()};
   if(op==='limit'&&limits.includes(n)&&update(i,{...r,minutes:n}))return editor(i,'premium:'+cmd);
   if(op==='toggle'&&choices[n]){
     const id=choices[n].id, ids=new Set(r.allow);
     if(ids.has(id))ids.delete(id);
     else if(ids.size>=128)return show('Höchstens 128 Freigaben pro Profil.');
     else ids.add(id);
     if(update(i,{...r,allow:[...ids]}))list(i,'premium:'+cmd);
   }
 }
 window.zockoFamily={locked,attach,returned};
 return {action,control,boot,locked,childAction,allowed,configured,offer,slot:()=>locked()?state.child:premiumProfiles.saved()};
})();
