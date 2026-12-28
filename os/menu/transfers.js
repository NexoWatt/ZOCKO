// Only in the local OS session. File names never become HTML or commands.
const transfers=(()=>{
 const sizes=['B','KiB','MiB','GiB','TiB'];
 function bytes(n){
   let i=0;
   while(n>=1024&&i<sizes.length-1){i++;n/=1024}
   return n.toLocaleString('de-DE',{maximumFractionDigits:1})+' '+sizes[i]
 }
 const labels={running:'Lädt',partial:'Unterbrochen',cancelled:'Abgebrochen',complete:'Gespeichert',
    library:'In der Bibliothek',unknown:'Gespeichert',error:'Import fehlgeschlagen'};
 let previous=new Map();
 let revision=0,pending=false,dirty=false,page=0,lastSize=0;
 function fill(data,root){
   const list=data.items||[];
   const running=list.filter(d=>d.state==='running').length;
   const pendingCount=running===1?'1 aktiver Download':running+' aktive Downloads';
   root.querySelector('.dl-space').textContent=bytes(data.free)+' frei auf dem Startmedium · '+pendingCount;
   const target=root.querySelector('.dl-list');
   lastSize=list.length;
   page=Math.min(page,Math.max(0,Math.ceil(lastSize/3)-1));
   const cards=[], now=performance.now(), next=new Map();
   for(const row of list)if(row.state==='running')next.set(row.name,{at:now,received:row.received});
   for(const d of list.slice(page*3,page*3+3)){
     const card=document.createElement('article');
     const name=document.createElement('strong');
     name.textContent=/^(Unconfirmed|Nicht bestätigt) [0-9]+$/i.test(d.name)?'Browserdownload '+d.name.split(' ').pop():d.name;
     name.title=d.name;
     const state=document.createElement('span');
     const size=bytes(d.received);
     const active=['running','partial','cancelled'].includes(d.state);
     const pct=active&&d.total>0?Math.min(99,Math.floor(100*d.received/d.total)):null;
     state.textContent=(labels[d.state]||'Prüfung')+
       (d.system?' · '+(systems.find(s=>s.id===d.system)?.name||d.system):'')+
       ' · '+size+(pct!==null?' von '+bytes(d.total)+' · '+pct+' %':'');
     const sample=previous.get(d.name);
     if(sample&&d.state==='running'&&now-sample.at>500&&d.received>sample.received){
       state.textContent+=' · '+bytes((d.received-sample.received)*1000/(now-sample.at))+'/s'
     }
     card.append(name,state);
     if(d.state==='running'){
       const bar=document.createElement('progress');
       bar.max=100;
       if(pct!==null)bar.value=pct;
       bar.setAttribute('aria-label','Übertragung');
       card.append(bar)
     }
     const detail=d.state==='partial'?'In ZOCKO Web unter „Downloads“ prüfen und, falls möglich, fortsetzen.':d.detail;
     if(detail&&!['running','library'].includes(d.state)){
       const note=document.createElement('small');note.textContent=detail;card.append(note)
     }
     cards.push(card)
   }
   previous=next;
   target.replaceChildren(...cards);
   if(!list.length)target.textContent='Noch keine Downloads. Dateien aus dem Webbrowser werden hier automatisch angezeigt.';
   root.querySelector('.dl-pages').hidden=lastSize<=3;
   root.querySelector('.dl-pages span').textContent=(page+1)+' / '+Math.max(1,Math.ceil(lastSize/3))
 }
 async function poll(){
   if(host!=='linux'||pending||document.hidden||!document.hasFocus())return;
   osTask.renderStatus();
   pending=true;
   const root=modal.querySelector('#os-downloads');
   try{
     const data=await hostAPI(root?'downloads':'download-status');
     if(!data.ok)throw Error();
     if(root&&root.isConnected)fill(data,root);
     const count=root?data.items.filter(i=>i.state==='running').length:data.running;
     document.querySelectorAll('[data-action="os:downloads"] .dl-count').forEach(el=>{
       el.textContent=count?' · '+count:''
     });
     if(data.revision!==revision){
       await refresh();revision=data.revision;dirty=true
     }
     if(dirty&&modal.hidden&&!window.jetInput&&!Retro.active&&!document.activeElement?.matches('input,textarea')){
       render(true);dirty=false
     }
   }catch{
     if(root?.isConnected)root.querySelector('.dl-space').textContent='Downloadstatus derzeit nicht verfügbar.'
   }finally{pending=false}
 }
 function action(cmd){
   if(cmd==='downloads-library'){
     close();changePage(1);return
   }
   if(cmd==='downloads-next'||cmd==='downloads-prev'){
     const n=Math.max(1,Math.ceil(lastSize/3));
     page=(page+n+(cmd==='downloads-next'?1:-1))%n;
     poll();return
   }
   page=0;previous.clear();
   dialog('Downloads','Downloads laufen auch bei geschlossenem Webfenster weiter. Erkannte Spiele erscheinen automatisch in der Bibliothek.',
      [['dismiss','Schließen'],['os:downloads-library','Bibliothek'],['os:n64:archives','N64-Archive'],['os:rom-manage','Spiele löschen'],['os:ota-storage','Speicherplatz']],
      '<div id="os-downloads"><b class="dl-space">Speicherplatz wird geprüft …</b><button type="button" class="plain" id="dl-update" data-action="os:ota-status" hidden>Softwareupdate <span></span></button><div class="dl-list"></div>'+
      '<div class="dl-pages" hidden>'+btn('os:downloads-prev','Zurück','plain')+'<span></span>'+
      btn('os:downloads-next','Weiter','plain')+'</div></div>');
   osTask.renderStatus();poll()
 }
 function boot(){
   setInterval(poll,1600);
   window.addEventListener('focus',poll);
   document.addEventListener('visibilitychange',poll)
 }
 return {action,boot}
})();
