/* ROM artwork is optional. Reading an image must never run a cartridge. */
window.ZRomArt=({host,android,api,items,dialog,close,render,show,read,write})=>{
 // Platform repositories from libretro-thumbnails, never supplied by a ROM.
 const sources={
  "nes": "Nintendo_-_Nintendo_Entertainment_System",
  "snes": "Nintendo_-_Super_Nintendo_Entertainment_System",
  "fds": "Nintendo_-_Family_Computer_Disk_System",
  "n64": "Nintendo_-_Nintendo_64",
  "gc": "Nintendo_-_GameCube",
  "wii": "Nintendo_-_Wii",
  "gb": "Nintendo_-_Game_Boy",
  "gbc": "Nintendo_-_Game_Boy_Color",
  "gba": "Nintendo_-_Game_Boy_Advance",
  "nds": "Nintendo_-_Nintendo_DS",
  "3ds": "Nintendo_-_Nintendo_3DS",
  "virtualboy": "Nintendo_-_Virtual_Boy",
  "pokemonmini": "Nintendo_-_Pokemon_Mini",
  "psx": "Sony_-_PlayStation",
  "ps2": "Sony_-_PlayStation_2",
  "psp": "Sony_-_PlayStation_Portable",
  "megadrive": "Sega_-_Mega_Drive_-_Genesis",
  "sms": "Sega_-_Master_System_-_Mark_III",
  "gamegear": "Sega_-_Game_Gear",
  "sg1000": "Sega_-_SG-1000",
  "32x": "Sega_-_32X",
  "segacd": "Sega_-_Mega-CD_-_Sega_CD",
  "saturn": "Sega_-_Saturn",
  "dreamcast": "Sega_-_Dreamcast",
  "a2600": "Atari_-_2600",
  "a5200": "Atari_-_5200",
  "a7800": "Atari_-_7800",
  "lynx": "Atari_-_Lynx",
  "jaguar": "Atari_-_Jaguar",
  "atarist": "Atari_-_ST",
  "arcade": "FBNeo_-_Arcade_Games",
  "neogeo": "SNK_-_Neo_Geo",
  "naomi": "Sega_-_Naomi",
  "atomiswave": "Atomiswave",
  "ngp": "SNK_-_Neo_Geo_Pocket",
  "ngpc": "SNK_-_Neo_Geo_Pocket_Color",
  "pce": "NEC_-_PC_Engine_-_TurboGrafx_16",
  "pcecd": "NEC_-_PC_Engine_CD_-_TurboGrafx-CD",
  "pcfx": "NEC_-_PC-FX",
  "3do": "The_3DO_Company_-_3DO",
  "ws": "Bandai_-_WonderSwan",
  "wsc": "Bandai_-_WonderSwan_Color",
  "coleco": "Coleco_-_ColecoVision",
  "intv": "Mattel_-_Intellivision",
  "vectrex": "GCE_-_Vectrex",
  "odyssey2": "Magnavox_-_Odyssey2",
  "channelf": "Fairchild_-_Channel_F",
  "c64": "Commodore_-_64",
  "amiga": "Commodore_-_Amiga",
  "amstrad": "Amstrad_-_CPC",
  "msx": "Microsoft_-_MSX",
  "zxspectrum": "Sinclair_-_ZX_Spectrum",
  "dos": "DOS",
  "scummvm": "ScummVM"
};
 const owns=id=>/^(?:cart:[a-f0-9]{64}|rom:[a-f0-9-]{1,48})$/.test(id);
 const MB=1024*1024, key='romArtwork.online.v1';
 let enabled=read(key,false)===true, paused=false, generation=0, view=0, active=0, observer, opening;
 const live=new Set(), recent=new Map(), misses=new Map(), queue=[];
 const remember=(map,id,value,max)=>{
   map.delete(id);map.set(id,value);
   if(map.size>max)map.delete(map.keys().next().value);
 };
 // Keep user choices separate from disposable, reduced-size online images.
 async function db(store,mode,apply){
   const connection=await (opening ||= new Promise((ok,fail)=>{
     const req=indexedDB.open('zocko-rom-art-v1',1);
     req.onupgradeneeded=()=>['own','online'].forEach(name=>req.result.createObjectStore(name));
     req.onsuccess=()=>ok(req.result);
     req.onerror=()=>fail(req.error);
   }));
   return new Promise((ok,fail)=>{
     const tx=connection.transaction(store,mode),request=apply(tx.objectStore(store));
     tx.onabort=()=>fail(tx.error);tx.oncomplete=()=>ok(request?.result);
   });
 }
 const stored=(store,id)=>db(store,'readonly',s=>s.get(id)).catch(()=>null);
 const save=(store,id,val)=>db(store,'readwrite',s=>s.put(val,id));
 const remove=(store,id)=>db(store,'readwrite',s=>s.delete(id));
 const valid=s=>typeof s==='string'&&s.length<160000&&/^data:image\/jpeg;base64,\/9j\/[a-zA-Z0-9+/]+=*$/.test(s);
 function reset(){
   generation++;
   recent.clear();
   for(const c of live)c.abort();
   queue.length=0;
   observer?.disconnect();observer=null;
 }
 function pause(value){
   paused=value;
   if(paused)reset();
 }
 async function forget(id){
   if(!owns(id))return;
   reset();misses.delete(id);
   await Promise.all(['own','online'].map(s=>remove(s,id)));
 }
 // Avoid decoding SVG or HTML even if an image extension is supplied.
 async function shrink(blob){
   if(!blob?.size||blob.size>2*MB)throw Error('size');
   const h=new DataView(await blob.arrayBuffer());
   const magic=h.getUint32(0);
   let w=0,t=0;
   if(magic===0x89504e47&&h.getUint32(4)===0x0d0a1a0a&&h.getUint32(12)===0x49484452){
     w=h.getUint32(16);t=h.getUint32(20);
   }else if(magic>>>8===0xffd8ff){
     // Skip metadata, never treat a small embedded EXIF preview as the main frame.
     for(let pos=2;pos+8<h.byteLength;){
       if(h.getUint8(pos++)!==255)break;
       while(h.getUint8(pos)===255)pos++;
       const tag=h.getUint8(pos++),length=h.getUint16(pos);
       if(length<2||tag===218||tag===217)break;
       if([192,193,194].includes(tag)){t=h.getUint16(pos+3);w=h.getUint16(pos+5);break}
       pos+=length;
     }
   }else if(magic===0x52494646&&h.getUint32(8)===0x57454250){
     switch(h.getUint32(12)){
       case 0x56503858:
         if(h.getUint8(20)&2)throw Error('animation');
         w=1+(h.getUint32(23,true)>>>8);t=1+(h.getUint32(26,true)>>>8);break;
       case 0x5650384c:
         w=1+(h.getUint32(21,true)&16383);t=1+((h.getUint32(21,true)>>>14)&16383);break;
       case 0x56503820:w=h.getUint16(26,true)&16383;t=h.getUint16(28,true)&16383;break;
     }
   }
   if(!w||!t||w>4096||t>4096||w*t>8388608)throw Error('dimensions');
   const img=await createImageBitmap(blob);
   try{
     if(!img.width||!img.height||img.width>4096||img.height>4096||img.width*img.height>8388608)throw Error('dimensions');
     const c=document.createElement('canvas'),scale=Math.min(1,384/img.width,420/img.height);
     c.width=Math.max(1,Math.round(scale*img.width));c.height=Math.max(1,Math.round(scale*img.height));
     const ctx=c.getContext('2d',{alpha:false});
     ctx.fillStyle='#111928';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(img,0,0,c.width,c.height);
     const url=c.toDataURL('image/jpeg',.84);
     return valid(url)?url:c.toDataURL('image/jpeg',.62);
   }finally{img.close()}
 }
 function unpack(src){
   if(typeof src!=='string'||src.length>2800000||!/^data:image\/(?:jpeg|png|webp);base64,/.test(src))throw Error('invalid');
   const bytes=atob(src.slice(src.indexOf(',')+1)),raw=new Uint8Array(bytes.length);
   for(let i=0;i<bytes.length;i++)raw[i]=bytes.charCodeAt(i);
   return new Blob([raw],{type:src.slice(5,src.indexOf(';'))});
 }
 // Exact system and basename. Remove download noise, never guess a sequel,
 // change an explicit region or substitute a different game's artwork.
 function names(game){
   if(!Object.hasOwn(sources,game.system)||!game.name||game.name.length>=128)return [];
   const name=game.name.normalize('NFC').trim();
   if(/[\/\\\x00-\x1f\x7f]/.test(name)||/https?:|@/i.test(name))return [];
   const clean=name.replace(/(?:\s*(?:\(\d{1,2}\)|\[!\]|\[romsgames(?:\.net)?\]|\(romsgames(?:\.net)?\)))+$/i,'')
     .replace(/\((U|E|J)\)(?=\s|$)/ig,(_,r)=>'('+({U:'USA',E:'Europe',J:'Japan'})[r.toUpperCase()]+')')
     .replace(/[&*:<>?|"‘’]/g,c=>c==='‘'||c==='’'?"'":'_').trim();
   if(!clean||clean==='.'||clean==='..')return [];
   const choices=[clean];
   if(!/[()[\]]/.test(clean)&&!['arcade','neogeo','naomi','atomiswave','dos','scummvm'].includes(game.system))
     choices.push(clean+' (Europe)',clean+' (USA)');
   return choices;
 }
 async function download(game,token){
   const choices=names(game);
   if(!choices.length)return '';
   const controller=new AbortController();
   live.add(controller);
   const alarm=setTimeout(()=>controller.abort(),9000);
   try{
     for(const label of choices){
       if(!enabled||token!==generation||controller.signal.aborted)return '';
       const address='https://raw.githubusercontent.com/libretro-thumbnails/'+sources[game.system]+
         '/master/Named_Boxarts/'+encodeURIComponent(label)+'.png';
       const res=await fetch(address,{credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',signal:controller.signal});
       if(res.status===404){await res.body?.cancel();continue}
       if(!res.ok||!res.body||res.headers.get('Content-Type')?.split(';')[0]!=='image/png'||
          Number(res.headers.get('Content-Length'))>2*MB){controller.abort();return ''}
       const reader=res.body.getReader(),chunks=[];
       let size=0;
       while(true){
         const {done,value}=await reader.read();
         if(done)break;
         size+=value.length;
         if(size>2*MB){controller.abort();return ''}
         chunks.push(value);
       }
       const file=new Blob(chunks,{type:'image/png'});
       if(new DataView(await file.slice(0,4).arrayBuffer()).getUint32(0)!==0x89504e47)throw Error('format');
       const src=await shrink(file);
       if(valid(src)&&token===generation&&enabled){
         // The opt-in cache is disposable. Reserve storage for game saves.
         await db('online','readwrite',s=>{
           const count=s.count();
           count.onsuccess=()=>{if(count.result<384)s.put(src,game.id)};
         }).catch(()=>{});
         return src;
       }
     }
     remember(misses,game.id,Date.now()+86400000,1024);
     return '';
   }finally{clearTimeout(alarm);live.delete(controller)}
 }
 async function resolve(a,token){
   const manual=await stored('own',a.id);
   if(valid(manual))return manual;
   if(token!==generation)return '';
   if(a.id.startsWith('rom:')){
     try{
       const sidecar=host()==='linux'?(await api('rom-cover',{id:a.id})).image:
         a.hasRomCover&&android?.romCover?.(a.id);
       if(token!==generation)return '';
       if(sidecar)return await shrink(unpack(sidecar));
     }catch{} // Missing or unreadable local art cannot prevent launching a game.
   }
   const cached=await stored('online',a.id);
   if(valid(cached))return cached;
   if(host()==='android'||!enabled||token!==generation||!navigator.onLine||misses.get(a.id)>Date.now())return '';
   try{return await download(a,token)}
   catch{
     if(token===generation)remember(misses,a.id,Date.now()+60000,1024);
     return '';
   }
 }
 function paint(node,src){
   if(!valid(src)||!node.isConnected)return;
   const box=node.matches('.console-quick')?node.querySelector('b'):node;
   if(!box)return;
   const img=new Image();
   img.alt='';img.className='game-photo rom-art';img.decoding='async';
   img.onload=()=>{
     if(paused||!box.isConnected)return;
     box.querySelectorAll(':scope > .game-photo,:scope > .ico,:scope > .game-poster').forEach(child=>child.remove());
     box.prepend(img);
     if(node===box)node.classList.add('photo','has-rom-art');
   };
   img.src=src;
 }
 // Only visible tiles. Bound decode and network work on SD cards with many games.
 function pump(){
   while(active<2&&queue.length){
     const {node,a,token,screen}=queue.shift();
     if(!node.isConnected||token!==generation||screen!==view)continue;
     observer?.unobserve(node);
     if(recent.has(a.id)){paint(node,recent.get(a.id));continue}
     active++;
     resolve(a,token).then(src=>{
       if(generation!==token)return;
       remember(recent,a.id,src,80);
       if(screen===view)paint(node,src);
     }).catch(()=>{}).finally(()=>{active--;pump()});
   }
 }
 function scan(root){
   if(paused)return;
   observer?.disconnect();observer=null;
   const screen=++view,token=generation;
   queue.length=0;
   const cards=root.querySelectorAll('[data-item^="rom:"],[data-item^="cart:"]');
   if(!cards.length)return;
   const games=new Map(items().map(a=>[a.id,a]));
   function begin(node){
     const a=games.get(node.dataset.item);
     if(a&&owns(a.id)&&node.matches('.tile,.console-quick'))queue.push({node,a,screen,token});
   }
   if(!window.IntersectionObserver){cards.forEach(begin);pump();return}
   observer=new IntersectionObserver((rows,source)=>{
     if(screen!==view||token!==generation)return;
     for(const row of rows){
       if(row.isIntersecting)begin(row.target);
       else{
         const waiting=queue.findIndex(task=>task.node===row.target);
         if(waiting!==-1)queue.splice(waiting,1);
       }
     }
     pump();
   },{rootMargin:'64px'});
   cards.forEach(node=>observer.observe(node));
 }
 function settings(){
   const options=[],mobile=host()==='android';
   if(!mobile)options.push(enabled?['art:disable','Online-Suche ausschalten']:['art:enable','Online-Suche einschalten']);
   if(!mobile)options.push(['art:confirm','Online-Bilder löschen']);
   if(host()==='linux')options.push(read('steamArtwork.online.v1',false)===true?
     ['art:steam-off','Steam-Cover ausschalten']:['art:steam-on','Steam-Cover einschalten']);
   options.push(['dismiss','Zurück']);
   const info=mobile?'Beim Einlesen der SD-Karte findet ZOCKO auch ein gleichnamiges Bild neben dem Spiel.':
     'Die Online-Suche ist '+(enabled?'an.':'aus.')+' Wenn du sie einschaltest, fragt ZOCKO für sichtbare Spiele ohne eigenes Cover bei Libretro auf GitHub nach. GitHub erhält den aus dem Dateinamen ermittelten Titel, die Konsole und deine IP-Adresse. Das Spiel bleibt auf deinem Gerät. Bis zu 384 gefundene Cover bleiben offline verfügbar.';
   dialog('Cover für eigene Spiele',info+(host()==='linux'?' Alternativ kannst du Spiel.png neben Spiel.sfc ablegen. Bei aktivierten Steam-Covern erhält das Bildnetz von Steam die App-ID und deine IP-Adresse für weitere installierte Steam-Spiele.':'')+
     ' Über Retro → Spiele → Optionen kannst du einem Spiel ein eigenes Bild zuweisen.',options);
 }
 function finish(note){
   reset();close();render(true);show(note);
 }
 function pick(id){
   const file=document.createElement('input');
   file.type='file';file.accept='image/png,image/jpeg,image/webp';
   file.onchange=async()=>{
     if(!file.files[0])return;
     try{
       const src=await shrink(file.files[0]);
       if(!valid(src)||!items().some(a=>a.id===id))throw Error();
       await save('own',id,src);
       finish('Eigenes Cover gespeichert.');
     }catch{show('Bild nicht gespeichert. Prüfe PNG, JPG oder WebP bis 2 MB und den freien Platz.')}
   };
   file.click();
 }
 async function action(cmd){
   const [op,...parts]=cmd.split(':'),id=parts.join(':');
   try{
     if(op==='settings')return settings();
     if((op==='steam-on'||op==='steam-off')&&host()==='linux'){
       const value=op==='steam-on';
       write('steamArtwork.online.v1',value);
       if(read('steamArtwork.online.v1',null)!==value)throw Error();
       window.ZArt.steamEnabled(value);
       return finish(value?'Zusätzliche Steam-Cover aktiviert.':'Zusätzliche Steam-Cover deaktiviert.');
     }
     if(op==='confirm')return dialog('Online-Bilder löschen?','Die Suche wird ausgeschaltet. Selbst ausgewählte Bilder, Spiele und Spielstände bleiben erhalten.',[['art:settings','Abbrechen'],['art:clear','Online-Bilder löschen']]);
     if(['enable','disable','clear'].includes(op)&&host()!=='android'){
       enabled=op==='enable';
       write(key,enabled);reset();misses.clear();
       if(op==='clear')await db('online','readwrite',s=>s.clear());
       return finish(op==='clear'?'Online-Bilder gelöscht.':enabled?'Cover werden für sichtbare Spiele gesucht.':'Online-Suche ausgeschaltet.');
     }
     if(!owns(id))return;
     const a=items().find(a=>a.id===id);
     if(!a)return;
     if(op==='game')return dialog(a.name,'Ein eigenes Cover hat Vorrang. Wähle eine PNG-, JPG- oder WebP-Datei bis 2 MB. Zurücksetzen entfernt nur die manuelle Auswahl.',[
       ['art:pick:'+id,'Bild auswählen'],['art:revert:'+id,'Auswahl zurücksetzen'],['art:settings','Cover-Einstellungen'],['retro:options:'+id,'Zurück']]);
     if(op==='pick')return pick(id);
     if(op==='revert'){
       await remove('own',id);
       finish('Automatische Cover-Auswahl wiederhergestellt.');
     }
   }catch{show('Cover-Einstellung konnte nicht gespeichert werden.')}
 }
 window.addEventListener('online',()=>{
   if(enabled){reset();misses.clear();scan(document.querySelector('#stage'))}
 });
 return {action,scan,forget,reset,pause};
};
