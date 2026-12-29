/* One record per game. A store listing, a stream and an installed game are different capabilities. */
window.ZLibrary=({get,catalog,webplay,mobile,host,hub,btn,esc,ico,dialog,close,run,openExternal,logged,show,refresh,render,
  byIds,tile,quality,items,systems,favorites,history,changePage,selectFilter})=>{
 const filters=['Alle','Favoriten','Lokal','Zuletzt','Installieren','Cloud','Steam'];
 const titles=catalog.filter(a=>a.playId||a.steamId||a.kind==='Stream');
 const known=a=>!!a&&(a.kind==='Titel'||a.kind==='Stream'||!!a.playId);
 const listed=new Map(titles.map(a=>[a.id,a]));
 const steamDevice=()=>hub.profile().arch==='x86_64'||hub.profile().steamArm===true;
 const offers=()=>!mobile().allowed()&&(host()!=='linux'||steamDevice());
 const hasSteam=()=>window.zockoGames&&host()==='linux'&&hub.native(get('app_steam'));
 const tabs=()=>[0,2,...(hasSteam()?[6]:[]),...(offers()?[4]:[]),5,1,3];
 let query='',current=0,local=[];
 function syncSteam(games){
   const installed=new Map(games.filter(a=>/^steam:[1-9][0-9]{0,9}$/.test(a.id)).map(a=>[a.id,a]));
   for(const a of titles){
     if(a.localId?.startsWith('steam:'))a.localId='';
     if(a.steamId&&installed.delete('steam:'+a.steamId))a.localId='steam:'+a.steamId;
   }
   const extra=Array.from(installed.values(),a=>({id:a.id,name:String(a.name||a.id).slice(0,120),kind:'Steam',available:true,
       isGame:true,native:true,icon:'steam',bg:'#10213b',hi:'#1e6688'}));
   local=[...extra,...local.filter(a=>!a.id.startsWith('steam:'))];
 }
 function sync(data){
   const pc=data.platform==='linux'&&data.hardware?.arch==='x86_64';
   const steam=(pc||data.platform==='linux'&&data.hardware?.steamArm===true)&&data.apps?.some(a=>a.id==='app_steam'&&a.native===true);
   const waydroid=new Set((data.platform==='linux'&&data.androidGames||[]).map(a=>a.id));
   for(const a of titles)a.localId=a.playId&&waydroid.has('waydroid:'+a.playId)?'waydroid:'+a.playId:'';
   local=[];
   syncSteam(steam&&data.steamGames||[]);
   if(data.platform==='linux'&&window.zockoGames) local.push(...window.zockoGames.entries(data));
   if(data.platform==='android')local.push(...mobile().games());
   if(pc){
     for(const a of data.heroicGames||[]){
       if(/^heroic:[a-f0-9]{32}$/.test(a.id))local.push({id:a.id,name:String(a.name).slice(0,128),
         kind:'Heroic · '+String(a.store),available:true,isGame:true,native:true,icon:'heroic',bg:'#251d41',hi:'#67539e'});
     }
     for(const a of data.wineGames||[]){
       if(a.ready&&/^wine:[a-f0-9]{32}$/.test(a.id))local.push({id:a.id,name:String(a.name).slice(0,120),
         kind:'Wine',available:true,isGame:true,native:true,icon:'wine',bg:'#352138',hi:'#9e4360'});
     }
   }
 }
 function edition(a){
   const {os,arch}=hub.profile();
   if(os==='linux'&&steamDevice()&&a.steamId)return 'steam';
   return '';
 }
 function localGame(a){
   const check=quality().readiness(a);
   if(check)return check.local;
   if(a.id.startsWith('pack:')&&webplay.uses(a.system))return true;
   if(a.localId||a.id==='jet'||a.native||host()==='android'&&a.internal&&hub.profile().nativeSystems?.includes(a.system))return true;
   if(mobile().allowed()&&a.system&&a.kind!=='Offline'&&(!['chip8','schip','nes','gb','gba','gbc','sms','sg1000','gamegear'].includes(a.system)||a.internal===false))return false;
   if(a.id.startsWith('pack:'))return host()==='android'&&hub.profile().nativeSystems?.includes(a.system);
   return !!a.system&&a.available!==false;
 }
 function status(a,check=quality().readiness(a)){
   if(current===5&&a.kind==='Stream')return 'Xbox Cloud';
   if(check)return check.label;
   if(a.id.startsWith('win32:')||a.id.startsWith('droid:'))return a.kind;
   if(a.isGame&&/^(wine|heroic):/.test(a.id))return a.kind+' · Spielen';
   if(a.localId||a.isGame)return 'Installiert · Spielen';
   if(a.id==='jet'||a.kind==='Offline')return 'Offline spielen';
   if(a.id.startsWith('pack:'))return webplay.uses(a.system)?'Im Browser spielen':'Einrichtung prüfen';
   const cloud=a.kind==='Stream',route=edition(a);

   if(route==='steam')return (a.compatibility?'Steam prüfen':'Steam')+(cloud?' + Cloud':'');
   if(cloud)return 'Xbox Cloud';
   if(mobile().allowed()&&a.steamId)return 'PC · Streaming prüfen';
   if(a.kind==='Titel'||a.playId)return a.playId&&a.steamId?'Android · PC':a.playId?'Android':'PC';
   return a.system?systems(a.system)?.name||a.kind:a.kind;
 }
 const canInstall=a=>known(a)&&!a.localId&&!!edition(a);
 function selection(){
   const data=items();
   const extra=data.clients.filter(a=>!known(a));
   const games=[...titles.filter(a=>a.localId),...local,...data.apps.filter(a=>a.isGame)];
   const builtin=data.roms.filter(a=>a.kind==='Offline');
   const own=data.roms.filter(a=>a.kind!=='Offline'&&!a.id.startsWith('pack:'));
   const ext=data.roms.filter(a=>a.id.startsWith('pack:'));
   const picks=['demo:wolkensaat','demo:kurvenwind','demo:bogenbucht'];
   const first=picks.map(get).filter(Boolean);
   const stream=titles.filter(a=>!a.localId&&a.kind==='Stream');
   const all=[...games,...own,...first,get('jet'),...stream,...titles.filter(a=>a.kind!=='Stream'&&!a.localId&&edition(a)),
     ...builtin.filter(a=>!picks.includes(a.id)),...ext,...titles.filter(a=>a.kind!=='Stream'&&!a.localId&&!edition(a)),
     ...data.apps.filter(a=>!a.isGame),...extra];
   let list=all;
   if(current===1)list=byIds(favorites());
   if(current===2)list=all.filter(localGame);
   // The installed Linux edition already has its own playable library entry.
   if(current===0||current===2)list=list.filter(a=>a.localId||!a.playId||!window.zockoGames?.playOption?.(a)?.installed);
   if(current===3)list=byIds(history());
   if(current===4)list=titles.filter(canInstall);
   if(current===5)list=titles.filter(a=>a.kind==='Stream');
   if(current===6)list=[get('app_steam'),...games.filter(a=>(a.localId||a.id).startsWith('steam:'))];
   const q=query.trim().toLocaleLowerCase('de');
   if(mobile().allowed())list=list.filter(a=>!a.playId||a.kind==='Stream'||a.steamId);
   if(!q)return list;
   return list.filter(a=>[a.name,a.genre,a.search,a.kind,status(a),systems(a.system)?.name,
     a.playId?'Android Google Play':'',a.steamId?'Steam PC':'',a.kind==='Stream'?'Cloud Xbox':''].join(' ').toLocaleLowerCase('de').includes(q));
 }
 function grid(){
   const list=selection();
   if(!list.length){
     const note=query?'Kein Treffer. Prüfe den Namen oder wechsle den Filter.':[
       'Keine Einträge.', 'Halte eine Kachel gedrückt oder drücke X.', 'Keine lokal installierten Spiele.',
       'Hier erscheinen deine zuletzt gestarteten Titel.', 'Für dieses Profil ist kein weiterer lokaler Store-Titel hinterlegt. Nutze Cloud, Retro oder den Store.', 'Keine passenden Cloud-Titel.'][current];
     return '<p class="empty">'+note+'</p>';
   }
   return list.map(a=>{
     if(!known(a)&&!a.isGame)return tile(a,false);
     const check=current===5?null:quality().readiness(a);
     const mark=check?.local?'play':a.kind==='Stream'?'xbox':a.localId||a.isGame?'play':edition(a)==='steam'?'steam':'shop';
     const color=a.kind==='Stream'?'#09724c':a.hi||'#385281';
     return '<button class="tile book-title" data-action="run" data-item="'+esc(a.id)+'" style="--hi:'+color+';--bg:#101927">'+
       window.ZArt.image(a)+'<span class="book-mark">'+ico(mark)+'</span>'+(favorites().includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+
       '<strong>'+esc(a.name)+'</strong>'+quality().caption(check,status(a,check))+'</button>';
   }).join('');
 }
 function view(filter){
   current=filter;
   if(!tabs().includes(current))current=0;
   const buttons=tabs().map(i=>btn('filter:'+i,filters[i],current===i?'active':'')).join('');
   const p=hub.profile(),model=esc(p.model||p.os);
   const device=btn('book:device',ico('tune')+' '+(host()==='browser'?'Vorschau · ':'')+model,'book-device');
   const label=current===6?'Hier siehst du installierte Spiele. Öffne Steam für deine ganze Sammlung.':
     current===4&&host()==='browser'?'Vorschau · Im Store ansehen. Zur Installation brauchst du die Geräte-App.':
     current===4&&host()==='linux'?'Steam-Angebote für dieses Gerät. Prüfe vor dem Kauf die Anforderungen und die Proton-Kompatibilität.':'';
   const tools='<div class="book-tools"><input id="book-search" aria-label="Bibliothek durchsuchen" type="search" maxlength="70" placeholder="Spiel oder Plattform suchen …" value="'+esc(query)+'">'+
     btn('book:add',ico('cart')+' Hinzufügen','plain')+btn('quality:list','Spielprofile','plain')+btn('book:accounts',ico('person')+' Konten','plain')+
     (mobile().hasAndroidGames?.()?btn('apc:installed',ico('pad')+' Android-Spiele','plain'):'')+
     (mobile().allowed()?btn('apc:open',ico('proton')+' PC-Spiele','plain pc-link'):'')+
     (window.zockoGames?btn('games:home',ico('pad')+' Lokal spielen','plain pc-link'):p.os==='linux'&&p.arch==='x86_64'?btn('pc:open',ico('proton')+' PC einrichten','plain pc-link'):'')+
     (host()==='browser'?'':btn('book:refresh',ico('refresh')+' Neu suchen','plain'))+'</div>';
   return '<div class="section book-heading"><h2>Bibliothek</h2>'+device+'</div><div class="filters book-tabs">'+buttons+btn('art:settings','Cover','art-settings')+'</div>'+
     tools+(label?'<p class="book-notice">'+label+'</p>':'')+'<div class="grid book-grid" id="book-grid">'+grid()+'</div>';
 }
 function details(a){
   if(!known(a))return;
   const options=[], route=edition(a), preview=host()==='browser', p=hub.profile();
   const steamReady=host()==='linux'&&hub.native(get('app_steam'));
   let hint=preview?'Vorschau · '+p.model+'. ':'';
   const nativeOption=host()==='linux'&&window.zockoGames?.playOption?.(a);
   if(nativeOption){
     options.push(nativeOption.button);
     hint+='Die Linux-Version läuft direkt auf ZOCKO. Für diese Fassung brauchst du weder Steam noch ein Google-Konto. ';
   }
   if(a.localId)options.push(['book:play:'+a.id,'Jetzt spielen']);
   else if(route==='steam'){
     if(steamReady)options.push(['book:install:'+a.id,'Über Steam installieren']);
     options.push(['book:store:'+a.id,'Steam-Store']);
     options.push(['pc:open',steamReady?'Proton einrichten':'Linux-PC einrichten'],['book:protondb:'+a.id,'Berichte bei ProtonDB']);
     if(!steamReady)options.push(['hub:details:app_steam','Steam einrichten']);
     if(p.steamArm)hint+='ARM64 · Experimentell. Prüfe FEX und Proton. Berichte für PCs sind nur ein Anhaltspunkt. ';
     hint+=a.compatibility?'Prüfe vor dem Kauf die Unterstützung von Steam Play / Proton für dieses Spiel und dein Gerät. ':'Prüfe die Linux-Systemanforderungen bei Steam. ';
   }
   if(a.kind==='Stream'){
     options.push(['retro:cloudplay:'+a.id,'Xbox Cloud öffnen']);
     hint+='Xbox prüft den Cloud-Zugang für dein Konto und Gerät. ';
   }
   if(!route&&!a.localId&&a.kind!=='Stream'){
     if(!nativeOption)hint+=host()==='linux'?quality().readiness(a)?.note||'Keine lokale Fassung hinterlegt.':a.steamId&&mobile().allowed()?'Eine Steam-Lizenz allein enthält keinen Offline-Installer. Die lokale Kompatibilität ist ungeprüft. ':'Keine passende lokale Fassung für dieses Profil hinterlegt. ';
     if(a.playId)options.push(['play:details:'+a.id,'Android-Fassung bei Google Play']);
     if(a.steamId)options.push(['book:store:'+a.id,'PC-Fassung ansehen']);
   }
   const fit=window.zockoCompatibility?.(a,p);
   if(fit&&(route||a.localId))hint+=fit.note+' ';
   if(a.steamId&&window.zockoGames)options.push(...window.zockoGames.options(a,false));
   if(a.steamId&&window.zockoGames&&p.arch==='arm64')options.push(['games:arm','Steam für ARM64 prüfen']);
   if(a.steamId)options.push(['book:steam','Steam-Konto']);
   if(a.steamId&&mobile().allowed())options.push(['apc:open','Eigener PC und Cloud']);
   else if(a.steamId)options.push(['book:remote:'+a.id,'Vom eigenen PC streamen']);
   if(a.kind==='Stream')options.push(['book:remoteXbox:'+a.id,'Eigene Xbox']);
   if(route&&!a.localId&&!nativeOption)hint+=preview?'Die Vorschau öffnet nur die Produktseite.':'Bestätige die Installation im Store. Wechsle danach zurück zu ZOCKO.';
   options.push(['quality:title:'+a.id,'Spielprofil'],['dismiss','Schließen']);
   dialog(a.name,hint.trim()||'Installiertes Spiel auf diesem Gerät.',options);
 }
 function accountPanel(){
   const service=['app_xbox','app_ps','app_steam','app_nintendo','app_epic','app_gog','app_play','luna','geforcenow','boosteroid','shadow','antstream'];
   dialog('Konten & Dienste','Öffne den Anbieter und melde dich dort an. Sitzungen bleiben auf dem Gerät gespeichert. Melde dich nach der Nutzung beim Anbieter ab. ZOCKO speichert keine Passwörter und liest keine Käufe aus.',
     [...service.filter(id=>id!=='app_play'&&(!mobile().allowed()||id!=='antstream')).map(id=>['book:account:'+id,get(id).name]),['dismiss','Schließen']]);
 }
 function steamAccount(){
   const client=host()==='linux'&&hub.profile().arch==='x86_64'&&hub.native(get('app_steam'));
   const options=client?[['hub:launch:app_steam','Im Steam-Client anmelden']]:[];
   options.push(['retro:launch:steam_login','Bei Steam anmelden'],['retro:launch:steam_games','Meine Steam-Spiele'],
      ['retro:launch:steam_account','Accountdetails'],['hub:web:app_steam','Steam-Shop'],['dismiss','Schließen']);
   dialog('Steam-Konto','Melde dich direkt bei Steam an. Am Fernseher kannst du den QR-Code mit der Steam-Mobile-App scannen. '+
     (client?'Die Anmeldung im Client und im Shop gilt jeweils separat.':'Die Webanmeldung öffnet dein Konto und deine Spieleliste. Für das Spielen brauchst du einen kompatiblen Client oder Streaming.'),options);
 }
 async function start(a){
   if(!a?.localId)return details(a);
   close();
   const steam=window.zockoGames&&a.localId.startsWith('steam:');
   try{
     if(await openExternal(a.localId,null)){logged(a.id);return}
     if(steam)return; // The active-session dialog already handled this request.
   }catch(error){
     if(steam&&error.message)return dialog(a.name,error.message,[['dismiss','Schließen']]);
   }
   await refresh();render(true);show('Spiel nicht mehr erreichbar. Die Bibliothek wurde aktualisiert.');
 }
 async function action(key){
   const [cmd,arg]=key.split(':');
   if(cmd==='device'){
     if(host()==='browser')return dialog('Gerät vergleichen','Die Vorschau zeigt die möglichen Spielwege. Eine echte Erkennung erfolgt erst auf dem Gerät.',
        [['book:sample:android','Mi 10T Lite'],['book:sample:rp6','Retroid Pocket 6'],['book:sample:pc','Linux-PC'],['book:sample:pi','Raspberry Pi 5'],['book:sample:web','Browser'],['dismiss','Zurück']]);
     return dialog('Gerät und Apps','Die Hardware wird lokal ermittelt. Prozessor und Arbeitsspeicher allein garantieren keine Spielbarkeit.',[['book:apps','Apps und Gerät anzeigen'],['dismiss','Zurück']]);
   }
   if(cmd==='sample'&&host()==='browser'){close();return hub.action('sample:'+arg)}
   if(cmd==='refresh'){await refresh();render(true);show('Bibliothek aktualisiert.');return}
   if(cmd==='accounts')return accountPanel();
   if(cmd==='steam'||cmd==='account'&&arg==='app_steam')return steamAccount();
   if(cmd==='account'){
     const a=get(arg);if(!a)return;
     if(hub.native(a)){close();return run(a.id)}
     if(a.url)return hub.action('web:'+a.id);
     return hub.details(a);
   }
   if(cmd==='add')return dialog('Spiele hinzufügen','Wähle die Quelle. Lokale Dateien bleiben auf deinem Gerät.',[
     ...(window.zockoGames?[['games:home','Lokal spielen']]:[]),...(mobile().allowed()?[['apc:open','PC-Spiele']]:offers()?[['book:offers','Installierbare Titel']]:[]),['book:shop','Alle Stores'],['retro:add','Eigene Spieldateien'],['retro:card','SD-Karte'],['dismiss','Zurück']]);
   if(cmd==='offers'&&offers()){close();selectFilter(4);return}
   if(cmd==='shop'||cmd==='apps'){close();return changePage(cmd==='shop'?6:7)}
   const a=listed.get(arg);if(!a)return;
   if(cmd==='protondb'&&edition(a)==='steam'){
     close();
     try{if(await openExternal('protondb:'+a.id,'https://www.protondb.com/app/'+a.steamId))return}catch{}
     return show('ProtonDB konnte nicht geöffnet werden.');
   }
   if(cmd==='remote')return dialog('Auf dem eigenen PC spielen','Das Spiel muss auf deinem eingeschalteten PC vorhanden sein. Kopple deinen PC im Client und wähle dort '+a.name+'.',
      [['hub:details:steam','Steam Link'],['hub:details:moonlight','Moonlight'],['book:details:'+a.id,'Zurück']]);
   if(cmd==='remoteXbox')return hub.details(get('xboxremote'));
   if(cmd==='details')return details(a);
   if(cmd==='play')return start(a);
   if(cmd==='store'&&a.steamId){close();return run('shopfor_'+a.id)}
   const route=edition(a);
   if(!mobile().allowed()&&(cmd==='storePlay'||cmd==='install')){
     if(cmd==='install'&&!canInstall(a))return;
     if(cmd==='storePlay'){
       if(!a.playId)return;
       close();return run('playfor_'+a.id);
     }
     if(route==='steam'&&cmd==='install'&&(host()!=='linux'||!hub.native(get('app_steam')))){close();return run('shopfor_'+a.id)}
     const url=route==='steam'&&cmd==='install'?get('shopfor_'+a.id).url:'https://play.google.com/store/apps/details?id='+a.playId;
     close();
     try{
       if(await openExternal('install:'+arg,url))return;
     }catch{}
     show('Der Store ist nicht erreichbar. Prüfe die Verbindung und die App.');
   }
 }
 return {sync,syncSteam,view,grid,action,details,known,start,tabs,local:()=>[...local],search:q=>{query=q},reset:()=>{query=''}};
};
