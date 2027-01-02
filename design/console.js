window.ZConsole=({get,btn,ico,esc,catalog,localImage,favorites,history,library})=>{
 function cloud(a){
   const top=a.hi||'#243458',bottom=a.bg||'#101725';
   return '<button data-action="run" data-item="'+a.id+'" class="tile console-cover" style="--sky:'+top+';--sun:'+bottom+'">'+window.ZArt.image(a)+
    '<span class="cloud-label">'+ico('cloud')+' Xbox</span>'+(favorites().includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+
    '<strong>'+esc(a.name)+'</strong></button>';
 }
 function quick(a){
   const source=a.id.startsWith('win32:')?a.kind:a.kind==='Remote'?'Remote Play':a.localId||a.isGame?'Installiert':a.kind==='Offline'?'Offline':a.kind;
   return '<button class="console-quick" data-item="'+esc(a.id)+'" data-action="run"><b style="--accent:'+esc(a.hi||'#476984')+'">'+
     (localImage(a)||ico(a.icon||(a.system?'cart':a.localId?.startsWith('steam:')?'steam':a.id)))+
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
     }else if(fast.length<3&&(a.localId||a.isGame||a.kind==='Offline'||a.kind==='Remote'||a.system||
              a.native||a.kind==='Cloud'||a.id.startsWith('pkg:')))fast.push(a);
   }
   for(const ids of [pinned,recent]){
     for(const id of ids){
       if(fast.length===3&&cloudGames.length===6)break;
       if(fast.length<3||streamIds.has(id))add(get(id));
     }
   }
   if(fast.length<3)for(const a of catalog){
     if(a.localId&&a.kind!=='Stream')add(a);
     if(fast.length===3)break;
   }
   if(fast.length<3)for(const a of library()){
     add(a);
     if(fast.length===3)break;
   }
   for(const id of ['demo:wolkensaat','demo:kurvenwind','demo:bogenbucht']){
     if(fast.length===3)break;
     add(get(id));
   }
   for(const id of ['stream_forza','stream_fortnite','stream_gtav','stream_halo','stream_sea','stream_flight']){
     if(cloudGames.length===6)break;
     add(get(id));
   }
   return {fast,cloudGames};
 }
 // Still vector artwork avoids a continuously running canvas on the home screen.
 const controller=`<svg aria-hidden="true" viewBox="0 0 400 311" class="hub-pad">
   <defs>
     <linearGradient id="pad-face" x1=".2" y1=".2" x2=".8" y2=".88"><stop stop-color="#fff"/><stop offset=".45" stop-color="#e4edff"/><stop offset=".82" stop-color="#9ab4eb"/><stop offset="1" stop-color="#6c8cda"/></linearGradient>
     <linearGradient id="pad-edge" x2="1" y2=".26"><stop stop-color="#c5eaff"/><stop offset=".22" stop-color="#5a67c7"/><stop offset=".56" stop-color="#152e84"/><stop offset=".83" stop-color="#734bae"/><stop offset="1" stop-color="#ceb5ff"/></linearGradient>
     <linearGradient id="pad-dark" x2=".38" y2="1"><stop stop-color="#39436f"/><stop offset="1" stop-color="#09112f"/></linearGradient>
     <path id="pad-body" d="M92 59C63 67 52 102 39 151Q10 244 40 251C69 262 100 199 126 186Q142 178 165 179H235Q258 178 274 186C300 199 331 262 360 251Q390 244 361 151C348 102 337 67 308 59Q296 56 280 58L247 63H153L120 58Q104 56 92 59Z"/>
     <g id="pad-stick">
       <circle r="28" fill="#8092be"/><circle cy="-2" r="26" fill="#121f46" stroke="#edf9ff" stroke-width="2"/>
       <circle r="19" fill="#070d24"/><circle cy="-6" r="19" fill="url(#pad-dark)" stroke="#4d6398" stroke-width="2"/>
       <circle cy="-6" r="15" fill="none" stroke="#7080a9" stroke-width="1.25" stroke-dasharray="1 2"/>
       <circle cy="-6" r="11.5" fill="#19264a" stroke="#0f1937"/>
     </g>
     <g id="pad-key"><circle r="12" fill="#111a3d" stroke="#94a7d6"/><circle cy="-3" r="10.5" fill="url(#pad-dark)" stroke="#435686"/><circle cy="-3" r="5.6" fill="currentColor"/><path d="M-5 -9Q0 -12 5 -9" fill="none" stroke="#e8ffff" stroke-opacity=".5"/></g>
   </defs>
   <g transform="rotate(-15 200 150) translate(0 -10)">
     <use href="#pad-body" y="24" fill="#0d1549" opacity=".3"/>
     <use href="#pad-body" y="16" fill="url(#pad-edge)" stroke="#9699ff" stroke-width="2"/>
     <use href="#pad-body" y="9" fill="#17265d"/>
     <path d="M74 81L83 54Q89 42 131 50L144 84M326 81L317 54Q311 42 269 50L256 84" fill="url(#pad-dark)" stroke="#84aeef" stroke-width="3"/>
     <use href="#pad-body" fill="url(#pad-face)" stroke="#e5f7ff" stroke-width="2.6"/>
     <path d="M38 226Q57 155 94 159L112 164M362 226Q343 155 306 159L288 164" fill="none" stroke="#6b85cf" stroke-width="1.3"/>
     <path d="M132 60L152 100Q156 108 166 108H234Q244 108 248 100L268 60L247 63H153Z" fill="url(#pad-dark)" stroke="#8995be" stroke-width="1.5"/>
     <path d="M176 100H224" stroke="#ddff4e" stroke-width="3" stroke-linecap="round"/>
     <path d="M186 75H215L212 80L198 87H209L206 92H180L183 87L198 80H184Z" fill="#f3f8ff"/>
     <path d="M191 127H209M194 132H206" stroke="#5364a1" stroke-width="3" stroke-dasharray="1.5 2"/>
     <use href="#pad-stick" x="146" y="153"/><use href="#pad-stick" x="254" y="153"/>
     <circle cx="95" cy="112" r="32" fill="#c1d5f3"/>
     <path fill="url(#pad-dark)" stroke="#0c1935" stroke-width="2" d="M86 86h18v16h16v18h-16v16H86v-16H70v-18h16Z"/>
     <path stroke="#bcd1f6" stroke-width="2" fill="none" d="M92 96l3-3 3 3M92 126l3 3 3-3M80 108l-3 3 3 3M110 108l3 3-3 3"/>
     <use href="#pad-key" color="#ae8aff" x="305" y="91"/><use href="#pad-key" color="#61efff" x="283" y="113"/>
     <use href="#pad-key" color="#ff7382" x="327" y="113"/><use href="#pad-key" color="#daff50" x="305" y="135"/>
   </g>
 </svg>`;
 function banner(s){
   const poster=s?.item&&localImage(s.item)||s&&window.ZArt.poster({name:s.title});
   const actions=s?btn(s.play,ico('play')+s.primary,'main')+(s.stop?btn(s.stop,s.secondary,'plain'):''):
     btn('page:1',ico('pad')+'Bibliothek','main')+
     (window.zockoGames&&get('app_steam')?.native?btn('games:steam',ico('steam')+'Steam','plain'):'')+
     btn('page:5',ico('xboxremote')+'Remote Play','plain');
   return '<div class="hub-art'+(poster?' has-cover':'')+'" aria-hidden="true">'+(poster||controller)+'</div><div class="copy">'+
     '<div class="pill">'+(s?'<i></i>'+esc(s.status):'Spiel auswählen')+'</div>'+
     '<h1 dir="auto">'+esc(s?s.title:'Deine Spiele')+'</h1>'+
     (s?'<p>'+esc(s.platform)+'</p>':'')+'<div class="actions">'+actions+'</div></div>';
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
 return {home,cloud,banner};
};
