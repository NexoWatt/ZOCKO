/* ZOCKO — device-local launcher. No external content or passwords in our view. */
(()=>{
'use strict';
const $=q=>document.querySelector(q);
const stage=$('#stage'), modal=$('#popup'), android=window.Pad, art=$('#art').innerHTML;
const esc=s=>String(s).replace(/[&"'<>]/g,c=>({'&':'&amp;','"':'&quot;',"'":'&#39;','<':'&lt;','>':'&gt;'}[c]));
const symbols={
  wifi:'<path d="M2 8q10-8 20 0M5 12q7-6 14 0M8.5 15.5q3.5-3 7 0"/><circle cx="12" cy="19" r="1"/>',
  offline:'<path d="M2 8q3-2 4-2m4-1q6-1 12 3M5 12q3-2 5-2m6 0 3 2M8 16q3-3 7-1M2 2l20 20"/><circle cx="12" cy="19" r="1"/>',
  cell:'<rect x="1" y="6" width="19" height="12" rx="3"/><path d="M23 10v4"/>',
  pad:'<path d="M7 5h10q4 0 5 9c1.3 7-2 7-6 2H8c-4 5-7.3 5-6-2Q3 5 7 5Z"/><path d="M6 11h4m-2-2v4m7-2h.1m2.8-2h.1"/>',
  play:'<path d="M5 3V21L21 12Z" fill="currentColor"/>',star:'<path d="M12 2l3 6.4 7 1-5 5 .9 7L12 18l-6 3.4 1-7-5-5 7-1Z"/>',
  heart:'<path d="M12 21 3.5 12C-2 5 7 0 12 6 17 0 26 5 20.5 12Z"/>',
  arrow:'<path d="M4 12h16m-7-7 7 7-7 7"/>',exit:'<path d="M10 3H4v18h6m-2-9h13l-5-5m5 5-5 5"/>',
  tune:'<path d="M3 7h3m5 0h10M3 17h10m5 0h3"/><circle cx="8.5" cy="7" r="2.5"/><circle cx="15.5" cy="17" r="2.5"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.3"/>',
  home:'<path d="M2 10 12 2l10 8v11h-7v-7H9v7H2Z"/>',
  refresh:'<path d="M3 12a9 9 0 1 1 2.8 6.5M3 4v8h8"/>',
  gear:'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.6 4.6l1.5 1.5m11.8 11.8 1.5 1.5m0-14.8-1.5 1.5M6.1 17.9l-1.5 1.5"/>',
  luna:'<path stroke="none" fill="currentColor" d="M4 15C.2 7 8.5-.6 16 3.3 9 4.5 9.5 11 15 11c5.8 0 7 5.3 2.1 8.6C11 24 6 19.7 4 15Z"/><path d="M16 15Q11 19 6.7 10" stroke="#7456de" stroke-width="1.15"/>',
  geforcenow:'<path d="M2 12q10-13 20 0-10 13-20 0Zm4.7.2q5-7.2 10.2-.5L12 16l-2.2-4" stroke-width="2.25"/>',
  xbox:'<path stroke="none" fill="currentColor" fill-rule="evenodd" d="M12 1a11 11 0 1 0 .01 0M4.3 4.2Q6.6 3 12 6q5-3.1 7.7-1.8-3.2 2.1-5.3 4.6Q21 17 20 19 17 15 12 11.4 7 15 4 19 3 17 9.6 8.8 7.5 6.4 4.3 4.2"/>',
  steam:'<circle cx="16" cy="8" r="5.6"/><circle cx="16" cy="8" r="2.3"/><circle cx="7" cy="16.7" r="4"/><path d="M1 14.5l6.3 2.3m0-4 3.6-5m0 9 5-3.1" stroke-width="3"/>',
  moonlight:'<circle cx="12" cy="12" r="10"/><path d="M12 3a9 9 0 0 0 0 18q-8-9 0-18m2 3q7 6 0 12 3-6 0-12Z" fill="currentColor"/>',
  boosteroid:'<path d="M4 19a5 5 0 0 1 1-9 7 7 0 0 1 14-1 5 5 0 0 1 1 10M13 8l-4 7h6l-4 7"/>',
  shadow:'<path d="M2 6 20 2 17 7 9 10 19 13 16 19 3 22 5 17 12 15 2 12Z"/>',xboxremote:'<rect x="2" y="3" width="20" height="14" rx="3"/><path d="M7 21h10m-5-4v4M9 10h6m-3-3v6"/>',
  jet:'<path d="M21 3l-5 18-4-7-9-3Z"/><path d="M21 3l-9 11M4 20l3-3"/>'
};
function ico(name,filled=false){return '<svg aria-hidden="true" class="ico" viewBox="0 0 24 24" fill="'+(filled?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+(symbols[name]||symbols.pad)+'</svg>'}
const base=[
 ['jet','Jetstrom','Offline','#653369','#fc7537',''],
 ['luna','Amazon Luna','Cloud','#452c96','#9272fb','https://luna.amazon.de/'],
 ['geforcenow','GeForce NOW','Cloud','#121913','#396323','https://play.geforcenow.com/'],
 ['xbox','Xbox Cloud','Cloud','#074633','#11975a','https://www.xbox.com/de-DE/play'],
 ['steam','Steam Link','Heimnetz','#142953','#217ac6',''],
 ['moonlight','Moonlight','Heimnetz','#0b415f','#2bafca',''],
 ['retroarch','RetroArch','Lokal','#3a2b67','#b07cde',''],
 ['boosteroid','Boosteroid','Cloud','#312265','#804cde','https://cloud.boosteroid.com/'],
 ['shadow','Shadow PC','Cloud','#203046','#6c7092','https://pc.shadow.tech/'],
 ['xboxremote','Xbox Remote Play','Konsole','#24552d','#77a745','https://play.xbox.com/remoteplay']
].map(([id,name,kind,bg,hi,url])=>({id,name,kind,bg,hi,url}));
const tabs=['Start','Bibliothek','Cloud','System'],filters=['Alle','Favoriten','Lokal','Zuletzt'];
const read=(key,d)=>{try{return JSON.parse(localStorage.getItem('zocko.'+key))??d}catch{return d}};
const write=(key,v)=>{try{localStorage.setItem('zocko.'+key,JSON.stringify(v))}catch{}};
let fav=read('favorites',[]), recent=read('recent',[]), tab=0,filter=0,selection=null,returnTarget=null;
let host=android?'android':'browser',apps=[],notice,testing=false,online=true;
if(!Array.isArray(fav))fav=[];if(!Array.isArray(recent))recent=[];
const platform=()=>({android:'Android',browser:'Browser',linux:'Linux'})[host];
const all=()=>base.concat(apps);
const get=id=>all().find(a=>a.id===id);
const idOf=b=>b?.dataset.item;
const byIds=ids=>ids.map(get).filter(Boolean);
const show=(s)=>{const e=$('#toast');clearTimeout(notice);e.textContent=s;e.hidden=false;notice=setTimeout(()=>e.hidden=true,2800)};
const attrib=s=>esc(s);
function deviceTest(){
 const cv=document.createElement('video');
 const size=Math.round(innerWidth*devicePixelRatio)+' × '+Math.round(innerHeight*devicePixelRatio);
 const h264=!!cv.canPlayType('video/mp4; codecs="avc1.42E01E"');
 const info=[['System',platform()],['Anzeigefläche',size+' px'],['Verbindung',online?'Netz verfügbar':'Offline'],['H.264 im Browser',h264?'Wiedergabe gemeldet':'Unbestätigt']];
 dialog('Gerätetest','Die Anzeige prüft lokale Funktionen. Die Qualität der Cloud-Verbindung testest du im jeweiligen Dienst.',[['dismiss','Schließen']],'<div class="facts">'+info.map(([k,v])=>'<div><small>'+esc(k)+'</small><strong>'+esc(v)+'</strong></div>').join('')+'</div>');
}
function clock(){
  let info={online:navigator.onLine,battery:-1};
  if(android)try{info=JSON.parse(android.status())}catch{}
  online=!!info.online;
  $('#signal').innerHTML=ico(online?'wifi':'offline');$('#signal').className=online?'':'offline';
  $('#signal').title=online?'Netz verfügbar':'Offline';
  $('#battery').innerHTML=info.battery>=0?ico('cell').replace('</svg>','<rect x="3" y="8" height="8" width="'+(15*info.battery/100)+'" fill="currentColor" stroke="none"/></svg>')+info.battery+'%':'';
  $('time').textContent=new Date().toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
}
async function hostAPI(endpoint,body){
  const res=await fetch('./api/'+endpoint,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'});
  return await res.json()
}
async function refresh(){
  try{
    let response;
    if(android)response=JSON.parse(android.apps());
    else if(location.hostname==='127.0.0.1' && /^\/[\w-]{25,}\//.test(location.pathname))response=await hostAPI('apps');
    else return;
    if(response.platform==='linux'){
      host='linux'; for(const app of response.apps){const data=get(app.id);if(data){data.available=app.available;data.name=app.name}}
    }else if(response.platform==='android'){
      const mapping={'pkg:com.limelight':'moonlight','pkg:com.valvesoftware.steamlink':'steam','pkg:com.retroarch':'retroarch','pkg:com.retroarch.aarch64':'retroarch','pkg:com.retroarch.ra32':'retroarch','pkg:com.nvidia.geforcenow':'geforcenow'};
      const newApps=[];
      base.forEach(a=>delete a.available);
      for(const a of response.apps){
        if(!/^pkg:[a-zA-Z0-9_.]+$/.test(a.id))continue;
        if(mapping[a.id]){get(mapping[a.id]).available=true;continue}
        const h=[...a.id].reduce((n,c)=>(n*17+c.charCodeAt(0))%360,0);
        newApps.push({...a,name:String(a.name||a.id).slice(0,100),kind:'Lokal',hi:'hsl('+h+' 37% 40%)',bg:'hsl('+h+' 36% 18%)'});
      }
      apps=newApps;
    }
  }catch{show('Geräteliste konnte nicht geladen werden.')}
}
function tile(a,tiny){
 const icon=a.id.startsWith('pkg:')?'<span class="initial">'+esc([...a.name][0].toUpperCase())+'</span>':ico(a.id);
 let detail=a.kind;
 if(!a.url&&a.id!=='jet'&&!a.available)detail=host==='browser'?'App benötigt':'Nicht installiert';
 if(a.id==='jet')detail=readScore()?'Rekord · '+readScore():'Offline';
 return '<button data-action="run" data-item="'+attrib(a.id)+'" class="tile" style="--hi:'+a.hi+';--bg:'+a.bg+';--ic:'+(a.id==='geforcenow'?'#9ae545':'white')+'" title="'+esc(a.name)+'">'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+icon+'<strong>'+esc(a.name)+'</strong>'+(tiny?'':'<small>'+esc(detail)+'</small>')+'</button>';
}
function readScore(){try{return Math.max(0,Number(localStorage.getItem('jetBest'))||0)}catch{return 0}}
const btn=(a,t,c='')=>'<button class="'+c+'" data-action="'+a+'">'+t+'</button>';
function home(){
 let quick=byIds([...new Set(fav.concat(['luna','geforcenow','xbox','steam','moonlight']))].filter(id=>id!=='jet')).slice(0,5);
 const liked=fav.includes('jet');
 return '<section class="hero">'+art+'<div class="copy"><div class="pill">'+ico('pad')+' Offline spielbar</div><h1>JETSTROM</h1><p>'+(readScore()?'Dein Rekord · '+readScore()+' Punkte':'Flieg durch die Ringe im Canyon.')+'</p><div class="actions"><button class="main" data-action="run" data-item="jet">'+ico('play')+'Spielen</button><button aria-label="Favorit" aria-pressed="'+liked+'" class="fav '+(liked?'star':'')+'" data-action="favorite" data-item="jet">'+ico('star',liked)+'</button></div></div></section><div class="title"><h2>Schnellstart</h2>'+btn('page:1','Alle anzeigen '+ico('arrow'),'link')+'</div><div class="tiles">'+quick.map(a=>tile(a,true)).join('')+'</div>';
}
function shelf(){
 let list=tab===2?base.filter(a=>a.url):[base[0],...apps,...base.slice(1)];
 if(tab===1){
   if(filter===1)list=byIds(fav);
   if(filter===2)list=list.filter(a=>a.id==='jet'||(!a.url&&a.available));
   if(filter===3)list=byIds(recent)
 }
 const heads=tab===2?'<span>Über Anbieter starten</span>':'<div class="filters">'+filters.map((name,i)=>btn('filter:'+i,name,filter===i?'active':'')).join('')+'</div>';
 return '<div class="section"><h2>'+tabs[tab]+'</h2>'+heads+'</div>'+(list.length?'<div class="grid">'+list.map(a=>tile(a,false)).join('')+'</div>':'<p class="empty">'+(filter===1?'Tippe länger auf eine Kachel oder drücke X, um sie als Favorit zu speichern.':'Hier erscheinen deine zuletzt gestarteten Spiele und Apps.')+'</p>');
}
function settings(){
 const row=(id,ic,title,detail)=>btn(id,ico(ic)+'<span>'+title+'<small>'+detail+'</small></span>'+ico('arrow'),'row');
 return '<div class="section"><h2>System</h2><span>'+platform()+' · ZOCKO 0.1.0</span></div><div class="settings">'+row('device','tune','Gerätetest','Display, Video und Netzwerk')+row('test','pad','Controller testen','Tasten und Steuerkreuz prüfen')+row('help','info','Hilfe & Bedienung','Touch, Gamepad und Tastatur')+(android?row('os','gear','Android-Einstellungen','WLAN, Bluetooth und Apps')+row('homepick','home','Start-App auswählen','Android-Startbildschirm ändern'):'')+row('refresh','refresh','Bibliothek neu laden','Apps und Verbindung aktualisieren')+row('reset','star','Favoriten & Verlauf','Gespeicherte Einträge löschen')+row('about','info','Über ZOCKO','Version und Lizenzen')+(host==='browser'?'':row('leave','exit','ZOCKO verlassen','Zurück zum System'))+'</div>';
}
function buttons(){
 const scope=modal.hidden?$('#frame'):modal;
 return [...scope.querySelectorAll('button')].filter(e=>e.getClientRects().length&&!e.disabled);
}
function choose(el,scroll=true){
 if(!el)return;
 selection?.classList.remove('sel');selection=el;el.classList.add('sel');
 if(scroll)el.scrollIntoView({block:'nearest',inline:'nearest'});
}
function preferred(){return stage.querySelector('[data-action="run"],.row')||stage.querySelector('button.active,button')||$('nav .active')}
function render(keep=false){
 const prev=selection,old=prev?.dataset.action,id=idOf(prev),pos=$('.grid')?.scrollTop||0;
 $('#tabs').innerHTML=tabs.map((name,i)=>btn('page:'+i,name,i===tab?'active':'')).join('');
 stage.innerHTML=tab===0?home():tab===3?settings():shelf();
 $('footer').innerHTML='<div class="mini">'+(tab===3?'ZOCKO · 0.1.0':'Gedrückt halten für Favoriten')+'</div><div class="legend">'+(tab===3?'':btn('pin','<kbd>X</kbd>Favorit'))+btn('back','<kbd>B</kbd>Zurück')+btn('ok','<kbd class="yes">A</kbd>Auswählen')+'</div>';
 if(keep&&$('.grid'))$('.grid').scrollTop=pos;
 const next=keep&&buttons().find(x=>x.dataset.action===old&&idOf(x)===id);
 choose(next||preferred(),false);
}
function dialog(title,content,options=[['dismiss','Schließen']],special=''){
 if(modal.hidden)returnTarget=selection;
 modal.innerHTML='<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title"><h2 id="modal-title">'+esc(title)+'</h2><p>'+esc(content)+'</p>'+special+'<div class="actions">'+options.map(([id,n],i)=>btn(id,esc(n),i?'plain':'main')).join('')+'</div></div>';
 modal.hidden=false;$('#frame').inert=true; choose(modal.querySelector('button'),false)
}
function close(){
 modal.hidden=true;modal.innerHTML='';testing=false;$('#frame').inert=false;choose(returnTarget?.isConnected?returnTarget:preferred(),false)
}
function changePage(i){tab=(i+4)%4;filter=0;render()}
function pin(id){
 const a=get(id);if(!a)return show('Wähle zuerst ein Spiel oder eine App aus.');
 const like=!fav.includes(id);fav=like?[id,...fav]:fav.filter(v=>v!==id);
 write('favorites',fav);render(true);show(a.name+(like?' als Favorit gespeichert':' aus Favoriten entfernt'))
}
function logged(id){recent=[id,...recent.filter(x=>x!==id)].slice(0,30);write('recent',recent)}
async function run(id){
 const a=get(id);if(!a)return;
 if(id==='jet'){
   logged(id);$('#frame').inert=true;window.jetStart(()=>{$('#frame').inert=false;render(true)});return;
 }
 clock();
 if(a.url&&!online){dialog('Keine Verbindung','Verbinde dein Gerät mit dem Internet. Jetstrom kannst du auch offline spielen.');return}
 let ok=false;
 try{
   if(android)ok=android.launch(id);
   else if(host==='linux')ok=(await hostAPI('launch',{id})).ok;
   else if(a.url){
     const link=document.createElement('a'); link.rel='noreferrer noopener';link.target='_blank';link.href=a.url;document.body.append(link);link.click();link.remove();ok=true
   }
 }catch{}
 if(ok)return logged(id);
 const need=({steam:'Installiere Steam Link und verbinde die App mit deinem Gaming-PC.',moonlight:'Installiere Moonlight und kopple es mit einem PC, auf dem Sunshine läuft.',retroarch:'Installiere RetroArch und verwende eigene, zulässige Spiele.'})[id];
 dialog(a.name,host==='browser'&&!a.url?'In der Browserfassung lassen sich lokale Programme nicht starten. Nutze dafür die Android- oder Linux-Version.':host==='linux'&&!a.url?'Dieses Programm konnte nicht gestartet werden. Prüfe, ob es auf dem Linux-Gerät installiert ist.':need||'Der Start ist fehlgeschlagen. Prüfe, ob ein Browser oder die passende App installiert ist.')
}
function back(){
 if(!modal.hidden)return close();
 if(tab!==0)return changePage(0);
 if(host!=='browser')return act('leave');
 choose(preferred())
}
async function act(action,el){
 const id=idOf(el);
 if(action.startsWith('page:'))return changePage(+action.slice(5));
 if(action.startsWith('filter:')){filter=+action.slice(7);render();choose($('.filters .active'),false);return}
 switch(action){
  case 'run':return run(id);
  case 'back':return back();
  case 'pin':return pin(idOf(selection));
  case 'favorite':return pin(id);
  case 'ok':if(selection&&!selection.closest('footer'))selection.click();return;
  case 'dismiss':return close();
  case 'device':clock();return deviceTest();
  case 'test':testing=true;return dialog('Controller testen','Drücke eine Taste oder bewege den linken Stick. Mit B kommst du zurück.',[['dismiss','Schließen']],'<div class="testkey">Warte auf Eingabe …</div>');
  case 'os':case 'homepick':if(!android?.launch(action==='os'?'settings':'home'))show('Öffne die Einstellungen direkt über Android.');return;
  case 'refresh':await refresh();clock();render(true);show('Bibliothek aktualisiert');return;
  case 'help':return dialog('So spielst du','Tippe auf ein Spiel. Langes Drücken oder X speichert es als Favorit. Bis zu fünf Apps oder Dienste erscheinen im Schnellstart. Mit L/R oder Q/E wechselst du den Bereich. Pfeiltasten bewegen die Auswahl, A oder Enter startet, B oder Esc führt zurück. Für Cloud-Spiele brauchst du Internet und gegebenenfalls ein Konto beim Anbieter. Dort gelten dessen Spiel- und Geräteanforderungen.');
  case 'reset':return dialog('Einträge löschen?','Favoriten und Verlauf werden auf diesem Gerät geleert. Dein Jetstrom-Rekord bleibt erhalten.',[['dismiss','Abbrechen'],['clear','Löschen']]);
  case 'clear':fav=[];recent=[];write('favorites',[]);write('recent',[]);close();render(true);show('Einträge gelöscht');return;
  case 'about':return dialog('ZOCKO 0.1.0','Testversion für '+platform()+'. Spiel und Menü funktionieren lokal. Cloud-Angebote öffnen im Browser oder in einer installierten App. Anmeldedaten bleiben beim jeweiligen Anbieter. Eigener Programmcode unter MIT-Lizenz. Schriftarten unter SIL OFL 1.1.',[['dismiss','Schließen'],['licenses','Schriften']]);
  case 'licenses':return dialog('Schriftlizenzen','Space Grotesk · Racing Sans One',[['dismiss','Schließen']],'<pre style="font:inherit;font-size:.81em;white-space:pre-wrap;max-height:40vh;overflow:auto">'+esc($('#license').content.textContent)+'</pre>');
  case 'leave':return dialog('ZOCKO verlassen?',android?'Android schließt die App. Falls ZOCKO deine Start-App ist, wähle unter System zunächst einen anderen Startbildschirm.':'Die lokale Oberfläche wird geschlossen.',[['dismiss','Bleiben'],['quit','Verlassen']]);
  case 'quit':close();if(android)android.exit();else if(host==='linux'){try{await hostAPI('exit',{})}catch{}}return;
 }
}
let held=null, longTimer, prevent=false;
function stopHold(){clearTimeout(longTimer);held=null}
document.addEventListener('pointerdown',e=>{
 document.body.classList.remove('keys');prevent=false;
 const b=e.target.closest('button');
 if(!b||window.jetInput)return;
 if(!b.closest('footer'))choose(b,false);
 if(idOf(b)&&b.dataset.action==='run'){
  stopHold();held=[e.clientX,e.clientY];
  longTimer=setTimeout(()=>{if(held){prevent=true;pin(idOf(b));stopHold()}},560)
 }
});
document.addEventListener('pointermove',e=>{if(held&&Math.hypot(e.clientX-held[0],e.clientY-held[1])>9)stopHold()});
for(const k of ['pointerup','pointercancel'])document.addEventListener(k,stopHold);
document.addEventListener('contextmenu',e=>e.preventDefault());
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(prevent){prevent=false;return}
 if(window.jetInput)return;
 if(b&&(modal.hidden||modal.contains(b)))act(b.dataset.action,b);
 else if(e.target===modal)close()
});
function move(key){
 const box=b=>{const r=b.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]};
 const [x,y]=box(selection), horiz=['left','right'].includes(key);
 let best=Infinity, winner;
 for(const b of buttons()){
  if(b===selection||b.closest('footer'))continue;
  const [u,v]=box(b),dx=u-x,dy=v-y;
  const forward={left:-dx,right:dx,up:-dy,down:dy}[key],off=Math.abs(horiz?dy:dx);
  if(forward<3)continue;
  const cost=forward+off*2.35+off*off/forward;
  if(cost<best){best=cost;winner=b}
 }
 if(winner)choose(winner)
}
window.padKey=key=>{
 if(window.jetInput){window.jetInput(key);return}
 document.body.classList.add('keys');
 if(testing&&key!=='b'){$('.testkey').textContent=({up:'↑ Oben',down:'↓ Unten',left:'← Links',right:'→ Rechts'})[key]||key.toUpperCase();return}
 if(key==='b')return back();
 if(!selection?.isConnected)choose(preferred());
 if(key==='a'){prevent=false;return selection.click()}
 if(['up','down','left','right'].includes(key))return move(key);
 if(!modal.hidden)return;
 if(key==='l'||key==='r')return changePage(tab+(key==='r'?1:-1));
 if(key==='x')return pin(idOf(selection));
 if(key==='start')return changePage(3);
 if(key==='y'){tab=1;filter=1;return render()}
 if(key==='select')return act('help')
};
const map={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'a',' ':'a',Escape:'b',Backspace:'b',x:'x',y:'y',a:'a',b:'b',q:'l',e:'r',F1:'select'};
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.altKey||e.metaKey)return;
 const key=map[e.key];if(!key)return;
 e.preventDefault();if(!e.repeat||key.length>2)window.padKey(key)
});
document.addEventListener('focusin',e=>{if(e.target.matches('button')&&!e.target.closest('footer'))choose(e.target,false)});
let prevKeys=new Set();
function poll(){
 let keys=new Set();
 const controllers=navigator.getGamepads?.()||[];
 const c=Array.from(controllers).find(Boolean);
 if(c){
   ['a','b','x','y','l','r','','','select','start','','','up','down','left','right'].forEach((k,i)=>{if(k&&c.buttons[i]?.pressed)keys.add(k)});
   if(Math.abs(c.axes[0])>.67)keys.add(c.axes[0]<0?'left':'right');
   if(Math.abs(c.axes[1])>.67)keys.add(c.axes[1]<0?'up':'down');
   for(const k of keys)if(!prevKeys.has(k))window.padKey(k)
 }
 prevKeys=keys;requestAnimationFrame(poll)
}
let refreshTimer;
window.padResume=()=>{clearTimeout(refreshTimer);clock();refreshTimer=setTimeout(async()=>{await refresh();if(modal.hidden&&!window.jetInput)render(true)},100)};
clock();render();if(!android){window.padResume();if(navigator.getGamepads)requestAnimationFrame(poll)}
setInterval(clock,20000);
window.addEventListener('online',clock);window.addEventListener('offline',clock);
})();
