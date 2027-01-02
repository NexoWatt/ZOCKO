// Keep marketing copy separate from requirements. A matching Steam ID
// alone is not evidence that a Windows game runs on this device.
window.ZGameFacts=a=>{
 const id=a.id||'';
 const exact={
   'demo:wolkensaat':'Springe und gleite zwischen den drei Himmelsgärten.',
   'demo:kurvenwind':'Nimm die Turbospur und schlage die Bestzeit auf drei Rallyestrecken.',
   'demo:bogenbucht':'Finde die richtige Schlagstärke auf fünf Inselbahnen.',
   'zlocal:native:kipu':'Erkunde die Windinseln allein oder gemeinsam zu zweit.',
   'zlocal:native:aschorbit':'Kämpfe dich im 3D-Shooter durch feindliche Gebiete.',
   'zlocal:native:kardyron':'Wechsle im Gefecht zwischen Roboter und Fahrzeug.',
   'stream_forza':'Fahre im offenen Festivalgelände von Rennen zu Rennen.',
   'stream_fortnite':'Erkunde Inseln, tritt im Team an oder spiele eigene Modi.',
   'pick-asphalt':'Rase durch Straßenrennen mit Sprüngen und Drifts.',
   'pick-precinct':'Gehe in einer offenen Stadt auf Polizeistreife.',
   'pick-dig':'Grabe dich mit Freunden immer tiefer in den Boden.',
   'pick-grinch':'Schleiche durch verschneite Hürden und sammle Geschenke.',
   'game_openttd':'Baue Strecken, verbinde Städte und betreibe ein Verkehrsnetz.',
   'game_terraria':'Erkunde Höhlen und baue in einer offenen 2D-Welt.',
   'game_stardew':'Pflege deinen Hof und entdecke das Dorfleben.',
   'game_mindustry':'Baue Produktionslinien und verteidige deine Basis.'
 };
 const cloud=a.provider==='luna'||a.provider==='xbox'||a.kind==='Stream'||a.kind==='Cloud';
 const steam=a.steamId||id.match(/^steam:([0-9]+)$/)?.[1];
 const minimum=steam&&window.zockoMinimum?.[steam];
 const description=Object.hasOwn(exact,id)?exact[id]:a.description||a.subtitle||a.genre||a.note||
    (cloud?'Spielseite beim Anbieter öffnen.':a.system?'Spiel aus deiner Sammlung.':'');
 const need=cloud?'Internet · Zugang bei '+(a.provider==='luna'?'Luna':a.provider==='xbox'||a.kind==='Stream'?'Xbox':a.name):
   a.kind==='Offline'?'Enthalten · Offline spielbar':
   steam?(minimum?['Steam',minimum[0]?minimum[0]+' MiB RAM':'',minimum[1]?minimum[1].toLocaleString('de-DE')+' MB Speicher':''].filter(Boolean).join(' · '):'Steam · Anforderungen im Store prüfen'):
   a.system?'Passender Emulator · ggf. eigenes BIOS':
   a.kind==='Remote'?'Gekoppeltes Gerät · Netzwerk':
   a.zockoLocal?(a.usbPlayable?'Spielmedium angeschlossen lassen':a.available?'Lokal installiert':'Zugang prüfen'):'';
 return {description:String(description).slice(0,200),need};
};
window.ZConsole=({get,btn,ico,esc,catalog,localImage,favorites,history,library})=>{
 function cloud(a){
   const top=a.hi||'#243458',bottom=a.bg||'#101725';
   return '<button data-action="run" data-item="'+a.id+'" class="tile console-cover" style="--sky:'+top+';--sun:'+bottom+'">'+window.ZArt.image(a)+
    '<span class="cloud-label">'+ico('cloud')+' Xbox</span>'+(favorites().includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+
    '<strong>'+esc(a.name)+'</strong></button>';
 }
 // These six illustrations live in a single local atlas. Never identify an
 // imported game by its filename, or use artwork as proof of availability.
 const covers=new Map([['zlocal:native:kardyron','kardyron'],['zlocal:native:kipu','kipu'],
   ['demo:kurvenwind','kurvenwind'],['jet','jet'],['demo:nebelwacht','nebelwacht'],['zlocal:native:aschorbit','aschorbit']]);
 function sleeve(a){
   const key=covers.get(a.id);
   return key?'<span class="gal-cover gal-'+key+'" aria-hidden="true"></span>':'';
 }
 function quick(a){
   const source=a.id.startsWith('win32:')?a.kind:a.kind==='Remote'?'Remote Play':a.localId||a.isGame?'Installiert':a.kind==='Offline'?'Offline':a.kind;
   return '<button class="console-quick" data-item="'+esc(a.id)+'" data-action="run"><b style="--accent:'+esc(a.hi||'#476984')+'">'+
     (sleeve(a)||localImage(a)||ico(a.icon||(a.system?'cart':a.localId?.startsWith('steam:')?'steam':a.id)))+
     (favorites().includes(a.id)?'<span class="star" aria-label="Favorit">'+ico('star',true)+'</span>':'')+'</b>'+
     '<span><strong dir="auto">'+esc(a.name)+'</strong><small>'+esc(source)+'</small></span>'+ico('play')+'</button>';
 }
 // Resolve just the displayed rows. Imported collections may contain thousands
 // of entries and looking up every removable game walks the whole library.
 const streamIds=new Set(catalog.filter(a=>a.kind==='Stream').map(a=>a.id));
 function shortcuts(pinned,recent){
   const fast=[],cloudGames=[],seen=new Set();
   function add(a){
     if(!a||seen.has(a.id)||a.id==='jet')return;
     seen.add(a.id);
     if(a.kind==='Stream'){
       if(cloudGames.length<6)cloudGames.push(a);
     }else if(fast.length<5&&(a.localId||a.isGame||a.kind==='Offline'||a.kind==='Remote'||a.system||
              a.native||a.kind==='Cloud'||a.id.startsWith('pkg:')))fast.push(a);
   }
   for(const ids of [pinned,recent]){
     for(const id of ids){
       if(fast.length===5&&cloudGames.length===6)break;
       if(fast.length<5||streamIds.has(id))add(get(id));
     }
   }
   if(fast.length<5)for(const a of catalog){
     if(a.localId&&a.kind!=='Stream')add(a);
     if(fast.length===5)break;
   }
   if(fast.length<5)for(const a of library()){
     add(a);
     if(fast.length===5)break;
   }
   for(const id of ['demo:kurvenwind','demo:nebelwacht','demo:wolkensaat','demo:bogenbucht',...catalog.filter(a=>a.kind==='Offline').map(a=>a.id)]){
     if(fast.length===5)break;
     add(get(id));
   }
   for(const id of ['stream_forza','stream_fortnite','stream_gtav','stream_halo','stream_sea','stream_flight']){
     if(cloudGames.length===6)break;
     add(get(id));
   }
   return {fast,cloudGames};
 }
 const studioFacts={
   'zlocal:native:aschorbit':['Ego-Shooter','1–2 Spieler'],
   'zlocal:native:kardyron':['Action',''],
   'zlocal:native:kipu':['Jump & Run','1–2 Spieler']
 };
 function facts(s){
   const info=Object.hasOwn(studioFacts,s.item?.id)?studioFacts[s.item.id]:null;
   const field=(icon,label)=>'<span>'+ico(icon)+esc(label)+'</span>';
   return '<p>'+field('pad',info?info[0]:s.platform)+
     (info?.[1]?field('person',info[1]):'')+
     (info&&Number.isSafeInteger(s.minutes)&&s.minutes>=0?field('clock',s.minutes?s.minutes+' Min.':'< 1 Min.'):'')+'</p>';
 }
 function banner(s){
   const poster=s?.item?.id==='zlocal:native:aschorbit'?'':s?.item&&(sleeve(s.item)||localImage(s.item))||s&&window.ZArt.poster({name:s.title});
   const actions=s?btn(s.play,ico('play')+s.primary,'main')+(s.stop?btn(s.stop,ico('stop')+s.secondary,'plain'):'')+
     (s.options?'<button class="plain gal-options" aria-label="Schnellmenü" data-action="'+esc(s.options)+'">'+ico('more')+'</button>':''):
     btn('page:1',ico('pad')+'Bibliothek','main')+
     (window.zockoGames&&get('app_steam')?.native?btn('games:steam',ico('steam')+'Steam','plain'):'')+
     btn('page:5',ico('xboxremote')+'Remote Play','plain');
   return '<div class="hub-art'+(poster?' has-cover':'')+'" aria-hidden="true">'+(poster||'')+'</div><div class="copy">'+
     '<div class="pill">'+(s?'<i></i>'+esc(s.status):'Spiel auswählen')+'</div>'+
     '<h1 dir="auto"'+(s?.item?.id==='zlocal:native:aschorbit'?' class="gal-word"':'')+'>'+esc(s?s.title:'Deine Spiele')+'</h1>'+
     (s?facts(s):'')+'<div class="actions">'+actions+'</div></div>';
 }
 function home(){
   const pinned=favorites();
   const {fast,cloudGames}=shortcuts(pinned,history());
   const stars=pinned.length?btn('home:favorites',ico('star',true)+'<span>Favoriten</span> '+pinned.length,'console-stars'):'';
   return '<div class="console-top"><section class="hero play-hub" aria-live="polite">'+banner()+'</section>'+
     '<aside class="console-side"><div><h2>Schnellstart</h2>'+btn('page:1','Bibliothek '+ico('arrow'),'link')+'</div>'+
     fast.map(quick).join('')+'</aside></div><div class="title console-row"><h2>Cloud-Spiele</h2>'+stars+
     btn('page:2','Alle '+catalog.filter(a=>a.kind==='Stream').length+' ansehen '+ico('arrow'),'link')+'</div><div class="tiles console-tiles">'+cloudGames.map(cloud).join('')+'</div>';
 }
 // A selected tile never replaces the controls of a running session.
 // Debounce direction repeats before decoding artwork or opening a local clip.
 let pending=0,painted=null;
 const compact=()=>document.documentElement?.hasAttribute('data-intel-compact');
 const reduced=()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
 function reset(){
   clearTimeout(pending);
   if(!painted)return;
   const {box,summary,title,old,media}=painted;
   painted=null;
   media?.();
   const hub=box.closest('.play-hub');
   if(hub){
     hub.classList.remove('has-showcase');
     title.textContent=old;
   }
   box.remove();summary.remove();
 }
 function valid(hub,el){
   return !document.hidden&&(!compact()||document.hasFocus())&&el.isConnected&&el.classList.contains('sel')&&hub.isConnected&&
     !hub.dataset.session&&!hub.querySelector('.pill i')&&!hub.closest('[inert]')&&
     !window.Retro?.active&&!window.jetInput;
 }
 // Only three bundled engines are eligible. Their canvas stays detached so
 // input sampling and achievement hooks cannot see a running game.
 function demo(id,box,canPlay){
   const rally=id==='demo:kurvenwind',golf=id==='demo:bogenbucht';
   const engine=rally?window.ZKurvenwind:golf?window.ZBogenbucht:id==='demo:wolkensaat'?window.ZSprung:null;
   if(!engine)return;
   const source=document.createElement('canvas'),out=document.createElement('canvas');
   out.width=384;out.height=240;
   const ctx=out.getContext('2d',{alpha:false});
   if(!ctx)return;
   const game=engine.create(source);
   let frame=0,timer,done=false;
   const started=performance.now();
   function stop(){
     if(done)return;
     done=true;clearTimeout(timer);game.destroy?.();out.remove();source.width=out.width=0;
   }
   function tick(){
     if(!canPlay()||frame>=360||performance.now()-started>7000)return stop();
     try{
       for(let i=0;i<4;i++,frame++){
         if(rally){
           game.input('a',true);
           game.input('right',frame>=58&&frame<78||frame>=244&&frame<251);
           game.input('left',frame>=142&&frame<167||frame>=251&&frame<266);
         }else if(golf){
           game.input('up',frame<23);game.input('a',frame===32||frame===196);
         }else{
           game.input('right',true);game.input('a',frame%65===21||frame%65===46);
           game.input('b',frame%65>48);
         }
         game.frame(i===3);
       }
       ctx.drawImage(source,0,0);
       if(!out.parentNode)box.append(out);
       timer=setTimeout(tick,67);
     }catch{stop()}
   }
   tick();
   return stop;
 }
 function clip(blob,box,canPlay){
   const video=document.createElement('video'),url=URL.createObjectURL(blob);
   let closed=false;
   function stop(){
     if(closed)return;
     closed=true;clearTimeout(timer);video.pause();video.removeAttribute('src');video.load();
     video.remove();URL.revokeObjectURL(url);
   }
   const timer=setTimeout(stop,6500);
   video.onerror=video.onended=stop;
   video.ontimeupdate=()=>{if(!canPlay())stop()};
   video.muted=true;video.playsInline=true;video.src=url;box.append(video);video.play().catch(stop);
   return stop;
 }
 function focus(el){
   reset();
   if(!el?.matches('.console-quick,.console-tiles .console-cover'))return;
   const hub=document.querySelector('.play-hub');
   if(!hub||!valid(hub,el))return;
   pending=setTimeout(()=>{
     if(!valid(hub,el))return;
     const id=el.dataset.item;
     if(!id)return;
     const provider=el.classList.contains('luna-cover')?'luna':el.classList.contains('xbox-cover')?'xbox':'';
     const item=/^(?:pick|new|recent|luna)-/.test(id)?null:get(id);
     const name=el.querySelector('strong')?.textContent||item?.name;
     if(!name)return;
     const {description,need}=window.ZGameFacts(item||{id,provider});
     const title=hub.querySelector('h1'),art=hub.querySelector('.hub-art');
     if(!title||!art)return;
     const box=document.createElement('div'),summary=document.createElement('div');
     box.className='spot-art';box.setAttribute('aria-hidden','true');
     summary.className='spot-info';
     const poster=el.querySelector('.gal-cover,.game-poster'),image=el.querySelector('img[src]');
     if(poster)box.append(poster.cloneNode(false));
     if(image)box.append(image.cloneNode(false));
     if(!box.childElementCount)box.innerHTML=window.ZArt.poster({id,name});
     for(const line of [description,need]){
       if(!line)continue;
       const text=document.createElement(line===need?'small':'span');
       text.textContent=line;summary.append(text);
     }
     const state=painted={box,summary,title,old:title.textContent};
     title.textContent=name;title.after(summary);hub.append(box);hub.classList.add('has-showcase');
     if(reduced())return;
     const canPlay=()=>state===painted&&box.isConnected&&valid(hub,el)&&!reduced();
     // The cover and title appear first. Wait for navigation to settle
     // before starting an extra game engine or decoding a recorded clip.
     pending=setTimeout(async()=>{
       if(!canPlay())return;
       try{
         const saved=await window.ZCapture?.preview?.(id);
         if(!canPlay())return;
         state.media=saved?clip(saved,box,canPlay):demo(id,box,canPlay);
       }catch{} // The selected cover remains visible without a preview.
     },compact()?1050:530);
   },180);
 }
 if(typeof document!=='undefined'){
   document.addEventListener('visibilitychange',()=>{if(document.hidden)reset()});
   window.addEventListener('blur',reset);
 }
 return {home,cloud,banner,focus};
};
