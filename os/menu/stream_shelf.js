// Only the OS launcher resolves cloud identifiers into validated destinations.
const osStreams=(()=>{
 let live={}, recentPages=[], stats={}, busy=false, again=false, played=[], fresh=[], detected=false;
 const pageSize=5;
 let times,offset,liveGeneration=0;
 function loadHistory(){
   times=read('playedAt',{});
   if(!times||typeof times!=='object'||Array.isArray(times))times={};
   offset=0;
 }
 loadHistory();
 const visible=()=>read('lunaTiles','auto')==='show'||(read('lunaTiles','auto')==='auto'&&detected);
 const known=g=>['xbox','luna'].includes(g.provider)&&/^[a-f0-9]{24}$/.test(g.id);
 const local=a=>a&&(a.system||a.localId||a.isGame||a.kind==='Offline'||a.id==='jet')&&(a.available!==false||a.localId||a.id==='jet');
 const norm=s=>s.toLowerCase().normalize('NFD').replace(/[^a-z0-9]/g,'');
 function entry(g){
   const p=g.provider, brand=get(p);
   const pick=(p==='luna'?lunaPicks:xboxPicks).find(a=>g.productId?a.productId===g.productId:norm(a.name)===norm(g.name));
   return {id:'recent-'+g.id,name:pick?.name||g.name,icon:p,provider:p,productId:g.productId,hi:brand.hi,bg:brand.bg,
           kind:p==='luna'?'Amazon Luna':'Xbox Cloud',played:g.played,added:g.added};
 }
 function stamp(id){
   const a=get(id);
   if(!local(a)&&a?.kind!=='Remote'&&a?.kind!=='Stream'&&a?.kind!=='Cloud'&&id!=='app_steam')return;
   times=Object.fromEntries([[id,Date.now()],...Object.entries(times).filter(([k])=>k!==id).slice(0,29)]);
   write('playedAt',times);offset=0;
 }
 function forgetId(id){
   delete times[id];write('playedAt',times);offset=0;
 }
 function forget(){
   write('playedAt',times={});played=[];recentPages=[];offset=0;
   hostAPI('os',{action:'stream-clear'}).catch(()=>show('Cloud-Verlauf konnte nicht gelöscht werden.'));
 }
 function localAdded(){
   if(host!=='linux')return [];
   const items=new Map(all().filter(a=>local(a)&&(a.system||a.isGame||a.localId)).map(a=>[a.id,a]));
   const ids=[...items.keys()].slice(0,4096);
   const old=read('knownTitles',null), seen=new Set(Array.isArray(old)?old:ids);
   const before=read('newTitles',[]), now=Date.now();
   const news=[...ids.filter(id=>!seen.has(id)).map(id=>({id,at:now})),
     ...(Array.isArray(before)?before:[]).filter(g=>items.has(g.id)&&now-g.at<21*86400000)].slice(0,12);
   if(JSON.stringify(old)!==JSON.stringify(ids))write('knownTitles',ids);
   if(JSON.stringify(before)!==JSON.stringify(news))write('newTitles',news);
   return news.map(g=>items.get(g.id));
 }
 function last(){
   const data=[...new Set([...Object.keys(times),...recent])].map(get).filter(a=>a&&a.id!=='jet'&&
      (local(a)||a.kind==='Remote'||a.kind==='Stream'||a.kind==='Cloud'||a.id==='app_steam'))
      .map(a=>({...a,played:Number(times[a.id])||0}));
   const seen=new Set(), providers=new Set(played.map(g=>g.provider));
   return [...played,...data].sort((a,b)=>b.played-a.played).filter(a=>{
     if(a.kind==='Cloud'&&providers.has(a.id))return false;
     if((a.provider==='luna'||a.id==='luna')&&read('lunaTiles','auto')==='hide')return false;
     const key=(a.provider||(a.kind==='Stream'?'xbox':'local-'+a.id))+':'+norm(a.name);
     if(seen.has(key))return false;
     seen.add(key);return true;
   }).slice(0,30);
 }
 function shortcuts(fallback,quick){
   const list=last();
   if(!list.length)return fallback.filter(a=>a.id!=='luna'||read('lunaTiles','auto')!=='hide').map(a=>quick({...a,coverLocal:true})).join('');
   if(offset>=list.length)offset=0;
   return list.slice(offset,offset+pageSize).map(a=>{
     let label=a.provider?a.kind:a.system?system(a.system)?.name:a.kind==='Stream'?'Xbox · Spielseite':
        a.kind==='Cloud'||a.id==='app_steam'?'Dienst':a.zockoLocal?a.kind:a.localId?'Steam':a.kind==='Remote'?'Remote Play':'';
     return quick({...a,coverLocal:true,hi:a.hi||'#476984',source:label||'Lokal',action:a.provider?'cloud:'+a.id:'run'});
   }).join('');
 }
 function heading(){
   const n=last().length;
   return '<h2>'+(n?'Zuletzt gespielt':'Schnellstart')+'</h2>'+(n>pageSize?
     btn('cloud:more',(1+offset/pageSize)+' / '+Math.ceil(n/pageSize)+' '+ico('arrow'),'link'):
     btn('page:1','Bibliothek '+ico('arrow'),'link'));
 }
 function homeTitles(xbox,cloud){
   const picks=p=>[...fresh.filter(a=>a.provider===p),...(typeof osDiscovery==='undefined'?[]:osDiscovery.latest(p))];
   const localNews=localAdded().slice(0,2);
   const luna=visible()?[...picks('luna'),...lunaPicks]:[];
   const xboxSet=[...picks('xbox'),...xboxPicks,...xbox];
   const result=[], used=new Set();
   function add(a){
      if(!a||result.length>=6)return;
      const key=(a.provider||(a.kind==='Stream'?'xbox':'local'))+norm(a.name);
      if(used.has(key))return;
      used.add(key);
      // Display public recommendations with their real covers. History,
      // private titles and a disabled automatic feed use local art only.
      const publicPick=/^(luna-|pick-|new-)/.test(a.id)||a.kind==='Stream';
      const home={...a,coverLocal:!publicPick||read('cloudNews.auto',true)===false};
      result.push(a.provider?tile(home):a.kind==='Stream'?cloud(home):tile(home,true));
   }
   localNews.forEach(add);
   for(let i=0;result.length<6&&i<Math.max(luna.length,xboxSet.length);i++){add(luna[i]);add(xboxSet[i])}
   return result.join('');
 }
 function cover(a){
   if(!window.ZArt)return '';
   const id=a.productId;
   if(a.coverLocal||!id)return window.ZArt.image(a);
   // Both lookups use public catalogues already in memory. Never send a
   // private game name or URL to a provider in order to find a cover.
   const url=(typeof cloudCovers!=='undefined'&&cloudCovers[id])||
     (typeof osDiscovery!=='undefined'&&osDiscovery.image(a.provider,id))||
     (a.id.startsWith('new-')&&a.image);
   return window.ZArt.image(a,url);
 }
 function tile(a,installed=false){
   const p=installed?'pad':a.provider;
   const label=installed?'Neu bei dir':(a.added||a.id.startsWith('new-')?'Neu · ':'')+(p==='luna'?'Luna':'Xbox');
   const action=installed?'run':'cloud:'+a.id;
   const art=installed?(typeof localImage==='function'&&localImage(a)):cover(a);
   return '<button data-action="'+esc(action)+'" data-item="'+esc(a.id)+'" class="tile console-cover stream-cover '+p+'-cover" style="--sky:'+a.hi+';--sun:'+a.bg+'">'+
      (art||'<span class="luna-orbit" aria-hidden="true">'+ico(p)+'</span>')+
      '<span class="cloud-label">'+ico(installed?'pad':'cloud')+' '+label+'</span>'+
      '<strong dir="auto">'+esc(a.name)+'</strong></button>';
 }
 function cards(){
   const q=cloudQuery.trim().toLocaleLowerCase('de');
   const found=recentPages.filter(g=>(g.name+' '+g.provider).toLocaleLowerCase('de').includes(q));
   const quality=id=>{
     const v=stats[id];
     const health=healthLine(stats[id+'Health'],true);
     if(health)return ' · '+health;
     return v?' · Letztes Video · '+Number(v[0])+' FPS · '+Number(v[1])+' % verworfen':'';
   };
   const provider=(id,name)=>'<button data-action="run" data-item="'+id+'" class="row find-game cloud-option" style="--hi:'+get(id).hi+';--bg:'+get(id).bg+'"><b>'+ico(id)+'</b><span>'+name+'<small>Öffnen oder fortsetzen'+quality(id)+'</small></span></button>';
   const row=g=>'<button data-action="cloud:recent-'+g.id+'" class="row find-game cloud-option" style="--hi:'+get(g.provider).hi+';--bg:'+get(g.provider).bg+'">'+
     '<b class="cloud-thumb">'+(cover(g)||ico(g.provider))+'</b><span>'+esc(g.name)+'<small>'+(g.provider==='luna'?'Amazon Luna':'Xbox Cloud')+' · Spielseite</small></span></button>';
   return provider('luna','Amazon Luna')+provider('xbox','Xbox Cloud')+
     (found.length?found.map(row).join(''):'<p class="empty">'+(q?'Kein passender Eintrag.':'Öffne eine Spielseite beim Anbieter. Erkannte Titel erscheinen hier, solange das Fenster geöffnet ist.')+'</p>');
 }
 function liveTitle(id){return live[id]}
 function clearLive(){
   liveGeneration++;
   live={};
 }
 function updateLive(res){
   const next={};
   for(const g of res?.games||[]){
     if(known(g)&&res.playing?.[g.provider]===g.id)next['screen:'+g.provider]=entry(g).name;
   }
   if(JSON.stringify(next)===JSON.stringify(live))return;
   live=next;
   osSessions.paint();
 }
 async function refresh(clear=false){
   if(host!=='linux'||tab!==0&&(tab!==2||cloudPage!==3))return;
   if(tab===0&&typeof osDiscovery!=='undefined')osDiscovery.home?.();
   if(busy){again=clear?'clear':again||true;return}
   busy=true;
   try{
     if(clear&&!(await hostAPI('os',{action:'stream-clear'})).ok)show('Liste konnte nicht vollständig geleert werden.');
     const generation=liveGeneration;
     const res=await hostAPI('os',{action:'stream-library'});
     if(generation===liveGeneration)updateLive(res?.ok?res:null);
     if(!res?.ok)return;
     if(res.storageError&&tab===2)show('Spielverlauf konnte nicht gespeichert werden. Prüfe den Speicherplatz.');
     const signature=()=>JSON.stringify([visible(),played,fresh]);
     const before=signature();
     played=(res.played||[]).filter(known).map(entry);
     fresh=(res.fresh||[]).filter(known).map(entry);
     detected=res?.lunaHint===true||!!(res?.video?.luna&&res?.games?.some(g=>g.provider==='luna'));
     if(tab===0&&before!==signature()&&modal.hidden&&!pcOpen&&!$('#frame').inert){offset=0;render(true)}
     if(tab!==2||cloudPage!==3)return;
     const list=(res?.games||[]).filter(g=>['xbox','luna'].includes(g.provider)&&/^[a-f0-9]{24}$/.test(g.id));
     const current={...res.video,lunaHealth:res.networkHealth?.luna,xboxHealth:res.networkHealth?.xbox};
     if(JSON.stringify(list)!==JSON.stringify(recentPages)||JSON.stringify(stats)!==JSON.stringify(current)){
       stats=current;
       recentPages=list;
       const grid=$('#cloud-grid');
       if(grid){
         const active=grid.contains(selection), action=active&&selection.dataset.action,item=active&&selection.dataset.item;
         grid.innerHTML=cards();
         if(active)choose([...grid.querySelectorAll('button')].find(b=>b.dataset.action===action&&b.dataset.item===item)||grid.querySelector('button'),false);
       }
     }
   }catch{recentPages=[];updateLive(null)}
   finally{busy=false;if(again){const clear=again==='clear';again=false;refresh(clear)}}
 }
 function healthLine(data,short=false){
   if(!Array.isArray(data)||data.length<6||data.length>9||!data.every(Number.isSafeInteger))return '';
   const [jitter,loss,decode,w,h,fps,buffer,format,rtt]=data;
   const codec=['','H.264','HEVC','VP8','VP9','AV1'][format];
   const picture=w+' × '+h+' · '+fps+' FPS'+(codec?' · '+codec:'');
   const wait=buffer>=0?' · Puffer '+buffer+' ms':'';
   const network=rtt>=0?' · RTT '+rtt+' ms':'';
   return short?picture+wait:picture+network+wait+' · Dekodierung '+decode+' ms/Bild · Schwankung '+jitter+' ms · Verlust '+(loss/10).toLocaleString('de-DE')+' %';
 }
 function decoderLine(data){
   // Older browser sessions have no decoder report. Never infer hardware
   // decoding from the codec, power efficiency or a wrapper like Mojo.
   const names=['','VA-API','FFmpeg','libvpx','dav1d','OpenH264','libaom','Extern','Mojo','VDA','V4L2'];
   const efficiency=['',' · laut Browser nicht energieeffizient',' · energieeffizient laut Browser'];
   const [id,power]=Array.isArray(data)&&data.length===2&&data.every(Number.isSafeInteger)?data:[];
   return 'Decoder '+(names[id]||'unbekannt')+(efficiency[power]||'');
 }
 const isPi5=()=>hub.profile().arch==='arm64'&&hub.profile().model==='Raspberry Pi 5';
 const intelCompact=()=>hub.profile().arch==='x86_64'&&hub.profile().intelCompact===true;
 const compactPC=()=>intelCompact()||hub.profile().arch==='x86_64'&&hub.profile().compactGPU===true;
 const tuningKey=()=>intelCompact()?'streamIntel':'streamCompactPC';
 const pcOff=()=>read(tuningKey(),'auto')==='off';
 function hdDevice(){
   const {arch,model}=hub.profile();
   return isPi5()||compactPC()||(arch==='x86_64'&&['Steam Deck LCD','Steam Deck OLED'].includes(model));
 }
 function preferHD(){
   return hdDevice()&&read('streamVideo','hd')==='hd';
 }
 function launchId(id){
   if(!id.startsWith('screen:')||id==='screen:luna-compat')return id;
   const dest=id.slice(7),selected=mode();
   const buffer=dest.startsWith('trial:')||selected==='default'?'':selected+':';
   const video=hdDevice()&&!preferHD()?'native:':'';
   const tuning=compactPC()&&pcOff()?'stock:':'';
   return 'screen:'+tuning+video+buffer+dest;
 }
 function videoSettings(){
   const hd=preferHD(),pc=compactPC(),off=pc&&pcOff(),label=intelCompact()?'Intel':'PC';
   dialog('Spielvideo',
     'GALAXIO kann beim ersten Start einmalig 720p wählen. Das Ziel sind 60 FPS, abhängig von Spiel und Anbieter. Bei Luna sucht GALAXIO die Einstellung automatisch. '+
     'Öffne bei Xbox „Cloud Gaming → Auflösung“, bei GeForce NOW „Streaming-Qualität → Benutzerdefiniert“. '+
     'Mit „Anbieter steuert“ behältst du deine bisherige Auflösung. Spätere Änderungen beim Anbieter bleiben erhalten. HDMI bleibt unverändert. '+
     (pc?'Auf „Automatisch“ fordert GALAXIO bei passendem Treiber Videobeschleunigung an und nutzt bei ausreichend freiem RAM einen temporären Browsercache. Bei Bildfehlern ausschalten. ':'')+
     'Nach Änderungen das Cloud-Fenster schließen und neu starten.',
     [['cloud:buffer-video-hd',(hd?'✓ ':'')+'720p bevorzugen'],
      ['cloud:buffer-video-native',(!hd?'✓ ':'')+'Anbieter steuert'],
      ...(pc?[['cloud:buffer-intel-auto',(!off?'✓ ':'')+label+'-Optimierung · Automatisch'],
                 ['cloud:buffer-intel-off',(off?'✓ ':'')+label+'-Optimierung · Aus']]:[]),
      ['cloud:buffer','Zurück']]);
   modal.firstChild.classList.add('local-games');
 }
 function resourceRows(network){
   if(!isPi5())return [];
   return ['luna','xbox'].flatMap(p=>{
     const v=network?.resourceLoad?.[p];
     if(!Array.isArray(v)||v.length!==5||!v.every((n,i)=>Number.isSafeInteger(n)&&
        (n===-1||(i<3?n>=0&&n<=100:n>0&&n<=10000)))||v.every(n=>n<0))return [];
     return [[p==='luna'?'Luna':'Xbox',v]];
   });
 }
 async function resources(){
   const title='Pi 5 · Wartezeiten & GPU';
   dialog(title,'Messwerte werden geprüft …');
   const root=modal.firstChild;
   const data=await hostAPI('os',{action:'stream-library'}).catch(()=>null);
   if(root!==modal.firstChild||modal.hidden)return;
   const rows=resourceRows(data);
   const labels=['CPU','Arbeitsspeicher','Datenträger','V3D-Takt','V3D-Obergrenze'];
   const table='<table class="stream-load"><thead><tr><th>Messwert</th>'+
     rows.map(([name])=>'<th scope="col">'+name+'</th>').join('')+'</tr></thead><tbody>'+
     labels.map((label,i)=>'<tr><th scope="row">'+label+'</th>'+rows.map(([,v])=>
       '<td>'+(v[i]<0?'–':v[i]+(i<3?' %':' MHz'))+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
   dialog(title,rows.length?
     'Zeitanteil, in dem mindestens ein Prozess warten musste. Die Werte gelten für den ganzen Pi im letzten Spielintervall. Der Grafiktakt ist eine Momentaufnahme. Ein Strich bedeutet, dass der Messwert fehlt.':
     'Keine aktuelle Messung. Öffne das Menü über Home während eines Spiels.',
     [['cloud:buffer-details','Zurück']],rows.length?table:'');
   modal.firstChild.classList.add('local-games');
 }
 function mode(){
   // An explicit choice (including browser defaults) always wins after an update.
   const selected=read('streamMode',null);
   if(selected===null&&(isPi5()||hub.profile().arch==='x86_64'))return 'direct';
   return ['direct','buffer'].includes(selected)?selected:'default';
 }
 function displayLine(screen){
   const {width:w,height:h,hz}=screen?.display||{};
   if(!screen?.ok||![w,h,hz].every(Number.isSafeInteger)||w<320||h<240||w>16384||h>16384||hz<24||hz>500)return '';
   const hint=hz<50?' Nach dem Spiel 60 Hz prüfen.':'';
   return 'Ausgabe '+w+' × '+h+' · ca. '+hz+' Hz ('+Math.round(1000/hz)+' ms/Bild).'+hint+' ';
 }
 async function stability(details=false){
   const selected=mode(),pi=isPi5(),intel=intelCompact(),title=details?'Messwerte & Tests':'Stream einstellen';
   dialog(title,'Lokale Messwerte werden geprüft …');
   const root=modal.firstChild;
   const request=action=>hostAPI('os',{action}).catch(()=>null);
   const display=details&&(pi||compactPC())?'display-mode':pi?'hdmi-status':null;
   const [network,downloads,current,screen]=await Promise.all([
     request('stream-library'),hostAPI('download-status').catch(()=>null),
     request('sessions'),display?request(display):null]);
   if(root!==modal.firstChild||modal.hidden)return;
   const sessions=current?.ok&&Array.isArray(current.sessions)?current.sessions:null;
   const active=sessions?.find(s=>s.kind==='stream');
   const names={direct:'Direkt',default:'Browserstandard',buffer:'Ruhiges Bild',compat:'Kompatibilitätsmodus',
     trial:active?.game==='screen:xbox'?'Xbox-Test':'Luna-Test'};
   const loaded=active?.streamMode;
   const samples=['luna','xbox'].map(p=>{
     const row=network?.networkHealth?.[p],delay=network?.displayDelay?.[p];
     const parts=[];
     if(details&&healthLine(row)){
       parts.push(healthLine(row));
       parts.push(decoderLine(network?.decoder?.[p]));
       const [jitter,loss,decode,,height,fps,,,rtt]=row;
       if(loss>=10||jitter>=15||rtt>=80)parts.push('LAN testen und Downloads pausieren');
       else if(fps>0&&decode*fps>=1000)parts.push('Dekodierung dauert mindestens ein Bildintervall'+(height>720?'. Falls möglich 720p testen':''));
     }
     if(details&&intel&&network?.intelVideo?.[p]===true)parts.push('Intel-Videoeinheit im Cloud-Browser aktiv');
     if(!details&&Number.isSafeInteger(row?.[8])&&row[8]>=0)parts.push('RTT '+row[8]+' ms');
     if(Number.isSafeInteger(delay)&&delay>=0&&delay<=4000){
       const peak=network?.displayPeak?.[p];
       const extra=details&&Number.isSafeInteger(peak)&&peak>=delay&&peak<=4000?' · Spitze '+peak+' ms':'';
       parts.push('Browser ca. '+delay+' ms'+extra);
     }
     const playback=network?.playback?.[p];
     if(details&&Array.isArray(playback)&&playback.length===2&&playback.every(Number.isSafeInteger)&&
        playback[0]>0&&playback[0]<=240&&playback[1]>=0&&playback[1]<=100){
       parts.push('Wiedergabe '+playback[0]+' FPS · '+playback[1]+' % verworfen');
     }
     const cores=network?.coreLoad?.[p];
     if(details&&pi&&Array.isArray(cores)&&cores.length===4&&
        cores.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=100)){
       parts.push('CPU je Kern '+cores.join(' / ')+' %');
     }
     return parts.length?(p==='luna'?'Luna':'Xbox')+' · '+parts.join(' · '):'';
   }).filter(Boolean);
   const detail=samples.length?samples.join(' / ')+'. ':'';
   if(details){
     dialog(title,displayLine(screen)+(detail||'Keine aktuelle Messung. Öffne während eines Spiels über Home dieses Menü. ')+
       'Browser und Spitze schätzen die Zeit vom Empfang bis zur geplanten Anzeige aus fünf Bildern. RTT misst den Hin- und Rückweg. Der TV kommt hinzu.',
       [...(pi&&sessions&&!sessions.some(s=>s.kind!=='web')&&downloads?.ok&&downloads.running===0?
          [['cloud:buffer-trial','Luna-Test'],['cloud:buffer-trial-xbox','Xbox-Test']]:[]),
        ['test','Controller testen'],['os:boost','Spiele-Boost & Netzwerk'],
        ...(resourceRows(network).length?[['cloud:buffer-resources','Pi 5 · Wartezeiten & GPU']]:[]),['cloud:buffer','Zurück']]);
   }else{
     const options=[],note=[];
     if(hdDevice()&&loaded!=='compat'){
       options.push(['cloud:buffer-video','Spielvideo · '+(preferHD()?'720p':'Anbieter')]);
       if(preferHD())note.push('Standard 720p · Ziel 60 FPS bei unterstützten Diensten.');
       const service=active?.game?.replace(/^screen:/,'');
       const providers=service?[service]:['luna','xbox'];
       for(const p of providers){
         const row=network?.networkHealth?.[p];
         if(!['luna','xbox'].includes(p)||!healthLine(row))continue;
         note.push((p==='luna'?'Luna':'Xbox')+' · Empfangen '+row[3]+' × '+row[4]+' · '+row[5]+' FPS.');
       }
     }
     if(active){
       if(Object.hasOwn(names,loaded))note.push('Fenster gestartet mit '+names[loaded]+'.');
       if(loaded==='trial')note.push('Zum Beenden des Tests das Cloud-Fenster schließen.');
       else if(loaded==='compat')note.push('Profile gelten nur beim normalen Start.');
       else if(loaded!==selected)note.push('Zum Wechseln speichern und das Cloud-Fenster schließen.');
       if(loaded!==selected)options.push(['session:show','Aktive Sitzung']);
     }else if(screen?.ok&&sessions&&!sessions.some(s=>s.kind!=='web')){
       if(screen.state==='available'){
         note.push('HDMI läuft mit '+screen.previous+'. Ohne Bestätigung kehrt das Bild zurück.');
         options.push(...osSystem.hdmiOptions(screen));
       }else if(screen.state==='kept'||screen.state==='testing'){
         note.push('HDMI · '+screen.target+(screen.state==='kept'?' bis zum Neustart.':' im Test.'));
         options.push(['os:hdmi-status','HDMI']);
       }
     }
     if(downloads?.running)note.push('Downloads abwarten.');
     const option=key=>['cloud:buffer-'+key,(key===selected?'✓ ':'')+names[key]];
     dialog(title,detail+note.join(' ')+(note.length?' ':'')+
       'Direkt für schnelle Reaktionen. Ruhiges Bild bei Aussetzern. Die Auswahl gilt beim nächsten Neustart des Cloud-Fensters.',
       [option('direct'),option('buffer'),option('default'),...options,['cloud:buffer-details','Messwerte & Tests'],['dismiss','Zurück']]);
   }
   modal.firstChild.classList.add('local-games');
 }
 function lunaCheck(){
   // Local launcher capabilities only. No account data, WebRTC connection,
   // video capture, download, external test site or stored fingerprint.
   const version=navigator.userAgent.match(/\bChrom(?:e|ium)\/(\d{1,4})\./)?.[1];
   function offered(kind,mime){
     try{
       const codecs=window.RTCRtpReceiver?.getCapabilities?.(kind)?.codecs;
       if(Array.isArray(codecs))return codecs.some(c=>c.mimeType?.toLowerCase()===mime)?'ja':'nein';
     }catch{}
     return 'unbekannt';
   }
   const video=offered('video','video/h264'),audio=offered('audio','audio/opus');
   const report='Chromium '+(version||'· Version unbekannt')+' · WebRTC im Menü · H.264 '+video+' · Opus '+audio+'. '+
     (preferHD()?'GALAXIO wählt einmalig 720p, wenn es das Luna-Videomenü erkennt. Unter Einstellungen → Audio und Video kannst du später bis zu 1080p wählen. Die Bildrate hängt vom Spiel und vom Stream ab. ':'');
   const advice=video==='nein'||audio==='nein'?'Prüfe zuerst das GALAXIO-Systemupdate. ':
     'Ob das Gerät spielen darf, prüft Amazon. ';
   dialog('Amazon Luna · Browser prüfen', report+advice+
     'Bei Browserwarnung zuerst Luna beenden. Im Kompatibilitätsmodus öffnet sich ein eigenes Profil ohne GALAXIO-Erweiterungen. Für die erneute Anmeldung kann eine Tastatur nötig sein. Home führt zurück.',
     [['cloud:luna-compat','Kompatibilitätsmodus'],['cloud:luna','Luna normal öffnen'],['dismiss','Zurück']]);
   modal.firstChild.classList.add('local-games');
 }
 async function open(id){
   const xboxTrial=id==='buffer-trial-xbox'||id==='buffer-try-xbox';
   const provider=xboxTrial?'xbox':'luna', label=xboxTrial?'Xbox':'Luna';
   const confirm=xboxTrial?'buffer-try-xbox':'buffer-try';
   if((id==='buffer-trial'||id==='buffer-trial-xbox')&&isPi5()){
     dialog(label+' mit kurzem Puffer testen?',
       'Für stabile Verbindungen. Der Test fordert 0 bis 40 ms Puffer an und kann die Vorgabe des Anbieters überschreiben. Bildaussetzer und Tonversatz sind möglich. Zum Beenden das Spiel speichern und das Cloud-Fenster schließen. Die normale Einstellung bleibt erhalten.',
       [['cloud:buffer-details','Zurück'],['cloud:'+confirm,label+' starten']]);
     modal.firstChild.classList.add('local-games');
     return;
   }
   if(id===confirm&&isPi5()){
     if(!modal.querySelector('[data-action="cloud:'+confirm+'"]')||modal.hidden)return;
     const prompt=modal.firstChild;
     const status=await hostAPI('download-status').catch(()=>null);
     if(modal.hidden||modal.firstChild!==prompt)return;
     if(!status?.ok||status.running!==0)return dialog(label+'-Test',
       'Bitte warte, bis alle Downloads abgeschlossen sind und überprüft werden können.',[['cloud:buffer-details','Zurück']]);
     close();
     try{
       if(!await osSessions.guard('screen:'+provider))return;
       const res=await hostAPI('launch',{id:'screen:trial:'+provider});
       if(!res.ok)throw Error(res.error);
     }catch(e){show(e.message||label+'-Test konnte nicht gestartet werden.')}
     return;
   }
   if(id==='buffer'||id==='buffer-details')return stability(id==='buffer-details');
   if(hdDevice()&&id==='buffer-video')return videoSettings();
   if(compactPC()&&['buffer-intel-auto','buffer-intel-off'].includes(id)){
     const key=id.slice('buffer-intel-'.length);
     write(tuningKey(),key);
     if(read(tuningKey(),null)!==key)return show('Einstellung nicht gespeichert.');
     return videoSettings();
   }
   if(hdDevice()&&['buffer-video-hd','buffer-video-native'].includes(id)){
     const key=id.slice('buffer-video-'.length);
     write('streamVideo',key);
     if(read('streamVideo',null)!==key)return show('Einstellung nicht gespeichert.');
     return stability();
   }
   if(id==='buffer-resources'&&isPi5())return resources();
   if(['buffer-direct','buffer-buffer','buffer-default'].includes(id)){
     const mode=id.slice(7);
     write('streamMode',mode);
     close();
     return show(read('streamMode',null)===mode?'Vorgemerkt. Downloads abwarten, Spiel speichern und Cloud-Fenster neu starten.':'Einstellung nicht gespeichert.');
   }
   if(id==='luna-check')return lunaCheck();
   const luna=id==='luna'||id==='luna-compat';
   if(luna&&!modal.hidden)close();
   if(id==='more'){offset=offset+pageSize>=last().length?0:offset+pageSize;return render(true)}
   if(id==='clear'){
     recent=recent.filter(id=>!['Stream','Cloud'].includes(get(id)?.kind));write('recent',recent);
     times=Object.fromEntries(Object.entries(times).filter(([id])=>!['Stream','Cloud'].includes(get(id)?.kind)));
     write('playedAt',times);offset=0;played=[];return refresh(true);
   }
   if(id==='refresh')return refresh();
   if(id==='tiles')return dialog('Luna auf der Startseite','Automatisch nutzt einen lokalen Hinweis auf eine Anmeldung oder ein erkanntes Luna-Video mit Spielseite. Fehlt der Hinweis trotz Anmeldung, wähle „Immer anzeigen“. Die Kacheln sind Empfehlungen. Deinen Zugang prüft Amazon.',[
     ['cloud:set-auto','Automatisch'],['cloud:set-show','Immer anzeigen'],['cloud:set-hide','Ausblenden'],['dismiss','Zurück']]);
   if(['set-auto','set-show','set-hide'].includes(id)){
      write('lunaTiles',id.slice(4));close();return changePage(0);
   }
   if(!luna&&!/^(?:recent|new)-[a-f0-9]{24}$/.test(id)&&![...lunaPicks,...xboxPicks].some(a=>a.id===id))return;
   try{
     if(!await osSessions.guard('screen:'+id))return;
     const res=await hostAPI('launch',{id:'screen:'+id});
     if(!res.ok)throw Error(res.error);
   }catch(e){show(e.message||'Diese Spielseite ist nicht mehr verfügbar.');refresh()}
 }
 window.addEventListener('focus',()=>{
   const paged=offset!==0;
   offset=0;
   if(paged&&tab===0&&modal.hidden&&!pcOpen&&!$('#frame').inert)render(true);
   else refresh();
 });
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
 return {mode,preferHD,launchId,cards,open,refresh,liveTitle,clearLive,homeTitles,tile,heading,shortcuts,stamp,forget,forgetId,loadHistory};
})();
