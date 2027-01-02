/* The catalog is part of the signed GALAXIO package. No remote script, installer
   or user-supplied path is loaded. Cartridge identity follows the import path. */
window.ZGameCenter=({playable,offers,originals,discs,installed,system,esc,btn,ico,dialog,close,render,
                      cartridges,show,startCart,localImage,searchBox,host})=>{
 const busy=new Set();
 const offer=id=>offers.find(x=>x.id===id);
 const copy=id=>installed().find(x=>x.id===id);
 const platform=a=>({nes:'NES',gb:'Game Boy',chip8:'CHIP-8',schip:'SUPER-CHIP',psx:'PS1',ps2:'PS2'})[a.system]||system(a.system)?.name||'GALAXIO';
 function grid(group,query){
   const q=query.toLocaleLowerCase('de').trim();
   const games=[...offers,...originals(),...discs()];
   const list=games.filter(a=>{
     if(group==='Module'&&!offer(a.id))return false;
     if(group==='Inklusive'&&offer(a.id))return false;
     return [a.name,platform(a),a.system].join(' ').toLocaleLowerCase('de').includes(q);
   });
   return list.map(a=>{
     const module=offer(a.id),ready=module&&copy(a.id),disc=a.id.startsWith('pack:');
     const label=module?(ready?'Spielen':busy.has(a.id)?'Wird installiert …':'Installieren'):disc&&!playable(a)?'Spieloptionen':'Spielen';
     const item=module&&!ready?'':' data-item="'+esc(a.id)+'"';
     return '<button class="store-release center-card" data-action="'+(module?'center:info:'+a.id:'run')+'"'+item+'>'+
      '<span class="store-art">'+localImage(a)+'</span><span class="store-label"><strong>'+esc(a.name)+'</strong>'+
      '<span class="store-tags"><span>'+esc(platform(a))+'</span><span class="store-ready">'+label+
      '</span></span></span></button>';
   }).join('')||'<p class="empty">Kein passendes Spiel gefunden.</p>';
 }
 function view(group,query){
   const groups=['Alle','Module','Inklusive'].map(x=>btn('retro:group:'+x,x,group===x?'active':'')).join('');
   return '<div class="section center-heading"><h2>Game Center</h2><div class="filters">'+
     btn('retro:add','Eigene Spiele')+btn('retro:tab:2','Konsolen')+btn('retro:tab:3','Store')+'</div></div>'+
     '<div class="tools store-tools"><div class="filters categories">'+groups+'</div>'+searchBox()+'</div>'+
     '<div class="store-grid discover center-grid" id="rom-grid">'+grid(group,query)+'</div>'+
     '<p class="hint">Kostenlos · Die Module liegen GALAXIO bei. Du kannst sie auch offline in deiner Bibliothek installieren.</p>';
 }
 function details(a){
   const ready=copy(a.id);
   const options=ready?[['center:play:'+a.id,'Jetzt spielen'],['retro:forget:'+a.id,'Aus Bibliothek entfernen']]:
     [['center:install:'+a.id,'Offline installieren']];
   if(host()==='browser')options.push(['center:download:'+a.id,'NES-Datei speichern']);
   options.push(['dismiss','Zurück']);
   dialog(a.name,a.description,options,
     '<section class="store-detail"><div class="store-art">'+localImage(a)+'</div><div><b>NES · GALAXIO</b><small>'+
     (ready?'Installiert':'Kostenlos · '+Math.ceil(a.size/1024)+' KiB')+
     '</small><p>MIT-Lizenz · Ohne Konto und ohne zusätzliches BIOS spielbar.</p></div></section>');
 }
 async function action(command){
   const pos=command.indexOf(':'),op=command.slice(0,pos),id=command.slice(pos+1);
   const a=offer(id);
   if(!a||busy.has(id))return;
   if(op==='info')return details(a);
   if(op==='play'&&copy(id))return startCart({...copy(id),description:a.description});
   if(op==='download'&&host()==='browser'){
     const link=document.createElement('a');
     link.href=URL.createObjectURL(new Blob([Retro.unpack(a)],{type:'application/octet-stream'}));
     link.download=a.name+'.nes';document.body.append(link);link.click();link.remove();
     setTimeout(()=>URL.revokeObjectURL(link.href),30000);return;
   }
   if(op!=='install'||copy(id))return;
   busy.add(id);
   const modal=document.querySelector('#popup'),button=modal.querySelector('button');
   if(button)button.textContent='Wird installiert …';
   try{
     const bytes=Retro.unpack(a);
     if(bytes.length!==a.size)throw Error('size');
     // Check the expected digest before both IndexedDB stores are written.
     await Retro.add(new File([bytes],a.name+'.nes'),a.id);
     await cartridges();
     if(!copy(id))throw Error('storage');
     if(button?.isConnected&&!modal.hidden){close();render(true);details(a)}
     else if(modal.hidden)render(true);
     show(a.name+' ist in deiner Bibliothek.');
   }catch{
     if(button?.isConnected&&!modal.hidden)details(a);
     show('Installation fehlgeschlagen. Prüfe den lokalen Speicher und die GALAXIO-Version.');
   }finally{busy.delete(id)}
 }
 return {view,grid,action};
};
