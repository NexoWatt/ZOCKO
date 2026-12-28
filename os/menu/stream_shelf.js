// Only the OS launcher resolves cloud identifiers into validated destinations.
const osStreams=(()=>{
 let live={}, recentPages=[], stats={}, busy=false, again=false, played=[], fresh=[], detected=false;
 let times=read('playedAt',{}), offset=0;
 if(!times||typeof times!=='object'||Array.isArray(times))times={};
 const visible=()=>read('lunaTiles','auto')==='show'||(read('lunaTiles','auto')==='auto'&&detected);
 const known=g=>['xbox','luna'].includes(g.provider)&&/^[a-f0-9]{24}$/.test(g.id);
 const local=a=>a&&(a.system||a.localId||a.isGame||a.kind==='Offline'||a.id==='jet')&&(a.available!==false||a.localId||a.id==='jet');
 const norm=s=>s.toLowerCase().normalize('NFD').replace(/[^a-z0-9]/g,'');
 function entry(g){
   const p=g.provider, brand=get(p);
   const pick=(p==='luna'?lunaPicks:xboxPicks).find(a=>norm(a.name)===norm(g.name));
   return {id:'recent-'+g.id,name:pick?.name||g.name,icon:p,provider:p,hi:brand.hi,bg:brand.bg,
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
   if(!list.length)return fallback.filter(a=>a.id!=='luna'||read('lunaTiles','auto')!=='hide').map(quick).join('');
   if(offset>=list.length)offset=0;
   return list.slice(offset,offset+3).map(a=>{
     let label=a.provider?a.kind:a.system?system(a.system)?.name:a.kind==='Stream'?'Xbox · Spielseite':
        a.kind==='Cloud'||a.id==='app_steam'?'Dienst':a.zockoLocal?a.kind:a.localId?'Steam':a.kind==='Remote'?'Remote Play':'';
     return quick({...a,hi:a.hi||'#476984',source:label||'Lokal',action:a.provider?'cloud:'+a.id:'run'});
   }).join('');
 }
 function heading(){
   const n=last().length;
   return '<h2>'+(n?'Zuletzt gespielt':'Schnellstart')+'</h2>'+(n>3?
     btn('cloud:more',(1+offset/3)+' / '+Math.ceil(n/3)+' '+ico('arrow'),'link'):
     btn('page:1','Bibliothek '+ico('arrow'),'link'));
 }
 function homeTitles(xbox,cloud){
   const picks=p=>fresh.filter(a=>a.provider===p);
   const localNews=localAdded().slice(0,2);
   const luna=visible()?[...picks('luna'),...lunaPicks]:[];
   const xboxSet=[...picks('xbox'),...xboxPicks,...xbox];
   const result=[], used=new Set();
   function add(a){
      if(!a||result.length>=6)return;
      const key=(a.provider||(a.kind==='Stream'?'xbox':'local'))+norm(a.name);
      if(used.has(key))return;
      used.add(key);
      result.push(a.provider?tile(a):a.kind==='Stream'?cloud(a):tile(a,true));
   }
   localNews.forEach(add);
   for(let i=0;result.length<6&&i<Math.max(luna.length,xboxSet.length);i++){add(luna[i]);add(xboxSet[i])}
   return result.join('');
 }
 function tile(a,installed=false){
   const p=installed?'pad':a.provider;
   const label=installed?'Neu bei dir':(a.added?'Neu · ':'')+(p==='luna'?'Luna':'Xbox');
   const action=installed?'run':'cloud:'+a.id;
   return '<button data-action="'+esc(action)+'" data-item="'+esc(a.id)+'" class="tile console-cover stream-cover '+p+'-cover" style="--sky:'+a.hi+';--sun:'+a.bg+'">'+
      '<span class="luna-orbit" aria-hidden="true">'+ico(p)+'</span><span class="cloud-label">'+ico(installed?'pad':'cloud')+' '+label+'</span>'+
      '<strong>'+esc(a.name)+'</strong></button>';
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
   const row=g=>'<button data-action="cloud:recent-'+g.id+'" class="row find-game cloud-option" style="--hi:'+get(g.provider).hi+';--bg:'+get(g.provider).bg+'"><b>'+ico(g.provider)+'</b><span>'+esc(g.name)+'<small>'+(g.provider==='luna'?'Amazon Luna':'Xbox Cloud')+' · Spielseite</small></span></button>';
   return provider('luna','Amazon Luna')+provider('xbox','Xbox Cloud')+
     (found.length?found.map(row).join(''):'<p class="empty">'+(q?'Kein passender Eintrag.':'Öffne eine Spielseite beim Anbieter. Erkannte Titel erscheinen hier, solange das Fenster geöffnet ist.')+'</p>');
 }
 function liveTitle(id){return live[id]}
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
   if(busy){again=clear?'clear':again||true;return}
   busy=true;
   try{
     if(clear&&!(await hostAPI('os',{action:'stream-clear'})).ok)show('Liste konnte nicht vollständig geleert werden.');
     const res=await hostAPI('os',{action:'stream-library'});
     updateLive(res?.ok?res:null);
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
 async function stability(){
   const mode=read('streamMode','default');
   dialog('Stream einstellen','Lokale Messwerte werden geprüft …');
   const root=modal.firstChild;
   const [network,downloads]=await Promise.all([hostAPI('os',{action:'stream-library'}).catch(()=>null),hostAPI('download-status').catch(()=>null)]);
   if(root!==modal.firstChild||modal.hidden)return;
   const samples=['luna','xbox'].map(p=>{
     const text=healthLine(network?.networkHealth?.[p]);
     return text?(p==='luna'?'Luna':'Xbox')+' · '+text:'';
   }).filter(Boolean);
   const detail=samples.length?samples.join(' / ')+'. ':'';
   const option=(key,name)=>['cloud:buffer-'+key,(key===mode?'✓ ':'')+name];
   dialog('Stream einstellen',detail+(downloads?.running?'Downloads aktiv. ':'')+
     'Direkt minimiert das Pufferziel bei stabilem WebRTC-Video. Ruhiges Bild kann die Steuerung verzögern. Nach dem Wechsel Downloads abwarten und das Cloud-Fenster neu starten. Ohne Wirkung im Luna-Kompatibilitätsmodus.',
     [option('direct','Direkt'),option('buffer','Ruhiges Bild'),option('default','Browserstandard'),['test','Controller testen'],['os:boost','Netzwerk prüfen'],['dismiss','Zurück']]);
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
   const report='Chromium '+(version||'· Version unbekannt')+' · WebRTC im Menü · H.264 '+video+' · Opus '+audio+'. ';
   const advice=video==='nein'||audio==='nein'?'Prüfe zuerst das ZOCKO-Systemupdate. ':
     'Ob das Gerät spielen darf, prüft Amazon. ';
   dialog('Amazon Luna · Browser prüfen', report+advice+
     'Bei Browserwarnung zuerst Luna beenden. Im Kompatibilitätsmodus öffnet sich ein eigenes Profil ohne ZOCKO-Erweiterungen. Für die erneute Anmeldung kann eine Tastatur nötig sein. Home führt zurück.',
     [['cloud:luna-compat','Kompatibilitätsmodus'],['cloud:luna','Luna normal öffnen'],['dismiss','Zurück']]);
   modal.firstChild.classList.add('local-games');
 }
 async function open(id){
   if(id==='buffer')return stability();
   if(['buffer-direct','buffer-buffer','buffer-default'].includes(id)){
     const mode=id.slice(7);
     write('streamMode',mode);
     close();
     return show(read('streamMode',null)===mode?'Vorgemerkt. Downloads abwarten, Spiel speichern und Cloud-Fenster neu starten.':'Einstellung nicht gespeichert.');
   }
   if(id==='luna-check')return lunaCheck();
   const luna=id==='luna'||id==='luna-compat';
   if(luna&&!modal.hidden)close();
   if(id==='more'){offset=offset+3>=last().length?0:offset+3;return render(true)}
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
   if(!luna&&!/^recent-[a-f0-9]{24}$/.test(id)&&![...lunaPicks,...xboxPicks].some(a=>a.id===id))return;
   try{
     if(!await osSessions.guard('screen:'+id))return;
     const res=await hostAPI('launch',{id:'screen:'+id});
     if(!res.ok)throw Error(res.error);
   }catch(e){show(e.message||'Diese Spielseite ist nicht mehr verfügbar.');refresh()}
 }
 window.addEventListener('focus',()=>{
   offset=0;
   if(tab===0&&modal.hidden&&!pcOpen&&!$('#frame').inert)render(true);
   else refresh();
 });
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
 return {cards,open,refresh,liveTitle,homeTitles,tile,heading,shortcuts,stamp,forget,forgetId};
})();
