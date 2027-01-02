// The local bridge only receives a filter and a query. Catalogue data never
// becomes a command, URL or unescaped HTML. Use the existing pad focus model.
window.zockoPorts=(()=>{
 const home=['games:home','Lokal spielen'],back=['games:ports','Zur Liste'];
 const filters={all:'Alle Titel',supported:'Mit GALAXIO-Startweg',installed:'Installiert',
   complete:'Spieldaten enthalten',data:'Eigene Daten nötig',arch:'CPU bei PortMaster gelistet'};
 let page=0,mode='all',query='',rows=[];
 const option=(id,label)=>['games:ports:'+id,label];
 const button=(id,label)=>btn('games:ports:'+id,esc(label),'plain');
 function panel(title,info,options,extra=''){
   dialog(title,info,options,extra);
   modal.firstChild.classList.add('local-games','ports-panel');
   return modal.firstChild;
 }
 function search(){
   const keys=[...'1234567890qwertzuiopasdfghjklyxcvbnm.-_'].map(c=>button('key:'+c,c)).join('');
   const box=panel('PortMaster durchsuchen','Titel oder Genre eingeben. Die Suche bleibt auf diesem Gerät.',
     [option('go','Suchen'),option('erase','Zeichen löschen'),option('clear','Eingabe leeren'),back],
     '<input type="search" id="ports-search" aria-label="Titel oder Genre" maxlength="64" spellcheck="false" autocomplete="off">'+
     '<div class="ports-keys">'+keys+button('space','Leer')+'</div>');
   const field=box.querySelector('input');
   field.value=query;
   field.addEventListener('keydown',e=>{
     if(e.key!=='Enter'&&e.key!=='Escape')return;
     e.preventDefault();e.stopPropagation();
     if(e.key==='Enter')action('ports:go');else list();
   });
   field.focus();
   field.select();
 }
 function display(r){
   page=r.page;rows=r.entries;
   const buttons=[button('search',query?'Suche „'+query+'“':'Suchen'),button('filter',filters[mode])];
   if(query||mode!=='all')buttons.push(button('reset','Alles zeigen'));
   const cards=rows.map((entry,i)=>btn('games:ports:show:'+i,
     '<b>'+esc(entry.name)+'</b><small>'+esc(entry.status)+'</small>',entry.game?'plain ports-ready':'plain')).join('');
   const options=[];
   if(page>0)options.push(option('prev','‹ Vorherige'));
   if(page+1<r.pages)options.push(option('next','Weitere ›'));
   if(!r.complete&&!r.loading)options.push(option('fetch','Gesamtkatalog laden'));
   options.push(home,['dismiss','Schließen']);
   const state=r.loading?'Gesamtkatalog wird geprüft …':r.message||(!r.complete?
     'Lokale Auswahl. Lade den Gesamtkatalog einmalig von PortMaster (ca. 2,6 MB).':'');
   const info=(r.complete?'Stand '+r.release:'Lokale Auswahl')+' · '+r.total+' Titel · '+r.supported+' mit Startweg · '+r.arch;
   const box=panel('PortMaster',info,options,
     '<div class="ports-tools">'+buttons.join('')+'</div>'+
     (state?'<div role="status" class="local-note">'+esc(state)+'</div>':'')+
     '<div class="ports-page">'+r.count+' Treffer · Seite '+(page+1)+' von '+r.pages+'</div>'+
     (cards?'<div class="ports-cards">'+cards+'</div>':'<div class="local-note">Kein Treffer. Prüfe Suche und Filter.</div>'));
   if(r.loading)setTimeout(()=>list(false,box),1000);
 }
 async function list(fetch=false,existing=null){
   const box=existing||panel('PortMaster','Katalog wird geöffnet …',[home]);
   const active=()=>!modal.hidden&&modal.firstChild===box;
   if(!active())return;
   let r;
   try{r=await hostAPI('os',{action:fetch?'ports-fetch':'ports-list',query,mode,page})}catch{}
   if(!active())return;
   if(!r?.ok||!Array.isArray(r.entries))return panel('PortMaster',r?.error||'Katalog nicht erreichbar.',
     [option('reset','Erneut versuchen'),home]);
   if(r.loading&&existing){setTimeout(()=>list(false,box),1000);return}
   display(r);
 }
 function detail(entry){
   if(!entry)return list();
   const options=[back,home];
   if(/^[a-z0-9_-]{1,48}$/.test(entry.game))options.unshift(['games:native:'+entry.game,entry.installed?'Spiel öffnen':'Installation prüfen']);
   const facts=[['PortMaster-CPU',entry.arch.join(', ')||'Keine Angabe'],
     ['Spieldaten',entry.complete===true?'Enthalten':entry.complete===false?'Zusätzlich nötig':'Keine Angabe'],
     ['Port-Archiv',entry.archiveMB?entry.archiveMB+' MiB':'Keine Angabe'],['Genre',entry.genres.join(' · ')||'Keine Angabe']];
   if(entry.requirements.length)facts.push(['Anforderungen',entry.requirements.join(', ')]);
   if(entry.runtime.length)facts.push(['PortMaster-Laufzeit',entry.runtime.join(', ')]);
   panel(entry.name,entry.reason,options,'<div class="game-facts">'+facts.map(([name,value])=>
     '<div><small>'+esc(name)+'</small><strong>'+esc(value)+'</strong></div>').join('')+'</div>');
 }
 function action(value){
   const [,cmd,arg]=value.split(':');
   if(cmd==='search')return search();
   if(cmd==='filter')return panel('PortMaster filtern','„Mit GALAXIO-Startweg“ zeigt die Spiele mit passender Installationsmethode.',
     [...Object.entries(filters).map(([id,label])=>option('mode:'+id,label)),back]);
   if(cmd==='show'&&/^[0-7]$/.test(arg))return detail(rows[Number(arg)]);
   if(cmd==='mode'&&Object.hasOwn(filters,arg)){mode=arg;page=0}
   if(cmd==='reset'){query='';mode='all';page=0}
   if(cmd==='next')page++;
   if(cmd==='prev')page=Math.max(0,page-1);
   if(['go','key','erase','clear','space'].includes(cmd)){
     const field=modal.querySelector('#ports-search');
     if(!field)return;
     if(cmd==='go'){query=field.value.trim().slice(0,64);page=0}
     else {
       if(cmd==='erase')field.value=[...field.value].slice(0,-1).join('');
       if(cmd==='clear')field.value='';
       if(field.value.length<64){
         if(cmd==='key'&&/^[a-z0-9._-]$/.test(arg))field.value+=arg;
         if(cmd==='space')field.value+=' ';
       }
       return;
     }
   }
   return list(cmd==='fetch');
 }
 return {action};
})();
