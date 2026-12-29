/* The store, media websites and local Android launcher have different trust
   boundaries. Only fixed catalog routes or current, opaque app IDs leave here. */
window.ZGooglePlay=({host,android,profile,catalog,get,btn,esc,ico,dialog,close,openExternal,call,refresh,render,show})=>{
 const media=catalog.filter(a=>a.kind==='Katalog'&&a.mediaPackage);
 const games=catalog.filter(a=>a.playId&&catalog.some(x=>x.id==='playfor_'+a.id));
 const clients=new Set();
 const serviceIds=new Set(media.map(a=>a.id));
 let page='',apps=[],enabled=false,linuxRuntime=false,store=false,generation=0;
 const device=()=>!!android?.androidApps&&!!android.showAndroidApps&&!!android.launchAndroidApp;
 const local=()=>device()||linuxRuntime;
 const guest=id=>host()==='linux'&&clients.has('waydroid:'+id);
 const wayStore=()=>guest('com.android.vending');
 const os=()=>host()==='linux'&&typeof window.zockoGames?.playOption==='function';
 const native=a=>os()&&window.zockoGames.playOption(a);
 const target=()=>profile().model||'dieses Gerät';
 const pi=()=>host()==='linux'&&profile().arch==='arm64'&&/Raspberry Pi 5/.test(profile().model)&&!!window.zockoGames;
 const droid=()=>pi()&&window.zockoGames.androidPi?.();
 const droidOption=['games:droid','Android auf dem Pi 5'];
 const mode=()=>store?'Play Store auf diesem Gerät':wayStore()?'Play Store in Waydroid':
   os()?'ZOCKO OS · '+target()+' · Linux':'Google Play im Web';
 const note=()=>store?'Installation und Käufe bestätigst du im Play Store. Danach findest du die App unter „Installiert“.':
   wayStore()?'Öffne den Store in der laufenden Android-Sitzung. Die Webansicht zeigt die Produktseiten.':
   os()?'Google Play installiert auf dem ausgewählten Android-Gerät. Auf diesem Gerät läuft Linux. Für passende Spiele bietet ZOCKO eine eigene Installation an.':
   'Google Play im Web installiert nur auf kompatiblen Android-Geräten deines Google-Kontos.'+
    (host()==='linux'&&!linuxRuntime?' Linux kann APKs ohne Android-Laufzeit nicht starten.':'');
 function devices(){
   const help=store?'Der Play Store ist auf diesem Gerät verfügbar.':
     wayStore()?'Der Play Store ist in Waydroid verfügbar. Google prüft die Kompatibilität.':
     host()==='linux'?'Hier läuft Linux. Eine Anmeldung im Browser macht dieses Gerät nicht zum Android-Installationsziel.':
     'Für die lokale Installation brauchst du ein kompatibles Android-Gerät mit aktivem Play Store.';
   dialog('Gerät bei Google Play',help+' Öffne auf dem Android-Gerät den Play Store mit demselben Google-Konto wie im Browser. Prüfe unter play.google.com/library/devices die Option „In Menüs anzeigen“. Als Alias kannst du „ZOCKO“ eintragen. Google filtert die Liste je nach Spiel.',
     [...(store||wayStore()?[['play:store','Play Store öffnen']]:[]),
      ['play:web:play_devices','Geräte bei Google verwalten'],
      ...(os()?[['games:linux','Linux-Spiele für ZOCKO']]:[]),
      ...(droid()?[droidOption]:[]),
      ...(pi()?[['games:android','Android per USB']]:[]),['dismiss','Zurück']]);
 }
 function inventory(data){
   apps=[];enabled=data?.enabled===true;
   if(!enabled||!Array.isArray(data.apps))return;
   const seen=new Set();
   for(const a of data.apps){
     if(typeof a?.id!=='string'||!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(a.id)||
        seen.has(a.id)||typeof a.name!=='string'||!a.name.trim())continue;
     seen.add(a.id);
     apps.push({id:a.id,name:a.name.slice(0,240),game:a.game===true,stream:a.stream===true,
       service:serviceIds.has(a.service)?a.service:'',
       titleId:device()&&games.some(g=>g.id===a.titleId)?a.titleId:''});
   }
   apps.sort((a,b)=>a.name.localeCompare(b.name,'de'));
 }
 async function sync(response){
   const stamp=++generation;
   linuxRuntime=response.platform==='linux'&&response.androidRuntime===true;
   clients.clear();
   if(response.platform==='linux')for(const list of [response.androidClients,response.androidGames]){
     if(Array.isArray(list))for(const app of list)clients.add(app?.id);
   }
   store=false;
   try{store=!!android?.playStoreAvailable?.()}catch{}
   try{
     if(device())inventory(JSON.parse(android.androidApps()));
     else if(linuxRuntime&&response.androidAppsEnabled===true){
       const data=await call('android-apps',{});
       if(stamp===generation)inventory(data);
     }else inventory(null);
   }catch{if(stamp===generation)inventory(null)}
 }
 const card=(id,title,sub,action,icon='play',color='#25628c')=>
   '<button class="hub-item row" data-action="'+esc(id)+'" style="--bg:#18334a;--hi:'+color+'"><b>'+ico(icon)+
   '</b><span><strong dir="auto">'+esc(title)+'</strong><small>'+esc(sub)+'</small><em class="ready">'+ico('arrow')+esc(action)+'</em></span></button>';
 const cards=()=>card('play:open','Google Play',mode(),'Apps und Spiele','shop','#18866d')+
   card('play:stream','Streaming','YouTube, Netflix, Prime Video und Disney+','Dienste öffnen','play','#7744bc');
 const tabs=()=>[['open','Store'],['games','Spiele'],['stream','Streaming'],...(local()?[['installed','Installiert']]:[])];
 function select(key){
   page=key;
   render();
 }
 const appCard=a=>card('play:launch:'+a.id,a.name,
   a.game?'Android-Spiel':a.stream?'Medien und Streaming':'Android-App','Starten',a.game?'pad':'play','#277968');
 const match=a=>apps.find(x=>x.titleId===a.id||x.service===a.id);
 function gameCard(a){
   const option=native(a),installed=match(a)||guest(a.playId);
   return card('play:details:'+a.id,a.name,option?'Linux auf ZOCKO · Android bei Google Play':installed?'Auf diesem Gerät installiert':'Android · Google Play',
     option?option.button[1]:installed?'Spielen oder ansehen':store?'Im Play Store ansehen':'Installationsziele ansehen','pad',option?'#18866d':undefined);
 }
 function installed(){
   return apps.map(a=>({name:a.name,group:a.game?'Spiele':a.stream?'Streaming':'Apps',html:appCard(a)}));
 }
 function optIn(){
   return local()&&!enabled?card('play:consent','Installierte Apps anzeigen','Spiele, Streaming und weitere Apps','Freigabe prüfen','home','#18866d'):'';
 }
 function view(){
   if(!tabs().some(([id])=>id===page))page='open';
   const filters=tabs().map(([id,t])=>btn('play:'+id,t,id===page?'active':'')).join('');
   let body='',help=note();
   const list=filter=>apps.filter(filter).map(appCard).join('');
   if(page==='open'){
     if(store||wayStore())body+=card('play:store','Google Play Store',mode(),'Store öffnen','shop','#18866d');
     if(droid())body+=card(...droidOption,'Experimentell · Ohne Neustart',linuxRuntime?'Android verwalten':'Android einrichten','gear','#18866d');
     if(os()){
       body+=games.filter(native).map(gameCard).join('');
       body+=card('games:linux','Weitere Linux-Spiele','Für dieses ZOCKO-Gerät','Lokal installieren','pad','#18866d');
     }
     if(!store&&!wayStore())body+=card('play:games','Spiele entdecken','Passende Version auswählen','Alle ansehen','pad');
     body+=card('play:devices','Gerät bei Google Play',store||wayStore()?'Play Store erkannt':'Welches Gerät erhält das Spiel?',
       'Geräte prüfen','gear');
     if(!store)body+=card('play:web:play_apps','Android-Apps','Für verknüpfte Android-Geräte','Im Web ansehen','globe','#18866d')+
       card('play:web:app_play','Android-Spiele','Für verknüpfte Android-Geräte','Im Web ansehen','pad');
     if(local())body+=card('play:installed','Meine Apps',enabled?apps.length+' auf diesem Gerät':'Lokale App-Liste ist aus',enabled?'Öffnen':'Freigabe prüfen','home');
     if(pi())body+=card('games:android','Android per USB','Pi 5 · Eigenes Android-Laufwerk nötig','Neustart vorbereiten','gear');
     if(host()==='browser')body+=card('play:web:play_pc','Google Play Games','Ausgewählte Spiele für Windows-PCs','Voraussetzungen','pad');
     if(store||wayStore())body+=card('play:games','Spiele entdecken','Android-Fassungen im Katalog','Alle ansehen','pad');
     body+=card('play:stream','Streaming','Filme, Serien und Videos','Dienste öffnen','play','#7744bc');
   }else if(page==='installed'){
     if(enabled){
       body=list(()=>true)||'<p class="empty">Keine startbaren Apps gefunden. Prüfe die Installation und aktualisiere die Liste.</p>';
       help='Die Liste bleibt lokal. Mit „Ausblenden“ kannst du die Freigabe widerrufen.';
     }else{
       body=optIn();
       help='Du entscheidest, ob ZOCKO die App-Liste dieses Geräts anzeigen darf.';
     }
   }else if(page==='games'){
     body=list(a=>a.game&&!a.titleId)+games.map(gameCard).join('');
   }else{
     body=media.map(a=>card('play:details:'+a.id,a.name,'Streaming',guest(a.mediaPackage)||apps.some(x=>x.service===a.id)?'App oder Website':'Website oder Google Play','play','#7744bc')).join('')+
       list(a=>a.stream&&!a.service);
     help='Die Wiedergabe hängt von Gerät, Kopierschutz, Anbieter und Abo ab.';
   }
   return '<div class="section hub-heading"><div><h2>Google Play</h2><p>'+esc(mode())+'</p></div>'+btn('play:back','← Apps','plain')+'</div>'+
     '<div class="filters hub-filters">'+filters+(enabled&&page==='installed'?btn('play:disable','Ausblenden','plain'):'')+btn('play:refresh',ico('refresh')+' Aktualisieren','plain')+
     '</div><div class="hub-grid">'+body+'</div><p class="hint">'+esc(help)+'</p>';
 }
 function details(a){
   if(!a)return;
   const options=[],isMedia=serviceIds.has(a.id),pkg=a.mediaPackage||a.playId;
   const installed=match(a),option=native(a);
   if(option)options.push(option.button);
   if(installed)options.push(['play:launch:'+installed.id,isMedia?'App starten':'Auf diesem Gerät spielen']);
   else if(guest(pkg))options.push(['play:guest:'+a.id,isMedia?'App starten':'Spielen']);
   if(isMedia)options.push(['play:web:'+a.id,'Website öffnen']);
   if(store)options.push(['play:store:'+a.id,'Im Play Store öffnen']);
   else{
     if(wayStore())options.push(['play:store','Play Store in Waydroid']);
     else if(droid())options.push(droidOption);
     if(os()&&!option&&a.steamId)options.push(['free:title:'+a.steamId,'PC-Version bei Steam prüfen']);
     options.push(['play:web:'+(isMedia?'play_':'playfor_')+a.id,os()?'Google Play für Android-Geräte':'Google Play im Web']);
   }
   if(!isMedia)options.push(['play:devices','Gerät bei Google Play']);
   if(local()&&!enabled)options.push(['play:installed','Installierte Apps anzeigen']);
   const message=option?'Auf diesem Gerät ('+target()+') kannst du die Linux-Version direkt über ZOCKO nutzen. Google Play installiert die Android-Version auf dem dort gewählten Gerät.':
     os()&&!isMedia?'Für dieses Spiel gibt es in ZOCKO keine direkte Linux-Installation. Google Play installiert die Android-Version auf einem verknüpften Android-Gerät.'+(a.steamId?' Steam ist ein separater Store.':''):
     (isMedia?'Der Anbieter prüft Abo und Wiedergabe. ':'')+note();
   dialog(a.name,message,[...options,['dismiss','Zurück']]);
 }
 async function change(value){
   const stamp=++generation;
   try{
     let data;
     if(device()){
       if(!android.showAndroidApps(value))throw Error();
       data=JSON.parse(android.androidApps());
     }else if(linuxRuntime)data=await call('android-apps',{enabled:value});
     if(stamp!==generation)return;
     if(data?.enabled!==value||data.ok===false)throw Error();
     inventory(data);render();
   }catch{if(stamp===generation){inventory(null);render();show('Freigabe konnte nicht geändert werden. Bitte aktualisieren.')}}
 }
 const webIds=new Set(['app_play','play_apps','play_devices','play_pc',...media.flatMap(a=>[a.id,'play_'+a.id]),...games.map(a=>'playfor_'+a.id)]);
 async function action(key){
   const [cmd,arg,extra]=key.split(':');
   if(extra!==undefined)return;
   if(cmd==='back')return select('');
   if(cmd==='devices'&&!arg)return devices();
   if(tabs().some(([id])=>id===cmd)){if(document.querySelector('#popup:not([hidden])'))close();return select(cmd)}
   if(cmd==='refresh'){await refresh();return render(true)}
   if(cmd==='consent'&&local())return dialog('Lokale App-Liste freigeben?',
     'ZOCKO liest die Namen startbarer Android-Apps auf diesem Gerät und zeigt auch Spiele an. Die Liste wird nicht hochgeladen. Die separate Spielebibliothek bleibt unverändert.'+(linuxRuntime?' Die Freigabe gilt für diese Sitzung.':''),
     [['play:enable','Lokal anzeigen'],['dismiss','Abbrechen']]);
   if(cmd==='enable'&&local()){close();return change(true)}
   if(cmd==='disable'&&local())return change(false);
   const item=[...games,...media].find(a=>a.id===arg);
   if(cmd==='details')return details(item);
   if(document.querySelector('#popup:not([hidden])'))close();
   try{
     if(cmd==='launch'&&enabled&&apps.some(x=>x.id===arg)){
       if(device()?android.launchAndroidApp(arg):await openExternal('wayapp:'+arg,null))return;
     }else if(cmd==='guest'&&item&&guest(item.playId||item.mediaPackage)){
       if(await openExternal('waydroid:'+(item.playId||item.mediaPackage),null))return;
     }else if(cmd==='store'&&(!arg||item)){
       if(store&&android.openPlayStore(item?.playId||item?.mediaPackage||''))return;
       if(!arg&&wayStore()&&droid())return window.zockoGames.action('droid:store');
       if(!arg&&wayStore()&&await openExternal('waydroid:com.android.vending',null))return;
     }else if(cmd==='web'&&webIds.has(arg)){
       const url=get(arg)?.url;
       if(android&&url?.startsWith('https://play.google.com/')){
         if(android.browser(url))return;
       }else if(await openExternal('web:'+arg,url))return;
     }else return;
   }catch{}
   if(cmd==='store'&&store){
     const key=!item?'play_apps':serviceIds.has(item.id)?'play_'+item.id:'playfor_'+item.id;
     return dialog('Play Store nicht erreichbar','Prüfe, ob der Play Store aktiv ist. Im Web wählst du ein verknüpftes Android-Gerät aus.',
       [['play:web:'+key,'Google Play im Web'],['play:devices','Geräte prüfen'],['dismiss','Zurück']]);
   }
   await refresh();render(true);
   show('Start nicht möglich. Prüfe die Verbindung und ob die App noch verfügbar ist.');
 }
 return {sync,cards,view,action,local,installed,optIn,enabled:()=>enabled,active:()=>!!page,reset:()=>{page=''},step:delta=>{
   const t=tabs(),i=t.findIndex(([id])=>id===page);
   select(t[(i+delta+t.length)%t.length][0]);
 }};
};
