// OS-only local activities. Controller seats come from the normal OS roster.
// Never grab a controller or redirect input from a running game.
const premiumFriends=(()=>{
 const home=['premium:home','Zurück'];
 const names={party:'Party',roulette:'Game Roulette',comeback:'Comeback'};
 const intros={
   party:'GALAXIO zählt die zugeordneten Controller und schlägt lokale Spiele vor. Lege für weitere installierte PC-Titel die Spielerzahl selbst fest.',
   roulette:'Drei Spiele aus deiner Bibliothek stehen zur Wahl. Gebt den Menü-Controller weiter. Jede Person hat eine Stimme.',
   comeback:'Sieh nach, wann du gespielt hast. Halte mit dem Controller dein nächstes Ziel fest und rufe die verfügbare Spielhilfe auf.'
 };
 const allowed=()=>premium.active()&&!premiumFamily.locked();
 const key=k=>'player.'+premiumSlot+'.'+k;
 const native=/^(steam:[1-9]\d{0,9}|zlocal:(?:exe:[a-f0-9]{32}|native:[a-z0-9_-]{1,48}))$/;
 const portable=/^(?:demo:[a-z0-9_:-]{1,60}|cart:[a-f0-9]{64})$/;
 const back=(op,label='Zurück')=>['premium:'+op,label];
 const activeForm=new WeakMap();
 function screen(op,name,hint,options,rows=[],parent='home',html=''){
   const callbacks=new Map(),slot=premiumSlot;
   const control=([id,text,fn])=>{
     if(!fn)return [id,text];
     callbacks.set(id,fn);
     return ['premium:'+op+':'+id,text];
   };
   const list=rows.length?'<div class="zp-list zrp-rows">'+rows.map(([id,text,sub,fn])=>
     btn(control([id,text,fn])[0],'<b>'+esc(text)+'</b><span>'+esc(sub)+'</span>','plain')).join('')+'</div>':'';
   const form=premium.panel(name,hint,options.map(control),html+list,parent);
   activeForm.set(form,{slot,op,callbacks});
   return form;
 }
 function library(){
   const items=new Map();
   for(const a of all()){
     if(!a||a.available===false)continue;
     const id=a.localId||a.id;
     if(!native.test(id)&&!(portable.test(a.id)&&a.system&&a.internal!==false))continue;
     if(!items.has(id))items.set(id,{id,a,title:String(a.name).slice(0,104)});
   }
   return [...items.values()];
 }
 const sort=list=>list.sort((x,y)=>Number(fav.includes(y.a.id))-Number(fav.includes(x.a.id))||x.title.localeCompare(y.title,'de'));
 function play(item){
   const current=library().find(g=>g.id===item.id);
   if(!current)return show('Bitte die Bibliothek aktualisieren. Dieses Spiel fehlt.');
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Bitte zuerst die aktive Sitzung beenden.');
   if(item.id.startsWith('steam:'))return book.start({...current.a,localId:item.id});
   if(item.id.startsWith('zlocal:native:'))return window.zockoGames.action('play:'+item.id.slice('zlocal:native:'.length));
   if(item.id.startsWith('zlocal:exe:'))return window.zockoGames.open(item.id);
   return startCart(current.a);
 }
 function pageOf(list,n,render){
   const pages=Math.max(1,Math.ceil(list.length/8)),i=Math.min(Math.max(0,n),pages-1);
   const actions=[];
   if(i>0)actions.push(['prev','Vorige',()=>render(i-1)]);
   if(i<pages-1)actions.push(['next','Weitere',()=>render(i+1)]);
   return {items:list.slice(i*8,i*8+8),actions,suffix:pages>1?' · '+(i+1)+' / '+pages:''};
 }
 const settings=()=>{
   const rules=read(key('partyRules'),[]);
   return new Map((Array.isArray(rules)?rules:[]).filter(r=>Array.isArray(r)&&native.test(r[0])&&Number.isInteger(r[1])&&r[1]>=1&&r[1]<=8).slice(0,250));
 };
 const capacity=g=>settings().get(g.id)??(g.id==='zlocal:native:supertuxkart'?4:1);
 const rotate=g=>['demo:kurvenwind','demo:bogenbucht','demo:wolkensaat'].includes(g.id);
 function partyGames(n){
   return sort(library().filter(g=>n===1||capacity(g)>=n||rotate(g)))
     .sort((a,b)=>Number(rotate(a))-Number(rotate(b)));
 }
 function configure(n=0){
   const p=pageOf(sort(library().filter(g=>native.test(g.id))),n,configure);
   const edit=g=>screen('party',g.title,'Wie viele Personen können in diesem Spiel gleichzeitig an einem Gerät spielen? Deine Angabe dient nur zur Auswahl.',
     [['cancel','Zurück',()=>configure(n)],['auto','Angabe entfernen',()=>save(0)]],
     Array.from({length:8},(_,j)=>['size'+(j+1),(j+1)+' '+(j?'Personen':'Person'),capacity(g)===j+1?'Aktuell':'Lokal',()=>save(j+1)]),'party');
   let current;
   function save(m){
     const map=settings();
     map.delete(current.id);
     if(m)map.set(current.id,m);
     if(map.size>250)return show('Maximal 250 eigene Einträge. Entferne zuerst eine Angabe.');
     write(key('partyRules'),[...map]);
     if(settings().get(current.id)!==(m||undefined))return show('Angabe konnte nicht gespeichert werden.');
     configure(n);
   }
   screen('party','Lokale Spielerzahl'+p.suffix,p.items.length?'Wähle ein installiertes PC-Spiel. Ein reiner Online-Modus zählt hier nicht.':'Installiere zuerst ein PC-Spiel.',
     [back('party'),...p.actions],p.items.map((g,i)=>['game'+i,g.title,'Bis '+capacity(g)+' lokal',()=>{current=g;edit(g)}]),'party');
 }
 async function party(){
   const form=screen('party','Party','Prüfe Spielerplätze …',[home]),slot=premiumSlot;
   await osPlayers.refresh();
   if(!form.isConnected||!allowed()||slot!==premiumSlot)return;
   const seats=new Set(osPlayers.players().map(p=>p?.slot).filter(n=>Number.isInteger(n)&&n>=1&&n<=8));
   const count=seats.size;
   function suggest(size,index=0){
     const p=pageOf(partyGames(size),index,n=>suggest(size,n));
     const options=[home,['premium:share','Party-Stream'],['poll','Neu zählen',party],['size','Personen ändern',()=>pickSize('party',suggest)],
       ['rules','PC-Spiele einstellen',()=>configure()],['vote','Abstimmen',()=>ballot(size,partyGames(size),'party')],...p.actions];
     const hint=(count?count+' Controller zugeordnet. ':'Keine zugeordneten Controller erkannt. ')+
       (size>count?'Im Wechsel könnt ihr den Controller weitergeben. ':'Für gemeinsames Spielen am selben Bildschirm. ')+
       'Die Spielerplätze im System bleiben unverändert.';
     screen('party','Party · '+size+(size===1?' Person':' Personen')+p.suffix,hint,options,p.items.map((g,i)=>
       ['start'+i,g.title,rotate(g)&&size>1?'Abwechselnd · Controller weitergeben':(size===1?'Lokal spielen':'Bis '+capacity(g)+' lokal'),()=>play(g)]));
   }
   suggest(Math.max(1,count));
 }
 function pickSize(op,fn){
   const parent=op==='roulette'?'home':'party';
   screen(op,'Wie viele spielen mit?',intros[op],[back(parent)],
     Array.from({length:8},(_,i)=>['n'+(i+1),(i+1)+' '+(i?'Personen':'Person'),op==='roulette'?'Je eine Stimme':'Vorschläge anzeigen',()=>fn(i+1)]),parent);
 }
 function ballot(size,pool,parent='roulette'){
   const candidates=pool.slice();
   if(!candidates.length)return show('Keine spielbaren Titel gefunden.');
   for(let i=candidates.length-1;i>0;i--){
     const n=Math.floor(Math.random()*(i+1));
     [candidates[i],candidates[n]]=[candidates[n],candidates[i]];
   }
   const picks=candidates.slice(0,3),votes=picks.map(()=>0);
   let turn=1,finished=false;
   const reroll=()=>ballot(size,pool,parent);
   function round(){
     if(turn>size)return result();
     const options=[back(parent,'Abbrechen')];
     if(turn===1)options.push(['shuffle','Neu auslosen',reroll]);
     screen('roulette','Abstimmung · '+turn+' / '+size,
       'Person '+turn+' wählt das nächste Spiel. Reicht den Controller nach jeder Stimme weiter.',options,
       picks.map((g,i)=>['vote'+i,g.title,'Meine Stimme',()=>{
         votes[i]++;turn++;
         if(turn>size)return result();
         screen('roulette','Stimme zählt','Bitte den Controller an Person '+turn+' weitergeben.',[back(parent,'Abbrechen'),['continue','Weiter',round]],[],parent);
       }]),parent);
   }
   function result(){
     if(finished)return;
     finished=true;
     const best=Math.max(...votes),ties=picks.filter((g,i)=>votes[i]===best);
     const winner=ties[Math.floor(Math.random()*ties.length)];
     screen('roulette',winner.title,(ties.length>1?'Gleichstand. Das Los hat entschieden. ':'')+'Du entscheidest, ob ihr jetzt startet.',
       [back(parent),['play','Spiel starten',()=>play(winner)],['shuffle','Neue Runde',reroll]],[],parent,
       '<div class="zp-ballot">'+picks.map((g,i)=>'<div><strong>'+esc(g.title)+'</strong><span>'+votes[i]+' / '+size+'</span><meter min="0" max="'+size+'" value="'+votes[i]+'"></meter></div>').join('')+'</div>');
   }
   round();
 }
 function roulette(){pickSize('roulette',n=>ballot(n,library()))}
 const notes=()=>{
   const data=read(key('memos'),[]);
   return new Map((Array.isArray(data)?data:[]).filter(a=>Array.isArray(a)&&typeof a[0]==='string'&&
     typeof a[1]==='string'&&a[1].length<=80).slice(0,30));
 };
 function comeback(index=0){
   const games=library(),find=id=>games.find(g=>g.id===id||g.a.id===id);
   const list=[...new Set([...recent,...notes().keys()].map(find).filter(Boolean))];
   const p=pageOf(list,index,comeback);
   screen('comeback','Comeback'+p.suffix,p.items.length?'Wähle eine frühere Runde. Notizen bleiben auf diesem Gerät.':
     'Spiele zuerst ein lokales Spiel. Dann kannst du hier dein nächstes Ziel hinterlegen.',
     [home,...p.actions],p.items.map((g,i)=>['pick'+i,g.title,notes().get(g.id)||last(g),()=>detail(g)]));
 }
 function last(g){
   const times=read('playedAt',{}),t=times?.[g.a.id]||times?.[g.id];
   return Number.isSafeInteger(t)&&t>0&&t<8640000000000000?'Zuletzt am '+new Date(t).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short'}):'Zuletzt gespielt';
 }
 function detail(g){
   const note=notes().get(g.id);
   const buttons=[back('comeback'),['edit',note?'Notiz ändern':'Ziel notieren',()=>edit(g,note||'')],['play','Spiel starten',()=>play(g)]];
   if(note)buttons.push(['delete','Notiz löschen',()=>screen('comeback','Notiz löschen?',note,
     [['cancel','Abbrechen',()=>detail(g)],['erase','Löschen',()=>save(g,'')]],[],'comeback')]);
   if(premiumSaves.supports(g.a))buttons.push(back('quick','Quick Resume'));
   screen('comeback',g.title,last(g),buttons,[],'comeback',
     '<div class="zp-note"><strong>'+esc(note||'Was steht als Nächstes an?')+'</strong><p>'+
     esc(g.a.description||g.a.note||'Öffne im Spiel die Steuerung und lade dort deinen Spielstand.')+'</p></div>');
 }
 function save(g,text){
   const memo=notes();
   memo.delete(g.id);
   if(text)memo.set(g.id,text);
   if(memo.size>30)return show('Bitte lösche zuerst eine der 30 Notizen.');
   write(key('memos'),[...memo]);
   if(notes().get(g.id)!==(text||undefined))return show('Notiz konnte nicht gespeichert werden.');
   detail(g);
 }
 function edit(g,value){
   const letters='QWERTZUIOPASDFGHJKLÖYXCVBNMÜÄß1234567890.,?!-';
   const keys='<div class="zp-name"></div><div class="zp-keys">'+[...letters].map((c,i)=>btn('premium:comeback:char'+i,c,'plain')).join('')+'</div>';
   const render=()=>form.querySelector('.zp-name').textContent=value+'▏';
   const add=c=>{if(value.length<80)value+=c;render()};
   const form=screen('comeback','Nächstes Ziel','Bis zu 80 Zeichen pro Spiel. Bitte keine Passwörter eintragen.',
     [['cancel','Abbrechen',()=>detail(g)],['space','Leertaste',()=>add(' ')],['del','Löschen',()=>{value=value.slice(0,-1);render()}],
      ['save','Speichern',()=>value.trim()?save(g,value.trim()):show('Bitte ein Ziel eingeben.')]],[],'comeback',keys);
   const controls=activeForm.get(form).callbacks;
   [...letters].forEach((c,i)=>controls.set('char'+i,()=>add(value&&!/[.?!] $/.test(value)?c.toLowerCase():c)));
   render();
 }
 function action(cmd){
   const [op,code]=cmd.split(':');
   if(!allowed())return premium.panel(names[op]+' · Vorschau',intros[op],[home]);
   if(!code)return ({party,roulette,comeback})[op]();
   const target=activeForm.get(modal.firstChild);
   if(!modal.hidden&&target?.slot===premiumSlot&&op===target.op)return target.callbacks.get(code)?.();
 }
 return {action};
})();
