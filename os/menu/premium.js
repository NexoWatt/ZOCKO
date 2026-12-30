// OS-only storefront. The unprivileged launcher checks the signed test receipt.
// There is no renderer payment callback, licence flag in web storage or live checkout.
const premium=(()=>{
 const demo=[
   {name:'Polarlicht',pattern:'orbit',base:'#111435',glow:'#6851ce',accent:'#95f2ff'},
   {name:'Nachtfahrt',pattern:'grid',base:'#051d28',glow:'#008f93',accent:'#78ffcf'},
   {name:'Abendrot',pattern:'wave',base:'#27132d',glow:'#c44a6b',accent:'#ffcf91'}
 ];
 const backHome=['premium:home','Zurück'], dismiss=['dismiss','Schließen'];
 const price='19,99 €', labels=['Meine Spiele','Mit Freunden','Für die Familie'];
 let current={}, updating=false, requestId=0, viewItems=[], timer;
 const active=()=>current.active===true;
 const themes=()=>active()?current.pack.themes:demo;
 function loadLayout(){
  const config=read('premiumLayout',null);
  return {
   theme:Number.isInteger(config?.theme)?config.theme:-1, motion:config?.motion===true,
   bar:Number.isInteger(config?.bar)?config.bar:-1,
   lists:labels.map((_,i)=>[0,1,2].map(j=>{
     const id=config?.lists?.[i]?.[j];
     return typeof id==='string'?id:'';
   }))
  };
 }
 let layout=loadLayout(), lastCard;
 const focus=id=>choose([...modal.querySelectorAll('button')].find(b=>b.dataset.action===id));
 function panel(title,summary,actions,body='',parent='home'){
   clearTimeout(timer);
   dialog(title,summary,actions,body);
   const form=modal.firstChild;
   form.classList.add('zp');
   form.dataset.zpBack=parent;
   return form;
 }
 function back(){
   const target=modal.firstChild?.dataset.zpBack;
   if(modal.hidden||!target)return false;
   action(target);
   return true;
 }
 function move(key){
   if(modal.hidden){
     if(tab!==6||!selection)return false;
     // The first filters are closer to the top logo than to the Store header.
     if(key==='up'&&selection.closest('.store-tools .categories')){
       const entry=stage.querySelector('.zp-entry');
       if(entry){choose(entry);return true}
     }
     return false;
   }
   if(!modal.firstChild?.hasAttribute('data-zp-back'))return false;
   // Follow DOM order across wrapped rows. Up and down keep spatial navigation.
   if(key!=='left'&&key!=='right')return false;
   const list=buttons(), index=list.indexOf(selection);
   if(index<0)return false;
   choose(list[index+(key==='left'?-1:1)]||selection);
   return true;
 }
 function appearance(){
   const el=document.body,t=active()&&themes()[layout.theme];
   if(t){
     el.dataset.zpStyle=t.pattern;
     el.style.setProperty('--acid',t.accent);
     el.style.setProperty('--zp-base',t.base);
     el.style.setProperty('--zp-glow',t.glow);
   }else{
     delete el.dataset.zpStyle;
     for(const name of ['--acid','--zp-base','--zp-glow'])el.style.removeProperty(name);
   }
   el.classList.toggle('zp-motion',!!t&&layout.motion);
 }
 function save(){
   write('premiumLayout',layout);
   if(JSON.stringify(read('premiumLayout',null))!==JSON.stringify(layout))
     show('Nur für diese Sitzung aktiv. Prüfe den lokalen Speicher.');
   appearance();
 }
 function switchPlayer(slot){
   premiumStats.stop();
   premiumProfiles.load(slot);
   layout=loadLayout();
   appearance();
   if(active())premiumStats.start(slot);
   premiumQuick.refresh();
 }
 function accept(data){
   const was=active();
   current=data;
   if(was&&!active())premiumRewind.clear();
   if(was===active())return appearance();
   switchPlayer(active()?premiumFamily.slot():0);
   if(!pcOpen&&[0,1,6].includes(tab))render(true);
 }
 async function call(op){
   try{return await hostAPI('premium',{action:'premium-'+op})}
   catch{return {ok:false,error:'Lokaler Store-Dienst nicht erreichbar.'}}
 }
 function pauseMotion(){
   document.body.classList.toggle('zp-paused',!osFocused());
 }
 async function boot(){
   premiumFamily.boot();
   for(const event of ['focus','blur'])window.addEventListener(event,pauseMotion);
   document.addEventListener('visibilitychange',pauseMotion);
   pauseMotion();
   const n=++requestId;
   const data=await call('status');
   if(n===requestId&&data?.ok)accept(data);
 }
 function card(id,symbol,name,info,decoration){
   return btn('premium:'+id,'<span aria-hidden="true" class="zp-art '+decoration+'">'+symbol+'</span>'+
     '<strong>'+name+'</strong><span>'+info+'</span>','zp-card');
 }
 const glyph=path=>'<svg class="ico" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>';
 const trophy=glyph('M8 4h16v6q0 9-8 9t-8-9zM8 7H3v2q0 6 6 6m15-8h5v2q0 6-6 6m-7 4v6m-6 2h12M16 8v6m-2-4 2-2');
 const rewind=glyph('M4 13a12 12 0 1 1 1 9M3 6v8h8M16 9v8l5 3');
 const group=glyph('M11 5a5 5 0 1 1 0 10 5 5 0 1 1 0-10M2 26c0-11 18-11 18 0M21 6a4 4 0 1 1 0 8M22 18q7 1 7 8');
 const camera=glyph('M4 10h5l3-4h8l3 4h5v16H4zM16 12a5.5 5.5 0 1 1 0 11 5.5 5.5 0 1 1 0-11M24 13h1');
 const reverse=glyph('M15 7 3 16l12 9zM28 7 16 16l12 9z');
 const shield=glyph('M16 3 27 7v7c0 8-6 12-11 15C11 26 5 22 5 14V7zM11 15l4 4 7-8');
 const drive=glyph('M4 20 8 6h16l4 14v6H4zM4 20h24M22 23h2M16 3v12m-5-5 5 5 5-5');
 function jump(section){
   modal.querySelector('.zp-more')?.scrollIntoView({block:'start'});
   focus(section);
 }
 function landing(message=''){
   const owned=active();
   const title=current.developer?'Premium · Entwicklertest':owned?'Premium · Testlizenz':current.enabled?'Premium · Testmodus':'Premium · Vorschau';
   const hint=message||(owned?'Aktives Profil · '+premiumProfiles.name(premiumSlot)+'   /   Lokale Extras funktionieren offline.':
     'Alle bisherigen Funktionen bleiben kostenlos. Externe Spiele und Abos sind separat.');
   const intro='<div class="zp-price"><div><b>'+price+'</b> einmalig · kein Abo</div><small>'+
     (current.pending?'Testzahlung offen':current.enabled?'Testbetrieb · keine Abbuchung':'Verkauf noch nicht gestartet')+'</small></div>';
   const pulse=glyph('M3 17h6l4-10 5 18 4-11 2 3h5M4 28h24');
   const screen=glyph('M3 6h26v16H3zM16 22v5m-6 0h12M13 11l6 3-6 3z');
   const layers=glyph('M3 10 16 4l13 6-13 6zM3 16l13 6 13-6M3 22l13 6 13-6');
   const flag=glyph('M6 28V4m0 2c8-6 12 6 21 0v13c-9 6-13-6-21 0');
   const moon=glyph('M26 21A12 12 0 0 1 11 5a12 12 0 1 0 15 16Z');
   const network=glyph('M12 3h8v8h-8zM3 21h8v8H3zM21 21h8v8h-8zM16 11v5M7 21v-5h18v5');
   const pass=glyph('M3 6h26v20H3zM19 13h6m-6 5h4M8 14a3 3 0 1 0 6 0 3 3 0 1 0-6 0m-2 8q5-8 10 0');
   const dice=glyph('M6 4h20q2 0 2 2v20q0 2-2 2H6q-2 0-2-2V6q0-2 2-2M9 10h1m12 0h1m-8 6h2M9 22h1m12 0h1');
   const cards='<div class="zp-grid zp-featured zp-pc">'+
     card('graphics',ico('tune'),'Grafik Pro','Nativ · Ultrawide · bis 360 FPS¹','zp-grid-art')+
     card('monitor',pulse,'Performance Pro','Last und Temperatur vergleichen','zp-orbit')+
     card('remotepro',screen,'Remote Play Pro','PC wecken und Spiel starten','zp-wave')+
     card('padpro',ico('pad'),'Controller Pro','Tasten und Sticks je Retro-Spiel','zp-cup-art')+'</div>'+
     '<div class="zp-grid zp-small zp-featured">'+
     card('quick',rewind,'Quick Resume','Weiterspielen','zp-wave')+
     card('multi',layers,'Multi-Save','Pro Spieler','zp-grid-art')+
     card('awards',trophy,'Erfolge','Level und Ziele','zp-cup-art')+
     card('profiles',group,'Spielerprofile','4 Startseiten','zp-orbit')+
     card('rewind',reverse,'Rewind','5 oder 10 s zurück','zp-orbit')+
     card('family',shield,'Family','Zeit und Freigaben','zp-grid-art')+
     card('capture',camera,'Capture','Bilder und Clips','zp-wave')+
     card('vault',drive,'Backup','5 Versionen','zp-cup-art')+'</div>'+
     '<div class="zp-grid zp-small zp-five">'+
     card('saves',layers,'Spielstände','5 Plätze','zp-grid-art')+
     card('cup',trophy,'Sofa-Turnier','2 bis 8 Spieler','zp-cup-art')+
     card('style',ico('proton'),'Designs','3 Farbwelten','zp-orbit')+
     card('bars',ico('pad'),'Schnellstart','3 Leisten','zp-grid-art')+
     card('diary',ico('tune'),'Tagebuch','14 Tage','zp-wave')+'</div>'+
     '<div class="zp-more"><strong>Spielen &amp; verbinden</strong><span>12 Extras</span></div>'+
     '<div class="zp-grid zp-featured zp-small">'+
     card('smart',layers,'Smart Play','Startweg wählen','zp-grid-art')+
     card('doctor',pulse,'Game Doctor','Ruckler prüfen','zp-wave')+
     card('anywhere',screen,'Play Anywhere','PC übernehmen','zp-orbit')+
     card('night',moon,'Nachtmodus','Leiser spielen','zp-grid-art')+
     card('pass',pass,'Player Pass','Profil mitnehmen','zp-orbit')+
     card('lan',network,'LAN-Party','Im Heimnetz','zp-grid-art')+
     card('party',group,'Party','Passende Spiele','zp-cup-art')+
     card('roulette',dice,'Game Roulette','Abstimmen','zp-wave')+
     card('challenge',flag,'Challenge Creator','Freunde fordern','zp-cup-art')+
     card('ghost',reverse,'Ghost','Geisterrennen','zp-wave')+
     card('timeline',rewind,'Time Machine','Zeitpunkte laden','zp-grid-art')+
     card('comeback',drive,'Comeback','Wo war ich?','zp-orbit')+'</div>'+
     '<small class="zp-foot">¹ Zielwert für unterstützte lokale Spiele. Monitor und Hardware bestimmen die erreichbare Bildrate.</small>';
   const options=[];
   if(current.developer)options.push(['premium:stop-test','Entwicklertest beenden']);
   else if(owned)options.push(['premium:backup','Testlizenz sichern']);
   else if(current.enabled)options.push([current.pending?'premium:resume':'premium:info',current.pending?'Test fortsetzen':'Testkauf mit PayPal oder Karte']);
   if(current.enabled&&!owned&&!current.pending)options.push(['premium:import','Wiederherstellen']);
   if(!current.enabled&&!owned)options.push(['premium:info','So funktioniert der Kauf'],['premium:developer','Entwicklercode']);
   if(!current.enabled&&!owned)options.push(['premium:usb-test','USB-Testpass aktivieren']);
   if(!owned&&premiumStats.hasData())options.push(['pstats:delete','Spieltagebuch löschen']);
   options.push(dismiss);
   panel('ZOCKO '+title,hint,options,intro+btn('premium:more','Spielen &amp; verbinden · 12 weitere Extras ↓','zp-skip')+btn('premium:share','Party-Stream · Gäste kostenlos','zp-skip')+btn('premium:install','Eigene Spiele installieren','zp-skip')+cards,'').classList.add('zp-landing');
   if(lastCard&&!message)jump(lastCard);
 }
 function info(){
   const explanation=current.enabled?
     'Zum Test öffnest du Stripe Checkout per QR-Code am Handy. Verwende nur Testdaten. Du kannst PayPal oder Karte auswählen. Es wird kein Geld abgebucht.':
     'Vorgesehen ist ein QR-Code für Stripe Checkout am Handy. Nach bestätigter Einmalzahlung per PayPal oder Karte schaltet ZOCKO die Extras frei. Der Verkauf ist noch geschlossen.';
   panel('Einmalig '+price+' · kein Abo',explanation,
     current.enabled?[backHome,['premium:checkout','Test-QR-Code anzeigen']]:[backHome],
     '<p>Die Vorschau ist kostenlos. Deine vorhandenen Spiele und Einstellungen bleiben erhalten.</p>');
 }
 function qr(){
   if(!current.qr)return landing('QR-Code nicht verfügbar. Öffne den Store erneut.');
   const root=panel('Stripe Checkout · Testmodus','Scanne den Code mit deinem Smartphone. Wähle im Test PayPal oder Karte. Es wird kein Geld abgebucht.',
     [backHome,['premium:refresh','Status prüfen'],['premium:ask-cancel','Test verwerfen']],
     '<div class="zp-check"><img alt="QR-Code für den Stripe-Test" src="data:image/png;base64,'+esc(current.qr)+'">'+
     '<div><strong>'+price+' · einmalig</strong><p role="status">Warte auf Testzahlung …</p></div></div>');
   // Poll only while viewing this exact dialog. A later visit can resume the same session.
   const check=async()=>{
     if(!root.isConnected)return;
     if(!updating&&osFocused()){
       const n=++requestId;
       const data=await call('claim');
       if(n!==requestId||!root.isConnected)return;
       if(data?.ok&&!data.pending){
         accept(data);
         return landing(active()?'Testzahlung bestätigt. Deine Extras sind jetzt aktiv.':'Test abgelaufen. Bitte erneut starten.');
       }
       root.querySelector('[role=status]').textContent=data?.ok?'Warte auf Testzahlung …':'Prüfung pausiert. Neuer Versuch folgt.';
     }
     if(root.isConnected)timer=setTimeout(check,5000);
   };
   timer=setTimeout(check,5000);
 }
 async function request(op){
   if(updating)return show('Der Store prüft noch die letzte Anfrage. Bitte kurz warten.');
   updating=true;
   const n=++requestId;
   const root=panel('ZOCKO Store',op==='checkout'?'Testzahlung wird vorbereitet …':'Lokalen Status prüfen …',[dismiss],'','');
   const data=await call(op);
   updating=false;
   if(n!==requestId)return;
   if(data?.ok)accept(data);
   if(!root.isConnected)return;
   if(!data?.ok)return panel('Store nicht verfügbar',data?.error||'Vorgang fehlgeschlagen.',[['premium:home','Zur Übersicht'],dismiss]);
   if(op==='usb-test')return landing('Premium-Entwicklertest bis zum Neustart aktiv. Öffne dein Spiel unter USB-Spielespeicher.');
   if(op==='export')return landing('Testlizenz als ZOCKO-Premium.json im Downloadordner gesichert. Bewahre die Datei privat auf.');
   if(op==='restore')return landing('Die Testlizenz wurde wiederhergestellt.');
   if(op==='cancel')return landing('Die lokale Testsitzung wurde verworfen.');
   if(data.expired)return landing('Test abgelaufen. Du kannst erneut starten.');
   if(data.pending&&op!=='status')return qr();
   landing();
 }
 function style(i=layout.theme>=0&&layout.theme<3?layout.theme:0){
   const t=themes()[i];
   const art='<div class="zp-sample zp-'+(t.pattern==='grid'?'grid-art':t.pattern)+'" style="--zp-glow:'+t.glow+
     ';--zp-base:'+t.base+';--zp-accent:'+t.accent+'"><span>'+esc(t.name)+'</span>'+ico('pad')+'</div>';
   const controls=themes().map((a,n)=>['premium:theme:'+n, a.name+(active()&&layout.theme===n?' ✓':'')]);
   if(active())controls.push(['premium:use:'+i,'Anwenden'],['premium:motion:'+i,'Bewegung '+(layout.motion?'aus':'an')+'schalten'],['premium:reset','Originaldesign']);
   panel('Designs',active()?'Wähle ein Design für die Startseite.':'Kostenlose Vorschau · deine Startseite bleibt unverändert.',[...controls,backHome],art);
   focus('premium:theme:'+i);
 }
 function shortcuts(quick){
   if(!active()||!labels[layout.bar])return '';
   const known=layout.lists[layout.bar].map(get).filter(Boolean);
   if(!known.length)return '';
   return known.map(a=>quick({...a,hi:a.hi||'#476984'})).join('');
 }
 function heading(){
   if(!active()||!labels[layout.bar]||!layout.lists[layout.bar].some(get))return '';
   return '<h2>'+labels[layout.bar]+'</h2>'+btn('premium:bars','Ändern '+ico('tune'),'link');
 }
 function bars(i=labels[layout.bar]?layout.bar:0){
   const owned=active();
   const row=labels.map((name,n)=>['premium:bar:'+n,name+(owned&&layout.bar===n?' ✓':'')]);
   const samples=[['demo:wolkensaat','demo:kurvenwind','demo:bogenbucht'],['xbox','moonlight','luna'],['jet','demo:wolkensaat','demo:kurvenwind']];
   const items=owned?layout.lists[i]:samples[i];
   const slots=items.map((id,j)=>{
     const content='<b>'+(j+1)+'</b><strong>'+esc(get(id)?.name||(id?'Nicht verfügbar':'Platz belegen'))+'</strong>';
     return owned?btn('premium:pick:'+i+':'+j+':0',content,'zp-slot'):'<span class="zp-slot">'+content+'</span>';
   }).join('');
   if(owned){
     if(items.some(get))row.push(['premium:apply:'+i,'Auf Startseite anzeigen']);
     row.push(['premium:default','Automatische Auswahl']);
   }
   panel(labels[i],owned?'Wähle einen Platz zum Bearbeiten. Deine bisherigen Favoriten bleiben erhalten.':
      'Beispiel · schalte zwischen den drei Leisten um. Deine Startseite bleibt unverändert.',
      [...row,backHome],'<div class="zp-grid">'+slots+'</div>');
   focus('premium:bar:'+i);
 }
 function pick(i,j,page){
   const prioritized=new Set([...fav,...recent,'xbox','luna','moonlight','chiaki','app_steam']);
   const items=all().filter(a=>a.system||a.localId||a.isGame||['Cloud','Remote','Offline','Stream'].includes(a.kind)||a.id==='app_steam');
   const unique=new Map(items.map(a=>[a.id,a]));
   const list=[...new Set([...prioritized,...unique.keys()])].map(id=>unique.get(id)).filter(Boolean);
   const pages=Math.max(1,Math.ceil(list.length/8));
   page=Math.min(page,pages-1);
   viewItems=list.slice(page*8,page*8+8);
   const prefix='premium:pick:'+i+':'+j+':';
   const options=[];
   if(page)options.push([prefix+(page-1),'Vorige']);
   if(page+1<pages)options.push([prefix+(page+1),'Weitere']);
   options.push(['premium:clear:'+i+':'+j,'Platz leeren'],['premium:bar:'+i,'Zurück']);
   panel(labels[i]+' · Platz '+(j+1),'Favoriten zuerst · Seite '+(page+1)+' von '+pages,options,
     '<div class="zp-list">'+viewItems.map((a,n)=>btn('premium:set:'+i+':'+j+':'+n,esc(a.name),'plain')).join('')+'</div>','bar:'+i);
 }
 function stats(key){
   if(!active()&&!['delete','confirm-delete'].includes(key))return;
   premiumStats.action(key);
   if(modal.firstChild)modal.firstChild.dataset.zpBack='home';
 }
 let enterToken;
 function developer(){
   const form=panel('Entwicklercode','Nur für die lokale Vorschau. Die Freischaltung endet mit dem Neustart des Launchers. Keine Zahlung.',
     [['premium:dev:accept','Test starten'],['premium:dev:undo','Löschen'],backHome],
     '<div class="zp-name" aria-live="polite">0 / 24</div><div class="zp-keys">'+[...'1234567890'].map(n=>btn('premium:dev:'+n,n,'plain')).join('')+'</div>');
   let digits='';
   enterToken=async k=>{
     if(!form.isConnected||modal.hidden||active()||current.enabled)return;
     if(/^[0-9]$/.test(k)&&digits.length<24)digits+=k;
     if(k==='undo')digits=digits.slice(0,-1);
     if(k==='accept'){
       if(digits.length!==24)return show('Bitte alle 24 Ziffern eingeben.');
       enterToken=null;
       const req=hostAPI('premium',{action:'premium-developer',code:digits});
       digits='';
       const reply=await req.catch(()=>null);
       if(reply?.ok)accept(reply);
       if(form.isConnected)landing(reply?.ok?'Lokaler Entwicklertest aktiv. Er endet beim Neustart.':reply?.error||'Prüfung fehlgeschlagen.');
       return;
     }
     form.querySelector('.zp-name').textContent=digits.length+' / 24 · '+Array.from({length:6},(_,i)=>'•'.repeat(digits.slice(i*4,i*4+4).length).padEnd(4,'–')).join(' ');
   };
 }
 function action(key){
   const [op,a,b,c]=key.split(':'),i=Number(a),j=Number(b),n=Number(c);
   const valid=x=>Number.isInteger(x)&&x>=0&&x<3;
   if(key==='home'){
     if(modal.hidden)lastCard=null;
     return request('status');
   }
   if(op==='dev')return enterToken?.(a);
   enterToken=null;
   if(key==='developer'&&!current.enabled&&!active())return developer();
   if(key==='usb-test'&&!current.enabled&&!active())return request('usb-test');
   if(key==='stop-test'&&current.developer)return request('stop-test');
   if(key==='more')return jump('premium:smart');
   const extra=modal.querySelector('.zp-landing .zp-more + .zp-grid');
   if(extra)lastCard=[...extra.querySelectorAll('button')].find(x=>x.dataset.action==='premium:'+key)?.dataset.action;
   if(key==='install'){
     const pc=hub.profile().arch==='x86_64';
     const actions=[backHome,['localstore:free','Kostenlose Spiele'],['localstore:premium','Premium-Spiele'],
       [pc?'deck:status':'games:arm','Steam einrichten'],['games:linux','Linux-Spiele']];
     if(hub.native(get('app_steam')))actions.push(['games:steam','Steam starten']);
     if(pc)actions.push(['games:windows','Portable EXE mit Wine']);
     return panel('Eigene Spiele installieren','Die Installation ist auch ohne Premium möglich. Melde dich im offiziellen Steam-Client an und installiere dein Spiel dort aus deiner Bibliothek.',
       actions,'<p>In ZOCKO findest du installierte Steam-Spiele unter Bibliothek → Steam. Prüfe bei Windows-Spielen die Proton-Kompatibilität. Geräteanforderungen, Kopierschutz und Anti-Cheat können den Start verhindern.</p><p>'+
       (pc?'Für Wine ein portables, entpacktes Spiel in einem eigenen Ordner unter ZOCKO/Windows ablegen. Ein beliebiges Setup wird nicht automatisch installiert.':'Auf ARM-Geräten sind viele PC-Spiele ungeeignet. Alternativ einen gekoppelten Gaming-PC per Moonlight nutzen.')+
       '</p><p>Für eine LAN-Party braucht jedes Gerät die passende Installation. Eine Cloud-Verknüpfung enthält keine lokale Kopie.</p>');
   }
   if(['smart','anywhere','night','doctor'].includes(op))return premiumSmart.action(key);
   if(['ghost','challenge'].includes(op))return premiumRace.action(key);
   if(op==='pass')return premiumPass.action(key);
   if(op==='pcparty')return premiumPCParty.action(key);
   if(op==='share')return premiumShare.action(key);
   if(op==='lan')return premiumLan.action(key);
   if(op==='timeline')return premiumTimeline.action(key);
   if(['party','roulette','comeback'].includes(op))return premiumFriends.action(key);
   if(op==='quick')return premiumQuick.action(key);
   if(op==='multi')return premiumMulti.action(key);
   if(op==='awards')return premiumAwards.action(key);
   if(op==='monitor')return premiumMonitor.action(key);
   if(op==='remotepro')return premiumRemotePro.action(key);
   if(op==='padpro')return premiumPadPro.action(key);
   if(op==='rewind')return premiumRewind.action(key);
   if(op==='capture')return premiumCapture.action(key.slice(8)||'open');
   if(op==='family')return premiumFamily.action(key);
   if(op==='vault')return premiumBackup.action(key);
   if(op==='graphics')return premiumGraphics.action(key);
   if(op==='profiles')return premiumProfiles.action(key);
   if(op==='cup')return premiumCup.action(key.slice(4)||'open');
   if(op==='saves')return premiumSaves.action(key);
   if(key==='info')return info();
   if(key==='style')return style();
   if(key==='bars')return bars();
   if(key==='diary'){
     if(active())return stats('open');
     premiumStats.preview();
     if(modal.firstChild)modal.firstChild.dataset.zpBack='home';
     return;
   }
   if(op==='theme'&&valid(i))return style(i);
   if(op==='bar'&&valid(i))return bars(i);
   if(!current.enabled)return;
   if(!active()){
     if(current.pending){
       if(key==='resume'||key==='refresh')return request('claim');
       if(key==='ask-cancel')return panel('Lokalen Test verwerfen?','Das entfernt die Zuordnung auf dieser Konsole. Die Stripe-Seite kann bis zum Ablauf weiter bestehen.',[['premium:resume','Behalten'],['premium:cancel','Lokal verwerfen']]);
       if(key==='cancel')return request('cancel');
     }else{
       if(key==='checkout')return request('checkout');
       if(key==='import')return panel('Testlizenz wiederherstellen','Lege deine gesicherte ZOCKO-Premium.json unter ~/ZOCKO/Downloads ab. Die Signatur wird vor der Aktivierung geprüft.',[backHome,['premium:restore','Datei prüfen']]);
       if(key==='restore')return request('restore');
     }
     return;
   }
   if(key==='backup')return panel('Lokale Sicherung','Die Datei ZOCKO-Premium.json erlaubt die Wiederherstellung nach einer Neuinstallation. Kopiere sie anschließend aus dem Downloadordner auf einen privaten Datenträger.',[backHome,['premium:export','Datei erstellen']]);
   if(key==='export')return request('export');
   if(key==='default'||key==='reset'||(valid(i)&&(op==='apply'||op==='use'))){
     if(key==='default'||op==='apply')layout.bar=key==='default'?-1:i;
     else layout.theme=key==='reset'?-1:i;
     save();close();changePage(0);return;
   }
   if(!valid(i))return;
   if(op==='motion'){layout.motion=!layout.motion;save();style(i);return focus('premium:motion:'+i)}
   if(!valid(j))return;
   if(op==='pick'&&Number.isInteger(n)&&n>=0)return pick(i,j,n);
   if(op==='clear'||op==='set'&&viewItems[n]){
     const id=op==='clear'?'':viewItems[n].id;
     layout.lists[i]=layout.lists[i].map((v,k)=>k===j?id:v===id?'':v);
     save();
     bars(i);
     focus('premium:pick:'+i+':'+j+':0');
   }
 }
 return {action,boot,back,move,stats,heading,shortcuts,active,panel,focus,switchPlayer};
})();
