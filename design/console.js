/* Original genre illustrations for shortcuts. No artwork is downloaded from any game. */
window.ZConsole=({get,btn,ico,esc,catalog,art,readScore,favorites,history,library,host})=>{
 const themes=[
   ['#506aea','#fcb1aa','#263865','#0b224c'],
   ['#5b3789','#ffa769','#af345e','#291934'],
   ['#163660','#57d2bf','#1e6688','#11233c'],
   ['#1772cb','#ffd495','#4985ba','#132e5e'],
   ['#49316d','#ff9156','#7f464e','#152344'],
   ['#43307c','#c177e8','#65399e','#1a143d'],
   ['#196556','#b4e56a','#308850','#0c3025']
 ];
 const theme={fortnite:0,forza:1,halo:2,flight:3,sea:4,dungeons:5,gtav:1,fc26:6,starfield:2,warzone:0,
   legostarwars:2,indiana:5,palworld:0,silksong:5,aoe2:4,bluey:0,tonyhawk:1,fallout4:2,banjo:3,legends:5,grounded:6};
 const skyline='<path d="M0 126V73h20V45h26v35h12V63h15V24h8V9h2v15h9v37h12v29h56V58h14V32h21v28h9V15h27v68h16V45h17v18h26V47h12v23h18v56z"/>';
 function graphic(a){
   const key=a.id.slice(7),i=theme[key]??0,colors=themes[i];
   const silhouettes=[
    '<path d="M0 150V52l33-6 28 40 19-9 33 33 36-9 74 12 50-42 23 10 24-19v88z"/><path d="M190 27q9-22 41-17 23 3 28 26-18-7-36-5-16-6-33-4m3 1 32 30 12-28-10 34-7-1zM234 36l-9 21 29-20-26 22-4 4z"/><path d="m222 60 7 3-3 15-6-1-8 9-3-3 9-14-5-12z"/>',
    '<path d="M0 86 76 63l51 24h45l78-30 70 17v96H0z"/><path d="M104 85h72l144 32v38L129 95 0 143v-19z" fill="#ff8756"/><path d="M145 64 169 45l53-6 20 13 29 5 8 16-6 8H142l-9-8 2-9z"/><path d="m175 48 39-4 15 10-69 4zm-32 19 30-2 2 5-33 2zm94-5 33-1 1 6-34 2z" fill="#ffdf92"/><path d="M0 81h116v3H0zm0-11h80v2H0zm0-9h57v1H0z" fill="#ffe189"/>',
    '<circle cx="204" cy="57" r="52" fill="none" stroke="#99fff4" stroke-width="8"/><path d="M0 136V78l35 13L78 62l48 30 25-16 46 20 34-8 48-40 41 22v66z"/><path d="m159 48 35-6 37-21-19 24 11 5-46 6z"/><path fill="#fff" d="m170 50-97 15 97-12z"/>',
    '<g transform="translate(200 54) rotate(-17)"><path d="M-83-24-58-6-9-7-41-48-25-47 21-9 64-7q33 6 0 13l-48 1-51 36h-15L-9 6l-51-1-29 11h-7l10-17-10-25z"/></g><path fill="#fff3" d="M0 96l120-25-120 36zM0 75l122-8-122 17z"/>',
    '<path d="M126 81h139l-18 17h-96zm68 3V10h4v74zm9-66q14 33 43 48l-44 10zm-13 9q-22 35-58 45h56q-8-18 2-45zm13-21 25 6-25 3z"/><path d="M0 100q40-14 80 0t80 0 80 0 80 0v55H0z"/>',
    '<path fill-rule="evenodd" d="M0 0h320v165H0z M130 150V57l20-28 29-11 30 11 20 28v93z"/><path fill="#fcbcff" d="m141 61 15-24 23-10 23 10 15 24-17-21-21-9-21 9zm32 12 6-12 6 12-6 13z"/><path d="m122 110 61-19 62 19-18 44H111z"/>',
    '<path d="M0 41h320v11H0zm0 49 145-32 175 32v60H0z" fill="#ffffff38"/><circle cx="207" cy="56" r="39" fill="#e1faea"/><path d="m188 44 17-11 18 11-7 21h-22zm-17 2 7-14 5 2-6 20-9 5zm44-26 16 6-8 4-9-4zm27 23 3 19-9-5-1-11zm-57 43 7-9 18 4 5 13z"/>'
   ];
   return '<svg class="cover-scene" viewBox="18 0 284 150" preserveAspectRatio="xMidYMin meet" aria-hidden="true">'+
    '<circle cx="184" cy="71" r="63" fill="#fff" opacity=".14"/><circle cx="184" cy="71" r="45" fill="#fff3b0" opacity=".65"/>'+
    '<g fill="'+colors[2]+'">'+(key==='gtav'?'':'<path d="M0 75 40 52l33 12 30-24 66 44 65-19 17-18 37 19 32-30v114H0z"/>')+'</g>'+
    '<g fill="'+colors[3]+'">'+(key==='gtav'?'<path d="M0 105h320v50H0z"/>'+skyline:silhouettes[i])+'</g></svg>';
 }
 function cloud(a){
   const [top,bottom]=themes[theme[a.id.slice(7)]??0];
   return '<button data-action="run" data-item="'+a.id+'" class="tile console-cover" style="--sky:'+top+';--sun:'+bottom+'">'+graphic(a)+
    '<span class="cloud-label">'+ico('cloud')+' Xbox</span>'+(favorites().includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+
    '<strong>'+esc(a.name)+'</strong></button>';
 }
 function quick(a){
   const shot=window.ZScreens[a.port]||a.shot;
   const source=a.kind==='Remote'?'Remote Play':a.localId||a.isGame?'Installiert':a.kind==='Offline'?'Offline':a.kind;
   return '<button class="console-quick" data-item="'+esc(a.id)+'" data-action="run"><b style="--accent:'+a.hi+'">'+
     (shot?'<img alt="" src="data:image/png;base64,'+shot+'">':ico(a.icon||(a.system?'cart':a.id)))+'</b>'+
     '<span><strong>'+esc(a.name)+'</strong><small>'+esc(source)+'</small></span>'+ico('play')+'</button>';
 }
 const unique=ids=>[...new Set(ids)].map(get).filter(Boolean);
 function home(){
   const pinned=favorites(),liked=pinned.includes('jet');
   const usable=a=>a.id!=='jet'&&a.kind!=='Stream'&&(a.localId||a.isGame||a.kind==='Offline'||a.kind==='Remote'||
     a.id.startsWith('cart:')||a.native||a.kind==='Cloud'||a.id.startsWith('pkg:'));
   const installed=[...catalog.filter(a=>a.localId),...library()].map(a=>a.id);
   const fast=unique([...pinned,...history(),...installed,'demo:wolkensaat','demo:kurvenwind','demo:bogenbucht']).filter(usable).slice(0,3);
   const cloudGames=unique([...pinned,...history(),'stream_forza','stream_fortnite','stream_gtav','stream_halo','stream_sea','stream_flight'])
     .filter(a=>a.kind==='Stream').slice(0,6);
   return '<div class="console-top"><section class="hero">'+art+'<div class="copy"><div class="pill">'+ico('pad')+' Offline spielbar</div><h1>JETSTROM</h1><p>'+
     (readScore()?'Dein Rekord · '+readScore()+' Punkte':'Flieg durch die Ringe im Canyon.')+
     '</p><div class="actions"><button class="main" data-action="run" data-item="jet">'+ico('play')+'Spielen</button>'+
     btn('page:5',ico('pad')+' Remote Play','cloud-button')+
     '<button aria-label="Favorit" aria-pressed="'+liked+'" class="fav '+(liked?'star':'')+'" data-action="favorite" data-item="jet">'+ico('star',liked)+'</button></div></div></section>'+
     '<aside class="console-side"><div><h2>Schnellstart</h2>'+btn('page:1','Bibliothek '+ico('arrow'),'link')+'</div>'+
     fast.map(quick).join('')+'</aside></div><div class="title console-row"><h2>Cloud-Spiele</h2>'+
     btn('page:2','Alle '+catalog.filter(a=>a.kind==='Stream').length+' ansehen '+ico('arrow'),'link')+'</div><div class="tiles console-tiles">'+cloudGames.map(cloud).join('')+'</div>';
 }
 return {home,cloud};
};
