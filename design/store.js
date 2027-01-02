/* A catalog release owns the artwork ID, localized name and approved purchase routes.
   User queries and imported ROM names never become shopping or launch URLs. */
window.ZStore=({catalog,get,host,hub,btn,esc,ico,dialog,favorites,readiness})=>{
 const releases=catalog.filter(a=>a.kind==='Titel'&&a.classic&&a.steamId);
 const shops=catalog.filter(a=>a.kind==='Tipp'&&a.group==='Shops');
 const groups=['Alle','Arcade','8 & 16 Bit','3D-Klassiker','Shops'];
 const strip=s=>String(s).toLocaleLowerCase('de').normalize('NFD')
   .replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,'');
 const provider=a=>new URL(a.url).hostname.replace(/^www\./,'');
 const cover=a=>'<span class="store-art" aria-hidden="true" style="--release:'+a.hi+'">'+
   '<span class="store-lettering">'+esc(a.name)+'</span>'+(window.ZArt?.image(a)||'')+'</span>';
 function heading(group){
   const context=group==='Shops'?'Kauf und Anmeldung beim Anbieter':
     hub().profile().os==='android'?'PC-Spiele · Kein Offline-Installer von Steam':'PC-Ausgaben · Preise im Shop';
   return '<div class="section store-heading"><h2>Retro Store</h2>'+btn('retro:tab:4','Game Center','link')+'<span class="store-context">'+context+'</span></div>';
 }
 function filters(group,query){
   const tabs=groups.map(g=>btn('retro:group:'+g,esc(g),g===group?'active':'')).join('');
   return '<div class="tools store-tools"><div class="filters categories">'+tabs+'</div>'+
     '<input type="search" id="retro-search" aria-label="Retro-Store durchsuchen" placeholder="'+
     (group==='Shops'?'Shop suchen …':'Titel oder Publisher …')+'" maxlength="60" value="'+esc(query)+'"></div>';
 }
 function card(a){
   const outlets=a.gogListing?'Steam + GOG':'Steam';
   return '<button class="store-release" data-action="run" data-item="'+a.id+'">'+cover(a)+
     (favorites().includes(a.id)?'<span aria-label="Favorit" class="store-star">'+ico('star',true)+'</span>':'')+
     '<span class="store-label"><strong>'+esc(a.name)+'</strong><span class="store-tags">'+
     '<span>'+esc(a.genre)+'</span><span class="'+(a.localId?'store-ready':'')+'">'+
     (a.localId?'Installiert':esc(readiness(a)?.label||'PC · '+outlets))+'</span></span></span></button>';
 }
 function shop(a){
   const icon={shop_xbox:'xbox',shop_steam:'steam',shop_gog:'gog',shop_epic:'epic',shop_ps:'chiaki'}[a.id]||'shop';
   return '<button class="store-shop row" data-action="run" data-item="'+a.id+'" style="--release:'+a.hi+'">'+
       '<b>'+ico(icon)+'</b><span><strong>'+esc(a.name)+'</strong><small>'+esc(a.access)+'</small></span>'+ico('arrow')+'</button>';
 }
 function grid(group,query){
   const q=strip(query);
   if(group==='Shops'){
     const list=shops.filter(a=>strip(a.name+' '+provider(a)+' '+a.access).includes(q));
     return list.map(shop).join('')||'<p class="empty">Kein passender Shop.</p>';
   }
   const list=releases.filter(a=>(group==='Alle'||group===a.classic)&&
     strip([a.name,a.publisher,a.genre,a.classic,a.search,a.gogListing?'GOG':'','Steam PC'].join(' ')).includes(q));
   return list.map(card).join('')||'<p class="empty">Kein Treffer. Wähle eine andere Kategorie oder ändere die Suche.</p>';
 }
 function view(group,query){
   return filters(group,query)+'<div class="store-grid discover" id="rom-grid">'+grid(group,query)+'</div>';
 }
 function release(a){
   if(!releases.includes(a))return;
   const pc=host()==='linux'&&hub().profile().arch==='x86_64';
   const android=hub().profile().os==='android';
   const options=[];
   if(pc&&a.localId)options.push(['book:play:'+a.id,'Jetzt spielen']);
   options.push(['book:store:'+a.id,'Preis bei Steam']);
   options.push(['book:steam','Steam-Konto']);
   if(a.gogListing&&get(a.gogListing))options.push(['retro:launch:'+a.gogListing,'Preis bei GOG']);
   if(pc){
     if(!a.localId&&hub().native(get('app_steam')))options.push(['book:install:'+a.id,'Über Steam installieren']);
     options.push(['book:protondb:'+a.id,'Linux-Kompatibilität']);
     if(!hub().native(get('app_steam')))options.push(['pc:open','Linux-PC einrichten']);
   }
   if(android)options.push(['apc:open','PC-Spiele in GALAXIO']);
   options.push(['quality:title:'+a.id,'Spielprofil'],['dismiss','Zurück']);
   const notice=readiness(a)?.note||(android?'Eine Steam-Lizenz allein enthält keinen Offline-Installer. Die lokale Spielbarkeit auf Android ist ungeprüft.':
     pc?'Prüfe vor dem Kauf die Anforderungen und die Unterstützung unter Linux.':
     'PC-Lizenz. Prüfe vor dem Kauf die Anforderungen für dein Gerät.');
   dialog(a.name,a.info,options,
     '<section class="store-detail">'+cover(a)+'<div><b>'+esc(a.publisher)+'</b><small>'+esc(a.classic)+' · '+esc(a.genre)+
     '</small><p>'+esc(notice)+'</p></div></section>');
 }
 function shopDetails(a){
   if(!shops.includes(a))return;
   const options=(a.routes||[]).map(get).filter(Boolean).map(dest=>['retro:launch:'+dest.id,dest.name]);
   options.push(['retro:source:'+a.id,'Zum Shop']);
   const clients=new Set(a.clients);
   if(a.id==='shop_steam')options.unshift(['book:steam','Steam-Konto']);
   if(a.id==='shop_steam')clients.add('app_steam');
   if(['shop_gog','shop_epic'].includes(a.id))clients.add('app_heroic');
   if(host()==='linux')for(const id of clients){
     const client=get(id);
     if(client&&hub().compatible(client))options.push(['hub:details:'+id,hub().name(client)]);
   }
   options.push(['dismiss','Zurück']);
   dialog(a.name,provider(a)+' · '+a.access+'. '+a.info+' Kauf und Anmeldung erfolgen beim Anbieter.',options);
 }
 return {heading,grid,view,release,shopDetails};
};
