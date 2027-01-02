/* GALAXIO — device-local launcher. No external content or passwords in our view. */
(()=>{
'use strict';
const $=q=>document.querySelector(q);
const stage=$('#stage'), modal=$('#popup'), android=window.Pad, art=$('#art').innerHTML;
const esc=s=>String(s).replace(/[&"'<>]/g,c=>({'&':'&amp;','"':'&quot;',"'":'&#39;','<':'&lt;','>':'&gt;'}[c]));
const symbols={
  globe:'<circle cx="12" cy="12" r="10"/><ellipse cx="12" cy="12" rx="4" ry="10"/><path d="M2 12h20"/>',
  proton:'<ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-40 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(40 12 12)"/><circle cx="12" cy="12" r="1"/>',
  heroic:'<path d="M4 5l8-3 8 3v7q0 6-8 10-8-4-8-10zM9 8v7m6-7v7m-6-4h6"/>',
  wine:'<path d="M6 3h12l1 6a7 7 0 0 1-14 0L6 3zM6 9q3-2 6 0t6 0m-6 7v5m-4 0h8"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  stop:'<rect x="5" y="5" width="14" height="14" rx="1" fill="currentColor"/>',
  more:'<path stroke-width="4" d="M4 12h.1m7.9 0h.1m7.9 0h.1"/>',
  find:'<circle cx="10" cy="10" r="7.5"/><path d="M16 16l6 6"/>',
  squares:'<path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"/>',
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
const profiles=systems;
const profilesById=new Map(profiles.map(s=>[s.id,s]));
const system=id=>id==='zocko'?{id,name:'GALAXIO'}:profilesById.get(id);
const bundled=window.ZGames.map((a,i)=>({...a,id:'demo:'+a.id,kind:'Offline',available:true,
 bg:['#201760','#053549','#4d1849','#193720'][i],hi:['#694abb','#098eaa','#ce3e88','#648c43'][i]}));
for(const a of [
 {port:'wolkensaat',name:'Wolkensaat',bg:'#193655',hi:'#239691',description:'Erreiche die Windblume in drei Himmelsgärten. Links und rechts laufen, A springen, nochmals A für einen Luftsprung und B zum Gleiten. Start bringt dich zum letzten Leuchtstein.'},
 {port:'bogenbucht',name:'Bogenbucht',bg:'#1d4162',hi:'#1aa777',description:'Fünf Minigolfbahnen. Links und rechts zielen, hoch und runter die Stärke ändern. Mit A schlagen und weitergehen, mit B den letzten Schlag zurücknehmen. Start beginnt die Bahn neu.'},
 {port:'kurvenwind',name:'Kurvenwind',bg:'#53233b',hi:'#cc5c39',description:'Schlage die Zielzeit auf drei Strecken. Linker Stick lenkt, RT gibt Gas, LT bremst. Alternativ links und rechts lenken, A oder hoch zum Beschleunigen, B oder runter zum Bremsen. Start wiederholt die Strecke. Nach dem Rennen geht es mit A weiter.'}
])bundled.push({...a,id:'demo:'+a.port,kind:'Offline',system:'zocko',available:true});
const primary=bundled.length;
for(const a of window.ZChipGames)bundled.push({...a,key:a.id,id:'demo:chip8:'+a.id,port:'chip8',kind:'Offline',system:'chip8',available:true,bg:'#19283d',hi:'#405c78'});
bundled.push({...window.ZSchipDemo,id:'demo:schip',port:'chip8',kind:'Offline',system:'schip',available:true,bg:'#241245',hi:'#914499'});
const pack=window.ZDiscs.map(a=>({...a,id:'pack:'+a.id,kind:'Spiel',bg:'#1e2140',hi:a.system==='psx'?'#4c43a3':'#17658a'}));
const base=[{id:'jet',name:'Jetstrom',kind:'Offline',bg:'#653369',hi:'#fc7537',available:true},...catalog];
const tabs=['Start','Bibliothek','Cloud','System','Retro','Remote','Store','Apps'],order=[0,1,4,2,6,5,7,3];
let retroPage=0,group='Alle',nativeGames=[],carts=[],query='',clipped=false;
const supported=a=>!!a&&(insideOnly()?!!a.url&&!blocked(a):a.url||host==='browser'||a.linux);
const insideOnly=()=>!!android||host==='browser'&&hub.profile().os==='android';
const blocked=a=>!!a&&(a.kind==='Emulator'||a.id==='antstream');
const nativeFormats={psx:['chd','bin','iso','pbp','exe'],ps2:['iso','chd','cso','isz','elf'],n64:['z64','n64','v64']};
let nativeSystems=new Set();
const nativeSystem=id=>!webplay.active()&&Object.hasOwnProperty.call(nativeFormats,id)&&(android?nativeSystems.has(id):insideOnly());
const playStationTitles=()=>pack.filter(a=>webplay.active()?webplay.uses(a.system):!insideOnly()||nativeSystem(a.system));
const retroList=()=>[...bundled,...playStationTitles(),...carts,...nativeGames];
const romStyle=a=>({...a,name:String(a.name).slice(0,128),kind:'Spiel',bg:'#21314c',hi:'#42568d'});
const read=(key,d)=>{try{return JSON.parse(localStorage.getItem('zocko.'+key))??d}catch{return d}};
const write=(key,v)=>{try{localStorage.setItem('zocko.'+key,JSON.stringify(v))}catch{}};
// Only retire the old store shortcuts. Other IDs can be temporarily missing
// while a game drive is offline or a different launcher version is active.
function readLibraryIds(key){
 const ids=read(key,[]);
 if(!Array.isArray(ids))return [];
 const current=ids.filter(id=>typeof id==='string'&&
   !/^(?:playfor_|play_(?:apps$|devices$|pc$|media_)|(?:app|shop)_(?:play|nintendo)$|pick_zara$|game_(?:unciv|clash|brawl)$)/.test(id)&&
   (!/^(?:pkg|droid):/.test(id)||window.ZAndroidPC.validPackage(id.split(':')[1])));
 if(current.length!==ids.length)write(key,current);
 return current;
}
let fav=readLibraryIds('favorites'), recent=readLibraryIds('recent'), tab=0,filter=0,selection=null,returnTarget=null;
let host=android?'android':'browser',apps=[],notice,testing=false,online=true;
const platform=()=>({android:'Android',browser:'Browser',linux:'Linux'})[host];
const all=()=>[...base,...apps,...book.local(),...retroList()];
// The fixed catalogue comes first in all(). Keep live references to its
// objects, so updating availability never requires rebuilding the index.
// Steam, ROM and removable entries can change between two menu actions.
const catalogueIndex=new Map();
for(const a of base)if(!catalogueIndex.has(a.id))catalogueIndex.set(a.id,a);
// Scans, imports and removals replace the ROM lists. Index each snapshot
// lazily so looking up a tile (including the controller footer) does not
// copy the entire collection. Preserve the first match as Array.find did.
const romIndexes=new WeakMap();
function findRetro(id){
 const list=typeof id==='string'&&(id.startsWith('rom:')?nativeGames:id.startsWith('cart:')?carts:null);
 if(!list)return retroList().find(a=>a.id===id);
 let index=romIndexes.get(list);
 if(!index){
   index=new Map();
   for(const a of list)if(!index.has(a.id))index.set(a.id,a);
   romIndexes.set(list,index);
 }
 return index.get(id);
}
const get=id=>catalogueIndex.get(id)||apps.find(a=>a.id===id)||
 book.local().find(a=>a.id===id)||findRetro(id);
const idOf=b=>b?.dataset.item;
const byIds=ids=>{const items=new Map(all().map(a=>[a.id,a]));return ids.map(id=>items.get(id)).filter(a=>a?.kind!=='Emulator').filter(a=>a&&supported(a)||a?.system||a?.kind==='Offline'||a?.isGame||a?.kind==='Titel'||a?.id.startsWith('pkg:'))};
const show=(s)=>{const e=$('#toast');clearTimeout(notice);e.textContent=s;e.hidden=false;notice=setTimeout(()=>e.hidden=true,2800)};
const attrib=s=>esc(s);
function clock(){
  let info={online:navigator.onLine,battery:-1};
  if(android)try{info=JSON.parse(android.status())}catch{}
  online=!!info.online;
  $('#signal').innerHTML=ico(online?'wifi':'offline');$('#signal').className=online?'':'offline';
  $('#signal').title=online?'Netz verfügbar':'Offline';
  $('#battery').innerHTML=info.battery>=0?ico('cell').replace('</svg>','<rect x="3" y="8" height="8" width="'+(15*info.battery/100)+'" fill="currentColor" stroke="none"/></svg>')+info.battery+'%':'';
  $('time').textContent=new Date().toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
}
async function hostAPI(endpoint,body,signal){
  const res=await fetch('./api/'+endpoint,body?{signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'});
  return await res.json()
}
async function cartridges(){
 try{
   carts=(await Retro.list()).filter(a=>/^cart:[a-f0-9]{64}$/.test(a.id)&&['nes','gb','chip8','schip','gba','gbc','sms','gamegear','sg1000'].includes(a.system)).map(romStyle);
 }catch{carts=[]}
}
const romArt=window.ZRomArt({host:()=>host,android,api:hostAPI,items:()=>[...carts,...nativeGames],dialog,close,render,show,read,write});
async function refresh(){
  romArt.reset();
  await cartridges();
  try{
    let response;
    if(android)response=JSON.parse(android.apps());
    else if(location.hostname==='127.0.0.1' && /^\/[\w-]{25,}\//.test(location.pathname))response=await hostAPI('apps');
    else return;
    nativeSystems=new Set(typeof android?.playNative==='function'&&Array.isArray(response.nativeSystems)?response.nativeSystems:[]);
    hub.update({...response.hardware,nativeSystems:[...nativeSystems]});
    const client=response.platform==='linux'&&response.apps?.find(a=>a.id==='retroarch');
    installedCores=new Set(Array.isArray(client?.cores)?client.cores:[]);
    apc.sync();
    await media.sync(response);
    book.sync(response);
    nativeGames=(response.games||[]).filter(a=>/^rom:[a-f0-9-]{1,48}$/.test(a.id)&&profilesById.has(a.system)).map(romStyle);
    clipped=!!response.gamesTruncated;
    if(response.sd){sd=response.sd;trackSD()}
    if(response.platform==='linux'){
      consoleSession=response.consoleSession===true; host='linux'; for(const app of response.apps){const data=get(app.id);if(data){data.available=app.available;data.native=app.native===true;data.name=app.name}}
    }else if(response.platform==='android'){
      apps=[];
      for(const app of catalog){delete app.available;delete app.native}
    }
  }catch{show('Geräteliste konnte nicht geladen werden.')}
}
function tile(a,tiny){
 const thumb=localImage(a);
 const icon=thumb||(a.system?ico('cart'):a.id.startsWith('pkg:')?'<span class="initial">'+esc([...a.name][0].toUpperCase())+'</span>':ico(a.icon||a.id));
 let detail=a.kind;
 if(!a.url&&a.id!=='jet'&&!a.available)detail=host==='browser'?'App benötigt':'Nicht installiert';
 if(a.system)detail=system(a.system).name+(a.available===false?' · Neu wählen':a.source==='sd'?' · SD':a.id.startsWith('rom:')?' · Extern':' · Intern');
 if(a.id==='chiaki'&&a.available)detail=android?'PS Remote Play':'chiaki-ng';
 if(a.kind==='Emulator'&&a.available)detail='Installiert';
 if(a.kind==='Titel')detail=a.localId?'Installiert':'Spieloptionen';
 if(a.kind==='Remote'&&a.id!=='chiaki'&&a.available)detail=a.url?'Eigene Konsole':'Installiert';
 if(a.id==='antstream'&&!(android&&a.available))detail='Zum Anbieter';
 if(a.id.startsWith('pack:'))detail=system(a.system).name+(nativeSystem(a.system)?' · Intern':' · Konsole');
 if(insideOnly()&&/^(rom|pack):/.test(a.id)&&a.available!==false)
   detail=system(a.system).name+(isIntegrated(system(a.system),a)?' · Intern':' · Nur Katalog');
 if(a.id.startsWith('pack:')&&webplay.uses(a.system))detail=system(a.system).name+' · Browser';
 if(a.kind==='Plattform')detail=hub.native(a)?'Installiert':'App und Store';
 if(a.kind==='Stream')detail='Xbox Cloud';
 if(a.kind==='Tipp')detail=android&&a.available?'App starten':a.group+' · '+a.access;
 if(a.id==='jet')detail=readScore()?'Rekord · '+readScore():'Offline';
 let displayName=a.name;
 if(/^(rom|cart):/.test(a.id)){
   const clean=a.name.replace(/(?:\s*\[!\])+$/i,'').trim();
   const region=clean.match(/\s+\((E|U|J|Europe|USA|Japan)\)$/i);
   if(region){
     const label={E:'EU',EUROPE:'EU',U:'USA',USA:'USA',J:'JP',JAPAN:'JP'}[region[1].toUpperCase()];
     displayName=clean.slice(0,region.index).trim()||a.name;
     detail=system(a.system).name+' · '+label+(a.available===false?' · Neu wählen':a.source==='sd'?' · SD':'');
   }
 }
 const check=quality.readiness(a);
 if(check){
   if(a.system)detail=check.label+' · '+system(a.system).name;
   else if(a.id!=='jet')detail=check.label;
 }
 return '<button data-action="run" data-item="'+attrib(a.id)+'" data-system="'+attrib(a.system||'')+'" class="tile'+(thumb?' photo':'')+'" style="--hi:'+a.hi+';--bg:'+a.bg+';--ic:'+(a.id==='geforcenow'?'#9ae545':'white')+'" title="'+esc(a.name)+'">'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+icon+'<strong>'+esc(displayName)+'</strong>'+(tiny?'':quality.caption(check,detail))+'</button>';
}
function readScore(){try{return Math.max(0,Number(localStorage.getItem('jetBest'))||0)}catch{return 0}}
const btn=(a,t,c='')=>'<button class="'+c+'" data-action="'+a+'">'+t+'</button>';
const homeScreen=window.ZConsole({get,btn,ico,esc,catalog,localImage,favorites:()=>fav,history:()=>recent,
  library:()=>[...book.local(),...apps.filter(a=>a.isGame)]});
let consoleSession=false;
function home(){return homeScreen.home()}
const cards=list=>'<div class="grid">'+list.map(a=>tile(a,false)).join('')+'</div>';
let cloudPage=1,cloudQuery='';
const cloudViews=['Dienste','Spiele','Eigene Käufe'];
function cloudCards(){
 const groups=[catalog.filter(a=>a.kind==='Cloud'&&(!insideOnly()||!blocked(a))),catalog.filter(a=>a.kind==='Stream'),
   ['xbox_owned','nvidia_games','boosteroid','shadow','ps_pc'].map(get)];
 const match=cloudQuery.trim().toLocaleLowerCase('de');
 const list=groups[cloudPage].filter(a=>!insideOnly()||!blocked(a)).filter(a=>[a.name,a.subtitle,a.info,a.search].join(' ').toLocaleLowerCase('de').includes(match));
 return list.map(a=>{
    if(a.kind==='Stream')return homeScreen.cloud(a);
    const alt={
     xbox_owned:['xbox','Xbox · freigegebene digitale Käufe'],
     nvidia_games:['geforcenow','PC-Version bei NVIDIA prüfen'],
     ps_pc:['chiaki','Separate PC-Lizenz erforderlich']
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
 '<div class="cloud-tools"><input id="cloud-search" data-action="cloud:search" type="search" aria-label="Auswahl durchsuchen" placeholder="'+(cloudPage===1?'Spiel suchen …':'Anbieter suchen …')+'" maxlength="70" value="'+esc(cloudQuery)+'">'+
 btn('retro:launch:xbox_all','Xbox-Katalog','plain')+btn('retro:launch:nvidia_games','GeForce NOW Katalog','plain')+
 btn('cloud:gta','GTA VI','plain')+btn('retro:guide',ico('info')+' Einrichtung','link')+'</div>'+
 '<div class="settings discover'+(cloudPage===1?' play-grid':'')+'" id="cloud-grid">'+cloudCards()+'</div><p class="hint">'+hint+'</p>';
}
// Use the active shelf's own input handler, filters and installed catalogue.
// Keep the original keyboard action IDs for existing kiosks and remotes.
const searchKeys=['1234567890-+','qwertzuiopüß','asdfghjklöä!','yxcvbnm.,_?&'];
const searchField=()=>stage.querySelector('input[type="search"]');
const typing=()=>!modal.hidden&&modal.querySelector('#cloud-keyboard');
function searchFirst(){
 if(tab===2)return $('#cloud-grid '+(cloudPage===3?'button[data-action^="cloud:recent-"]':'button'));
 if(tab===1)return $('#book-grid button');
 return $('#rom-grid button,.retro-scroll:not(.filtering) .covers button');
}
function searchTitle(){
 if(tab===2)return 'Cloud durchsuchen · '+cloudViews[cloudPage];
 if(tab===1)return 'Bibliothek durchsuchen';
 if(retroPage===3)return group==='Shops'?'Shop suchen':'Store durchsuchen';
 if(retroPage===4)return 'Game Center durchsuchen';
 if(retroPage===1)return 'System suchen';
 return 'Spiel suchen';
}
function searchKeyboard(){
 const field=searchField();
 if(!field||!modal.hidden)return;
 field.blur();
 if(!selection?.isConnected)choose(field);
 const keys=[...searchKeys.join('')].map(c=>btn('cloud:key:'+esc(c),esc(c),'plain')).join('');
 dialog(searchTitle(),'X löscht ein Zeichen · Y fügt ein Leerzeichen ein · Start sucht',
   [['cloud:apply','Suchen'],['cloud:space','Leerzeichen'],['cloud:erase','Löschen'],['cloud:reset','Leeren'],['dismiss','Abbrechen']],
   '<div id="cloud-keyboard"><output id="cloud-draft" aria-label="Suchbegriff" aria-live="polite"></output>'+
   '<div class="cloud-keys">'+keys+'</div></div>');
 modal.firstChild.classList.add('cloud-typing');
 typing().dataset.field=field.id;
 searchDraft(field.value);
 choose(modal.querySelector('[data-action="cloud:key:q"]'),false);
}
function searchDraft(value){
 const draft=$('#cloud-draft');
 draft.textContent=value;
 draft.scrollLeft=draft.scrollWidth;
}
function searchEdit(id,letter){
 const pad=typing(),field=searchField();
 if(!pad||!field||pad.dataset.field!==field.id)return;
 const text=$('#cloud-draft').textContent;
 if(id==='apply'){
   close();
   field.value=text;
   field.dispatchEvent(new Event('input',{bubbles:true}));
   choose(searchFirst()||field);
   return;
 }
 if(id==='reset')return searchDraft('');
 if(id==='erase')return searchDraft([...text].slice(0,-1).join(''));
 const c=letter??(id==='space'?' ':id.slice(4));
 if([...c].length===1&&(letter||c===' '||searchKeys.some(row=>row.includes(c)))&&text.length+c.length<=field.maxLength)
   searchDraft(text+c);
}
function cloudAction(id){
 if(id==='search')return searchKeyboard();
 if(id.startsWith('key:')||['space','erase','reset','apply'].includes(id))return searchEdit(id);
 if(id==='gta')return dialog('GTA VI · Geräte prüfen','Microsoft nennt Xbox-Konsolen und unterstützte Smart-TVs für Cloud Gaming. Ein direkter Cloud-Start auf Android oder Linux ohne eigene Xbox ist für diesen Titel nicht bestätigt. Prüfe vor dem Kauf die Geräteliste bei Xbox.',[['retro:launch:xbox_gtavi','Geräteliste bei Xbox'],['dismiss','Zurück']]);
 cloudPage=Number(id);cloudQuery='';render();
}
function shelf(){
 if(tab===5&&remote.applies())return remote.view();
 if(tab===5&&insideOnly())return '<div class="section"><h2>Remote Play</h2>'+btn('quality:network','Streaming testen','link')+'</div><div class="settings remote-grid">'+
    '<section class="remote-card" style="--hi:#21865c;--bg:#173932"><button class="remote-start row" data-action="run" data-item="xboxremote">'+ico('xboxremote')+'<span><strong>Xbox Remote Play</strong><small>Eigene Xbox · Webzugang</small></span></button><div>'+btn('hub:details:xboxremote','Hinweise','plain')+'</div></section>'+
    '<section class="remote-card" style="--hi:#166598;--bg:#11233c"><button class="remote-start row" data-action="apc:open" data-item="moonlight">'+ico('moonlight')+'<span><strong>Eigener Gaming-PC</strong><small>Web-Streaming · HTTPS</small></span></button><div>'+btn('apc:open','Server einrichten','plain')+'</div></section></div>'+
    '<p class="hint">Keine Zusatz-Apps. Eine direkte Verbindung mit PS4 oder PS5 ist in dieser Android-Version nicht verfügbar.</p>';
 if(tab===2)return cloudShelf();
 if(tab===5){
   const list=catalog.filter(a=>a.kind==='Remote');
   const guides=list.map(a=>{
     const native=hub.native(a),web=a.id==='xboxremote',auto=pc.allowed()&&!web&&!native;
     const setup=auto?'pc:remote:'+a.id:'hub:details:'+a.id;
     const name=a.id==='chiaki'?'PlayStation Remote Play':a.name;
     const target=web?'Eigene Xbox · Webzugang':a.id==='chiaki'?(hub.profile().os==='linux'?'PS4 / PS5 · chiaki-ng':'PS4 / PS5 · PS Remote Play'):'Eigener Spiele-PC';
     const mode=native?'Verbinden':web?'Ohne Xbox-App öffnen':auto?'Mit GALAXIO einrichten':hub.compatible(a)?'Einrichten':'Anleitung';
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
let store;
function retroStore(){
 return store??=window.ZStore({catalog,get,host:()=>host,hub:()=>hub,btn,esc,ico,dialog,favorites:()=>fav,readiness:quality.readiness});
}
function discover(){return retroStore().grid(group,query)}
function pickInfo(a){return retroStore().shopDetails(a)}
const center=window.ZGameCenter({playable:a=>!!emulatorChoice(a),offers:window.ZCenterGames,originals:()=>[base[0],...bundled],discs:playStationTitles,
 installed:()=>carts,system,esc,btn,ico,dialog,close,render,cartridges,show,startCart,localImage,searchBox,host:()=>host});
function appChoice(game){
 const options=emulators(system(game.system),game).filter(em=>em.id===group);
 if(!options.length)return null;
 const chosen=emulatorChoice(game);
 return options.find(em=>em.key===chosen?.key)||options[0];
}
function retroGrid(){
 if(retroPage===5){
   const list=[...nativeGames,...playStationTitles()].filter(a=>appChoice(a)&&visibleText(a.name+' '+system(a.system).name));
   return list.map(a=>tile(a,false)).join('')||'<p class="empty">Kein passendes Spiel gefunden. Lege eine Spieldatei im passenden Systemordner ab und wähle „Neu laden“.</p>';
 }
 if(retroPage===4)return center.grid(group,query);
 if(retroPage===3)return discover();
 if(retroPage===1){
   const matches=profiles.filter(s=>(group==='Alle'||group===s.group)&&visibleText(s.name+' '+s.id+' '+s.ext.join(' ')));
   if(!matches.length)return '<p class="empty">Kein System gefunden.</p>';
   const counts=new Map();
   for(const game of retroList()){
     const id=game.system;
     counts.set(id,(counts.get(id)||0)+1);
   }
   return matches.map(s=>{
     const count=counts.get(s.id)||0;
     const found=emulatorChoice(null,s);
     const state=webplay.uses(s.id)?'Im Browser':found?'Bereit':webplay.active()?'Nicht im Browser':insideOnly()?'Nur Katalog':'Einrichten';
     return '<button class="system-card" data-action="retro:system:'+s.id+'"><small>'+esc(s.group)+'</small><strong>'+esc(s.name)+'</strong><span>'+esc(state)+(count?' · '+count+(count===1?' Spiel':' Spiele'):'')+'</span></button>';
   }).join('');
 }
 const games=[...carts,...nativeGames].filter(a=>visibleText(a.name+' '+system(a.system).name));
 const included=query.trim()?[...bundled,...playStationTitles()].filter(a=>visibleText(a.name+' '+system(a.system).name+' '+a.system)):[];
 return games.map(a=>'<div class="game-entry">'+tile(a,false)+
   '<button class="game-options" aria-label="Optionen für '+esc(a.name)+'" data-action="retro:options:'+esc(a.id)+'">'+ico('tune')+'</button></div>').join('')+included.map(a=>tile(a,false)).join('')||(query.trim()?'<p class="empty">Kein Spiel gefunden.</p>':'');
}
function consoleList(){
 return profiles.map(s=>({s,ready:!!emulatorChoice(null,s)}))
   .filter(({s,ready})=>ready||(!webplay.active()&&!insideOnly()&&romApps(s).length>0));
}
function retroShelf(){
 if(retroPage===5){
   const app=get(group);
   return '<div class="section"><h2>'+esc('Konsole')+' · Spiele</h2>'+btn('retro:tab:0','Alle Spiele','plain')+'</div>'+
     '<div class="tools">'+btn('retro:card','Spielespeicher','plain')+btn('retro:rescan','Neu laden','plain')+
     btn('retro:configure:'+group,'Einstellungen','plain')+searchBox()+'</div><div class="grid" id="rom-grid">'+retroGrid()+'</div>';
 }
 if(retroPage===4)return center.view(group,query);
 const header=tab===6?retroStore().heading(group):'<div class="section"><h2>Retro</h2><div class="filters">'+['Spiele','Systeme','Konsolen','Store'].map((name,i)=>btn('retro:tab:'+i,name,i===retroPage?'active':'')).join('')+'</div></div>';
 if(retroPage===1){
   const tags=['Alle',...new Set(profiles.map(s=>s.group))].map(g=>btn('retro:group:'+g,g,g===group?'active':'')).join('');
   return header+'<div class="tools">'+searchBox()+'<div class="filters categories">'+tags+'</div></div><div class="grid sysgrid" id="rom-grid">'+retroGrid()+'</div>';
 }
 if(retroPage===2){
   if(webplay.active())return header+webplay.list(profiles.filter(s=>isIntegrated(s)));
   const list=consoleList();
   const scan=host==='linux'?btn('retro:scan',ico('refresh')+' Neu prüfen','plain')+btn('retro:online',ico('globe')+' Im Browser','plain'):'';
   return header+(scan?'<div class="tools">'+scan+'</div>':'')+'<div class="grid sysgrid">'+list.map(({s,ready})=>
     '<button class="system-card" data-action="retro:system:'+s.id+'"><small>'+esc(s.group)+'</small><strong>'+esc(s.name)+'</strong><span>'+(ready?'Spiele auswählen':'Einrichten')+'</span></button>').join('')+
     '</div><p class="hint">'+list.filter(x=>x.ready).length+' von '+list.length+' Systemen bereit. Wähle eine Konsole für ihre Spiele und Optionen.</p>';
 }
 if(retroPage===3)return header+retroStore().view(group,query);
 const picks='<div class="system-picks">'+btn('retro:tab:4',ico('pad')+' Game Center')+btn('retro:tab:3',ico('star')+' Zum Store')+btn('retro:starter','SD-Starterpaket')+(webplay.active()?[['psx','PS1 / PSX'],[webplay.uses('ps2')?'ps2':'snes',webplay.uses('ps2')?'PS2':'SNES'],['n64','Nintendo 64']]:insideOnly()&&!nativeSystem('n64')?[['nes','NES'],['gb','Game Boy'],['gba','GBA']]:[['psx','PS1 / PSX'],['ps2','PS2'],['n64','Nintendo 64']]).map(([id,label])=>btn('retro:system:'+id,label)).join('')+btn('retro:tab:1','Alle '+systems.length+' Systeme '+ico('arrow'))+'</div>';
 const cover=(a,i)=>'<button data-action="run" data-item="'+a.id+'" data-cover="'+i+'" class="cover" style="--hi:'+a.hi+';--bg:'+a.bg+'"><div class="preview"></div><span class="caption"><strong>'+esc(a.name)+'</strong><small>'+esc(system(a.system).name)+' · Offline</small></span>'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+'</button>';
 const covers=bundled.slice(0,primary).map(cover).join('');
 const mini=bundled.slice(primary).map((a,i)=>cover(a,i+primary)).join('');
 const consoles=playStationTitles().map(a=>'<button class="cover" data-item="'+a.id+'" data-action="run" style="--bg:'+a.bg+';--hi:'+a.hi+'"><div class="preview"><img alt="" src="data:image/png;base64,'+a.shot+'"></div><span class="caption"><strong>'+esc(a.name)+'</strong><small>'+(a.system==='psx'?'PS1':'PS2')+(webplay.uses(a.system)?' · Browser':nativeSystem(a.system)?' · '+(android?'Intern':'APK'):' · Konsole')+'</small></span>'+(fav.includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+'</button>').join('');
 return header+'<div class="retro-scroll'+(query.trim()?' filtering':'')+'"><div class="tools">'+btn('retro:add','＋ Spiel hinzufügen','main')+btn('retro:card','SD-Karte'+(sd.busy?' …':sd.connected?' · '+sd.count:''),'plain')+btn('retro:rescan',ico('refresh')+' Neu laden','plain')+searchBox()+'</div>'+picks+
 (clipped?'<p class="hint">Nur ein Teil der Dateien wird angezeigt. Hinweise in der Linux-Anleitung.</p>':'')+
 '<div class="grid library-rows" id="rom-grid">'+retroGrid()+'</div>'+
 '<div class="covers">'+covers+'</div>'+
 (!consoles?'':'<h3 class="shelf-label">PlayStation <small>'+(webplay.active()?'Im Browser spielen':insideOnly()?(android?'Offline · in GALAXIO':'Vorschau · in der Android-APK spielbar'):'Mitgeliefert · Einrichtung prüfen')+'</small></h3><div class="covers ps-games">'+consoles+'</div>')+
 '<h3 class="shelf-label">CHIP-8 &amp; SUPER-CHIP <small>10 Community-Spiele und Leuchtfang</small></h3><div class="covers c8-games">'+mini+'</div></div>';
}
const previewItems=[...bundled,...window.ZCenterGames];
const previews=[];
const localShots=new Map();
const jetPoster='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(art);
let previewFrame=0,previewsPaused=false;
const previewTarget='img[data-preview],[data-cover] .preview:empty';
function schedulePreview(){
 if(!previewsPaused&&!previewFrame)previewFrame=requestAnimationFrame(fillShots);
}
// Only the OS launcher suspends its shelves when another window has focus.
// The game's own canvas, audio and input have independent lifetimes.
function pausePreviews(paused){
 if(previewsPaused===paused)return;
 previewsPaused=paused;
 romArt.pause(paused);
 if(paused){
   cancelAnimationFrame(previewFrame);previewFrame=0;
   for(const [i,canvas] of previews.entries()){
     if(!canvas||canvas.isConnected)continue;
     canvas.width=0;
     previews[i]=null;
   }
 }else{
   if(stage.querySelector(previewTarget))schedulePreview();
   romArt.scan(stage);
 }
}
function localImage(a){
 if(a.zockoLocal&&a.kind==='ZOCKO')return window.ZArt.image(a);
 if(/^rom:/.test(a.id)&&typeof a.nativeCover==='string'&&/^[a-zA-Z0-9+/]+=*$/.test(a.nativeCover))
   return '<img class="game-photo" alt="" src="data:image/jpeg;base64,'+a.nativeCover+'">';
 if(a.id==='jet')return '<img class="game-photo jet-art" alt="" src="'+jetPoster+'">';
 const png=window.ZScreens[a.port]||a.shot||Retro.cover(a.id)||localShots.get(a.id);
 if(png)return '<img class="game-photo" alt="" src="data:image/png;base64,'+png+'">';
 // Only the fixed set shipped with GALAXIO may run to paint a preview.
 const index=previewItems.findIndex(x=>x.id===a.id);
 if(index<0)return /^(rom|cart):/.test(a.id)?window.ZArt.poster(a)+ico('cart'):window.ZArt.image(a);
 schedulePreview();
 return '<img class="game-photo" alt="" data-preview="'+index+'">';
}
function fillShots(){
 previewFrame=0;
 if(previewsPaused||Retro.active||window.jetInput)return;
 const target=stage.querySelector(previewTarget);
 if(!target)return;
 const cover=target.parentElement.dataset.cover;
 const i=Number(cover??target.dataset.preview),a=previewItems[i];
 try{
   if(!previews[i])previews[i]=Retro.preview(a);
   if(cover!==undefined)target.appendChild(previews[i]);
   else{
     const png=previews[i].toDataURL('image/png').split(',')[1];
     localShots.set(a.id,png);
     for(const node of stage.querySelectorAll('img[data-preview="'+i+'"]')){
       node.src='data:image/png;base64,'+png;
       delete node.dataset.preview;
     }
   }
 }catch{if(cover!==undefined)target.innerHTML=ico('pad');else target.remove()}
 schedulePreview();
}
stage.addEventListener('input',e=>{
 if(e.target.id==='book-search'){book.search(e.target.value);$('#book-grid').innerHTML=book.grid();romArt.scan(stage);return}
 if(e.target.id==='cloud-search'){
   cloudQuery=e.target.value;$('#cloud-grid').innerHTML=cloudCards();return;
 }
 if(e.target.id!=='retro-search')return;
 query=e.target.value;
 e.target.closest('.retro-scroll')?.classList.toggle('filtering',!!query.trim());
 $('#rom-grid').innerHTML=retroGrid();
 romArt.scan(stage);
 if(retroPage===0)schedulePreview();
});
const portal=window.ZPortal({host:()=>host,android,dialog,close,choose,btn,esc,modal});
const webplay=window.ZWebPlay({portal,system,pack,dialog,close,btn,esc,show,logged});
const browser=window.ZBrowser({host:()=>host,android,portal,call:hostAPI,read,write,btn,esc,ico,dialog,close,choose,render,show});
const media=window.ZMediaApps({android,catalog,btn,esc,ico,dialog,close,openExternal,call:hostAPI,refresh,render,show});
const hub=window.ZHub({browser,webplay,consoles:consoleList,media,host:()=>host,catalog,get,btn,esc,ico,dialog,close,run,openExternal,logged,show,refresh,render,read,write});
const remote=window.ZRemote({host:()=>host,hub,btn,esc,ico,get,dialog,close,run,show,refresh,render,
 steamSetup:()=>act(hub.native(get('app_steam'))?'deck:open':'deck:status')});
const book=window.ZLibrary({get,catalog,webplay,mobile:()=>apc,host:()=>host,hub,btn,esc,ico,dialog,close,run,openExternal,logged,show,refresh,render,
 byIds,tile,quality:()=>quality,items:()=>({apps,roms:retroList(),clients:catalog.filter(a=>supported(a)&&!['Katalog','Stream','Titel','Emulator'].includes(a.kind)&&(a.kind!=='Plattform'||hub.native(a))&&(a.kind!=='Tipp'||(android&&a.available)))}),
 systems:system,favorites:()=>fav,history:()=>recent,changePage,selectFilter:i=>{filter=i;book.reset();render()}});
let pcOpen=false,pcReturn=7;
const apc=window.ZAndroidPC({host:()=>host,android,hub,get,read,write,btn,esc,ico,dialog,close,render,refresh,show,logged,
 active:()=>pcOpen==='android',enter:()=>{if(!pcOpen)pcReturn=tab;pcOpen='android';tab=7;render();$('#frame').scrollTop=0},
 leave:()=>{pcOpen=false;tab=pcReturn;render();$('#frame').scrollTop=0}});
const pc=window.ZPC({host:()=>host,hub,btn,esc,ico,dialog,close,run,call:hostAPI,refresh,render,show,logged,
 active:()=>pcOpen===true,enter:()=>{if(!pcOpen)pcReturn=tab;pcOpen=true;tab=7;render();$('#frame').scrollTop=0},
 leave:library=>{pcOpen=false;tab=library?1:pcReturn;if(library){book.reset();filter=4}render();$('#frame').scrollTop=0}});
const quality=window.ZockoQuality=window.ZQuality({host:()=>host,hub,android,get,all,dialog,read,write,btn,esc,show,close,run,
 online:()=>online,canPlay:a=>!!emulatorChoice(a),emulatorState:a=>{
   const s=system(a.system),selected=emulatorChoice(a,s);
   return {selected,missingCore:!selected&&!!s?.cores?.length&&romApps(s,a).some(em=>em.id==='retroarch'&&em.native)};
 }});
const updates=window.ZUpdates({host:()=>host,android,call:hostAPI,open:id=>run(id),read,write,dialog,close,toast:show,
 allowed:()=>modal.hidden&&!window.jetInput&&!Retro.active,online:()=>{clock();return online}});
function deviceMode(){
 const h=hub.profile(),real=!!android;
 const info=real?[
   h.homeScreen?'GALAXIO ist dein Startbildschirm.':'Du kannst GALAXIO als Startbildschirm wählen.',
   h.freeGiB!=null?h.freeGiB+' GiB frei.':'',
   h.win64?'Windows x64 · experimentell.':'Windows x64 benötigt ARM64, Android 12+ und 4-KiB-Speicherseiten.',
   h.gl&&h.gl<0x30002?'PS2 benötigt OpenGL ES 3.2.':'',
   'Im Cloud-Spiel kehrst du mit L1 + R1 + Start oder F10 direkt zurück.'
 ].filter(Boolean).join(' '):'In der Android-APK kannst du GALAXIO als Startbildschirm auswählen. Die Oberfläche bleibt auch bei Cloud-Spielen in derselben App. Im Browser führt Zurück nach dem Spielen ins Menü.';
 dialog('GALAXIO als Startbildschirm',info,[...(real?[['homepick',h.homeScreen?'Startbildschirm ändern':'Als Start-App wählen']]:[]),['apc:open','PC-Spiele'],['dismiss','Zurück']]);
}
function settings(){
 const row=(id,ic,title,detail)=>btn(id,ico(ic)+'<span>'+title+'<small>'+detail+'</small></span>'+ico('arrow'),'row');
 return '<div class="section"><h2>System</h2><span>'+platform()+' · GALAXIO 0.12.55</span></div><div class="settings">'+row('quality:open','tune','Gameplay','Leistung, FPS und Spielprofile')+row('update:show','refresh','Updates',updates.label())+(android?.webDownloads?row('web-progress','refresh','Web-Downloads','Fortschritt und Abbrechen'):'')+(apc.allowed()?row('home-mode','home','Handheld-Modus',android?(hub.profile().homeScreen?'GALAXIO ist Startbildschirm':'Als Startbildschirm einrichten'):'Android · Vorschau'):'')+(host==='linux'||host==='browser'&&!apc.allowed()?row('console','home',consoleSession?'GALAXIO-Sitzung':'Konsolenmodus',consoleSession?'Super + Z für das Hauptmenü':'Als Linux-Sitzung anmelden'):'')+(host==='linux'?row('screen','xbox','Cloud-Fenster',read('streamWindow',true)?'Eigenes Fenster im Vollbild':'Standardbrowser'):'')+(android?.androidGames?row('apc:installed','pad','Android-Spiele','Installierte Spiele anzeigen'):'')+(apc.allowed()?row('apc:open','proton','PC-Spiele','Windows lokal und Streaming'):'')+(pc.allowed()?row('pc:open','proton','Linux-PC einrichten','Steam, Proton, Heroic und Wine'):'')+row('device','tune','Gerätetest','Display, Video und Netzwerk')+row('mapping','pad','Tasten belegen','Steuerung für dein Gerät anpassen')+row('test','pad','Controller testen','Sticks, Trigger und Tasten prüfen')+row('help','info','Hilfe & Bedienung','Touch, Gamepad und Tastatur')+(android?row('os','gear','Android-Einstellungen','WLAN, Bluetooth und Apps'):'')+row('refresh','refresh','Bibliothek neu laden','Apps und Verbindung aktualisieren')+row('reset','star','Favoriten & Verlauf','Gespeicherte Einträge löschen')+row('about','info','Über GALAXIO','Version und Lizenzen')+(host==='browser'?'':row('leave','exit',consoleSession?'Sitzung beenden':'GALAXIO verlassen',consoleSession?'Abmelden und zur Anmeldung zurück':'Zurück zum System'))+'</div>';
}
function buttons(){
 return Array.from(menuCandidates()).filter(e=>!e.disabled&&e.getClientRects().length);
}
function menuCandidates(){
 const scope=modal.hidden?$('#frame'):modal;
 return scope.querySelectorAll('button,#stage input[type=search]');
}
const pcMenu=()=>host==='linux'&&modal.hidden&&!previewsPaused&&
 typeof window.zockoMenuPad==='function'&&hub.profile().arch==='x86_64';
// The kiosk gets this flag from the local hardware probe. Browser previews,
// the desktop launcher and other devices retain the general navigation path.
const compactMenu=()=>pcMenu()&&(hub.profile().intelCompact===true||hub.profile().compactGPU===true);
const menuScroll=el=>{
 if(el.closest('.console-top,header')&&stage.classList.contains('gal-home')&&
    matchMedia('(min-aspect-ratio: 11/10) and (min-width: 700px)').matches)stage.scrollTop=0;
 el.scrollIntoView({block:'nearest',inline:'nearest'});
};
// A direct neighbour in a regular row or column needs no measurement of
// the entire library. Check live geometry (resizes, filters, partial rows)
// and fall back to spatial search at boundaries or in irregular layouts.
function adjacentTile(el,box,key){
 const vertical=key==='up'||key==='down',backward=key==='up'||key==='left';
 if(!el.matches('.console-tiles>.tile,#book-grid>.tile,#cloud-grid.play-grid>.tile,.news-games>.tile')&&
    !el.matches('.console-side>.console-quick'))return;
 const step=backward?'previousElementSibling':'nextElementSibling';
 let other=el;
 for(let i=0;i<(vertical?6:1);i++){
   other=other[step];
   if(!other?.matches('button.tile,button.console-quick')||other.disabled||
      other.closest('[inert],[hidden],[aria-disabled="true"]'))return;
   const r=other.getBoundingClientRect();
   if(!r.width||!r.height)return;
   const dx=r.left+r.width/2-box.left-box.width/2,dy=r.top+r.height/2-box.top-box.height/2;
   if(Math.abs(vertical?dx:dy)<1&&(backward?-1:1)*(vertical?dy:dx)>=3)return other;
 }
}
// Keep the column when crossing a wide control (e.g. cover -> search -> cover).
// Store a fraction, not screen coordinates: the next press may follow a scroll.
let focusLane;
const panels='#bt-body,.os-options,.os-index,.grid,.settings,.hub-grid,.pc-scroll,.retro-scroll,.os-list,.news-games';
function neighbor(box,key){
 const horizontal=key==='left'||key==='right',sign=key==='up'||key==='left'?-1:1;
 const main=horizontal?'left':'top',size=horizontal?'width':'height';
 const side=horizontal?'top':'left',span=horizontal?'height':'width';
 const anchor=box[side]+box[span]*(focusLane?.horizontal===horizontal?focusLane.at:.5);
 const source=selection.closest(panels), header=selection.closest('header');
 const limits=new Map();
 let best=Infinity,winner,at,internal=false;
 for(const b of menuCandidates()){
  if(b.disabled||b.hidden||b.closest('[inert],[hidden],[aria-disabled="true"]'))continue;
  if(b===selection||b.closest('footer'))continue;
  if(horizontal&&!!b.closest('header')!==!!header)continue;
  const panel=b.closest(panels),r=b.getBoundingClientRect();
  if(!r.width||!r.height)continue;
  // Buttons clipped by another list must not intercept a move on this page.
  // Within a list the next row may be off screen. Reveal it before leaving.
  if(panel&&panel!==source){
    if(!limits.has(panel))limits.set(panel,panel.scrollHeight>panel.clientHeight+1&&
      getComputedStyle(panel).overflowY!=='visible'?panel.getBoundingClientRect():null);
    const clip=limits.get(panel);
    if(clip&&(r.top+r.height<=clip.top+1||r.top>=clip.bottom-1))continue;
  }
  const gap=sign>0?r[main]-box[main]-box[size]:box[main]-r[main]-r[size];
  // Allow the small focus zoom, never treat two buttons in one row as
  // vertically adjacent merely because their labels have different heights.
  if(gap < -Math.min(r[size],box[size])*.16)continue;
  const overlap=Math.min(box[side]+box[span],r[side]+r[span])-Math.max(box[side],r[side]);
  const miss=Math.max(0,r[side]-anchor,anchor-r[side]-r[span]);
  const aligned=overlap>Math.min(box[span],r[span])*.08;
  if(horizontal&&!aligned)continue;
  // An incomplete next row may have no tile in this column. Allow a short
  // diagonal there, but do not jump to a remote corner of the page.
  if(!aligned&&panel!==source&&miss>gap+box[span])continue;
  const offset=Math.abs(r[side]+r[span]/2-anchor);
  const inside=!!source&&source===panel&&!horizontal;
  const cost=Math.max(0,gap)+miss*1.65+offset*.12+
     (aligned?0:Math.min(box[size],r[size])*.6);
  if(inside!==internal?inside:cost<best){
    best=cost;winner=b;internal=inside;
    at=Math.max(.15,Math.min(.85,(anchor-r[side])/r[span]));
  }
 }
 if(!winner)return;
 const measured=pcMenu();
 if(measured)menuScroll(winner);
 choose(winner,!measured);
 focusLane={horizontal,at};
}
function choose(el,scroll=true){
 if(!el)return;
 focusLane=undefined;
 selection?.classList.remove('sel');selection=el;el.classList.add('sel');
 if(typeof homeScreen!=='undefined')homeScreen.focus(el);
 if(scroll)menuScroll(el);
}
function preferred(){
 const field=searchField();
 if(field)return searchFirst()||$('#cloud-grid button')||field;
 return stage.querySelector('.play-hub .main,.pc-head button,.center-card,[data-action="run"],.row,.system-card')||stage.querySelector('button.active,button')||$('nav .active')}
// The same action can appear in the header, shortcuts and a game card.
// Refreshes must keep the original location as well as the game ID.
function focusRegion(el){
 if(!el)return '';
 if(el.id==='os-playing')return 'playing';
 for(const region of ['.play-hub','.console-side','.console-row','.console-tiles','#os-system'])
   if(el.closest(region))return region;
 return '';
}
let lastHome;
function navigation(){
 const icons={5:'xboxremote',7:'squares',3:'gear'};
 return order.map(i=>{
   const icon=icons[i];
   const button=icon?'<button class="gal-short'+(i===tab?' active':'')+'" data-action="page:'+i+
     '" aria-label="'+tabs[i]+'" title="'+tabs[i]+'">'+ico(icon)+'</button>':
     btn('page:'+i,tabs[i],i===tab?'active':'');
   return i===5?'<button class="gal-short gal-search" data-action="home:find" aria-label="Spiele suchen" title="Spiele suchen">'+ico('find')+'</button>'+button:button;
 }).join('');
}
function render(keep=false){
 const prev=selection,old=prev?.dataset.action,id=idOf(prev),pos=($('.pc-scroll')||$('.hub-grid')||$('.retro-scroll')||$('.grid')||$('.discover'))?.scrollTop||0;
 const content=pcOpen==='android'?apc.view():pcOpen?pc.view():tab===7?hub.view():tab===0?home():tab===3?settings():(tab===4||tab===6)?retroShelf():shelf();
 // An unchanged Home after padResume already owns the decoded covers.
 // Session controls, artwork scans and the footer still refresh below.
 const remember=tab===0&&!pcOpen&&compactMenu()&&content.length<524288;
 // A sidecar ROM cover can disappear without changing its tile markup.
 const reuse=remember&&keep&&lastHome===content&&stage.firstElementChild?.matches('.console-top')&&
   !stage.querySelector('.rom-art');
 if(!reuse){
   $('#tabs').innerHTML=navigation();
   stage.classList.toggle('gal-home',tab===0&&!pcOpen);
   if(!keep)stage.scrollTop=0;
   stage.innerHTML=content;
 }
 lastHome=remember?content:undefined;
 const field=searchField();
 if(field){
   field.inputMode='none';
   field.dataset.action||='search:'+field.id;
   field.setAttribute('aria-haspopup','dialog');
 }
 updates.refresh();
 if(tab===4&&retroPage===0)schedulePreview();
 romArt.scan(stage);
 $('footer').innerHTML='<div class="mini">'+(tab===3||pcOpen?'GALAXIO · 0.12.55':field?'Y · Suche öffnen':'Gedrückt halten für Favoriten')+'</div>'+(tab===0&&!pcOpen?'<div class="gal-player">'+ico('pad')+'<span>Spieler 1</span></div>':'')+'<div class="legend">'+(tab===3||pcOpen?'':btn('pin','<kbd>X</kbd>Favorit'))+btn('back','<kbd>B</kbd>Zurück')+btn('ok','<kbd class="yes">A</kbd>Auswählen')+'</div>';
 const scrollView=$('.pc-scroll')||$('.hub-grid')||$('.retro-scroll')||$('.grid')||$('.discover');if(keep&&scrollView)scrollView.scrollTop=pos;
 const region=focusRegion(prev);
 const next=keep&&Array.prototype.find.call(menuCandidates(),x=>!x.disabled&&x.dataset.action===old&&idOf(x)===id&&
   focusRegion(x)===region&&x.getClientRects().length);
 choose(next||preferred(),false);
}
function dialog(title,content,options=[['dismiss','Schließen']],special=''){
 if(modal.hidden)returnTarget=selection;
 modal.innerHTML='<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title"><h2 id="modal-title">'+esc(title)+'</h2><p>'+esc(content)+'</p>'+special+'<div class="actions">'+options.map(([id,n],i)=>btn(id,esc(n),i?'plain':'main')).join('')+'</div></div>';
 modal.hidden=false;$('#frame').inert=true; choose(modal.querySelector('button'),false)
}
function close(){
 portal.clear();heldGameKeys.clear();
 sdPopup=false;controller.cancel();modal.hidden=true;modal.innerHTML='';testing=false;$('#frame').inert=false;choose(returnTarget?.isConnected&&returnTarget.getClientRects().length&&!returnTarget.disabled?returnTarget:preferred(),false)
}
function changePage(i){media.reset();pcOpen=false;book.reset();tab=i;cloudPage=1;cloudQuery='';filter=0;retroPage=i===6?3:0;group='Alle';query='';render();$('#frame').scrollTop=0}
function pin(id){
 const a=get(id);if(!a)return show('Wähle zuerst ein Spiel oder eine App aus.');
 const like=!fav.includes(id);fav=like?[id,...fav]:fav.filter(v=>v!==id);
 write('favorites',fav);render(true);show(a.name+(like?' als Favorit gespeichert':' aus Favoriten entfernt'))
}
function logged(id){recent=[id,...recent.filter(x=>x!==id)].slice(0,30);write('recent',recent)}
let sd={connected:false,busy:false,count:0},sdTimer=null,sdPopup=false;
// Retain only identifiers, never file paths. Rebuild candidates from the latest
// native inventory before applying a system default or a per-game override.
let installedCores=new Set();
const isIntegrated=(s,game)=>!!s&&(webplay.uses(s.id)?(!game||pack.includes(game)):nativeSystem(s.id)?(!game?.ext||nativeFormats[s.id].includes(game.ext)):(s.internalOnly||['nes','gb','chip8','schip','gba','gbc','sms','gamegear','sg1000'].includes(s.id))&&game?.internal!==false&&
  (!game?.ext||game.ext===s.ext[0]));
const romApps=(s,game)=>insideOnly()||!s?.emulators||game?.id.startsWith('cart:')?[]:
  s.emulators.map(id=>catalog.find(a=>a.id===id)).filter(a=>supported(a)&&
    (host==='browser'&&hub.profile().os==='browser'&&(a.linux?.setup||a.setup)||hub.compatible(a))&&!(game?.ext==='elf'&&a.id==='retroarch'));
function emulators(s,game){
 if(!s||game?.available===false)return [];
 const choices=[];
 if(isIntegrated(s,game)||game?.data||game?.port)
   choices.push({id:'internal',name:s.name,key:'internal'});
 if(host==='linux'&&(!game||/^(rom|pack):/.test(game.id)))for(const app of romApps(s,game)){
   if(!app.native)continue;
   if(app.id!=='retroarch')choices.push({id:app.id,name:s.name,key:app.id});
   else for(const core of s.cores)if(installedCores.has(core))
     choices.push({id:app.id,name:s.name,key:'retroarch@'+core,core});
 }
 return choices;
}
const defaultKey=(s,a)=>'emulator.'+(a?'game.'+a.id:'system.'+s.id);
function emulatorChoice(a,s=system(a?.system)){
 const options=emulators(s,a);
 if(!options.length)return null;
 const lookup=id=>options.find(em=>em.key===id);
 return (a&&lookup(read(defaultKey(s,a),'')))||lookup(read(defaultKey(s),''))||options[0];
}
function startPreferred(a){
 if(!a)return;
 const em=emulatorChoice(a);
 if(!em)return romMenu(a);
 return em.id==='internal'?startCart(a):via(a,em.key);
}
function pickEmulator(target,selected){
 if(host!=='linux')return;
 const game=/^(rom|pack):/.test(target)?get(target):null;
 const s=system(game?game.system:target);
 if(!s?.emulators)return;
 const choices=emulators(s,game),key=defaultKey(s,game),old=read(key,'auto');
 if(selected){
   if(selected!=='auto'&&!choices.some(em=>em.key===selected))return;
   write(key,selected);
   if(read(key,null)!==selected)return show('Die Auswahl konnte nicht gespeichert werden.');
   close();render(true);
   return game?romMenu(game):inspectSystem(s);
 }
 const items=[{key:'auto',name:game?'Systemstandard':'Automatisch'},...choices.map((em,i)=>({...em,name:s.name+(choices.length>1?' · Variante '+(i+1):'')}))];
 const note=game?'Diese Auswahl gilt nur für dieses Spiel.':'Diese Auswahl gilt für alle passenden Spiele dieses Systems.';
 dialog(game?.name||s.name,note+' GALAXIO wählt bei Bedarf eine verfügbare Alternative.',
   [...items.map(em=>['retro:prefer:'+em.key+':'+target,(old===em.key?'✓ ':'')+em.name]),['dismiss','Abbrechen']]);
}
function showSD(){
 sdPopup=true;
 const state=sd.busy?'Ordnerauswahl oder Suche läuft …':sd.connected?'Ordner verknüpft · '+sd.count+' Spiele':'Noch kein Ordner verknüpft.';
 const advice=host==='browser'?'In der Browserfassung kannst du eigene Dateien der neun integrierten Systeme importieren. Für den gesamten Ordner nutze die Android- oder Linux-App.':'Wähle den Ordner ZOCKO/ROMs auf deiner Speicherkarte. GALAXIO erkennt Spiele anhand von Systemordner und Dateiformat. Die Originale bleiben auf der Karte.';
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
 dialog('SD-Starterpaket','Enthält 20 Spiele für PS1, PS2, NES, Game Boy und CHIP-8. Entpacke die ZIP auf der Karte oder im Gerätespeicher. Wähle in der Android- oder Linux-App unter SD-Karte den Ordner ZOCKO/ROMs. '+(nativeSystem('psx')&&nativeSystem('ps2')?'Alle 20 Titel sind in der Android-APK direkt anwählbar.':'16 Spiele laufen direkt in GALAXIO. Für die vier PS1- und PS2-Spiele brauchst du unter Linux einen passenden Emulator.'),actions);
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
 const start=bundled.find(a=>a.system===s.id), options=[];
 const matches=[...carts,...nativeGames].filter(a=>a.system===s.id&&emulatorChoice(a));
 for(const game of matches.slice(0,6))options.push(['retro:launch:'+game.id,game.name+' spielen']);
 if(matches.length>6)options.push(['retro:select:'+s.id,'Alle Spiele für '+s.name]);
 const folder='ZOCKO/ROMs/'+s.id+'/';
 if(webplay.uses(s.id))return webplay.menu(s);
 if(webplay.active()&&!isIntegrated(s))return dialog(s.name,'Für dieses System ist in der Browserversion kein Emulator enthalten. Welche Systeme auf einem Gerät laufen, hängt von der installierten GALAXIO-Version und der Hardware ab.',[['retro:tab:2','Im Browser spielbar'],['dismiss','Zurück']]);
 if(nativeSystem(s.id)){
   if(android)options.push(['retro:pick:'+s.id,'Spieldatei auswählen']);
   for(const game of pack.filter(a=>a.system===s.id))options.push(['retro:launch:'+game.id,game.name+(android?' spielen':' ansehen')]);
   options.push(['retro:card','SD-Karte'],['dismiss','Zurück']);
   const extra=s.id==='ps2'?' OpenGL ES 3.2 erforderlich.':s.id==='psx'?' Bei mehreren CD-Spuren verwende ein eigenes CHD-Image.':'';
   return dialog(s.name,nativeFormats[s.id].map(x=>'.'+x).join(' · ')+'.'+extra+
     (android?' Ordner '+folder+'. Zum Start benötigt GALAXIO Speicher für eine Arbeitskopie.':' Die native Emulation läuft in der Android-APK.'),options);
 }
 if(insideOnly()&&!isIntegrated(s))return dialog(s.name,'Nur Katalog. GALAXIO erkennt Dateien in '+folder+' auf der SD-Karte. Für dieses System ist kein interner Emulator enthalten.',[['retro:tab:2','Eingebaute Systeme'],['dismiss','Zurück']]);
 if(start)options.push(['retro:launch:'+start.id,start.name+' spielen']);
 if(isIntegrated(s))options.push(['retro:import:'+s.id,'Intern importieren']);
 if(host==='linux')options.push(['retro:pick:'+s.id,'Spieleordner öffnen']);
 const preferred=emulatorChoice(null,s), choices=emulators(s);
 if(host==='linux'&&!preferred&&['n64','ps2','psx','snes','nds','virtualboy','fds','megadrive','32x','segacd','a2600','a5200','a7800','ngp','ngpc','pce','pcecd','ws','wsc','coleco','c64'].includes(s.id))
   options.unshift(['retro:online:'+s.id,'Im Browser öffnen']);
 if(host==='linux'&&(choices.length>1||read(defaultKey(s), 'auto')!=='auto'))
   options.push(['retro:emulator:'+s.id,'Systemstandard ändern']);
 for(const a of romApps(s))options.push(['retro:launch:'+a.id,s.name+(romApps(s).length>1?' · Variante '+(romApps(s).indexOf(a)+1):'')+(a.native?' öffnen':' einrichten')]);
 options.push(['dismiss','Zurück']);
 let info=(insideOnly()?[s.ext[0]]:s.ext).map(x=>'.'+x).join(' · ')+'. Ordner '+folder;
 if(host==='linux'&&preferred)info+=' Bereit zum Spielen.';
 if(s.internalOnly)info+=' Dateien mit 2 bis 3584 Byte. Die Pause zeigt die Steuerung.';
 if(s.id==='nes')info+=' Intern wird .nes unterstützt.';
 if(!insideOnly()&&s.emulators.includes('retroarch')){
   if(!preferred&&get('retroarch')?.native)info+=' Prüfe die Einrichtung der Konsole.';
   info+=' Je nach Spiel kann eigene Firmware nötig sein.';
 }
 dialog(s.name,info,options);
}
function romMenu(a){
 const s=system(a.system),options=[],packed=a.id.startsWith('pack:');
 const preferred=emulatorChoice(a), choices=emulators(s,a);
 if(preferred){
   const order=[preferred,...choices.filter(em=>em.key!==preferred.key)];
   for(const em of order)options.push(em.id==='internal'?['retro:play:'+a.id,em===preferred?'Spielen':s.name+' · Variante '+(choices.indexOf(em)+1)]:
     ['retro:via:'+em.key+':'+a.id,em===preferred?'Spielen':s.name+' · Variante '+(choices.indexOf(em)+1)]);
 }
 if(host==='linux'&&(choices.length>1||read(defaultKey(s,a),'auto')!=='auto'))
   options.push(['retro:emulator:'+a.id,'Standard für dieses Spiel']);
 for(const em of romApps(s,a)){
   if(!em.native)options.push(['retro:launch:'+em.id,s.name+' einrichten']);
   else if(em.id==='retroarch'&&!s.cores.some(c=>installedCores.has(c)))
     options.push(['retro:system:'+s.id,'Einrichtung prüfen']);
 }
 if(!packed)options.push(['art:game:'+a.id,'Cover auswählen']);
 if(packed)options.push(['retro:starter','ZIP für SD-Karte']);
 if(a.id.startsWith('cart:')||(android&&!packed&&a.source!=='sd'))options.push(['retro:forget:'+a.id,'Entfernen']);
 if(host==='linux')options.push(['quality:title:'+a.id,'Spielprofil']);
 options.push(['dismiss','Zurück']);
 const where=packed?'SD-Starterpaket':a.id.startsWith('cart:')?'Interne Kopie auf diesem Gerät':a.source==='sd'?'SD-Karte':'Lokale Datei';
 let hint='';
 if(a.available===false)hint='Der Zugriff ist abgelaufen. Bitte die Datei erneut auswählen.';
 else if(insideOnly()&&!preferred)hint='Nur Katalog. Für diese Datei ist kein interner Emulator enthalten.';
 else if(nativeSystem(s.id))hint=(packed?a.description+' ':'')+s.name+(android?' · Lokaler Start in GALAXIO.':' · In der Android-APK spielbar.');
 else if(packed)hint=a.description+(host==='browser'?' Die vier Konsolentitel im SD-Paket benötigen einen Emulator unter Linux.':'');
 else if(host==='linux')hint=quality.readiness(a).note;
 else if(a.ext==='elf')hint='Programm für PlayStation 2.';
 else if(a.ext==='exe')hint='PS-X EXE für einen PS1-Emulator.';
 dialog(a.name,s.name+' · '+where+' '+hint.trim(),options);
}
async function startCart(a){
 if(a&&pack.includes(a)&&webplay.uses(a.system))return webplay.start(a);
 if(a&&nativeSystem(a.system)){
   if(a.system==='ps2'&&android&&hub.profile().gl&&hub.profile().gl<0x30002)return dialog(a.name,'Dieses Gerät meldet keine Unterstützung für OpenGL ES 3.2. PlayStation 2 ist hier nicht verfügbar.');
   if(!android)return dialog(a.name,'Die Vorschau zeigt das Spielmenü. Zum Spielen brauchst du die GALAXIO-App für Android.');
   if(!modal.hidden)close();
   if(a.available===false||!isIntegrated(system(a.system),a)||!android.playNative(a.id))return show('Spiel derzeit nicht verfügbar.');
   logged(a.id);return;
 }
 try{
   let bytes;
   if(a.id.startsWith('rom:')){
     const data=android?android.cart(a.id):(await hostAPI('cart',{id:a.id})).data;
     if(!data)throw Error('Keine Datei');
     const raw=atob(data);bytes=new Uint8Array(raw.length);
     for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
     const hash=await crypto.subtle.digest('SHA-256',bytes);
     a={...a,saveId:'cart:'+Array.from(new Uint8Array(hash),c=>c.toString(16).padStart(2,'0')).join('')};
   }else if(!a.port)bytes=await Retro.unpack(a);
   // Detect exact copies from the SD starter pack by content, not filename.
   // Their original gamepad mapping and instruction rate differ per title.
   if(bytes&&bytes.length<=3584&&a.system==='chip8'){
     const encoded=btoa(String.fromCharCode(...bytes));
     const preset=bundled.find(item=>item.system==='chip8'&&item.data===encoded);
     if(preset)a={...preset,id:a.id,name:a.name,saveId:a.saveId};
   }
   if(!modal.hidden)close();
   if(Retro.active||window.jetInput)return;
   quality.begin(a.id);
   Retro.start(a,bytes,error=>{
     quality.end();
     $('#frame').inert=false;render(true);
     if(error)dialog('Emulation gestoppt',error);
   });
   $('#frame').inert=true;logged(a.id);
 }catch{quality.end();dialog(a.name,'Der interne Emulator konnte die Spieldatei nicht laden. Prüfe Format und Kompatibilität. Die unterstützten Dateitypen findest du unter Systeme.')}
}
async function openExternal(id,url){
 if(url&&!online){dialog('Keine Verbindung','Verbinde dein Gerät mit dem Internet. Die mitgelieferten Spiele funktionieren auch offline.');return false}
 if(android){
   if(/^(pkg|setup|install|game):/.test(id)||blocked(get(id.replace(/^web:/,''))))return false;
   return android.launch(id);
 }
 const service=id.replace(/^web:/,''),cloud=['Stream','Cloud'].includes(get(service)?.kind)||['xboxremote','xbox_all'].includes(service);
 if(host==='linux'){
   if(read('streamWindow',true)&&cloud)id='screen:'+service;
   const res=await hostAPI('launch',{id});
   if(!res.ok)throw Error(res.error);
   return true;
 }
 return portal.navigate(url);
}
function setup(a){
 if(insideOnly())return show('Dieser Dienst bietet hier keinen integrierten Start.');
 const url=a.linux?.setup||a.setup;
 const options=url?[['retro:setup:'+a.id,'Anleitung öffnen']]:[];
 dialog(a.name,a.info+' '+(host==='browser'?'Für lokale Apps ist die GALAXIO-Version für Linux oder Android nötig.':'Installiere oder öffne die passende App und lade die Liste danach neu.'),[...options,['dismiss','Schließen']]);
}
async function run(id,recommended=false){
 const a=get(id);if(!a)return;
 if(host==='linux'&&a.kind==='Emulator'&&a.native){
   if(!modal.hidden)close();
   pcOpen=false;tab=4;retroPage=5;group=id;query='';return render();
 }
 if(tab===4&&retroPage===5&&a.system){
   const selected=appChoice(a);
   return selected?via(a,selected.key):romMenu(a);
 }
 if(id.startsWith('droid:'))return apc.action('android:'+id.slice(6));
 if(id.startsWith('win32:'))return apc.action('game:'+id.slice(6));
 if(id.startsWith('pack:')&&(webplay.uses(a.system)||nativeSystem(a.system)&&android))return startCart(a);
 if(a.classic&&(!a.localId||tab===6||tab===4&&retroPage===3))return retroStore().release(a);
 if(insideOnly()&&(blocked(a)||id.startsWith('pkg:')||a.kind==='Remote'&&id!=='xboxremote'))return show('In GALAXIO für Android nicht verfügbar.');
 if(recommended||tab===0||tab===1&&filter!==5&&a.localId){
   clock();const route=quality.preferred(a);
   if(route==='cloud')return retroAction('cloudplay:'+id);
   if(route==='local'&&a.system)return startPreferred(a);
   if(route==='local'&&a.localId)return book.start(a);
 }
 if(id.startsWith('wine:'))return pc.play(id);
 if(id==='jet'){
   quality.begin(id);logged(id);$('#frame').inert=true;window.jetStart(()=>{quality.end();$('#frame').inert=false;render(true)});return;
 }
 if(a.kind==='Stream'&&(tab===2||tab===0||tab===1&&filter===5))return retroAction('cloudplay:'+id);
 if(tab===0&&id.startsWith('cart:'))return startCart(a);
 if(a.system)return a.data||a.port?startCart(a):startPreferred(a);
 if(book.known(a)&&(a.kind==='Titel'||tab===1||tab===0)){
   if(a.localId&&!(tab===1&&filter===5))return book.start(a);
   return book.details(a);
 }
 if(a.kind==='Plattform'&&!hub.native(a))return hub.details(a);
 if(a.kind==='Tipp'||a.kind==='Spiele')return pickInfo(a);
 if(a.kind==='Stream')return book.details(a);
 if(a.kind==='Emulator')return dialog('Konsole einrichten','Prüfe die Unterstützung für dein Gerät beim Anbieter.',[...(a.linux?.setup||a.setup?[['retro:setup:'+a.id,'Einrichtung öffnen']]:[]),['dismiss','Zurück']]);
 clock();
 if(a.url&&!online&&!hub.native(a))return openExternal(id,a.url);
 if(!a.url&&!a.available&&!id.startsWith('pkg:'))return setup(a);
 try{
   if(await openExternal(id,hub.native(a)?null:a.url))return logged(id);
 }catch(e){if(a.url)return dialog(a.name,e.message||'Start fehlgeschlagen.')}
 if(a.info)return setup(a);
 dialog(a.name,'Der Start ist fehlgeschlagen. Prüfe, ob die App noch installiert ist.');
}
async function via(a,key){
 if(host!=='linux'||!a||!(/^(rom|pack):/.test(a.id)))return;
 const em=emulators(system(a.system),a).find(option=>option.key===key&&option.id!=='internal');
 if(!em)return romMenu(a);
 let why='Emulator oder Datei ist nicht mehr verfügbar. Bitte neu prüfen.';
 try{
   const res=await hostAPI('rom',{id:a.id,emulator:em.id,...(em.core?{core:em.core}:{})});
   if(res.ok){logged(a.id);close();return}
   if(res.error)why=res.error;
 }catch{}
 dialog(em.name,why,[['retro:scan','Neu prüfen'],['retro:configure:'+em.id,'Einstellungen'],['dismiss','Zurück']]);
}
async function removeGame(a){
 if(!a)return;
 try{
   if(a.id.startsWith('cart:'))await Retro.forget(a.id);
   else if(!android||a.source==='sd'||!android.forget(a.id))return show('Eintrag konnte nicht entfernt werden.');
   else await Retro.forgetCover(a.id).catch(()=>{});
   try{localStorage.removeItem('zocko.'+defaultKey(system(a.system),a))}catch{}
   await romArt.forget(a.id).catch(()=>{});
   fav=fav.filter(f=>f!==a.id);recent=recent.filter(f=>f!==a.id);
   write('favorites',fav);write('recent',recent);close();await refresh();render();show('Aus der Bibliothek entfernt.');
 }catch{show('Fehler beim Entfernen.')}
}
async function retroAction(cmd){
 const [op,...parts]=cmd.split(':'),arg=parts.join(':'),a=get(arg);
 switch(op){
  case 'tab':if(!modal.hidden)close();tab=4;retroPage=+arg;group='Alle';query='';return render();
  case 'online':{
    if(host!=='linux'||(arg&&!profiles.some(s=>s.id===arg)))return;
    if(!modal.hidden)close();
    const url='https://nexowatt.github.io/ZOCKO/spielen/#'+(arg?'system/'+arg:'emulatoren');
    try{
      const res=await hostAPI('browser',{url});
      if(!res?.ok)throw Error(res?.error);
    }catch{show('Web-Player nicht erreichbar. Prüfe Internet und Chromium.')}
    return;
  }
  case 'scan':if(!modal.hidden)close();await refresh();render(true);return show('Konsolen neu geprüft.');
  case 'options':if(a?.system)return romMenu(a);return;
  case 'configure':
    if(host!=='linux'||!a?.native||a.kind!=='Emulator')return;
    if(!modal.hidden)close();
    try{await openExternal(a.id,null)}catch{show('Emulator-Einstellungen sind nicht verfügbar.')}
    return;
  case 'emulator':return pickEmulator(arg);
  case 'prefer':return pickEmulator(parts.slice(1).join(':'),parts[0]);
  case 'group':group=arg;render();choose($('.categories .active'));return;
  case 'guide':{
    const kind=tab===2?'Cloud':'Remote';
    if(insideOnly())return dialog('Webzugang','Öffne einen Anbieter in GALAXIO. Die Verfügbarkeit von Login und Wiedergabe in der Webansicht hängt vom Anbieter ab.',[['quality:network','Streaming testen'],['dismiss','Schließen']]);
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
  case 'select':
    if(!system(arg))return;
    if(!modal.hidden)close();
    changePage(4);query=system(arg).name;render();return;
  case 'system':if(!modal.hidden)close();return inspectSystem(system(arg));
  case 'launch':if(!modal.hidden)close();return run(arg);
  case 'setup':
    if(insideOnly())return;
    close();
    try{if(!await openExternal('setup:'+arg,android?a.setup:a.linux?.setup||a.setup))show('Einrichtung nicht verfügbar.')}
    catch(e){show(e.message||'Einrichtung fehlgeschlagen.')}return;
  case 'add':
    if(webplay.active())return dialog('Spiel hinzufügen','NES, Game Boy, GBC, GBA, Master System, Game Gear, SG-1000, CHIP-8 und SUPER-CHIP lassen sich hier offline speichern. Für weitere Konsolen wählst du zuerst das System und dann eine eigene Datei.',
      [['retro:tab:2','System und Datei wählen'],['retro:import:all','Offline importieren'],['browser:show','Webbrowser'],['dismiss','Zurück']]);
    return dialog('Spiel hinzufügen','Kopiere eigene Dateien mit .nes, .gb, .gbc, .gba, .sms, .gg, .sg, .ch8, .sc8 in GALAXIO. Weitere Formate findest du unter Systeme. Nutze nur Spiele, für die du die nötigen Rechte hast.',[['retro:import:all','Module auswählen'],...['psx','ps2','n64'].filter(nativeSystem).map(s=>['retro:system:'+s,system(s).name]),['retro:systems','Andere Systeme'],['retro:card','SD-Karte'],['browser:show','Webbrowser'],['dismiss','Zurück']]);
  case 'systems':close();tab=4;retroPage=1;return render();
  case 'import':{
    const input=$('#import-cart');input.accept=arg==='all'?'.nes,.gb,.gbc,.gba,.sms,.gg,.sg,.ch8,.sc8':'.'+(system(arg)?.ext[0]||arg);input.value='';
    if(!modal.hidden)close();
    input.click();return;
  }
  case 'rescan':
    if(!modal.hidden)close();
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
  case 'via':return via(get(parts.slice(1).join(':')),parts[0]);
  case 'play':return startCart(a);
  case 'forget':return dialog('Eintrag entfernen?',arg.startsWith('cart:')?'Die interne Kopie und ihr GALAXIO-Spielstand werden gelöscht. Die Originaldatei bleibt erhalten.':'Die Datei bleibt erhalten. Nur die Verknüpfung wird entfernt.',[['dismiss','Abbrechen'],['retro:confirm:'+arg,'Entfernen']]);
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
 if(ok!==files.length)dialog('Import',ok+' von '+files.length+' übernommen. Pro Auswahl bis zu 40 unkomprimierte Spiel-Dateien der neun integrierten Systeme. Prüfe Dateiformat, Speicherplatz und Schreibzugriff. Weitere Formate sind plattformabhängig.');
 else show(ok+' eingelesen. Doppelte Dateien werden nur einmal angezeigt.');
});
function back(){
 if(!modal.hidden)return close();
 if(pcOpen==='android')return apc.action('back');
 if(pcOpen)return pc.action('back');
 if(tab===4&&retroPage===5){retroPage=2;group='Alle';query='';return render()}
 if(tab===4&&retroPage!==0){retroPage=0;query='';return render()}
 if(tab===7&&media.active())return media.action('back');
 if(tab!==0)return changePage(0);
 if(host!=='browser')return act('leave');
 choose(preferred())
}
async function act(action,el){
 const id=idOf(el);
 if(!action)return;
 if(action.startsWith('remote:'))return remote.action(action.slice(7));
 if(remote.applies()&&action.startsWith('hub:details:')&&get(action.slice(12))?.kind==='Remote'){
   const key=action.slice(12);
   return remote.action('help:'+(key==='steam'&&!remote.supported(key)?'moonlight':key));
 }
 if(action==='portal:tab')return portal.tab();
 if(action==='portal:licenses')return portal.navigate(new URL('cores/licenses.html',location.href));
 if(action.startsWith('webplay:'))return webplay.action(action.slice(8));
 if(action.startsWith('browser:'))return browser.action(action.slice(8));
 if(action.startsWith('art:'))return romArt.action(action.slice(4));
 if(action.startsWith('quality:'))return quality.action(action.slice(8));
 if(action==='mapping')return controller.setup();
 if(action.startsWith('apc:'))return apc.action(action.slice(4));
 if(action.startsWith('pc:'))return pc.action(action.slice(3));
 if(action.startsWith('book:'))return book.action(action.slice(5));
 if(action.startsWith('media:'))return media.action(action.slice(6));
 if(action.startsWith('hub:'))return hub.action(action.slice(4));
 if(action.startsWith('update:'))return updates.action(action.slice(7));
 if(action.startsWith('cloud:'))return cloudAction(action.slice(6));
 if(action.startsWith('pad:'))return controller.act(action);
 if(action.startsWith('center:'))return center.action(action.slice(7));
 if(action.startsWith('retro:'))return retroAction(action.slice(6));
 if(action==='home:find'){
   if(!searchField()||pcOpen)changePage(1);
   if(searchField())return searchKeyboard();
   return;
 }
 if(action==='home:favorites'){
   media.reset();pcOpen=false;book.reset();tab=1;filter=1;render();$('#frame').scrollTop=0;return;
 }
 if(action.startsWith('page:'))return changePage(+action.slice(5));
 if(action.startsWith('filter:')){book.reset();filter=+action.slice(7);render();choose($('.filters .active'),false);return}
 switch(action){
  case 'run':return run(id);
  case 'back':return back();
  case 'pin':return pin(idOf(selection));
  case 'favorite':return pin(id);
  case 'ok':if(selection&&selection===searchField())return searchKeyboard();if(selection&&!selection.closest('footer'))selection.click();return;
  case 'dismiss':return close();
  case 'device':clock();return quality.action('device');
  case 'test':testing=true;return controller.test();
  case 'home-mode':return deviceMode();
  case 'web-progress':return android?.webDownloads?.();
  case 'os':case 'homepick':if(!modal.hidden)close();if(!android?.launch(action==='os'?'settings':'home'))show('Öffne die Einstellungen direkt über Android.');return;
  case 'refresh':await refresh();clock();render(true);show('Bibliothek aktualisiert');return;
  case 'help':return dialog('So spielst du','Tippe auf ein Spiel. Langes Drücken oder X speichert es als Favorit. Bis zu fünf Apps oder Dienste erscheinen im Schnellstart. Mit L/R oder Q/E wechselst du den Bereich. In Retro wechseln die Trigger die Unterseiten. In den integrierten Emulatoren öffnet L oder Esc die Pause. Start ist Enter, Select ist die Leertaste. Pfeiltasten bewegen die Auswahl, A oder Enter startet, B oder Esc führt zurück. In der Android-Cloudansicht führt L1 + R1 + Start oder F10 direkt zurück. Für Cloud-Spiele brauchst du Internet und gegebenenfalls ein Konto beim Anbieter. Dort gelten dessen Spiel- und Geräteanforderungen.');
  case 'reset':return dialog('Einträge löschen?','Favoriten und Verlauf werden auf diesem Gerät geleert. Dein Jetstrom-Rekord bleibt erhalten.',[['dismiss','Abbrechen'],['clear','Löschen']]);
  case 'clear':fav=[];recent=[];write('favorites',[]);write('recent',[]);close();render(true);show('Einträge gelöscht');return;
  case 'about':return dialog('GALAXIO 0.12.55','Testversion für '+platform()+'. Spiel und Menü funktionieren lokal. Cloud-Angebote nutzen unter Android die integrierte Webansicht. Anmeldedaten bleiben beim jeweiligen Anbieter. GALAXIO unter MIT. Emulatoren, Windows-Laufzeit und Schriften unter eigenen Lizenzen.',[['dismiss','Schließen'],['licenses','Lizenzen']]);
  case 'licenses':return dialog('Lizenzen','GALAXIO · JSNES · Game Boy · mGBA · TotalSMS · PCSX-ReARMed · Play! · ParaLLEl · Boxedwine · Box64 · Winlator · Wine · Space Grotesk · Racing Sans One',[['dismiss','Schließen']],'<pre style="font:inherit;font-size:.81em;white-space:pre-wrap;max-height:40vh;overflow:auto">'+esc($('#license').content.textContent)+'</pre>');
  case 'console':return dialog('GALAXIO als Linux-Sitzung',consoleSession?'Du bist im Konsolenmodus. Mit Super + Z holst du GALAXIO zurück. Alt + Tab wechselt zwischen Spielen und Programmen. Über System kannst du dich abmelden. Speichere vorher alle Spielstände.':'Installiere auf deinem Linux-PC das Debian-Paket mit Openbox. Melde dich ab und wähle auf dem X11-Anmeldebildschirm GALAXIO als Sitzung. Dein anderer Desktop bleibt auswählbar. Im Browser wird nur die Oberfläche gezeigt.',[['dismiss','Schließen']]);
  case 'screen':return dialog('Cloud-Fenster','Im eigenen Fenster startet jeder Cloud-Anbieter im Vollbild mit einem getrennten Chromium-Profil. F11 blendet die Browserleiste ein oder aus. Mit Alt + F4 schließt du das Fenster. Im Konsolenmodus holt Super + Z das Menü zurück.',[['screen-app','Eigenes Fenster im Vollbild'],['screen-web','Standardbrowser'],['dismiss','Abbrechen']]);
  case 'screen-app':case 'screen-web':write('streamWindow',action==='screen-app');close();render(true);return;
  case 'leave':
    if(pc.working())return dialog('Vorgang läuft','Warte den aktuellen Installations- oder Startvorgang ab, bevor du GALAXIO beendest.');
    if(consoleSession)return dialog('GALAXIO-Sitzung beenden?','Du wirst abgemeldet. Offene Spiele und Programme werden geschlossen. Speichere deine Daten und warte laufende Installationen ab.',[['dismiss','Bleiben'],['quit','Abmelden']]);
    return dialog('GALAXIO verlassen?',android?'Android schließt die App. Falls GALAXIO deine Start-App ist, wähle unter System zunächst einen anderen Startbildschirm.':'Die lokale Oberfläche wird geschlossen.',[['dismiss','Bleiben'],['quit','Verlassen']]);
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
 if(modal.hidden&&e.target===searchField()){
   e.preventDefault();choose(e.target,false);return searchKeyboard();
 }
 if(b&&(modal.hidden||modal.contains(b)))act(b.dataset.action,b);
 else if(e.target===modal)close()
});
function move(key){
 const box=selection?.getBoundingClientRect();
 if(!selection)return;
 const field=modal.hidden&&searchField();
 if(field){
   const first=searchFirst(),head=stage.querySelector('.book-tabs button.active,.section .filters button.active');
   if(key==='up'&&(selection===first||selection===$('#cloud-grid button')))return choose(field);
   if(key==='up'&&selection===field&&head)return choose(head);
   if(key==='down'&&selection===head)return choose(field);
   if(key==='down'&&selection===field&&first&&focusLane?.horizontal!==false)return choose(first);
 }
 if(compactMenu()){
   const next=adjacentTile(selection,box,key);
   if(next){menuScroll(next);return choose(next,false)}
 }
 neighbor(box,key);
}
window.padNotice=show;
const heldGameKeys=new Set();
const keyUp=key=>{heldGameKeys.delete(key);Retro.active?.key(key,false)};
window.padBack=()=>Retro.active?Retro.active.key('menu',true):keyDown('b');
const keyDown=key=>{
 if(portal.game()){
   heldGameKeys.add(key);
   if(['l','r','start'].every(k=>heldGameKeys.has(k)))close();
   return;
 }
 if(Retro.active)return Retro.active.key(key,true);
 if(window.jetInput){window.jetInput(key);return}
 document.body.classList.add('keys');
 if(testing&&key!=='b'){$('.testkey').textContent=({up:'↑ Oben',down:'↓ Unten',left:'← Links',right:'→ Rechts'})[key]||key.toUpperCase();return}
 if(key==='b')return back();
 if(!selection?.isConnected||selection.disabled||!modal.hidden&&!modal.contains(selection)){
   const fallback=modal.hidden?preferred():buttons()[0];
   if(!fallback)return;
   choose(fallback);
   if(key==='a')return; // a refreshed dialog must not confirm a different action
 }
 if(modal.hidden&&(key==='y'||key==='a')){
   const field=searchField();
   if(field&&(key==='y'||selection===field))return searchKeyboard();
 }
 if(typing()){
   if(key==='start')return searchEdit('apply');
   if(key==='x')return searchEdit('erase');
   if(key==='y')return searchEdit('space');
 }
 if(key==='a'){prevent=false;return selection.click()}
 if(['up','down','left','right'].includes(key))return move(key);
 if(!modal.hidden)return;
 if(key==='l'||key==='r')return changePage(order[(order.indexOf(tab)+(key==='r'?1:-1)+order.length)%order.length]);
 if(tab===1&&['lt','rt'].includes(key)){
   const tabs=book.tabs();filter=tabs[(tabs.indexOf(filter)+(key==='rt'?1:tabs.length-1))%tabs.length];book.reset();return render();
 }
 if(pcOpen&&['lt','rt'].includes(key))return;
 if(tab===7&&['lt','rt'].includes(key))return hub.step(key==='rt'?1:-1);
 if(tab===2&&['lt','rt'].includes(key))return cloudAction(String((cloudPage+(key==='rt'?1:2))%3));
 if((tab===6||tab===4&&retroPage===4)&&['lt','rt'].includes(key)){
   const groups=[...stage.querySelectorAll('.categories button')],i=groups.findIndex(b=>b.classList.contains('active'));
   return groups[(i+(key==='rt'?1:-1)+groups.length)%groups.length]?.click();
 }
 if(tab===4&&['lt','rt'].includes(key))return retroAction('tab:'+((retroPage+(key==='rt'?1:3))%4));
 if(key==='select')return quality.action('title:'+idOf(selection));
 if(key==='x')return pin(idOf(selection));
 if(key==='start')return changePage(3);
 if(key==='y'){pcOpen=false;book.reset();tab=1;filter=1;return render()}
 if(key==='select')return act('help')
};
const retroKeys={Escape:'menu',Enter:'start',' ':'select',z:'a',x:'b',q:'lt',e:'rt'};
document.addEventListener('keyup',e=>{if(Retro.active)keyUp(retroKeys[e.key]||map[e.key])});
const map={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'a',' ':'a',Escape:'b',Backspace:'b',x:'x',y:'y',a:'a',b:'b',q:'l',e:'r',F1:'select'};
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.altKey||e.metaKey)return;
 if(portal.game()){
   if(e.key==='F10'||e.key==='Escape'){e.preventDefault();close()}
   return;
 }
 if(typing()&&e.isTrusted&&!e.isComposing){
   // Printable hardware keys are text here. Synthetic Wii Enter is still A.
   if(e.key==='Enter'||e.key==='Backspace'||[...e.key].length===1){
     e.preventDefault();
     if(e.key==='Enter'){if(!e.repeat)searchEdit('apply');return}
     if(e.key==='Backspace')return searchEdit('erase');
     return searchEdit('type',e.key);
   }
 }
 if(e.target.matches('.apc-fields select'))return;
 if(e.target.matches('input')){
   if(e.target===searchField()&&['Enter','Escape'].includes(e.key)){
     e.preventDefault();e.target.blur();choose(e.key==='Enter'&&searchFirst()||e.target);return;
   }
   if(e.target.id==='browser-url'){
     if(e.key==='Enter'||e.key==='Escape'){
       e.preventDefault();e.target.blur();if(e.key==='Enter')act('browser:open');else close();
     }
     return;
   }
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
document.addEventListener('focusin',e=>{if(!Retro.active&&e.target.matches('button,#stage input[type=search]')&&!e.target.closest('footer'))choose(e.target,false)});
const controller=ZPad.create({android:!!android,down:keyDown,up:keyUp,dialog,close,show,
 isGame:()=>!!Retro.active||!!window.jetInput||portal.game(),isTest:()=>testing,
 isMenu:()=>modal.hidden&&!previewsPaused,isPCMenu:pcMenu});
window.padKey=(key,profile)=>controller.input(key,true,profile);
window.padKeyUp=(key,profile)=>controller.input(key,false,profile);
let refreshTimer;
window.padResume=()=>{clearTimeout(refreshTimer);clock();refreshTimer=setTimeout(async()=>{
 if(previewsPaused&&host==='linux')return;
 await refresh();
 if(previewsPaused)return;
 updates.poll();
 if(!modal.hidden||window.jetInput||Retro.active)return;
 if(document.activeElement?.id==='book-search'){$('#book-grid').innerHTML=book.grid();romArt.scan(stage)}
 else if(!document.activeElement?.matches('input'))render(true)},100)};
function previewRoute(){
 if(android||host!=='browser'||window.jetInput||Retro.active||!modal.hidden)return;
 if(/^#gameplay(?:\/(rp6|android|pc|pi))?$/.test(location.hash)){
   hub.preview(location.hash.split('/')[1]);changePage(3);quality.overview();return
 }
 const requested=/^#system\/([a-z0-9]+)$/.exec(location.hash);
 if(webplay.active()&&requested&&profiles.some(s=>s.id===requested[1])){
   retroAction('tab:2');inspectSystem(system(requested[1]));return;
 }
 if(location.hash==='#remote/os'){changePage(5);return}
 if(location.hash==='#emulatoren'){retroAction('tab:2');return}
 if(location.hash==='#webbrowser'){changePage(7);browser.action('show');return}
 if(webplay.active()&&/^#spiel\/(sternwache|schaltwerk|funkfeuer|blitzlicht)$/.test(location.hash)){
   const game=get('pack:'+location.hash.split('/')[1]);
   if(game){retroAction('tab:4');history.replaceState(history.state,'','#game-center');startCart(game);return}
 }
 if(!location.hash&&location.pathname.endsWith('/spielen/')){changePage(4);return}
 // A shared play link may select one shipped cartridge, never import an arbitrary URL.
 const direct=/^#spiel\/(prismapuls|nebelwacht)$/.exec(location.hash);
 if(direct){
   const game=window.ZCenterGames.find(a=>a.name.toLowerCase()===direct[1]);
   if(game){
     retroAction('tab:4');
     history.replaceState(history.state,'','#game-center');
     startCart(game);
     return;
   }
 }
 if(location.hash==='#game-center'){retroAction('tab:4');return}
 if(location.hash==='#store'){changePage(6);return}
 if(location.hash==='#windows'){hub.preview('android');changePage(7);apc.action('open');return}
 if(location.hash==='#linux'){hub.preview('pc');changePage(7);pc.action('open');return}
 const match=/^#(start|cloud|apps|bibliothek|installieren|remote|konten|retro)(?:\/(android|rp6|pc|pi|web))?$/.exec(location.hash);
 if(match){
   hub.preview(match[2]);changePage(({start:0,cloud:2,apps:7,bibliothek:1,installieren:1,remote:5,konten:7,retro:4})[match[1]]);
   if(match[1]==='installieren'){filter=insideOnly()?0:4;render()}
   if(match[1]==='konten')book.action('accounts');
 }
}
window.addEventListener('hashchange',previewRoute);
// Native sessions start with playable titles. A web preview keeps its own route.
if(android||location.hostname==='127.0.0.1'&&/^\/[\w-]{25,}\//.test(location.pathname))tab=4;
clock();render();previewRoute();
if(!android&&host==='browser'&&history.state?.zockoBack&&performance.getEntriesByType('navigation')[0]?.type==='back_forward'){
 const saved=history.state.zockoBack;
 if(Number.isInteger(saved.tab)&&saved.tab>=0&&saved.tab<8){
   changePage(saved.tab);cloudPage=[0,1,2].includes(saved.cloudPage)?saved.cloudPage:1;
   filter=Number.isInteger(saved.filter)&&saved.filter>=0&&saved.filter<=5?saved.filter:0;
   cloudQuery=typeof saved.cloudQuery==='string'?saved.cloudQuery:'';render();
 }
}
$('#file-preview')?.remove();
window.padResume();
setInterval(updates.poll,300000);
window.addEventListener('online',updates.poll);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)updates.poll()});
window.addEventListener('focus',()=>{if(host==='linux'){if(pcOpen)pc.scan();else window.padResume()}});
setInterval(clock,20000);
window.addEventListener('online',clock);window.addEventListener('offline',clock);
})();
