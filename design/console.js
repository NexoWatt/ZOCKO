window.ZConsole=({get,btn,ico,esc,catalog,localImage,favorites,history,library})=>{
 function cloud(a){
   const top=a.hi||'#243458',bottom=a.bg||'#101725';
   return '<button data-action="run" data-item="'+a.id+'" class="tile console-cover" style="--sky:'+top+';--sun:'+bottom+'">'+window.ZArt.image(a)+
    '<span class="cloud-label">'+ico('cloud')+' Xbox</span>'+(favorites().includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+
    '<strong>'+esc(a.name)+'</strong></button>';
 }
 function quick(a){
   const source=a.id.startsWith('win32:')?a.kind:a.kind==='Remote'?'Remote Play':a.localId||a.isGame?'Installiert':a.kind==='Offline'?'Offline':a.kind;
   return '<button class="console-quick" data-item="'+esc(a.id)+'" data-action="run"><b style="--accent:'+a.hi+'">'+
     (window.ZArt.image(a)||localImage(a)||ico(a.icon||(a.system?'cart':a.localId?.startsWith('steam:')?'steam':a.id)))+'</b>'+
     '<span><strong>'+esc(a.name)+'</strong><small>'+esc(source)+'</small></span>'+ico('play')+'</button>';
 }
 const unique=ids=>[...new Set(ids)].map(get).filter(Boolean);
 // The device draws this once. No running preview or remote images on an idle console.
 const controller=`<svg aria-hidden="true" viewBox="0 0 360 270" class="hub-pad">
   <defs>
     <linearGradient id="face" x2=".28" y2="1"><stop stop-color="#ecfaff"/><stop offset="1" stop-color="#89a2ea"/></linearGradient>
     <linearGradient id="edge" x2=".44" y2="1"><stop stop-color="#539bff"/><stop offset="1" stop-color="#201684"/></linearGradient>
     <path id="shell" d="M92 65Q61 65 47 112C29 175 19 215 40 226C61 239 81 212 111 176Q118 169 135 169H225Q242 169 249 176C279 212 299 239 320 226C341 215 331 175 313 112Q299 65 268 65L219 72H141Z"/>
     <g id="stick" fill="#121736" stroke="#667fc7" stroke-width="2"><circle r="23"/><circle cy="-4" r="16" stroke="#29365d" stroke-width="5"/><circle cy="-5" r="12" stroke="#455385"/></g>
   </defs>
   <g transform="rotate(-16 180 135) translate(0 -14)">
     <path d="M64 76L74 57Q81 46 122 58L131 78M296 76L286 57Q279 46 238 58L229 78" fill="#192660" stroke="#5b7dc8" stroke-width="3"/>
     <use href="#shell" y="13" fill="url(#edge)" stroke="#6684ff" stroke-width="2"/>
     <use href="#shell" fill="url(#face)" stroke="#edf9ff" stroke-width="2"/>
     <path d="M114 68L129 99Q133 107 144 107H216Q227 107 231 99L246 68L216 72H144Z" fill="#1e2b56"/>
     <path d="M159 95H201" stroke="#ddff4e" stroke-width="5" stroke-linecap="round"/>
     <use href="#stick" x="133" y="145"/><use href="#stick" x="227" y="145"/>
     <path fill="#172244" d="M81 91h16v16h16v16H97v16H81v-16H65v-16h16Z"/>
     <g stroke="#172244" stroke-width="4"><circle fill="#a381ff" cx="271" cy="93" r="9"/><circle fill="#64eeff" cx="249" cy="115" r="9"/><circle fill="#ff7880" cx="293" cy="115" r="9"/><circle fill="#dbff57" cx="271" cy="137" r="9"/></g>
   </g>
 </svg>`;
 function banner(s){
   const poster=s?.item&&localImage(s.item);
   const actions=s?btn(s.play,ico('play')+s.primary,'main')+(s.stop?btn(s.stop,s.secondary,'plain'):''):
     btn('page:1',ico('pad')+'Bibliothek','main')+
     (window.zockoGames&&get('app_steam')?.native?btn('games:steam',ico('steam')+'Steam','plain'):'')+
     btn('page:5','Remote Play','plain');
   return '<div class="hub-art" aria-hidden="true">'+(poster||controller)+'</div><div class="copy">'+
     '<div class="pill">'+(s?'<i></i>'+esc(s.status):'Spiel auswählen')+'</div>'+
     '<h1 dir="auto">'+esc(s?s.title:'Deine Spiele')+'</h1>'+
     (s?'<p>'+esc(s.platform)+'</p>':'')+'<div class="actions">'+actions+'</div></div>';
 }
 function home(){
   const pinned=favorites();
   const usable=a=>a.id!=='jet'&&a.kind!=='Stream'&&(a.localId||a.isGame||a.kind==='Offline'||a.kind==='Remote'||
     a.id.startsWith('cart:')||a.id.startsWith('rom:')||a.native||a.kind==='Cloud'||a.id.startsWith('pkg:'));
   const installed=[...catalog.filter(a=>a.localId),...library()].map(a=>a.id);
   const fast=unique([...pinned,...history(),...installed,'demo:wolkensaat','demo:kurvenwind','demo:bogenbucht']).filter(usable).slice(0,3);
   const cloudGames=unique([...pinned,...history(),'stream_forza','stream_fortnite','stream_gtav','stream_halo','stream_sea','stream_flight'])
     .filter(a=>a.kind==='Stream').slice(0,6);
   return '<div class="console-top"><section class="hero play-hub" aria-live="polite">'+banner()+'</section>'+
     '<aside class="console-side"><div><h2>Schnellstart</h2>'+btn('page:1','Bibliothek '+ico('arrow'),'link')+'</div>'+
     fast.map(quick).join('')+'</aside></div><div class="title console-row"><h2>Cloud-Spiele</h2>'+
     btn('page:2','Alle '+catalog.filter(a=>a.kind==='Stream').length+' ansehen '+ico('arrow'),'link')+'</div><div class="tiles console-tiles">'+cloudGames.map(cloud).join('')+'</div>';
 }
 return {home,cloud,banner};
};
