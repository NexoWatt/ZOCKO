// Hands off to the installed Steam client. No invitations, account credentials
// or game streams are sent to GALAXIO. The local library proves installation
// only; Steam decides whether a particular title can use Remote Play Together.
const premiumPCParty=(()=>{
 const back=['premium:pcparty','Zurück'],parent=['premium:share','Zurück'];
 const option=(op,label)=>['premium:pcparty:'+op,label];
 const installed=()=>hub.native(get('app_steam'));
 const setup=()=>[hub.profile().arch==='x86_64'?'deck:status':'games:arm','Steam einrichten'];
 const valid=/^steam:[1-9][0-9]{0,9}$/;
 let state;
 function games(){
   const list=new Map();
   if(installed())for(const game of all()){
     const key=game.localId||game.id;
     if(valid.test(key)&&Number(key.slice(6))<4294967295)list.set(key,game);
   }
   return list;
 }
 function screen(title,summary,actions,body='',previous='pcparty'){
   const form=premium.panel(title,summary,actions,body,previous);
   state={form,slot:premiumSlot};
   return state;
 }
 function owns(s){
   return !!s&&s===state&&s.slot===premiumSlot&&!premiumFamily.locked()&&
     !modal.hidden&&s.form.isConnected&&s.form===modal.firstChild;
 }
 function menu(){
   const ready=installed(),active=premium.active();
   const actions=[parent];
   if(ready&&active)actions.push(option('list:0','Spiel auswählen'));
   actions.push(option('guest','Als Gast mitspielen'));
   if(!ready)actions.push(setup());
   screen('PC-Party · Steam Remote Play Together',ready?
     'Der Gastgeber startet ein passendes lokales Mehrspielerspiel. Steam überträgt das gemeinsame Spielbild und die Controller-Eingaben.':
     'Auf diesem Gerät wurde kein Steam-Client erkannt. Richte Steam ein und melde dich dort an.',
     actions,'<p><b>Gastgeber</b> · '+(active?games().size+' Steam-Spiele installiert.':'Die Spielauswahl im GALAXIO-Assistenten gehört zu Premium.')+
     ' Nur Titel mit „Remote Play Together“ sind geeignet.</p>'+
     '<p><b>Gast</b> · Ohne Premium und ohne eigene Spielkopie. Verbindet euch als Steam-Freunde. Einladungen und Streaming laufen direkt über Steam.</p>','share');
 }
 function guest(){
   screen('Als Gast mitspielen','Du brauchst auf diesem Gerät weder das Spiel noch GALAXIO Premium.',
     [back,installed()?option('client','Steam öffnen'):setup()],
     '<p><b>1</b> · Melde dich mit deinem eigenen Steam-Konto an. Öffne in Big Picture deine Freundesliste.</p>'+
     '<p><b>2</b> · Nimm die Einladung des Gastgebers zu Remote Play Together in Steam an.</p>'+
     '<p><b>3</b> · Tritt im lokalen Mehrspielermodus mit deinem Controller bei. Alle sehen dasselbe Spielbild.</p>');
 }
 function list(n,message=''){
   const entries=[...games()].sort((a,b)=>a[1].name.localeCompare(b[1].name,'de'));
   const total=Math.max(1,Math.ceil(entries.length/6)),page=Math.min(total-1,n);
   const rows=entries.slice(page*6,page*6+6);
   const buttons=rows.map(([id,g],i)=>btn('premium:pcparty:pick:'+i,esc(g.name)+' · '+id.slice(6),'plain')).join('');
   const actions=[back];
   if(page)actions.push(option('list:'+(page-1),'Vorige'));
   if(page+1<total)actions.push(option('list:'+(page+1),'Weitere'));
   actions.push(option('refresh','Neu suchen'),option('client','Steam öffnen'));
   const here=screen('Installierte Spiele · '+(page+1)+' / '+total,message||(buttons?
     'Prüfe auf der Steam-Shopseite das Merkmal „Remote Play Together“. Diese Liste enthält auch inkompatible Spiele.':
     'Keine lokalen Steam-Spiele gefunden. Installiere in Steam ein Spiel mit „Remote Play Together“ und suche erneut.'),
     actions,buttons?'<div class="zp-list">'+buttons+'</div>':'');
   here.rows=rows;here.page=page;
 }
 function host(s,i){
   const [id,game]=s.rows[i],previous='pcparty:list:'+s.page;
   const here=screen(game.name,'Nur mit „Remote Play Together“ und lokalem Mehrspielermodus. Steam entscheidet über Verfügbarkeit und Spielerzahl.',
     [['premium:'+previous,'Zurück'],option('play','Spiel starten')],
     '<p><b>1</b> · Öffne im Spiel das Steam-Overlay über die Guide-Taste deines Controllers in Big Picture.</p>'+
     '<p><b>2</b> · Wähle in der Freundesliste einen Gast und lade ihn über „Remote Play Together“ ein.</p>'+
     '<p><b>3</b> · Prüfe die Controller-Zuordnung in Steam und wähle den lokalen Mehrspielermodus im Spiel.</p>',previous);
   here.id=id;here.page=s.page;
 }
 async function refreshList(){
   const pending=screen('Installierte Spiele','Steam-Bibliothek wird lokal geprüft …',[back]);
   const ok=await window.zockoGames.syncSteam().catch(()=>false);
   if(!owns(pending))return;
   if(!premium.active()||!installed())return menu();
   return list(0,ok?'':'Suche fehlgeschlagen. Die letzte Liste bleibt sichtbar. Prüfe die Unterstützung in Steam.');
 }
 function action(key){
   if(premiumFamily.locked())return;
   if(key==='pcparty')return menu();
   const s=state;
   if(!owns(s))return;
   const visible=[...s.form.querySelectorAll('button')].some(b=>b.dataset.action==='premium:'+key);
   if(!visible&&s.form.dataset.zpBack!==key)return;
   if(key==='pcparty:guest')return guest();
   const client=key==='pcparty:client';
   if(!installed()||(!client&&!premium.active()))return menu();
   const [,op,value]=key.split(':');
   if(op==='list')return list(Number(value));
   if(op==='refresh')return refreshList();
   if(op==='pick')return host(s,Number(value));
   if(!client&&key!=='pcparty:play')return;
   if(!document.hasFocus()||document.hidden)return;
   if(osSessions.playing()||Retro.active||window.jetInput)return show('Beende zuerst dein laufendes Spiel.');
   state=null;
   if(client)return window.zockoGames.action('steam');
   const game=games().get(s.id);
   if(!game)return list(s.page,'Dieses Spiel ist nicht mehr installiert. Wähle einen anderen Titel.');
   return book.start({...game,localId:s.id});
 }
 return {action};
})();
