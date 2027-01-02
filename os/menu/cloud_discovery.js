// Public data only. The launcher owns the cache, rate limit and launch targets.
const osDiscovery=(()=>{
 const sources={
   xbox:['Xbox','news.xbox.com','/(?:en-us|de-de)/20[0-9]{2}/[0-9]{2}/[0-9]{2}/'],
   luna:['Luna','www.amazongamestudios.com','/de-de/news/articles/'],
   geforcenow:['GeForce NOW','blogs.nvidia.com','/blog/'],
   boosteroid:['Boosteroid','boosteroid.com','/blog/20[0-9]{2}/[0-9]{2}/[0-9]{2}/'],
   antstream:['Antstream','www.antstream.com','/post/'],
   shadow:['Shadow','shadow.tech','/de/blog/']
 };
 const images={xbox:'https://xboxwire.thesourcemediaassets.com/sites/',geforcenow:'https://blogs.nvidia.com/wp-content/uploads/',
   luna:'https://images.ctfassets.net/5lpapfxq15sk/',shadow:'https://shadow.tech/app/uploads/'};
 const known=id=>Object.hasOwn(sources,id);
 const enabled=()=>read('cloudNews.auto',true)!==false;
 const compact=()=>hub.profile()?.intelCompact===true;
 const away=()=>compact()&&!document.hasFocus();
 // On a fresh installation the home screen stays cache-only. Visiting Cloud
 // once with automatic updates enabled arms the same public feed on Home.
 const onHome=()=>tab===0&&enabled()&&read('cloudNews.visited',false)===true;
 const active=()=>host==='linux'&&!pcOpen&&!document.hidden&&!away()&&modal.hidden&&!$('#frame').inert&&
   (tab===2||onHome()&&!window.Retro?.active&&!window.jetInput&&!window.zockoFamily?.locked?.()&&
     document.querySelector('.play-hub:not([data-session])'));
 function home(){
   if(host!=='linux'||!onHome()||busy)return;
   clearTimeout(timer);
   timer=setTimeout(enter,2500);
 }
 const date=t=>new Date(t*1000).toLocaleDateString('de-DE',{day:'2-digit',month:'2-digit',year:'2-digit'});
 let games=[],posts=[],records=[],filter='',chosen=null;
 let dirty=false,busy=false,loading=false,error=false,timer=0,next=0,retries=0,manual=false,lastData='';
 function articleOK(p,url){
   if(!known(p)||typeof url!=='string'||url.length>512||!url.startsWith('https://'+sources[p][1]+'/'))return false;
   return new RegExp('^'+sources[p][2]+'[a-zA-Z0-9][a-zA-Z0-9_-]*/?$').test(url.slice(sources[p][1].length+8));
 }
 function accept(data){
   const valid=r=>r&&known(r.id)&&Array.isArray(r.items);
   if(!data.providers.every(valid)||!data.catalogues.every(valid))throw Error();
   records=[...data.providers,...data.catalogues];
   posts=[];games=[];
   for(const {id:p,items} of data.providers){
     if(!known(p)||!Array.isArray(items))continue;
     for(const a of items.slice(0,5)){
       if(!a||!articleOK(p,a.url)||typeof a.title!=='string'||!a.title)continue;
       const image=images[p]&&typeof a.image==='string'&&a.image.startsWith(images[p])&&
         /^[a-zA-Z0-9./_@,~+-]+$/.test(a.image.slice(images[p].length))&&!a.image.includes('..')?a.image:'';
       posts.push({provider:p,title:a.title.slice(0,180),date:Number.isSafeInteger(a.date)?a.date:0,url:a.url,image});
     }
   }
   posts.sort((a,b)=>b.date-a.date);
   // Stable article actions survive updates even if the order changes.
   for(const a of posts)a.key='post-'+a.provider+'-'+a.url.slice(8+sources[a.provider][1].length).replaceAll('/','_');
   const groups=[];
   for(const {id:p,items} of data.catalogues){
     if(!['xbox','luna'].includes(p)||!Array.isArray(items))continue;
     const brand=get(p);
     groups.push(items.slice(0,32).filter(g=>g&&g.provider===p&&/^[a-f0-9]{24}$/.test(g.id)&&
       (p==='xbox'?/^[A-Z0-9]{12}$/:/^[A-Z0-9]{10}$/).test(g.productId)&&typeof g.name==='string'&&g.name)
       .map(g=>({id:'new-'+g.id,productId:g.productId,provider:p,kind:sources[p][0],search:sources[p][0]+' Cloud',
         name:g.name.slice(0,100),image:g.image,hi:brand.hi,bg:brand.bg})));
   }
   for(let i=0;i<32;i++)for(const group of groups)if(group[i])games.push(group[i]);
 }
 function image(provider,id){return games.find(g=>g.provider===provider&&g.productId===id)?.image||''}
 function extra(){
   if(!games.length)return [];
   const ids=new Set([...lunaPicks,...xboxPicks].map(a=>a.productId));
   for(const a of catalog)if(a.kind==='Stream'){
     const match=a.url?.match(/\/([A-Z0-9]{12})(?:\/|$)/);
     if(match)ids.add(match[1]);
   }
   return games.filter(g=>!ids.has(g.productId));
 }
 function status(){
   const rows=records.filter(r=>!filter||r.id===filter);
   const times=rows.map(r=>r.updated).filter(t=>t>0);
   const failed=[...new Set(rows.filter(r=>r.failed).map(r=>sources[r.id][0]))];
   let info=loading?'Aktualisiere …':error?'Abruf fehlgeschlagen':enabled()?'Prüfung alle 6 Stunden':'Automatik aus';
   if(times.length){
     const t=Math.min(...times);
     info+=' · Ältester Stand '+date(t)+' '+new Date(t*1000).toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
   }
   if(error&&times.length)info+=' · gespeicherte Auswahl';
   if(failed.length&&!loading)info+=' · Ohne Aktualisierung bei '+failed.join(', ');
   return info;
 }
 function post(a){
   const b=get(a.provider);
   return '<button class="news-post" data-action="cloud:'+esc(a.key)+'" style="--hi:'+b.hi+';--bg:'+b.bg+'">'+
     '<span class="news-art">'+ico(a.provider)+(a.image?'<img class="official-cover" alt="" referrerpolicy="no-referrer" decoding="async" loading="lazy" src="'+esc(a.image)+'">':'')+'</span>'+
     '<span><small>'+sources[a.provider][0]+(a.date?' · '+date(a.date):'')+'</small><strong dir="auto">'+esc(a.title)+'</strong></span></button>';
 }
 function cards(){
   const q=cloudQuery.trim().toLocaleLowerCase('de');
   const matches=a=>(!filter||filter===a.provider)&&((a.name||a.title)+' '+sources[a.provider][0]).toLocaleLowerCase('de').includes(q);
   const titles=games.filter(matches),articles=posts.filter(matches);
   const first=[],more=[];
   for(const a of articles)(first.length<3&&!first.some(b=>a.provider===b.provider)?first:more).push(a);
   const section=(title,rows,news=false)=>rows.length?'<h3>'+title+'</h3><div class="news-'+(news?'stories':'games')+'">'+
      rows.map(a=>news?post(a):osStreams.tile(a)).join('')+'</div>':'';
   const html=section('Neu im Katalog',titles.slice(0,5))+section('Von den Anbietern',first,true)+
      section('Weitere Spiele',titles.slice(5))+section('Weitere Meldungen',more,true);
   if(html)return html;
   if(q)return '<p class="empty">Keine Treffer. Versuche einen anderen Suchbegriff.</p>';
   if(filter)return '<p class="empty">Keine Meldungen für diesen Dienst verfügbar.</p>'+
      '<button class="plain" data-action="run" data-item="'+filter+'">'+sources[filter][0]+' öffnen</button>';
   return section('Empfehlungen', [lunaPicks[0],xboxPicks[0],lunaPicks[1],xboxPicks[1],lunaPicks[2]])+
     '<p class="empty">'+(loading?'Neuheiten werden geladen …':'Hier siehst du die feste Auswahl. Prüfe die Neuheiten bei bestehender Verbindung.')+'</p>';
 }
 function view(heads){
   return '<div class="section"><h2>Cloud</h2><div class="filters">'+heads+'</div></div>'+
     '<div class="cloud-tools news-tools"><input id="cloud-search" data-action="cloud:search" type="search" aria-label="Neuheiten durchsuchen" placeholder="Spiele und Meldungen …" maxlength="70" value="'+esc(cloudQuery)+'">'+
     btn('cloud:news-filter',filter?sources[filter][0]:'Alle Anbieter','plain')+
     btn('cloud:news-auto','Automatisch '+(enabled()?'an':'aus'),'plain')+btn('cloud:news-check','Jetzt prüfen','plain')+'</div>'+
     '<div class="settings discover" id="cloud-grid" data-news>'+cards()+'</div>'+
     '<p class="hint" id="news-status" role="status">'+esc(status())+'</p>';
 }
 function paint(changed){
   if(!active()){dirty=dirty||changed;return}
   if(tab===0){
     // Don't move the focused tile while a player is considering it. A new
     // render picks up the snapshot once focus moves or the page changes.
     dirty=!!((changed||dirty)&&selection?.closest('.console-tiles,.console-side'));
     if(changed&&!dirty)render(true);
     return;
   }
   dirty=false;
   const node=$('#news-status');
   if(node)node.textContent=status();
   if(!changed||![1,4].includes(cloudPage))return;
   const grid=$('#cloud-grid');
   if(!grid)return;
   const old=grid.contains(selection)?selection:null;
   const pos=grid.scrollTop,focus=old&&document.activeElement===old;
   grid.innerHTML=cloudCards();
   if(old){
     const item=Array.from(grid.querySelectorAll('button')).find(b=>b.dataset.action===old.dataset.action&&b.dataset.item===old.dataset.item);
     const target=item||grid.querySelector('button')||$('#cloud-search');
     choose(target,false);
     if(focus)target.focus({preventScroll:true});
     grid.scrollTop=item?pos:0;
     if(item&&(item.offsetHeight+item.getBoundingClientRect().y<grid.getBoundingClientRect().y||item.getBoundingClientRect().y>=grid.getBoundingClientRect().bottom))menuScroll(item);
   }else grid.scrollTop=pos;
 }
 function enter(){
   clearTimeout(timer);
   if((tab!==2&&!onHome())||pcOpen||document.hidden||away()||busy||(!enabled()&&!manual&&!dirty))return;
   if(tab===2&&enabled()&&!read('cloudNews.visited',false))write('cloudNews.visited',true);
   if(!active()){timer=setTimeout(enter,2500);return}
   if(dirty){
     paint(true);
     clearTimeout(timer);
     if(dirty&&Date.now()<next){timer=setTimeout(enter,2500);return}
   }
   if(!enabled()&&!manual)return;
   if(Date.now()<next){timer=setTimeout(enter,next-Date.now());return}
   check();
 }
 async function check(){
   if(busy||!active())return;
   busy=true;loading=true;paint(false);
   let changed=false;
   try{
     const data=await hostAPI('os',{action:'cloud-news'});
     if(!data?.ok||!Array.isArray(data.providers)||!Array.isArray(data.catalogues))throw Error();
     const stamp=JSON.stringify([data.providers,data.catalogues]);
     if(lastData!==stamp){accept(data);lastData=stamp;changed=true}
     error=false;
     loading=data.refreshing===true&&++retries<48;
   }catch{error=true;loading=false}
   finally{
     busy=false;
     if(!loading){retries=0;manual=false}
     next=Date.now()+(loading?1400:900000);
     paint(changed);
     if(dirty&&tab===2)next=Math.min(next,Date.now()+2500);
     enter();
   }
 }
 async function open(id){
   if(id==='article'){
     if(modal.hidden||!chosen||!articleOK(chosen.provider,chosen.url))return;
     const url=chosen.url;chosen=null;close();
     try{if(!(await hostAPI('browser',{url}))?.ok)throw Error()}catch{show('Beitrag konnte nicht geöffnet werden.')}
     return;
   }
   if(id.startsWith('post-')){
     chosen=posts.find(a=>a.key===id);
     if(chosen)dialog(chosen.title,sources[chosen.provider][0]+' · Öffnet den Beitrag im Webbrowser.',[['cloud:article','Beitrag öffnen'],['dismiss','Zurück']]);
     return;
   }
   if(id==='news-filter')return dialog('Anbieter','Spiele und Meldungen filtern.',[['cloud:news-show-all','Alle Anbieter'],
     ...Object.keys(sources).map(p=>['cloud:news-show-'+p,sources[p][0]]),['dismiss','Zurück']]);
   if(id.startsWith('news-show-')){
     const p=id.slice(10);filter=known(p)?p:'';close();render(true);return;
   }
   if(id==='news-auto'){
     write('cloudNews.auto',!enabled());manual=false;next=0;clearTimeout(timer);
     if(!enabled())loading=false;
     render(true);return;
   }
   if(id==='news-check'){
     manual=true;next=0;retries=0;return enter();
   }
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)enter()});
 // Openbox may leave the menu mapped behind the cloud window.
 window.addEventListener('blur',()=>{if(compact())clearTimeout(timer)});
 window.addEventListener('focus',()=>{if(compact())enter()});
 return {cards,view,extra,image,enter,open,home,latest:p=>games.filter(g=>g.provider===p).slice(0,2)};
})();
