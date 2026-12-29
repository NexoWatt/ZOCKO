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
 const config=read('premiumLayout',null);
 const layout={
   theme:Number.isInteger(config?.theme)?config.theme:-1, motion:config?.motion===true,
   bar:Number.isInteger(config?.bar)?config.bar:-1,
   lists:labels.map((_,i)=>[0,1,2].map(j=>{
     const id=config?.lists?.[i]?.[j];
     return typeof id==='string'?id:'';
   }))
 };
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
 function accept(data){
   const was=active();
   current=data;
   appearance();
   if(active()&&!was)premiumStats.start();
   if(!active()&&was)premiumStats.stop();
   if(was!==active()&&tab===0&&modal.hidden)render(true);
 }
 async function call(op){
   try{return await hostAPI('premium',{action:'premium-'+op})}
   catch{return {ok:false,error:'Lokaler Store-Dienst nicht erreichbar.'}}
 }
 function pauseMotion(){
   document.body.classList.toggle('zp-paused',!osFocused());
 }
 async function boot(){
   for(const event of ['focus','blur'])window.addEventListener(event,pauseMotion);
   document.addEventListener('visibilitychange',pauseMotion);
   pauseMotion();
   const n=++requestId;
   const data=await call('status');
   if(n===requestId&&data?.ok)accept(data);
 }
 function card(id,icon,name,info,decoration){
   return btn('premium:'+id,'<span aria-hidden="true" class="zp-art '+decoration+'">'+ico(icon)+'</span>'+
     '<strong>'+name+'</strong><span>'+info+'</span>','zp-card');
 }
 function landing(message=''){
   const owned=active();
   const title=owned?'Premium · Testlizenz':current.enabled?'Premium · Testmodus':'Premium · Vorschau';
   const hint=message||(owned?'Deine Extras sind auf diesem Gerät auch offline verfügbar.':
     'Remote Play, Cloud-Zugang, Controller und Updates bleiben kostenlos. Abos der Anbieter sind separat.');
   const intro='<div class="zp-price"><div><b>'+price+'</b> einmalig · kein Abo</div><small>'+
     (current.pending?'Testzahlung offen':current.enabled?'Testbetrieb · keine Abbuchung':'Verkauf noch nicht gestartet')+'</small></div>';
   const cards='<div class="zp-grid">'+
     card('style','proton','Designs','Drei Farbenwelten mit optionaler Bewegung.','zp-orbit')+
     card('bars','pad','Schnellstart','Drei eigene Leisten mit je drei Plätzen.','zp-grid-art')+
     card('diary','tune','Spieltagebuch','Spielzeiten und Top-Spiele lokal ansehen.','zp-wave')+'</div>';
   const options=[];
   if(owned)options.push(['premium:backup','Testlizenz sichern']);
   else if(current.enabled)options.push([current.pending?'premium:resume':'premium:info',current.pending?'Test fortsetzen':'Testkauf mit PayPal oder Karte']);
   if(current.enabled&&!owned&&!current.pending)options.push(['premium:import','Wiederherstellen']);
   if(!current.enabled)options.push(['premium:info','So funktioniert der Kauf']);
   if(!owned&&premiumStats.hasData())options.push(['pstats:delete','Spieltagebuch löschen']);
   options.push(dismiss);
   panel('ZOCKO '+title,hint,options,intro+cards,'').classList.add('zp-landing');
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
 function action(key){
   const [op,a,b,c]=key.split(':'),i=Number(a),j=Number(b),n=Number(c);
   const valid=x=>Number.isInteger(x)&&x>=0&&x<3;
   if(key==='home')return request('status');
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
 return {action,boot,back,move,stats,heading,shortcuts};
})();
