window.ZConsole=({get,btn,ico,esc,catalog,art,localImage,readScore,favorites,history,library,host})=>{
 function cloud(a){
   const top=a.hi||'#243458',bottom=a.bg||'#101725';
   return '<button data-action="run" data-item="'+a.id+'" class="tile console-cover" style="--sky:'+top+';--sun:'+bottom+'">'+window.ZArt.image(a)+
    '<span class="cloud-label">'+ico('cloud')+' Xbox</span>'+(favorites().includes(a.id)?'<span class="star">'+ico('star',true)+'</span>':'')+
    '<strong>'+esc(a.name)+'</strong></button>';
 }
 function quick(a){
   const source=a.id.startsWith('win32:')?a.kind:a.kind==='Remote'?'Remote Play':a.localId||a.isGame?'Installiert':a.kind==='Offline'?'Offline':a.kind;
   return '<button class="console-quick" data-item="'+esc(a.id)+'" data-action="run"><b style="--accent:'+a.hi+'">'+
     (window.ZArt.image(a)||localImage(a)||ico(a.icon||(a.system?'cart':a.id)))+'</b>'+
     '<span><strong>'+esc(a.name)+'</strong><small>'+esc(source)+'</small></span>'+ico('play')+'</button>';
 }
 const unique=ids=>[...new Set(ids)].map(get).filter(Boolean);
 function home(){
   const pinned=favorites(),liked=pinned.includes('jet');
   const usable=a=>a.id!=='jet'&&a.kind!=='Stream'&&(a.localId||a.isGame||a.kind==='Offline'||a.kind==='Remote'||
     a.id.startsWith('cart:')||a.id.startsWith('rom:')||a.native||a.kind==='Cloud'||a.id.startsWith('pkg:'));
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
