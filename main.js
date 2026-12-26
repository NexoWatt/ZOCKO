/* ZOCKO — device-local launcher. No external content or passwords in our view. */
(()=>{
'use strict';
const $=q=>document.querySelector(q);
const stage=$('#stage'), modal=$('#popup'), android=window.Pad, art=$('#art').innerHTML;
const esc=s=>String(s).replace(/[&"'<>]/g,c=>({'&':'&amp;','"':'&quot;',"'":'&#39;','<':'&lt;','>':'&gt;'}[c]));
const symbols={
  proton:'<ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-40 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(40 12 12)"/><circle cx="12" cy="12" r="1"/>',
  heroic:'<path d="M4 5l8-3 8 3v7q0 6-8 10-8-4-8-10zM9 8v7m6-7v7m-6-4h6"/>',
  wine:'<path d="M6 3h12l1 6a7 7 0 0 1-14 0L6 3zM6 9q3-2 6 0t6 0m-6 7v5m-4 0h8"/>',
  person:'<circle cx="12" cy="8" r="4"/><path d="M3 21a9 8 0 0 1 18 0"/>',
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
  cloud:'<path d="M6 19a5 5 0 0 1-1-10 7 7 0 0 1 13 1 4.5 4.5 0 0 1 .5 9Z"/>',
  shop:'<path d="M5 8h14l2 13H3L5 8ZM9 10V6a3 3 0 0 1 6 0v4"/>',
  cart:'<path d="M3 3h18v18H3zM7 3v9h10V3M7 17h10M9 8h6"/>',
  chiaki:'<rect x="2" y="3" width="20" height="14" rx="3"/><path d="M7 21h10m-5-4v4M6 10l3-3 3 3m3-1h1m1 3h1"/>',
  antstream:'<path d="M3 19 11 4h3l7 15M6 14h12M9 19h6"/>',
  jet:'<path d="M21 3l-5 18-4-7-9-3Z"/><path d="M21 3l-9 11M4 20l3-3"/>'
};
function ico(name,filled=false){return '<svg aria-hidden="true" class="ico" viewBox="0 0 24 24" fill="'+(filled?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+(symbols[name]||symbols.pad)+'</svg>'}
const {apps:catalog,systems}=window.ZCatalog;
const internalSystems=[{id:'chip8',name:'CHIP-8',ext:['ch8']},{id:'schip',name:'SUPER-CHIP',ext:['sc8']}].map(s=>({...s,group:'Homebrew',emulators:[],cores:[],internalOnly:true}));
const profiles=systems.concat(internalSystems);
const system=id=>id==='zocko'?{id,name:'ZOCKO'}:profiles.find(a=>a.id===id);
const bundled=window.ZGames.map((a,i)=>({...a,id:'demo:'+a.id,kind:'Offline',available:true,
 bg:['#201760','#053549','#4d1849','#193720'][i],hi:['#694abb','#098eaa','#ce3e88','#648c43'][i]}));
for(const a of [
 {port:'wolkensaat',name:'Wolkensaat',bg:'#193655',hi:'#239691',description:'Erreiche die Windblume in drei Himmelsgärten. Links und rechts laufen, A springen, nochmals A für einen Luftsprung und B zum Gleiten. Start bringt dich zum letzten Leuchtstein.'},
 {port:'bogenbucht',name:'Bogenbucht',bg:'#1d4162',hi:'#1aa777',description:'Fünf Minigolfbahnen. Links und rechts zielen, hoch und runter die Stärke ändern. Mit A schlagen und weitergehen, mit B den letzten Schlag zurücknehmen. Start beginnt die Bahn neu.'},
 {port:'kurvenwind',name:'Kurvenwind',bg:'#53233b',hi:'#cc5c39',description:'Schlage die Zielzeit auf drei Strecken. Links und rechts lenken, A oder hoch zum Beschleunigen, B oder runter zum Bremsen. Start wiederholt die Strecke. Nach dem Rennen geht es mit A weiter.'}
])bundled.push({...a,id:'demo:'+a.port,kind:'Offline',system:'zocko',available:true});
const primary=bundled.length;
for(const a of window.ZChipGames)bundled.push({...a,key:a.id,id:'demo:chip8:'+a.id,port:'chip8',kind:'Offline',system:'chip8',available:true,bg:'#19283d',hi:'#405c78'});
bundled.push({...window.ZSchipDemo,id:'demo:schip',port:'chip8',kind:'Offline',system:'schip',available:true,bg:'#241245',hi:'#914499'});
const pack=window.ZDiscs.map(a=>({...a,id:'pack:'+a.id,kind:'Spiel',bg:'#1e2140',hi:a.system==='psx'?'#4c43a3':'#17658a'}));
const base=[{id:'jet',name:'Jetstrom',kind:'Offline',bg:'#653369',hi:'#fc7537',available:true},...catalog];
const tabs=['Start','Bibliothek','Cloud','System','Retro','Remote','Store','Apps'],order=[0,1,4,6,2,5,7,3];
let retroPage=0,group='Alle',nativeGames=[],carts=[],query='',clipped=false;
const supported=a=>!!a&&(a.url||host==='browser'||(host==='android'?a.android:a.linux));
const retroList=()=>[...bundled,...pack,...carts,...nativeGames];
const romStyle=a=>({...a,name:String(a.name).slice(0,128),kind:'Spiel',bg:'#21314c',hi:'#42568d'});
const read=(key,d)=>{try{return JSON.parse(localStorage.getItem('zocko.'+key))??d}catch{return d}};
const write=(key,v)=>{try{localStorage.setItem('zocko.'+key,JSON.stringify(v))}catch{}};
let fav=read('favorites',[]), recent=read('recent',[]), tab=0,filter=0,selection=null,returnTarget=null;
let host=android?'android':'browser',apps=[],notice,testing=false,online=true;
if(!Array.isArray(fav))fav=[];if(!Array.isArray(recent))recent=[];
const platform=()=>({android:'Android',browser:'Browser',linux:'Linux'})[host];
const all=()=>[...base,...apps,...book.local(),...retroList()];
const get=id=>all().find(a=>a.id===id);
const idOf=b=>b?.dataset.item;
const byIds=ids=>{const items=new Map(all().map(a=>[a.id,a]));return ids.map(id=>items.get(id)).filter(a=>a&&supported(a)||a?.system||a?.kind==='Offline'||a?.isGame||a?.kind==='Titel'||a?.id.startsWith('pkg:'))};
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
async function cartridges(){
 try{
   carts=(await Retro.list()).filter(a=>/^cart:[a-f0-9]{64}$/.test(a.id)&&['nes','gb','chip8','schip'].includes(a.system)).map(romStyle);
 }catch{carts=[]}
}
async function refresh(){
  await cartridges();
  try{
    let response;
    if(android)response=JSON.parse(android.apps());
    else if(location.hostname==='127.0.0.1' && /^\/[\w-]{25,}\//.test(location.pathname))response=await hostAPI('apps');
    else return;
    hub.update(response.hardware);
    apc.sync(response);
    const mapped=book.sync(response);
    nativeGames=(response.games||[]).filter(a=>/^rom:[a-f0-9-]{1,48}$/.test(a.id)&&systems.some(s=>s.id===a.system)).map(romStyle);
    clipped=!!response.gamesTruncated;
    if(response.sd){sd=response.sd;trackSD()}
    if(response.platform==='linux'){
      consoleSession=response.consoleSession===true; host='linux'; for(const app of response.apps){const data=get(app.id);if(data){data.available=app.available;data.native=app.native===true;data.name=app.name}}
    }else if(response.platform==='android'){
      const mapping={};
      for(const app of catalog){
        delete app.available;delete app.native;
        for(const pkg of app.android||[])mapping['pkg:'+pkg]=app.id;
      }
      const newApps=[];
      for(const a of response.apps){
        if(!/^pkg:[a-zA-Z0-9_.]+$/.test(a.id))continue;
        if(mapping[a.id]){get(mapping[a.id]).available=true;get(mapping[a.id]).native=true;continue}
        if(mapped.has(a.id))continue;
        const h=[...a.id].reduce((n,c)=>(n*17+c.charCodeAt(0))%360,0);
        newApps.push({...a,name:String(a.name||a.id).slice(0,100),kind:a.isGame?'Android-Spiel':'Lokal',hi:'hsl('+h+' 37% 40%)',bg:'hsl('+h+' 36% 18%)'});
      }
      apps=newApps;
    }
  }catch{show('Geräteliste konnte nicht geladen werden.')}
}
function tile(a,tiny){
 const thumb=window.ZScreens[a.port]||a.shot;
 const icon=thumb?'<img class="game-photo" alt="" src="data:image/png;base64,'+thumb+'">':a.system?ico('cart'):a.id.startsWith('pkg:')?'<span class="initial">'+esc([...a.name][0].toUpperCase())+'</span>':ico(a.icon||a.id);
 let detail=a.kind;
 if(!a.url&&a.id!=='jet'&&!a.available)detail=host==='browser'?'App benötigt':'Nicht installiert';
 if(a.system)detail=system(a.system).name+(a.available===false?' · Neu wählen':a.source==='sd'?' · SD':a.id.startsWith('rom:')?' · Extern':' · Intern');
 if(a.id==='chiaki'&&a.available)detail=android?'PS Remote Play':'chiaki-ng';
 if(a.kind==='Emulator'&&a.available)detail='Installiert';
 if(a.kind==='Titel')detail=a.localId?'Installiert':'Spieloptionen';
 if(a.kind==='Remote'&&a.id!=='chiaki'&&a.available)detail=a.url?'Eigene Konsole':'Installiert';
 if(a.id==='antstream'&&!(android&&a.available))detail='Zum Anbieter';
 if(a.id.startsWith('pack:'))detail=system(a.system).name+' · Emulator';
 if(a.kind==='Plattform')detail=hub.native(a)?'Installiert':'App und Store';
 if(a.kind==='Stream')detail='Xbox Cloud';
 if(a.kind==='Tipp')detail=android&&a.available?'App starten':a.group+' · '+a.access;
 if(a.id==='jet')detail=readScore()?'Rekord · '+readScore():'Offline';
 return '<button data-action="run" data-item="'+attrib(a.id)+'" data-system="'+attrib(a.system||'')+'" class="tile'+(thumb?' photo':'')+'" style="--hi:'+a.hi+';--bg:'+a.bg+';--ic:'+(a.id==='geforcenow'?'#9ae545':'white')+'" title="'+esc(a.name)+'">'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+icon+'<strong>'+esc(a.name)+'</strong>'+(tiny?'':'<small>'+esc(detail)+'</small>')+'</button>';
}
function readScore(){try{return Math.max(0,Number(localStorage.getItem('jetBest'))||0)}catch{return 0}}
const btn=(a,t,c='')=>'<button class="'+c+'" data-action="'+a+'">'+t+'</button>';
const homeScreen=window.ZConsole({get,btn,ico,esc,catalog,art,readScore,favorites:()=>fav,history:()=>recent,
  library:()=>[...book.local(),...apps.filter(a=>a.isGame)],host:()=>host});
let consoleSession=false;
function home(){return homeScreen.home()}
const cards=list=>'<div class="grid">'+list.map(a=>tile(a,false)).join('')+'</div>';
let cloudPage=1,cloudQuery='';
const cloudViews=['Dienste','Spiele','Eigene Käufe'];
function cloudCards(){
 const groups=[catalog.filter(a=>a.kind==='Cloud'),catalog.filter(a=>a.kind==='Stream'),
   ['xbox_owned','nvidia_games','boosteroid','shadow','ps_pc','pick_zara'].map(get)];
 const match=cloudQuery.trim().toLocaleLowerCase('de');
 const list=groups[cloudPage].filter(a=>[a.name,a.subtitle,a.info,a.search].join(' ').toLocaleLowerCase('de').includes(match));
 return list.map(a=>{
    if(a.kind==='Stream')return homeScreen.cloud(a);
    const alt={
     xbox_owned:['xbox','Xbox · freigegebene digitale Käufe'],
     nvidia_games:['geforcenow','PC-Version bei NVIDIA prüfen'],
     ps_pc:['chiaki','Separate PC-Lizenz erforderlich'],
     pick_zara:['pad','Android · separat erhältlich']
    }[a.id];
    const line=alt?alt[1]:a.subtitle;
    return '<button data-action="run" data-item="'+a.id+'" style="--hi:'+a.hi+';--bg:'+a.bg+'" class="row find-game cloud-option">'+
      '<b aria-hidden="true">'+ico(alt?alt[0]:a.id)+'</b><span>'+esc(a.name)+'<small>'+esc(line)+'</small></span>'+
      (fav.includes(a.id)?ico('star',true):'')+'</button>';
 }).join('')+(cloudPage===1&&(!list.length||/(?:gta|grand theft auto)\s*(?:6|vi)\b/i.test(match))?
 '<p class="empty">'+(/(?:gta|grand theft auto)\s*(?:6|vi)\b/i.test(match)?'GTA VI ist für Android und Linux ohne Konsole nicht bestätigt.':'Kein Treffer in der lokalen Auswahl. Suche den Titel im Katalog des Anbieters.')+'</p>':'')||
 '<p class="empty">Kein Eintrag für diesen Suchbegriff.</p>';
}
function cloudShelf(){
 const heads=[1,0,2].map(i=>btn('cloud:'+i,cloudViews[i],i===cloudPage?'active':'')).join('');
 const hint=[
  'Die Spiele laufen beim Anbieter. Öffne den Dienst und prüfe Spiel, Gerät und Tarif.',
  'Eine Kachel öffnet direkt die Xbox-Spielseite. Melde dich dort an. Gerät, Lizenz und Tarif bestimmen, ob du spielen kannst.',
  'Prüfe immer die genaue Shop-Version. Ein Kauf allein garantiert keinen Cloud-Zugang.'
 ][cloudPage];
 return '<div class="section"><h2>Ohne Konsole</h2><div class="filters">'+heads+'</div></div>'+
 '<div class="cloud-tools"><input id="cloud-search" type="search" aria-label="Auswahl durchsuchen" placeholder="'+(cloudPage===1?'Spiel suchen …':'Anbieter suchen …')+'" maxlength="70" value="'+esc(cloudQuery)+'">'+
 btn('retro:launch:xbox_all','Xbox-Katalog','plain')+btn('retro:launch:nvidia_games','GeForce NOW Katalog','plain')+
 btn('cloud:gta','GTA VI','plain')+btn('retro:guide',ico('info')+' Einrichtung','link')+'</div>'+
 '<div class="settings discover'+(cloudPage===1?' play-grid':'')+'" id="cloud-grid">'+cloudCards()+'</div><p class="hint">'+hint+'</p>';
}
function cloudAction(id){
 if(id==='gta')return dialog('GTA VI · Geräte prüfen','Microsoft nennt Xbox-Konsolen und unterstützte Smart-TVs für Cloud Gaming. Ein direkter Cloud-Start auf Android oder Linux ohne eigene Xbox ist für diesen Titel nicht bestätigt. Prüfe vor dem Kauf die Geräteliste bei Xbox.',[['retro:launch:xbox_gtavi','Geräteliste bei Xbox'],['dismiss','Zurück']]);
 cloudPage=Number(id);cloudQuery='';render();
}
function shelf(){
 if(tab===2)return cloudShelf();
 if(tab===5){
   const list=catalog.filter(a=>a.kind==='Remote');
   const guides=list.map(a=>{
     const native=hub.native(a),web=a.id==='xboxremote',auto=pc.allowed()&&!web&&!native;
     const setup=auto?'pc:remote:'+a.id:'hub:details:'+a.id;
     const name=a.id==='chiaki'?'PlayStation Remote Play':a.name;
     const target=web?'Eigene Xbox · Webzugang':a.id==='chiaki'?(hub.profile().os==='linux'?'PS4 / PS5 · chiaki-ng':'PS4 / PS5 · PS Remote Play'):'Eigener Spiele-PC';
     const mode=native?'Verbinden':web?'Ohne Xbox-App öffnen':auto?'Mit ZOCKO einrichten':hub.compatible(a)?'Einrichten':'Anleitung';
     const launch=native||web?'run':setup;
     return '<section class="remote-card" style="--hi:'+a.hi+';--bg:'+a.bg+'"><button class="remote-start row" data-action="'+launch+'" data-item="'+a.id+'">'+ico(a.id)+'<span><strong>'+esc(name)+'</strong><small>'+target+'</small></span></button>'+
       '<div>'+btn(native||web?'retro:launch:'+a.id:setup,mode,'plain')+btn('hub:details:'+a.id,'Kopplung','link')+'</div></section>';
   });
   return '<div class="section"><h2>Remote Play</h2>'+(host==='browser'?btn('book:device',ico('tune')+' '+esc(hub.profile().model),'link'):btn('book:accounts',ico('person')+' Konten','link'))+'</div><div class="settings remote-grid">'+guides.join('')+'</div><p class="hint">Aktiviere Remote Play auf der Konsole und kopple sie einmal. Für PS4 oder PS5 unter Linux unterstützt chiaki-ng die automatische Verbindung.</p>';
 }
 return book.view(filter);
}
const searchBox=()=>'<input type="search" id="retro-search" placeholder="Suchen …" aria-label="Suchen" maxlength="60" value="'+esc(query)+'">';
function visibleText(s){return String(s).toLowerCase().includes(query.trim().toLowerCase())}
const pickGroup=a=>a.group||'Sammlungen';
const provider=a=>new URL(a.url).hostname.replace(/^www\./,'');
function discover(){
 const sources=catalog.filter(a=>a.kind==='Tipp'||a.kind==='Spiele');
 return sources.filter(a=>(group==='Alle'||group===pickGroup(a))&&
   visibleText([a.name,provider(a),pickGroup(a),a.target,system(a.target)?.name,a.info,a.access].join(' '))).map(a=>{
   const label=a.closed?'Archiv':a.group==='Shops'?'Shop':a.target?system(a.target).name:a.android?'Android':pickGroup(a);
   const detail=a.kind==='Spiele'?'Sammlung · Extern':label+' · '+(android&&a.available?'Installiert':a.access);
   return '<button class="row find-game" data-action="run" data-item="'+a.id+'" style="--hi:'+a.hi+';--bg:'+a.bg+'">'+
     '<b aria-hidden="true">'+ico(a.group==='Shops'?'shop':a.android?'pad':a.target?'cart':'info')+'</b><span>'+esc(a.name)+'<small>'+esc(detail)+'</small><small class="domain">'+esc(provider(a))+'</small></span>'+ico('arrow')+'</button>';
 }).join('')||'<p class="empty">Keine passenden Spiele gefunden.</p>';
}
function pickInfo(a){
 const s=system(a.target), actions=[['retro:source:'+a.id,a.closed?'Hinweis von Nintendo':a.group==='Shops'?'Zum Shop':android&&a.available?'App starten':a.android?'Google Play':'Zum Anbieter']];
 let info=provider(a)+' · '+(a.access?a.access+' · ':'')+a.info;
 if(a.closed)actions.unshift(['retro:launch:pick_zara','Super Mario Run']);
 if(a.group==='Shops'){
   const paths=(a.routes||[]).map(get).filter(Boolean);
   actions.unshift(...paths.map(dest=>['retro:launch:'+dest.id,dest.name]));
   info+=' Kauf und Anmeldung erfolgen beim Anbieter. ZOCKO übernimmt keine Lizenzen.';
   for(const id of a.clients){
     const client=get(id);
     if(!supported(client))continue;
     const name=id==='chiaki'?'PS Remote Play':id==='steam'&&host==='linux'?'Steam':client.name;
     actions.push(['retro:launch:'+id,name]);
   }
   const platformClient=get(a.id.replace('shop_','app_'));
   if(platformClient&&(hub.compatible(platformClient)||host==='browser'))
     actions.push(['hub:details:'+platformClient.id,hub.native(platformClient)?'Installierte App':'App und Spieloptionen']);
   if(['shop_gog','shop_epic'].includes(a.id)&&hub.compatible(get('app_heroic')))
     actions.push(['hub:details:app_heroic','Heroic']);
   if(a.id==='shop_play'&&android)actions.push(['retro:installed','Meine Apps']);
 }
 if(s){
   info+=' SD-Ordner ZOCKO/ROMs/'+s.id+'/' +(s.id==='psx'?' Bei CUE/BIN alle Dateien zusammen ablegen und die CUE öffnen.':'');
   if(['nes','gb'].includes(s.id))actions.push(['retro:import:'+s.id,'Datei importieren']);
   else if(host!=='browser')actions.push(['retro:pick:'+s.id,android?'Datei hinzufügen':'Spieleordner']);
   actions.push(['retro:system:'+s.id,s.name+' einrichten']);
 }
 actions.push(['dismiss','Zurück']);
 dialog(a.name,info,actions);
}
function retroGrid(){
 if(retroPage===3)return discover();
 if(retroPage===1){
   return profiles.filter(s=>(group==='Alle'||group===s.group)&&visibleText(s.name+' '+s.id+' '+s.ext.join(' '))).map(s=>{
     const count=retroList().filter(g=>g.system===s.id).length;
     const onboard=s.id==='nes'||s.id==='gb'||s.internalOnly;
     const found=romApps(s).find(a=>a.native);
     const state=onboard?'Eingebaut':found?found.name+(found.id==='retroarch'?' · Core prüfen':' erkannt'):s.cores[0]||'Extern';
     return '<button class="system-card" data-action="retro:system:'+s.id+'"><small>'+esc(s.group)+'</small><strong>'+esc(s.name)+'</strong><span>'+esc(state)+(count?' · '+count+' Spiele':'')+'</span></button>';
   }).join('')||'<p class="empty">Kein System gefunden.</p>';
 }
 const games=[...carts,...nativeGames].filter(a=>visibleText(a.name+' '+system(a.system).name));
 return games.map(a=>tile(a,false)).join('')||(query?'<p class="empty">Kein Spiel gefunden.</p>':'');
}
function retroShelf(){
 const header=tab===6?'<div class="section"><h2>Game Store</h2>'+btn('page:2',ico('cloud')+' Ohne Konsole','link')+'</div>':'<div class="section"><h2>Retro</h2><div class="filters">'+['Spiele','Systeme','Emulatoren','Store'].map((name,i)=>btn('retro:tab:'+i,name,i===retroPage?'active':'')).join('')+'</div></div>';
 if(retroPage===1){
   const tags=['Alle',...new Set(profiles.map(s=>s.group))].map(g=>btn('retro:group:'+g,g,g===group?'active':'')).join('');
   return header+'<div class="tools">'+searchBox()+'<div class="filters categories">'+tags+'</div></div><div class="grid sysgrid" id="rom-grid">'+retroGrid()+'</div>';
 }
 if(retroPage===2){
   const em=catalog.filter(a=>a.kind==='Emulator'&&hub.compatible(a));
   return header+'<div class="tools">'+btn('retro:system:nes','NES · integriert','plain')+btn('retro:system:gb','Game Boy · integriert','plain')+btn('retro:system:chip8','CHIP-8','plain')+btn('retro:system:schip','SUPER-CHIP','plain')+'</div>'+(em.length?cards(em):'<p class="empty">Wähle unter Apps ein Beispielgerät für weitere Emulatoren.</p>');
 }
 if(retroPage===3){
   const tags=['Alle','Shops','PS1','PS2','Mario','Nintendo','Sammlungen'].map(g=>btn('retro:group:'+g,g,g===group?'active':'')).join('');
   return header+'<div class="tools">'+searchBox()+'<div class="filters categories">'+tags+'</div></div>'+
     '<div class="settings discover" id="rom-grid">'+discover()+'</div><p class="hint">Anmeldung und Kauf beim Anbieter · Spielbarkeit und Geräte vor dem Kauf prüfen.</p>';
 }
 const found=carts.length+nativeGames.length;
 const picks='<div class="system-picks">'+btn('retro:tab:3',ico('star')+' Zum Store')+btn('retro:starter','SD-Starterpaket')+[['psx','PS1 / PSX'],['ps2','PS2'],['n64','Nintendo 64']].map(([id,label])=>btn('retro:system:'+id,label)).join('')+btn('retro:tab:1','Alle '+systems.length+' Systeme '+ico('arrow'))+'</div>';
 const cover=(a,i)=>'<button data-action="run" data-item="'+a.id+'" data-cover="'+i+'" class="cover" style="--hi:'+a.hi+';--bg:'+a.bg+'"><div class="preview"></div><span class="caption"><strong>'+esc(a.name)+'</strong><small>'+esc(system(a.system).name)+' · Offline</small></span>'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+'</button>';
 const covers=bundled.slice(0,primary).map(cover).join('');
 const mini=bundled.slice(primary).map((a,i)=>cover(a,i+primary)).join('');
 const consoles=pack.map(a=>'<button class="cover" data-item="'+a.id+'" data-action="run" style="--bg:'+a.bg+';--hi:'+a.hi+'"><div class="preview"><img alt="" src="data:image/png;base64,'+a.shot+'"></div><span class="caption"><strong>'+esc(a.name)+'</strong><small>'+(a.system==='psx'?'PS1':'PS2')+' · Emulator</small></span>'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+'</button>').join('');
 return header+'<div class="retro-scroll"><div class="covers">'+covers+'</div><div class="tools">'+btn('retro:add','＋ Spiel hinzufügen','main')+btn('retro:card','SD-Karte'+(sd.busy?' …':sd.connected?' · '+sd.count:''),'plain')+btn('retro:rescan',ico('refresh')+' Neu laden','plain')+(found?searchBox():'')+'</div>'+picks+
 (clipped?'<p class="hint">Nur ein Teil der Dateien wird angezeigt. Hinweise in der Linux-Anleitung.</p>':'')+
 '<div class="grid library-rows" id="rom-grid">'+retroGrid()+'</div>'+
 '<h3 class="shelf-label">PlayStation <small>Mitgeliefert · externer Emulator nötig</small></h3><div class="covers ps-games">'+consoles+'</div>'+
 '<h3 class="shelf-label">CHIP-8 &amp; SUPER-CHIP <small>10 Community-Spiele und Leuchtfang</small></h3><div class="covers c8-games">'+mini+'</div></div>';
}
const previews=[];
function paintCovers(){
 let index=0;
 function preview(){
   const i=index++,box=stage.querySelector('[data-cover="'+i+'"] .preview');
   if(!box)return;
   try{
     if(!previews[i])previews[i]=Retro.preview(bundled[i]);
     box.appendChild(previews[i]);
   }catch{box.innerHTML=ico('pad')}
   if(index<bundled.length)requestAnimationFrame(preview);
 }
 requestAnimationFrame(preview);
}
stage.addEventListener('input',e=>{
 if(e.target.id==='book-search'){book.search(e.target.value);$('#book-grid').innerHTML=book.grid();return}
 if(e.target.id==='cloud-search'){
   cloudQuery=e.target.value;$('#cloud-grid').innerHTML=cloudCards();return;
 }
 if(e.target.id!=='retro-search')return;
 query=e.target.value;
 $('#rom-grid').innerHTML=retroGrid();
});
const hub=window.ZHub({host:()=>host,catalog,get,btn,esc,ico,dialog,close,run,openExternal,logged,show,refresh,render,read,write});
const book=window.ZLibrary({get,catalog,mobile:()=>apc,host:()=>host,hub,btn,esc,ico,dialog,close,run,openExternal,logged,show,refresh,render,
 byIds,tile,items:()=>({apps,roms:retroList(),clients:catalog.filter(a=>supported(a)&&!['Katalog','Stream','Titel'].includes(a.kind)&&(a.kind!=='Plattform'||hub.native(a))&&(a.kind!=='Tipp'||(android&&a.available)))}),
 systems:system,favorites:()=>fav,history:()=>recent,changePage,selectFilter:i=>{filter=i;book.reset();render()}});
let pcOpen=false,pcReturn=7;
const apc=window.ZAndroidPC({host:()=>host,android,hub,get,read,write,btn,esc,ico,dialog,close,render,refresh,show,logged,
 active:()=>pcOpen==='android',enter:()=>{if(!pcOpen)pcReturn=tab;pcOpen='android';tab=7;render();$('#frame').scrollTop=0},
 leave:()=>{pcOpen=false;tab=pcReturn;render();$('#frame').scrollTop=0}});
const pc=window.ZPC({host:()=>host,hub,btn,esc,ico,dialog,close,run,call:hostAPI,refresh,render,show,logged,
 active:()=>pcOpen===true,enter:()=>{if(!pcOpen)pcReturn=tab;pcOpen=true;tab=7;render();$('#frame').scrollTop=0},
 leave:library=>{pcOpen=false;tab=library?1:pcReturn;if(library){book.reset();filter=4}render();$('#frame').scrollTop=0}});
const updates=window.ZUpdates({host:()=>host,android,call:hostAPI,open:id=>run(id),read,write,dialog,close,toast:show,
 allowed:()=>modal.hidden&&!window.jetInput&&!Retro.active,online:()=>{clock();return online}});
function settings(){
 const row=(id,ic,title,detail)=>btn(id,ico(ic)+'<span>'+title+'<small>'+detail+'</small></span>'+ico('arrow'),'row');
 return '<div class="section"><h2>System</h2><span>'+platform()+' · ZOCKO 0.7.0</span></div><div class="settings">'+row('update:show','refresh','Updates',updates.label())+(host==='linux'||host==='browser'?row('console','home',consoleSession?'ZOCKO-Sitzung':'Konsolenmodus',consoleSession?'Super + Z für das Hauptmenü':'Als Linux-Sitzung anmelden'):'')+(host==='linux'?row('screen','xbox','Xbox-Streaming',read('streamWindow',true)?'Eigenes Chromium-Fenster':'Standardbrowser'):'')+(apc.allowed()?row('apc:open','proton','Windows-Spiele','GameNative und Winlator'):'')+(pc.allowed()?row('pc:open','proton','Linux-PC einrichten','Steam, Proton, Heroic und Wine'):'')+row('device','tune','Gerätetest','Display, Video und Netzwerk')+row('mapping','pad','Tasten belegen','Steuerung für dein Gerät anpassen')+row('test','pad','Controller testen','Tasten und Steuerkreuz prüfen')+row('help','info','Hilfe & Bedienung','Touch, Gamepad und Tastatur')+(android?row('os','gear','Android-Einstellungen','WLAN, Bluetooth und Apps')+row('homepick','home','Start-App auswählen','Android-Startbildschirm ändern'):'')+row('refresh','refresh','Bibliothek neu laden','Apps und Verbindung aktualisieren')+row('reset','star','Favoriten & Verlauf','Gespeicherte Einträge löschen')+row('about','info','Über ZOCKO','Version und Lizenzen')+(host==='browser'?'':row('leave','exit',consoleSession?'Sitzung beenden':'ZOCKO verlassen',consoleSession?'Abmelden und zur Anmeldung zurück':'Zurück zum System'))+'</div>';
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
function preferred(){return stage.querySelector('.pc-head button,[data-action="run"],.row,.system-card')||stage.querySelector('button.active,button')||$('nav .active')}
function render(keep=false){
 const prev=selection,old=prev?.dataset.action,id=idOf(prev),pos=($('.pc-scroll')||$('.hub-grid')||$('.retro-scroll')||$('.grid')||$('.discover'))?.scrollTop||0;
 $('#tabs').innerHTML=order.map(i=>btn('page:'+i,tabs[i],i===tab?'active':'')).join('');
 stage.innerHTML=pcOpen==='android'?apc.view():pcOpen?pc.view():tab===7?hub.view():tab===0?home():tab===3?settings():(tab===4||tab===6)?retroShelf():shelf();
 updates.refresh();
 if(tab===4&&retroPage===0)paintCovers();
 $('footer').innerHTML='<div class="mini">'+(tab===3||pcOpen?'ZOCKO · 0.7.0':'Gedrückt halten für Favoriten')+'</div><div class="legend">'+(tab===3||pcOpen?'':btn('pin','<kbd>X</kbd>Favorit'))+btn('back','<kbd>B</kbd>Zurück')+btn('ok','<kbd class="yes">A</kbd>Auswählen')+'</div>';
 const scrollView=$('.pc-scroll')||$('.hub-grid')||$('.retro-scroll')||$('.grid')||$('.discover');if(keep&&scrollView)scrollView.scrollTop=pos;
 const next=keep&&buttons().find(x=>x.dataset.action===old&&idOf(x)===id);
 choose(next||preferred(),false);
}
function dialog(title,content,options=[['dismiss','Schließen']],special=''){
 if(modal.hidden)returnTarget=selection;
 modal.innerHTML='<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title"><h2 id="modal-title">'+esc(title)+'</h2><p>'+esc(content)+'</p>'+special+'<div class="actions">'+options.map(([id,n],i)=>btn(id,esc(n),i?'plain':'main')).join('')+'</div></div>';
 modal.hidden=false;$('#frame').inert=true; choose(modal.querySelector('button'),false)
}
function close(){
 sdPopup=false;controller.cancel();modal.hidden=true;modal.innerHTML='';testing=false;$('#frame').inert=false;choose(returnTarget?.isConnected?returnTarget:preferred(),false)
}
function changePage(i){pcOpen=false;book.reset();tab=i;cloudPage=1;cloudQuery='';filter=0;retroPage=i===6?3:0;group='Alle';query='';render();$('#frame').scrollTop=0}
function pin(id){
 const a=get(id);if(!a)return show('Wähle zuerst ein Spiel oder eine App aus.');
 const like=!fav.includes(id);fav=like?[id,...fav]:fav.filter(v=>v!==id);
 write('favorites',fav);render(true);show(a.name+(like?' als Favorit gespeichert':' aus Favoriten entfernt'))
}
function logged(id){recent=[id,...recent.filter(x=>x!==id)].slice(0,30);write('recent',recent)}
let sd={connected:false,busy:false,count:0},sdTimer=null,sdPopup=false;
const romApps=(s,game)=>s.emulators.map(get).filter(a=>supported(a)&&!(game?.ext==='elf'&&a.id==='retroarch'));
function showSD(){
 sdPopup=true;
 const state=sd.busy?'Ordnerauswahl oder Suche läuft …':sd.connected?'Ordner verknüpft · '+sd.count+' Spiele':'Noch kein Ordner verknüpft.';
 const advice=host==='browser'?'In der Browserfassung kannst du eigene NES-, Game-Boy-, CHIP-8- und SUPER-CHIP-Dateien importieren. Für den gesamten Ordner nutze die Android- oder Linux-App.':'Wähle den Ordner ZOCKO/ROMs auf deiner Speicherkarte. Darunter liegen z. B. psx, ps2 und n64. Die Originale bleiben auf der Karte.';
 const actions=host==='browser'||sd.busy?[]:[['retro:sd:pick','Ordner wählen']];
 if(sd.connected&&!sd.busy)actions.push(['retro:sd:rescan','Neu suchen'],['retro:sd:unlink','Trennen']);
 if(!sd.busy)actions.push(['retro:starter','Starterpaket']);
 dialog('SD-Karte',state+' '+(sd.error||'')+' '+advice,[...actions,['dismiss','Schließen']]);
}
function showStarter(){
 sdPopup=false;
 const actions=[['retro:export','ZIP speichern']];
 if(host!=='browser')actions.push(['retro:card','SD-Karte']);
 actions.push(['dismiss','Zurück']);
 dialog('SD-Starterpaket','Enthält 18 Spiele für PS1, PS2, NES, Game Boy und CHIP-8. Entpacke die ZIP auf der Karte oder im Gerätespeicher. Wähle in der Android- oder Linux-App unter SD-Karte den Ordner ZOCKO/ROMs. Für PS1 und PS2 brauchst du einen passenden externen Emulator.',actions);
}
function exportStarter(){
 close();
 try{
   if(android){
     if(!android.sd('starter'))show('Speichern ist gerade nicht verfügbar.');
     return;
   }
   const link=document.createElement('a');
   const bytes=Uint8Array.from(atob(window.ZStarter.data),c=>c.charCodeAt(0));
   const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));
   link.href=url;link.download=window.ZStarter.name;document.body.append(link);link.click();link.remove();
   setTimeout(()=>URL.revokeObjectURL(url),60000);
 }catch{show('Starterpaket konnte nicht gespeichert werden.')}
}
function trackSD(){
 clearTimeout(sdTimer);
 if(!sd.busy)return;
 sdTimer=setTimeout(async()=>{
   try{
     if(host==='linux')sd=(await hostAPI('sd')).sd;
     else if(android)sd=JSON.parse(android.apps()).sd||sd;
     if(!sd.busy){
       await refresh();
       if(!Retro.active&&!window.jetInput){
         if(modal.hidden)render(true);
         else if(sdPopup){close();render(true);showSD()}
       }
     }
     else trackSD();
   }catch{show('Speicherkarte konnte nicht gelesen werden.')}
 },900);
}
async function sdAction(sub){
 if(sub==='unlink'){
   sdPopup=false;
   return dialog('Ordner trennen?','Nur die Verknüpfung wird entfernt. Deine Spiele bleiben auf der Karte.',[['dismiss','Abbrechen'],['retro:sd:disconnect','Trennen']]);
 }
 if(!['pick','rescan','disconnect'].includes(sub))return;
 try{
   if(android){
     if(!android.sd(sub))return show('Die Ordnerauswahl ist gerade nicht verfügbar.');
   }else if(host==='linux'){
     const res=await hostAPI('sd',{action:sub});
     if(!res.ok)return dialog('SD-Karte',res.error||'Kein Dateimanager gefunden.');
     sd=res.sd;
   }
   close();
   await refresh();
   if(!Retro.active&&!window.jetInput)render(true);
   trackSD();
   if(sub==='disconnect'&&!android)show('Ordner getrennt.');
   else if(host==='linux'&&sub==='pick')showSD();
 }catch{show('Die Speicherkarte konnte nicht geöffnet werden.')}
}
function inspectSystem(s){
 if(!s)return;
 const path=host==='linux'?' Ordner ~/ZOCKO/ROMs/'+s.id+'/':'';
 const core=s.emulators.includes('retroarch')?' RetroArch mit '+s.cores.join(' oder ')+'.':'';
 const options=[];
 const start=bundled.find(a=>a.system===s.id);
 if(start)options.push(['retro:launch:'+start.id,start.name+' spielen']);
 if(s.id==='nes'||s.id==='gb'||s.internalOnly)options.push(['retro:import:'+s.id,'Intern importieren']);
 if(s.internalOnly)return dialog(s.name,'Integriert. Öffne eine eigene .'+s.ext[0]+'-Datei mit 2 bis 3584 Byte. Die Pause zeigt die Steuerung.',[...options,['dismiss','Zurück']]);
 if(host!=='browser')options.push(['retro:pick:'+s.id,android?'Extern verknüpfen':'Spieleordner öffnen']);
 for(const a of romApps(s))options.push(['retro:launch:'+a.id,a.name+(a.available?' öffnen':' einrichten')]);
 options.push(['dismiss','Zurück']);
 dialog(s.name,'Dateien mit '+s.ext.map(x=>'.'+x).join(', ')+'.'+path+core+' Je nach Spiel kann eigene Firmware nötig sein.'+
   (s.id==='gb'?' Intern läuft der klassische Game Boy ohne Ton.':s.id==='nes'?' Der interne Emulator liest .nes.':'')+
   (android?' Mehrteilige Spiele im Emulator als Ordner öffnen.':''),options);
}
function romMenu(a){
 const s=system(a.system),options=[],packed=a.id.startsWith('pack:');
 if(a.id.startsWith('cart:')||(['nes','gb'].includes(s.id)&&a.internal!==false))
   options.push(['retro:play:'+a.id,'Intern spielen']);
 if(packed||a.id.startsWith('rom:'))for(const em of romApps(s,a))options.push([em.available?'retro:via:'+em.id+':'+a.id:'retro:launch:'+em.id,em.name+(em.available?' starten':' einrichten')]);
 if(packed){
   options.push(['retro:starter','ZIP für SD-Karte'],['dismiss','Zurück']);
   return dialog(a.name,s.name+' · '+a.description+' Für den Start brauchst du einen externen Emulator. '+(host==='browser'?'In der Browserfassung kannst du das SD-Paket speichern.':'Falls der Dateistart nicht klappt, entpacke das SD-Paket und öffne das Spiel im Emulator.'),options);
 }
 if(a.id.startsWith('cart:')||(android&&a.source!=='sd'))options.push(['retro:forget:'+a.id,'Entfernen']);
 options.push(['dismiss','Zurück']);
 const where=a.id.startsWith('cart:')?'Interne Kopie auf diesem Gerät':a.source==='sd'?'SD-Karte':'Lokale Datei';
 dialog(a.name,s.name+' · '+where+(a.available===false?' · Zugriff abgelaufen. Bitte die Datei erneut auswählen.':
   (a.ext==='elf'?' · PS2-Programm. Bei Bedarf direkt im Emulator laden.':
    a.ext==='exe'?' · PS-X EXE. Öffne die Datei im PS1-Emulator.':
    a.id.startsWith('rom:')&&s.emulators.includes('retroarch')?' · Core '+s.cores.join(' / '):'')),options);
}
async function startCart(a){
 try{
   let bytes;
   if(a.id.startsWith('rom:')){
     const data=android?android.cart(a.id):(await hostAPI('cart',{id:a.id})).data;
     if(!data)throw Error('Keine Datei');
     bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
     const hash=await crypto.subtle.digest('SHA-256',bytes);
     a={...a,saveId:'cart:'+Array.from(new Uint8Array(hash),c=>c.toString(16).padStart(2,'0')).join('')};
   }else if(!a.port)bytes=await Retro.unpack(a);
   if(!modal.hidden)close();
   if(Retro.active||window.jetInput)return;
   Retro.start(a,bytes,error=>{
     $('#frame').inert=false;render(true);
     if(error)dialog('Emulation gestoppt',error);
   });
   $('#frame').inert=true;logged(a.id);
 }catch{dialog(a.name,'Der interne Emulator konnte die Spieldatei nicht laden. Prüfe Format und Kompatibilität. Über Systeme kannst du einen externen Emulator auswählen.')}
}
async function openExternal(id,url){
 if(url&&!online){dialog('Keine Verbindung','Verbinde dein Gerät mit dem Internet. Die mitgelieferten Spiele funktionieren auch offline.');return false}
 if(android)return android.launch(id);
 if(host==='linux'){
   if(read('streamWindow',true)&&(get(id)?.kind==='Stream'||['xboxremote','xbox_all','xbox'].includes(id)))id='screen:'+id;
   const res=await hostAPI('launch',{id});
   if(!res.ok)throw Error(res.error);
   return true;
 }
 if(url&&url.startsWith('https://')){
   const link=document.createElement('a'); link.rel='noreferrer noopener';link.target='_blank';link.href=url;document.body.append(link);link.click();link.remove();return true;
 }
 return false;
}
function setup(a){
 const url=host==='android'?a.setup:a.linux?.setup||a.setup;
 const options=url?[['retro:setup:'+a.id,host==='android'&&url.includes('play.google.com')?'Google Play':'Anleitung öffnen']]:[];
 dialog(a.name,a.info+' '+(host==='browser'?'Für lokale Apps ist die ZOCKO-Version für Linux oder Android nötig.':'Installiere oder öffne die passende App und lade die Liste danach neu.'),[...options,['dismiss','Schließen']]);
}
async function run(id){
 const a=get(id);if(!a)return;
 if(a.pcLink)return apc.play(id);
 if(id.startsWith('wine:'))return pc.play(id);
 if(id==='jet'){
   logged(id);$('#frame').inert=true;window.jetStart(()=>{$('#frame').inert=false;render(true)});return;
 }
 if(a.kind==='Stream'&&(tab===2||tab===0||tab===1&&filter===5))return retroAction('cloudplay:'+id);
 if(tab===0&&id.startsWith('cart:'))return startCart(a);
 if(a.system)return a.data||a.port?startCart(a):romMenu(a);
 if(book.known(a)&&(a.kind==='Titel'||tab===1||tab===0)){
   if(a.localId&&!(tab===1&&filter===5))return book.start(a);
   return book.details(a);
 }
 if(a.kind==='Plattform'&&!hub.native(a))return hub.details(a);
 if(a.kind==='Tipp'||a.kind==='Spiele')return pickInfo(a);
 if(a.kind==='Stream')return book.details(a);
 if(a.kind==='Emulator'&&host==='browser'&&hub.compatible(a))return hub.details(a);
 clock();
 if(a.url&&!online&&!hub.native(a))return openExternal(id,a.url);
 if(!a.url&&!a.available&&!id.startsWith('pkg:'))return setup(a);
 try{
   if(await openExternal(id,hub.native(a)?null:a.url))return logged(id);
 }catch(e){if(a.url)return dialog(a.name,e.message||'Start fehlgeschlagen.')}
 if(a.info)return setup(a);
 dialog(a.name,'Der Start ist fehlgeschlagen. Prüfe, ob die App noch installiert ist.');
}
async function via(a,em){
 if(!a||!em||!romApps(system(a.system),a).includes(em))return;
 let why='Diese App nimmt den Dateilink nicht an. Öffne das Spiel direkt im Emulator und erlaube dort den Zugriff auf den Spieleordner.';
 try{
   const res=android?{ok:android.play(a.id,em.id)}:await hostAPI('rom',{id:a.id,emulator:em.id});
   if(res.ok){logged(a.id);close();return}
   if(res.error)why=res.error;
 }catch{}
 dialog(em.name,why,[['retro:launch:'+em.id,'App öffnen'],['dismiss','Zurück']]);
}
async function removeGame(a){
 if(!a)return;
 try{
   if(a.id.startsWith('cart:'))await Retro.forget(a.id);
   else if(!android||a.source==='sd'||!android.forget(a.id))return show('Eintrag konnte nicht entfernt werden.');
   fav=fav.filter(f=>f!==a.id);recent=recent.filter(f=>f!==a.id);
   write('favorites',fav);write('recent',recent);close();await refresh();render();show('Aus der Bibliothek entfernt.');
 }catch{show('Fehler beim Entfernen.')}
}
async function retroAction(cmd){
 const [op,...parts]=cmd.split(':'),arg=parts.join(':'),a=get(arg);
 switch(op){
  case 'tab':retroPage=+arg;group='Alle';query='';return render();
  case 'group':group=arg;render();choose($('.categories .active'));return;
  case 'guide':{
    const kind=tab===2?'Cloud':'Remote';
    return dialog(kind==='Cloud'?'Cloud Gaming':'Remote Play','Wähle einen Dienst für die Einrichtung.',[...catalog.filter(t=>t.kind===kind).map(t=>['retro:info:'+t.id,t.name]),['dismiss','Zurück']]);
  }
  case 'installed':
    close();await refresh();book.reset();tab=1;filter=2;retroPage=0;query='';return render();
  case 'cloudplay':
  case 'source':
    if(!['Tipp','Spiele','Stream'].includes(a?.kind))return;
    close();clock();
    try{
      if(await openExternal(a.id,a.kind==='Stream'?a.url:android&&a.available?null:a.url)){logged(a.id);return}
      if(modal.hidden)show('Angebot konnte nicht geöffnet werden.');
    }catch{show('Angebot konnte nicht geöffnet werden.')}
    return;
  case 'info':return dialog(a.name,a.info,[['retro:launch:'+arg,'Öffnen'],['dismiss','Zurück']]);
  case 'sd':return sdAction(arg);
  case 'card':return showSD();
  case 'starter':return showStarter();
  case 'export':return exportStarter();
  case 'system':if(!modal.hidden)close();return inspectSystem(system(arg));
  case 'launch':if(!modal.hidden)close();return run(arg);
  case 'setup':
    close();
    try{if(!await openExternal('setup:'+arg,android?a.setup:a.linux?.setup||a.setup))show('Einrichtung nicht verfügbar.')}
    catch(e){show(e.message||'Einrichtung fehlgeschlagen.')}return;
  case 'add':return dialog('Spiel hinzufügen','Kopiere eigene .nes- oder .gb-Dateien in ZOCKO oder wähle für andere Formate das System. Nutze nur Spiele, für die du die nötigen Rechte hast.',[['retro:import:all','Spieldateien auswählen'],['retro:systems','Andere Systeme'],['retro:card','SD-Karte'],['dismiss','Zurück']]);
  case 'systems':close();tab=4;retroPage=1;return render();
  case 'import':{
    const input=$('#import-cart');input.accept=arg==='all'?'.nes,.gb,.ch8,.sc8':'.'+(system(arg)?.ext[0]||arg);input.value='';
    if(!modal.hidden)close();
    input.click();return;
  }
  case 'rescan':
    if(sd.connected&&!sd.busy)return sdAction('rescan');
    await refresh();render(true);return show('Bibliothek aktualisiert.');
  case 'pick':{
    close();
    if(android){if(!android.pick(arg))show('Dateiauswahl fehlgeschlagen.')}
    else if(host==='linux')try{
      const res=await hostAPI('folder',{system:arg});
      show(res.ok?'Dateien ablegen, dann unter Spiele neu laden.':res.error);
    }catch{show('Spieleordner nicht erreichbar.')}
    tab=4;retroPage=0;query='';return render();
  }
  case 'via':return via(get(parts.slice(1).join(':')),get(parts[0]));
  case 'play':return startCart(a);
  case 'forget':return dialog('Eintrag entfernen?',arg.startsWith('cart:')?'Die interne Kopie und ihr ZOCKO-Spielstand werden gelöscht. Die Originaldatei bleibt erhalten.':'Die Datei bleibt erhalten. Nur die Verknüpfung wird entfernt.',[['dismiss','Abbrechen'],['retro:confirm:'+arg,'Entfernen']]);
  case 'confirm':return removeGame(a);
 }
}
$('#import-cart').addEventListener('change',async e=>{
 const files=Array.from(e.target.files||[]);if(!files.length)return;
 let ok=0;
 for(const f of files.slice(0,40)){
   try{await Retro.add(f);ok++}catch{}
 }
 await cartridges();tab=4;retroPage=0;query='';render();
 if(ok!==files.length)dialog('Import',ok+' von '+files.length+' übernommen. Pro Auswahl bis zu 40 unkomprimierte .nes-, .gb-, .ch8- oder .sc8-Dateien. Prüfe Dateiformat, Speicherplatz und Schreibzugriff. Für weitere Formate nutze einen externen Emulator.');
 else show(ok+' eingelesen. Doppelte Dateien werden nur einmal angezeigt.');
});
function back(){
 if(!modal.hidden)return close();
 if(pcOpen==='android')return apc.action('back');
 if(pcOpen)return pc.action('back');
 if(tab===4&&retroPage!==0){retroPage=0;query='';return render()}
 if(tab!==0)return changePage(0);
 if(host!=='browser')return act('leave');
 choose(preferred())
}
async function act(action,el){
 const id=idOf(el);
 if(!action)return;
 if(action==='mapping')return controller.setup();
 if(action.startsWith('apc:'))return apc.action(action.slice(4));
 if(action.startsWith('pc:'))return pc.action(action.slice(3));
 if(action.startsWith('book:'))return book.action(action.slice(5));
 if(action.startsWith('hub:'))return hub.action(action.slice(4));
 if(action.startsWith('update:'))return updates.action(action.slice(7));
 if(action.startsWith('cloud:'))return cloudAction(action.slice(6));
 if(action.startsWith('pad:'))return controller.act(action);
 if(action.startsWith('retro:'))return retroAction(action.slice(6));
 if(action.startsWith('page:'))return changePage(+action.slice(5));
 if(action.startsWith('filter:')){book.reset();filter=+action.slice(7);render();choose($('.filters .active'),false);return}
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
  case 'help':return dialog('So spielst du','Tippe auf ein Spiel. Langes Drücken oder X speichert es als Favorit. Bis zu fünf Apps oder Dienste erscheinen im Schnellstart. Mit L/R oder Q/E wechselst du den Bereich. In Retro wechseln die Trigger die Unterseiten. In den integrierten Emulatoren öffnet L oder Esc die Pause. Start ist Enter, Select ist die Leertaste. Pfeiltasten bewegen die Auswahl, A oder Enter startet, B oder Esc führt zurück. Für Cloud-Spiele brauchst du Internet und gegebenenfalls ein Konto beim Anbieter. Dort gelten dessen Spiel- und Geräteanforderungen.');
  case 'reset':return dialog('Einträge löschen?','Favoriten und Verlauf werden auf diesem Gerät geleert. Dein Jetstrom-Rekord bleibt erhalten.',[['dismiss','Abbrechen'],['clear','Löschen']]);
  case 'clear':fav=[];recent=[];write('favorites',[]);write('recent',[]);close();render(true);show('Einträge gelöscht');return;
  case 'about':return dialog('ZOCKO 0.7.0','Testversion für '+platform()+'. Spiel und Menü funktionieren lokal. Cloud-Angebote öffnen im Browser oder in einer installierten App. Anmeldedaten bleiben beim jeweiligen Anbieter. ZOCKO unter MIT, JSNES unter Apache 2.0, Game-Boy-Emulator unter ISC und Schriften unter SIL OFL 1.1.',[['dismiss','Schließen'],['licenses','Lizenzen']]);
  case 'licenses':return dialog('Lizenzen','ZOCKO · JSNES · Game Boy · Space Grotesk · Racing Sans One',[['dismiss','Schließen']],'<pre style="font:inherit;font-size:.81em;white-space:pre-wrap;max-height:40vh;overflow:auto">'+esc($('#license').content.textContent)+'</pre>');
  case 'console':return dialog('ZOCKO als Linux-Sitzung',consoleSession?'Du bist im Konsolenmodus. Mit Super + Z holst du ZOCKO zurück. Alt + Tab wechselt zwischen Spielen und Programmen. Über System kannst du dich abmelden. Speichere vorher alle Spielstände.':'Installiere auf deinem Linux-PC das Debian-Paket mit Openbox. Melde dich ab und wähle auf dem X11-Anmeldebildschirm ZOCKO als Sitzung. Dein anderer Desktop bleibt auswählbar. Im Browser wird nur die Oberfläche gezeigt.',[['dismiss','Schließen']]);
  case 'screen':return dialog('Xbox-Streaming','Im eigenen Fenster bleiben Xbox-Konto und Cookies in einem separaten Chromium-Profil. Der Standardbrowser verwendet sein eigenes Profil. Melde dich auf gemeinsam genutzten Geräten bei Xbox ab.',[['screen-app','Eigenes Fenster'],['screen-web','Standardbrowser'],['dismiss','Abbrechen']]);
  case 'screen-app':case 'screen-web':write('streamWindow',action==='screen-app');close();render(true);return;
  case 'leave':
    if(pc.working()||apc.busy())return dialog('Vorgang läuft','Warte den aktuellen Installations- oder Startvorgang ab, bevor du ZOCKO beendest.');
    if(consoleSession)return dialog('ZOCKO-Sitzung beenden?','Du wirst abgemeldet. Offene Spiele und Programme werden geschlossen. Speichere deine Daten und warte laufende Installationen ab.',[['dismiss','Bleiben'],['quit','Abmelden']]);
    return dialog('ZOCKO verlassen?',android?'Android schließt die App. Falls ZOCKO deine Start-App ist, wähle unter System zunächst einen anderen Startbildschirm.':'Die lokale Oberfläche wird geschlossen.',[['dismiss','Bleiben'],['quit','Verlassen']]);
  case 'quit':close();if(android)android.exit();else if(host==='linux'){try{await hostAPI('exit',{})}catch{}}return;
 }
}
let held=null, longTimer, prevent=false;
function stopHold(){clearTimeout(longTimer);held=null}
document.addEventListener('pointerdown',e=>{
 document.body.classList.remove('keys');prevent=false;
 const b=e.target.closest('button');
 if(!b||window.jetInput||Retro.active||b.closest('#console'))return;
 if(!b.closest('footer'))choose(b,false);
 if(idOf(b)&&(b.dataset.action==='run'||b.dataset.action.startsWith('hub:details:'))){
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
 if(window.jetInput||Retro.active||b?.closest('#console'))return;
 if(b&&(modal.hidden||modal.contains(b)))act(b.dataset.action,b);
 else if(e.target===modal)close()
});
function move(key){
 const box=b=>{const r=b.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]};
 if(!selection)return;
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
window.padNotice=show;
const keyUp=key=>Retro.active?.key(key,false);
window.padBack=()=>Retro.active?Retro.active.key('menu',true):keyDown('b');
const keyDown=key=>{
 if(Retro.active)return Retro.active.key(key,true);
 if(window.jetInput){window.jetInput(key);return}
 document.body.classList.add('keys');
 if(testing&&key!=='b'){$('.testkey').textContent=({up:'↑ Oben',down:'↓ Unten',left:'← Links',right:'→ Rechts'})[key]||key.toUpperCase();return}
 if(key==='b')return back();
 if(!selection?.isConnected)choose(preferred());
 if(key==='a'){prevent=false;return selection.click()}
 if(['up','down','left','right'].includes(key))return move(key);
 if(!modal.hidden)return;
 if(key==='l'||key==='r')return changePage(order[(order.indexOf(tab)+(key==='r'?1:-1)+order.length)%order.length]);
 if(tab===1&&['lt','rt'].includes(key)){
   const tabs=[0,2,4,5,1,3];filter=tabs[(tabs.indexOf(filter)+(key==='rt'?1:5))%6];book.reset();return render();
 }
 if(pcOpen&&['lt','rt'].includes(key))return;
 if(tab===7&&['lt','rt'].includes(key))return hub.step(key==='rt'?1:-1);
 if(tab===2&&['lt','rt'].includes(key))return cloudAction((cloudPage+(key==='rt'?1:2))%3);
 if(tab===6&&['lt','rt'].includes(key)){
   const groups=[...stage.querySelectorAll('.categories button')],i=groups.findIndex(b=>b.classList.contains('active'));
   return groups[(i+(key==='rt'?1:-1)+groups.length)%groups.length]?.click();
 }
 if(tab===4&&['lt','rt'].includes(key))return retroAction('tab:'+((retroPage+(key==='rt'?1:3))%4));
 if(key==='x')return pin(idOf(selection));
 if(key==='start')return changePage(3);
 if(key==='y'){pcOpen=false;book.reset();tab=1;filter=1;return render()}
 if(key==='select')return act('help')
};
const retroKeys={Escape:'menu',Enter:'start',' ':'select',z:'a',x:'b'};
document.addEventListener('keyup',e=>{if(Retro.active)keyUp(retroKeys[e.key]||map[e.key])});
const map={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'a',' ':'a',Escape:'b',Backspace:'b',x:'x',y:'y',a:'a',b:'b',q:'l',e:'r',F1:'select'};
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.target.matches('.apc-fields select'))return;
 if(e.target.matches('input')){
   if(e.target.matches('.apc-fields input')){
     if(e.key==='Enter'||e.key==='Escape'){e.preventDefault();e.target.blur();if(e.key==='Enter')act('apc:save')}
     return;
   }
   if(e.key==='Escape'||e.key==='Enter'){e.target.blur();choose(preferred())}
   return;
 }
 if(Retro.active){
   const code=retroKeys[e.key]||map[e.key];
   if(code){e.preventDefault();if(!e.repeat)keyDown(code)}
   return;
 }
 const key=map[e.key];if(!key)return;
 e.preventDefault();if(!e.repeat||key.length>2)keyDown(key)
});
document.addEventListener('focusin',e=>{if(!Retro.active&&e.target.matches('button')&&!e.target.closest('footer'))choose(e.target,false)});
const controller=ZPad.create({android:!!android,down:keyDown,up:keyUp,dialog,close,show,
 isGame:()=>!!Retro.active||!!window.jetInput,isTest:()=>testing});
window.padKey=(key,profile)=>controller.input(key,true,profile);
window.padKeyUp=(key,profile)=>controller.input(key,false,profile);
let refreshTimer;
window.padResume=()=>{clearTimeout(refreshTimer);clock();refreshTimer=setTimeout(async()=>{
 await refresh();updates.poll();
 if(!modal.hidden||window.jetInput||Retro.active)return;
 if(document.activeElement?.id==='book-search')$('#book-grid').innerHTML=book.grid();
 else if(!document.activeElement?.matches('input'))render(true)},100)};
function previewRoute(){
 if(android||host!=='browser'||window.jetInput||Retro.active||!modal.hidden)return;
 if(location.hash==='#windows'){hub.preview('android');changePage(7);apc.action('open');return}
 if(location.hash==='#linux'){hub.preview('pc');changePage(7);pc.action('open');return}
 const match=/^#(start|cloud|apps|bibliothek|installieren|remote|konten|retro)(?:\/(android|pc|pi|web))?$/.exec(location.hash);
 if(match){
   hub.preview(match[2]);changePage(({start:0,cloud:2,apps:7,bibliothek:1,installieren:1,remote:5,konten:7,retro:4})[match[1]]);
   if(match[1]==='installieren'){filter=4;render()}
   if(match[1]==='konten')book.action('accounts');
 }
}
window.addEventListener('hashchange',previewRoute);
clock();render();previewRoute();
$('#file-preview')?.remove();
window.padResume();
setInterval(updates.poll,300000);
window.addEventListener('online',updates.poll);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)updates.poll()});
window.addEventListener('focus',()=>{if(host==='linux'){if(pcOpen)pc.scan();else window.padResume()}});
setInterval(clock,20000);
window.addEventListener('online',clock);window.addEventListener('offline',clock);
})();
