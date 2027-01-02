// GALAXIO OS. Only a public numeric app ID crosses from a Steam product page.
// The web account, Steam client and Xbox session remain independent.
const osFree=(()=>{
 const games={
   '1815780':{name:'Asphalt Legends',xbox:'pick-asphalt',windows:true},
   '599390':{name:'Battle for Wesnoth',native:'wesnoth'},
   '1536610':{name:'OpenTTD',native:'openttd'},
   '291550':{name:'Brawlhalla',windows:true}
 };
 const order=['1815780','599390','1536610','291550'];
 const valid=id=>/^[1-9][0-9]{0,9}$/.test(id)&&Number(id)<4294967295;
 const done=['dismiss','Schließen'],home=['free:home','Free-to-Play'];
 const arm=()=>hub.profile().arch==='arm64';
 const ready=()=>hub.native(get('app_steam'))&&(!arm()||hub.profile().steamArm===true);
 const setup=()=>arm()?['games:arm','Steam für ARM64']:['deck:status','Steam und Proton'];
 const client=()=>ready()?[arm()?'games:steam':'deck:open','Steam-Client öffnen']:setup();
 const local=id=>all().find(a=>a.id==='steam:'+id||a.localId==='steam:'+id);
 const overview=['free:hub','Steam in GALAXIO OS'];
 const title=id=>games[id]?.name||local(id)?.name||all().find(a=>a.steamId===id)?.name;
 let pending='',busy=false;
 function panel(name,note,options,extra=''){
   if($('#toast').textContent.startsWith('Bibliothek aktualisiert'))$('#toast').hidden=true;
   dialog(name,note,options,extra);
   modal.firstChild.classList.add('local-games','free-panel');
   return modal.firstChild;
 }
 // Only local manifests are authoritative here. Never infer ownership from
 // the storefront, a browser session or a successful handoff to the client.
 async function library(){
   const have=ready();
   const fromSettings=modal.firstChild?.dataset.steamBack==='hub';
   let stale=false;
   if(have){
     const current=panel('Steam','Installierte Spiele werden gesucht …',[done]);
     stale=!await window.zockoGames.syncSteam();
     if(modal.hidden||modal.firstChild!==current)return;
   }
   const installed=new Map();
   if(have)for(const a of all()){
     const id=(a.localId||a.id).match(/^steam:([1-9][0-9]{0,9})$/)?.[1];
     if(id&&valid(id))installed.set(id,a);
   }
   const recentIds=new Map(recent.map((id,i)=>[id,i]));
   const rank=a=>recentIds.get(a.id)??Infinity;
   const quick=[...installed].sort((a,b)=>rank(a[1])-rank(b[1])||a[1].name.localeCompare(b[1].name,'de'))
     .slice(0,2).map(([id,a])=>['free:play:'+id,a.name]);
   const message=!have?'Für lokale Spiele richtest du Steam einmal ein.':stale?'Die Liste konnte nicht aktualisiert werden. Letzter bekannter Stand.':
     installed.size?'Wähle ein installiertes Spiel. Steam übernimmt den Start.':'Noch kein Spiel auf diesem Gerät erkannt. Melde dich zum Installieren im Steam-Client an.';
   const el=panel('Steam',message,[
     have?['games:steam-library','Installierte Spiele · '+installed.size]:setup(),['free:settings','Einstellungen'],
     ...quick,['free:home','Free-to-Play'],['games:lookup','Spiel per App-ID suchen'],
     have?client():['book:steam','Webkonto'],['hub:web:app_steam','Webshop öffnen'],done]);
   el.classList.add('steam-hub');
   el.querySelector('h2').insertAdjacentHTML('afterbegin',ico('steam'));
   for(const button of el.querySelectorAll('.actions button')){
     const key=button.dataset.action;
     const play=key.startsWith('free:play:');
     const icon=play?'play':({'games:steam-library':'pad','free:settings':'gear','free:home':'star','games:lookup':'cart',
       'games:steam':'steam','deck:open':'steam','hub:web:app_steam':'shop','book:steam':'person'})[key];
     if(!icon)continue;
     if(play){
       button.classList.add('steam-quick');
       if(quick.length===1)button.classList.add('single');
       button.title=button.textContent;
     }
     button.innerHTML=ico(icon)+'<span>'+esc(button.textContent)+'</span>';
   }
   if(fromSettings)choose(el.querySelector('[data-action="free:settings"]'));
 }
 function settings(){
   const fromControls=modal.firstChild?.dataset.steamBack==='settings';
   const el=panel('Steam-Einstellungen','Spiele und Profile verwaltest du hier. Für die Anmeldung, Käufe und Steam Input öffnest du den Client.',
     [setup(),['quality:list','Spielprofile'],['free:controls','Controller-Hilfe'],['book:steam','Steam-Webkonto'],
      ...(ready()?[client()]:[]),overview]);
   el.dataset.steamBack='hub';
   if(fromControls)choose(el.querySelector('[data-action="free:controls"]'));
 }
 function controls(){
   const el=panel('Steam mit Controller','Mit dem Steuerkreuz navigierst du. A oder Kreuz bestätigt, B oder Kreis geht zurück. Mit Home oder PS kommst du aus Steam zu GALAXIO OS.',
     [['free:settings','Zurück zu den Einstellungen'],done],
     '<div class="local-note">Für die Maus im Steam-Dialog View + Menü oder Share + Options 1,2 s halten und loslassen. Stick bewegt den Zeiger, A klickt, L1/R1 wechseln das Feld. View + Y oder Share + Dreieck 0,8 s öffnet die Tastatur. Nach einem Fensterwechsel bei Bedarf erneut aktivieren.</div>');
   el.dataset.steamBack='settings';
 }
 function list(){
   const status=ready()?'Melde dich zum Installieren im Steam-Client an.':'Richte für lokale Steam-Spiele zuerst den Client ein.';
   const keys=[...order];
   if(pending&&!keys.includes(pending))keys.unshift(pending);
   panel('Free-to-Play',status+' Bei Xbox Cloud prüft Microsoft deinen Zugang.',
     [...keys.map(id=>['free:title:'+id,(games[id]?.name||'Steam · '+id)+(local(id)?' · Installiert':'')]),
      ['free:catalog','Mehr bei Steam'],client(),['games:lookup','App-ID eingeben'],done]);
 }
 function detail(id,item,message=''){
   const source=games[id],installed=local(id),have=ready(),saved=item?.id===id?item:null;
   const name=title(id)||saved?.name||'Steam-Spiel';
   const choices=[];
   if(installed)choices.push(['free:play:'+id,'Lokal spielen']);
   if(source?.xbox)choices.push(['free:cloud:'+id,'Xbox Cloud öffnen']);
   if(source?.native)choices.push(['games:native:'+source.native,arm()?'Pi-Version ohne Steam':'Linux-Version ohne Steam']);
   const device=hub.profile(), ram=saved?.ramMiB||window.zockoMinimum[id]?.[0];
   const mb=saved?.storageMB||window.zockoMinimum[id]?.[1];
   const low=!installed&&mb>device.freeMB;
   const note=[message];
   if(!installed){
     if(!have)choices.push(setup());
     if(low)choices.push(['os:ota-storage','Speicher prüfen']);
     if(have&&saved?.free===true&&!low&&saved?.current===true)choices.push(['free:confirm:'+id,'In Steam installieren']);
     choices.push(['free:check:'+id,saved?'Bei Steam aktualisieren':'Bei Steam prüfen']);
     if(have)choices.push(['free:store:'+id,'Shop im Steam-Client öffnen']);
     if(saved?.free===false)note.push('Steam bestätigt kein kostenloses Spiel. Prüfe den Preis im Client.');
     else if(!have)note.push('Die Shop-Anmeldung ersetzt die Anmeldung im Steam-Client nicht.');
     if(low)note.push('Prüfe den freien Platz für die lokale Installation.');
   }
   if(arm()){
     if(source?.xbox)note.push('Xbox prüft deinen Cloud-Zugang. Lokal auf dem Pi ist der Start mit ARM64-Proton und DirectX 12 experimentell.');
     else if(source?.native)note.push('Die separate Pi-Version läuft ohne Steam. Spielstände können abweichen.');
     else note.push('Pi 5 · Experimentell. Prüfe '+(saved?.linux?'FEX für Linux-x86':source?.windows?'ARM64-Proton':'FEX oder ARM64-Proton')+' und die Grafik im Spiel.');
   }else if(source?.xbox)note.push('Für Xbox Cloud gelten die Zugangsbedingungen von Microsoft.');
   const ramLow=ram&&device.ramMiB>0&&device.ramMiB<ram;
   const amount=n=>n.toLocaleString('de-DE',{maximumFractionDigits:1});
   const facts=!installed?[
     ram&&('RAM · '+amount(ram/1024)+' GiB'+(ramLow?' benötigt, '+amount(device.ramMiB/1024)+' GiB erkannt':'')),
     mb&&('Speicher · '+amount(mb/1000)+' GB')
   ].filter(Boolean):[];
   choices.push(['free:refresh:'+id,'Installation prüfen'],overview,done);
   const fee=saved?.free===true?(saved.current?' · Kostenlos laut Steam':' · Angaben erneut prüfen'):'';
   panel(name,note.filter(Boolean).join(' ')||'Wähle einen Startweg.',choices,
     '<div class="steam-meta"><strong>Steam · '+esc(id)+(installed?' · Installiert':fee)+'</strong>'+
     facts.map((text,i)=>'<span'+((!i&&ram&&ramLow||text.startsWith('Speicher')&&low)?' class="steam-warn"':'')+'>'+esc(text)+'</span>').join('')+'</div>'+
     (installed?'':'<div class="local-note">Beim Prüfen erhält Steam die App-ID und deine IP-Adresse.</div>'));
 }
 async function inspect(id,cmd){
   const el=panel(games[id]?.name||'Steam',cmd==='check'?'Preisstatus und Anforderungen werden abgerufen …':'Installation wird geprüft …',[done]);
   let result;
   try{
     if(cmd!=='check')await refresh();
     if(el!==modal.firstChild||modal.hidden)return;
     result=await hostAPI('os',{action:cmd==='check'?'requirements-refresh':'requirements-status',id,...(cmd==='check'?{confirm:'yes'}:{})});
   }catch{}
   if(el!==modal.firstChild||modal.hidden)return;
   render(true);
   detail(id,result?.item,result?.ok?'':result?.error||'Prüfung nicht verfügbar.');
 }
 async function send(cmd,id){
   if(busy)return;
   busy=true;
   const origin=modal.firstChild;
   try{
     const installed=local(id);
     if(['cloud','play'].includes(cmd)&&!await osSessions.guard(cmd==='cloud'?'screen:'+games[id].xbox:'steam:'+id))return;
     const result=cmd==='catalog'?await hostAPI('browser',{url:'https://store.steampowered.com/genre/Free%20to%20Play'}):
        cmd==='cloud'?await hostAPI('launch',{id:'screen:'+games[id].xbox}):
        cmd==='play'&&installed?await hostAPI('launch',{id:'steam:'+id}):
        ['store','install'].includes(cmd)?await hostAPI('steam-game',{action:cmd,id,confirm:'yes'}):null;
     if(!result?.ok)throw Error(result?.error||'Bitte den Steam-Client und die Installation prüfen.');
     if(cmd==='play')logged(installed.id);
     if(modal.hidden||modal.firstChild!==origin)return;
     if(cmd==='store'||cmd==='install'){
       const store=cmd==='store';
       panel(title(id)||'Steam · '+id,store?
         'Shopseite im Steam-Client angefordert. Es wurde kein Download gestartet. Mit Home oder PS kommst du zurück.':
         'Anfrage an Steam gesendet. Melde dich im Client an und bestätige dort den Download. Prüfe nach Abschluss die Installation.',
         [store?['free:title:'+id,'Zurück zum Spiel']:['free:refresh:'+id,'Installation prüfen'],
          ['free:controls','Controller-Hilfe'],overview,done]);
     }else close();
   }catch(err){
     if(!modal.hidden&&modal.firstChild===origin)panel('Start prüfen',err.message||'Anfrage fehlgeschlagen.',[home,done]);
   }finally{busy=false}
 }
 return action=>{
   const [cmd,id]=action.split(':');
   if(cmd==='hub')return library();
   if(cmd==='settings')return settings();
   if(cmd==='controls')return controls();
   if(cmd==='home')return list();
   if(cmd==='catalog')return send(cmd);
   if(!valid(id))return;
   pending=id;
   if(['title','refresh','check'].includes(cmd))return inspect(id,cmd);
   if(cmd==='confirm')return panel('Steam-Installation anfragen?',(games[id]?.name||'Steam-Spiel')+' · App-ID '+id+'. Prüfe Titel und Preis im Steam-Client. Der Client verwaltet die Lizenz, mögliche Käufe im Spiel und den Download.',
     [['free:title:'+id,'Abbrechen'],['free:install:'+id,'An Steam senden']]);
   if(cmd==='cloud'&&!games[id]?.xbox)return;
   if(['catalog','cloud','store','install','play'].includes(cmd))return send(cmd,id);
 };
})();
