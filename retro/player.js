/* Local cartridges live in IndexedDB. No ROM, paths or saves leave this origin. */
(() => {
 'use strict';
 let opening;
 function db(){
   return opening ||= new Promise((resolve,reject)=>{
     const req=indexedDB.open('zocko-retro-v1',1);
     req.onupgradeneeded=()=>['titles','data','states'].forEach(s=>req.result.createObjectStore(s));
     req.onsuccess=()=>resolve(req.result);
     req.onerror=()=>reject(req.error);
   });
 }
 async function transaction(stores,mode,apply){
   const database=await db();
   return new Promise((resolve,reject)=>{
     const tx=database.transaction(stores,mode);
     tx.onabort=()=>reject(tx.error);
     const result=apply(name=>tx.objectStore(name));
     tx.oncomplete=()=>resolve(result?.result);
   });
 }
 const read=(store,key)=>transaction([store],'readonly',s=>s(store).get(key));
 // Covers use a separate key space in the existing store. Never run imported
 // ROMs during a library scan. Only capture a canvas the player already saw.
 const covers=new Map();
 const ownTitle=id=>typeof id==='string'&&/^(cart:[a-f0-9]{64}|rom:[a-f0-9-]{1,48})$/.test(id);
 const cover=id=>covers.get(id);
 async function list(){
   const titles=await transaction(['titles'],'readonly',s=>s('titles').getAll());
   if(!covers.size&&window.IDBKeyRange){
     const range=IDBKeyRange.bound(['cover'],['cover',[]]);
     const saved=await transaction(['data'],'readonly',s=>s('data').getAll(range,256));
     for(const {id,png} of saved){
       if(ownTitle(id)&&typeof png==='string'&&png.length<150000&&/^iVBORw0KGgo[a-zA-Z0-9+/]+=*$/.test(png))
         covers.set(id,png);
     }
   }
   return titles;
 }
 async function setCover(id,screen,automatic=false){
   const image=document.createElement('canvas');
   image.width=Math.min(192,screen.width);
   image.height=Math.round(image.width*screen.height/screen.width);
   const ctx=image.getContext('2d',{alpha:false});
   ctx.imageSmoothingEnabled=false;
   ctx.drawImage(screen,0,0,image.width,image.height);
   if(automatic){
     // Skip loading screens. The user can still explicitly choose any frame.
     const pixels=new Uint32Array(ctx.getImageData(0,0,image.width,image.height).data.buffer);
     let different=0;
     for(const pixel of pixels)if(pixel!==pixels[0])different++;
     if(different<pixels.length/100)return;
   }
   const png=image.toDataURL('image/png').split(',')[1];
   if(!png||png.length>=150000)throw Error('Titelbild zu groß.');
   const old=covers.get(id);
   covers.set(id,png);
   try{
     await transaction(['data'],'readwrite',s=>s('data').put({id,png},['cover',id]));
   }catch(error){
     if(old)covers.set(id,old);else covers.delete(id);
     throw error;
   }
 }
 async function forgetCover(id){
   await transaction(['data'],'readwrite',s=>s('data').delete(['cover',id]));
   covers.delete(id);
 }
 const forget=id=>transaction(['titles','data','states'],'readwrite',s=>{
   for(const table of ['data','titles','states'])s(table).delete(id);
   s('states').delete([id,'previous']);
   s('data').delete(['cover',id]);covers.delete(id);
 });
 const unpack=title=>title.data?Uint8Array.from(atob(title.data),c=>c.charCodeAt(0)):read('data',title.id);
 function check(system,data){
   const invalid=()=>{throw Error('Ungültige oder nicht unterstützte Spieldatei.')};
   if(window.ZCores?.get(system)){
     if(!window.ZCores.valid(system,data))invalid();
     return;
   }
   if(!(data instanceof Uint8Array)||data.length>4*1024*1024)invalid();
   if(system==='nes'){
     if(data.length<16||data[0]!==78||data[1]!==69||data[2]!==83||data[3]!==26||
       !data[4]||data[4]>128||data[5]>64||((data[7]&12)===8&&data[9])||
       16+((data[6]&4)?512:0)+16384*data[4]+8192*data[5]>data.length)invalid();
   }else if(system==='gb'){
     if(data.length<32768||data[0x143]===0xc0||![0,1,2,3,15,16,17,18,19].includes(data[0x147])||
       data[0x148]>6||data.length!==(32768<<data[0x148])||data[0x149]>3)invalid();
     let sum=0;
     for(let i=0x134;i<=0x14c;i++)sum=(sum-data[i]-1)&255;
     if(data[0x14d]!==sum)invalid();
   }else if(system==='chip8'||system==='schip'){
     if(!window.ZChip.validate(data,system==='schip'))invalid();
   }else invalid();
 }
 async function add(file,expectedId){
   const suffix=/\.(nes|gb|gbc|gba|sms|gg|sg|ch8|sc8)$/i;
   const ext=suffix.exec(file.name)?.[1]?.toLowerCase();
   const system=({ch8:'chip8',sc8:'schip',gg:'gamegear',sg:'sg1000'})[ext]||ext;
   const chip=system==='chip8'||system==='schip';
   const limit=window.ZCores?.get(system)?.limit||(chip?3584:4194304);
   if(!ext||file.size>limit||(chip&&file.size<2))throw Error('Format oder Größe nicht unterstützt.');
   const bytes=new Uint8Array(await file.arrayBuffer());
   check(system,bytes);
   // The same bytecode can be loaded in either dialect with different semantics.
   const material=chip?Uint8Array.of(system==='schip'?83:67,...bytes):bytes;
   const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',material));
   const id='cart:'+Array.from(digest,c=>c.toString(16).padStart(2,'0')).join('');
   if(expectedId!==undefined&&id!==expectedId)throw Error('Prüfsumme stimmt nicht überein.');
   const name=file.name.replace(suffix,'').trim().slice(0,100)||'Spiel';
   await transaction(['data','titles'],'readwrite',s=>{
     s('titles').put({id,system,name},id);
     s('data').put(bytes,id);
   });
   return id;
 }
 const keys=['a','b','select','start','up','down','left','right'];
 // Output only samples produced by an emulated cartridge. Keep a short queue,
 // flush pre-pause samples, and resynchronise after a stall without piling up lag.
 function audioQueue(rate){
   let ctx,enabled=false,pos=0,next=0,buffer,resyncs=0;
   const pending=new Set();
   function flush(){
     for(const source of pending)source.stop();
     pending.clear();next=0;pos=0;
   }
   function sample(value){
     if(!enabled||ctx.state!=='running')return;
     if(!pos)buffer=ctx.createBuffer(1,1024,rate);
     buffer.getChannelData(0)[pos++]=Number.isFinite(value)?Math.min(1,Math.max(-1,value)):0;
     if(pos<buffer.length)return;
     pos=0;
     const now=ctx.currentTime;
     if(next>now+.10){resyncs++;flush()}
     if(next<=now){
       if(next)resyncs++;
       next=now+.026;
     }
     const source=ctx.createBufferSource();
     source.buffer=buffer;source.connect(ctx.destination);
     pending.add(source);source.onended=()=>pending.delete(source);
     source.start(next);next+=buffer.duration;
   }
   function unlock(){
     if(enabled&&ctx?.state==='suspended')ctx.resume().catch(()=>{});
   }
   function listen(on){
     for(const name of ['keydown','pointerup','click'])
       document[on?'addEventListener':'removeEventListener'](name,unlock,true);
   }
   async function sound(on){
     if(on){
       if(!ctx)ctx=new AudioContext({latencyHint:'interactive'});
       enabled=true;listen(true);
       // A blocked autoplay request can remain pending indefinitely. Keep
       // mute, pause and exit usable while waiting for the first gesture.
       const request=ctx.resume();
       if(ctx.state==='suspended')request.catch(()=>{});
       else await request;
     }else{
       enabled=false;listen(false);flush();
       if(ctx)await ctx.suspend();
     }
   }
   return {sample,sound,resyncs:()=>resyncs,destroy(){
     enabled=false;listen(false);flush();ctx?.close().catch(()=>{});
   }};
 }

 // Only restore fields selected from the current engine, never keys supplied
 // by a file. Fixed-size arrays, type checks and bounds also apply to local saves.
 function requireState(ok){if(!ok)throw Error('Ungültiger Spielstand.')}
 function checkShape(sample,value){
   if(typeof sample==='number')return requireState(Number.isFinite(value)&&Math.abs(value)<2**48);
   if(typeof sample==='boolean')return requireState(typeof value==='boolean');
   if(sample===null||typeof sample!=='object')return requireState(sample===value);
   requireState(value&&typeof value==='object'&&Array.isArray(value)===Array.isArray(sample));
   if(Array.isArray(sample)){
     requireState(sample.length===value.length);
     for(let i=0;i<sample.length;i++)checkShape(sample[i],value[i]);
   }else{
     const fields=Object.keys(sample);
     requireState(fields.length===Object.keys(value).length);
     for(const key of fields){
       requireState(Object.prototype.hasOwnProperty.call(value,key));
       checkShape(sample[key],value[key]);
     }
   }
 }
 function encodeBytes(bytes){
   let out='';
   for(let i=0;i<bytes.length;i+=8192)out+=String.fromCharCode(...bytes.subarray(i,i+8192));
   return btoa(out);
 }
 function gbEngine(data,canvas,preview=false){
   const audio=audioQueue(44100);
   const em=zGameBoy(preview?null:audio.sample);
   em.loadGame(data.buffer);
   const {cpu,gpu,memory,cartridge,input,apu}=em;
   cpu.initialize();memory.reset();memory.writeByte(0xff40,131);
   const ctx=canvas.getContext('2d',{alpha:false});
   let cycles=0;
   // Snapshot registers, writable RAM, LCD and sound phase, including mapper
   // bank selection. Keep the cartridge ROM and object prototypes out of it.
   const arrays=[new Uint8Array(cpu.registers.registersBuffer),memory.memoryBytes,
     gpu.screen.data,cartridge.ramBytes||new Uint8Array()];
   const parts=[cpu,gpu,input,cartridge,apu,apu?.sound1,apu?.sound2,apu?.sound3,
     apu?.sound4,apu?.sound1.enveloper,apu?.sound2.enveloper,apu?.sound4.enveloper].filter(Boolean);
   const fields=parts.map(obj=>Object.keys(obj).filter(k=>
     (typeof obj[k]==='boolean'||typeof obj[k]==='number')&&
     !['cycleMultiplier','_isAudioEnabled','cyclesPerSample','FrameSequencerInterval'].includes(k)));
   const values=()=>parts.map((obj,i)=>fields[i].map(k=>obj[k]));
   function save(){return {version:1,cycles,arrays:arrays.map(encodeBytes),parts:values()}}
   function load(v){
     requireState(v?.version===1&&Number.isInteger(v.cycles)&&v.cycles>=0&&v.cycles<128&&
       Array.isArray(v.arrays)&&v.arrays.length===arrays.length);
     checkShape(values(),v.parts);
     const decoded=v.arrays.map((text,i)=>{
       requireState(typeof text==='string'&&text.length===Math.ceil(arrays[i].length/3)*4);
       const bytes=Uint8Array.from(atob(text),ch=>ch.charCodeAt(0));
       requireState(bytes.length===arrays[i].length);
       return bytes;
     });
     cycles=v.cycles;
     parts.forEach((obj,i)=>fields[i].forEach((k,j)=>{obj[k]=v.parts[i][j]}));
     arrays.forEach((bytes,i)=>bytes.set(decoded[i]));
     ctx.putImageData(gpu.screen,0,0);
   }
   return {
     save,load,sound:audio.sound,destroy:audio.destroy,resyncs:audio.resyncs,
     input(key,down){input['isPressing'+key[0].toUpperCase()+key.slice(1)]=down},
     frame(present=true){
       // CPU opcodes count machine cycles, the LCD and APU count clock ticks.
       // Some branches return zero cycles. Cap instructions, not isolated zeros.
       let budget=80000;
       while(cycles<70224){
         const clocks=cpu.tick()*cpu.cycleMultiplier;
         if(!Number.isFinite(clocks)||clocks<0||--budget<0)throw Error('Fehler im Modul.');
         gpu.tick(clocks);apu?.tick(clocks);cycles+=clocks;
       }
       cycles-=70224;
       if(present)ctx.putImageData(gpu.screen,0,0);
     }
   };
 }
 function nesEngine(data,canvas){
   const ctx=canvas.getContext('2d',{alpha:false}), img=ctx.createImageData(256,240);
   const pixels=new Uint32Array(img.data.buffer),audio=audioQueue(48000);
   let draw=true,fade=0;
   const nes=new jsnes.NES({
     onFrame(src){
       if(!draw)return;
       for(let i=0;i<pixels.length;i++)pixels[i]=src[i]|0xff000000;
       ctx.putImageData(img,0,0);
     },
     sampleRate:48000,
     onAudioSample(l,r){
       // Fade the initial DC transient of the NES audio unit in over 20 ms.
       if(fade<960)fade++;
       audio.sample((l+r)*.3*fade/960);
     }
   });
   nes.loadROM(data);
   return {
     input(k,d){nes[d?'buttonDown':'buttonUp'](1,keys.indexOf(k))},
     frame(present=true){draw=present;nes.frame()},
     sound:audio.sound,destroy:audio.destroy,resyncs:audio.resyncs,
     save(){return nes.toJSON()},
     load(v){
       const old=nes.toJSON();
       checkShape(old,v);
       const {ppu,cpu,papu}=v;
       const inRange=(x,max)=>Number.isInteger(x)&&x>=0&&x<=max;
       requireState(v.version===old.version&&inRange(ppu.line,261)&&inRange(ppu.dot,340)&&
         inRange(cpu.cycles,2**47)&&inRange(cpu.cycles-papu.lastCycle,100000)&&
         papu.sampleRate===48000&&papu.sampleTimerMax===old.papu.sampleTimerMax&&
         inRange(papu.frameCycleCounter,100000)&&inRange(papu.pendingAudioCycles,100000)&&
         inRange(papu.frameStep,6)&&inRange(papu.sampleTimer,papu.sampleTimerMax)&&
         inRange(papu.noise.progTimerMax,8192)&&papu.noise.progTimerMax>0&&
         [papu.square1,papu.square2,papu.triangle].every(c=>inRange(c.progTimerMax,65535))&&
         cpu.mem.every(b=>inRange(b,255))&&ppu.vramMem.every(b=>inRange(b,255)));
       try{nes.fromJSON(v)}catch(e){nes.fromJSON(old);throw e}
     }
   };
 }
 function original(item,canvas){
   const id=item.port;
   if(id==='chip8')return window.ZChip.create(canvas,item);
   if(id==='bogenbucht')return window.ZBogenbucht.create(canvas);
   if(id==='wolkensaat')return window.ZSprung.create(canvas);
   if(id==='kurvenwind')return window.ZKurvenwind.create(canvas);
   throw Error('Unbekanntes Spiel');
 }
 function preview(item){
   const gb=item.system==='gb',canvas=document.createElement('canvas');
   canvas.width=item.port?384:gb?160:256;canvas.height=gb?144:240;
   const engine=item.port?original(item,canvas):(gb?gbEngine:nesEngine)(unpack(item),canvas,true);
   const frames=item.port==='chip8'?75:18;
   for(let i=0;i<frames;i++)engine.frame(i===frames-1);
   engine.destroy?.();
   return canvas;
 }
 // Keep the 0.7.0 IndexedDB key intact. The preceding save is rotated in
 // the same transaction, so an abort cannot replace either known-good slot.
 function saveWithBackup(id,state){
   return transaction(['states'],'readwrite',s=>{
     const store=s('states'),before=store.get(id);
     before.onsuccess=()=>{
       if(before.result)store.put(before.result,[id,'previous']);
       store.put(state,id);
     };
   });
 }
 const limit=2*1024*1024;
 const digest=async bytes=>encodeBytes(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)));
 const hashState=state=>digest(new TextEncoder().encode(JSON.stringify(state)));
 async function exportFile(bytes,system,state){
   const file={format:'ZOCKO',version:1,system,rom:await digest(bytes),state};
   const text=JSON.stringify({...file,checksum:await hashState(file)});
   requireState(text.length<=limit);
   if(window.Pad){
     if(!window.Pad.saveCheckpoint?.(text))throw Error('Export nicht verfügbar.');
   }else{
     const link=document.createElement('a');
     link.download='ZOCKO-'+system+'-'+new Date().toISOString().replace(/[:.]/g,'-')+'.zsave';
     link.href=URL.createObjectURL(new Blob([text],{type:'application/octet-stream'}));
     link.click();
     setTimeout(()=>URL.revokeObjectURL(link.href),30000);
   }
 }
 async function importFile(file,bytes,system){
   requireState(file&&file.size>0&&file.size<=limit&&/\.zsave$/i.test(file.name));
   const {format,version,system:type,rom,state,checksum}=JSON.parse(await file.text());
   requireState(format==='ZOCKO'&&version===1&&type===system&&rom===await digest(bytes));
   requireState(checksum===await hashState({format,version,system,rom,state}));
   return state;
 }
 // Measure submitted frames, not monitor Hz or simulated frames. Exclude
 // pause time; include visible stutters, even on a slow device.
 function meter(){
   let began,previous,gaps=[],stats;
   function sample(now){
     if(previous===undefined){began=previous=now;return}
     gaps.push(now-previous);previous=now;
     const duration=now-began;
     if(duration<1000)return;
     const ms=duration/gaps.length;
     gaps.sort((a,b)=>a-b);
     stats={fps:1000/ms,ms,p95:gaps[Math.ceil(gaps.length*.95)-1]};
     gaps=[];began=now;
     return stats;
   }
   return {sample,reset(){gaps=[];previous=undefined},get latest(){return stats}};
 }
 let active=null;
 function start(item,bytes,exit){
   if(active)return;
   if(!item.port)check(item.system,bytes);
   const ownChip=!item.port&&(item.system==='chip8'||item.system==='schip');
   if(ownChip)item={...item,port:'chip8',bytes,ticks:item.system==='schip'?30:12,
     ink:'#dfff54',paper:'#101728',description:'Links 7, rechts 9, hoch 5, runter 8, A 6 und B 4. Mit Select öffnest du die 16 Tasten. Tippe eine Zahl an oder wähle sie mit dem Steuerkreuz und drücke A. B schließt die Tastatur. Ohne Ton.'};
   const own=ownTitle(item.id);
   const gb=item.system==='gb',core=!item.port&&window.ZCores?.get(item.system);
   const gba=item.system==='gba'&&core,sega=core?.core==='sms';
   const activeKeys=gba?keys.concat(['lt','rt']):keys;
   const root=document.createElement('section');
   root.id='console';
   root.innerHTML=`
    <div class="deck-top"><button data-fn="quit">‹ Menü</button><strong></strong>
      <button data-fn="pause">Pause</button></div>
    <div class="joy"><div class="arrows">
      <button data-key="up">▲</button><button data-key="left">◀</button><button data-key="right">▶</button><button data-key="down">▼</button>
    </div></div>
    <canvas width="${core?.width||(item.port?384:gb?160:256)}" height="${core?.height||(gb?144:240)}"></canvas>
    <div class="joy"><div class="letters"><button data-key="b">B</button><button data-key="a">A</button></div></div>
    <div class="deck-bottom">
      ${gba?'<button data-key="lt">L</button>':''}
      <button data-key="select">Select</button><button data-key="start">Start</button>
      ${item.port?'': '<button data-fn="sound">Ton aus</button>'}
      ${gba?'<button data-key="rt">R</button>':''}</div>
    <div class="pausepanel" hidden><div class="dialog" style="width:min(88vw,850px)"><h2>Pause</h2><p></p>
      <div data-summary style="color:var(--acid);font-variant-numeric:tabular-nums"></div>
      <div class="actions">
      <button class="main" data-fn="resume">Weiter</button>
      ${item.port?'':`<button class="plain" data-fn="save">Speichern</button>
      <button class="plain" data-fn="load">Laden</button>
      <button class="plain" data-fn="previous">Vorheriger</button>
      <button class="plain" data-fn="export">Exportieren</button>
      <button class="plain" data-fn="import">Datei laden</button>
      <input type="file" accept=".zsave" hidden>
      <button class="plain" data-fn="audio" aria-pressed="false">Ton aus</button>`}
      ${own?'<button class="plain" data-fn="cover">Titelbild setzen</button>':''}
      <button class="plain" data-fn="metrics"></button>
      <button class="plain" data-fn="quit">Zum Menü</button></div><small role="status"></small></div></div>`;
   const find=selector=>root.querySelector(selector);
   const panel=find('.pausepanel'), title=find('strong'), screen=find('canvas');
   const settings=window.ZockoQuality?.settings?.()||{};
   let eco=settings.mode==='eco',checkAt=0;
   const frames=meter();
   let metrics=!!settings.metrics;
   function refreshTitle(stat){
     title.textContent=metrics?(stat?Math.round(stat.fps)+' FPS · '+stat.ms.toFixed(1)+' ms':'FPS · …'):item.name;
     title.style.fontSize=metrics?'clamp(11px,1.3vw,20px)':'';
     title.style.color=metrics?'var(--acid)':'';
     const toggle=find('[data-fn=metrics]');
     toggle.textContent=metrics?'FPS an':'FPS aus';toggle.setAttribute('aria-pressed',String(metrics));
   }
   refreshTitle();
   if(gba)root.classList.add('gba-game');
   if(sega){
     find('[data-key="select"]').hidden=true;
     find('[data-key="a"]').textContent='1';
     find('[data-key="b"]').textContent='2';
     if(item.system!=='gamegear')find('[data-key="start"]').textContent='Pause (Spiel)';
   }
   if(item.port){
     root.classList.add('wide-game');
     find('[data-key="select"]').hidden=!ownChip&&item.key!=='octorancher';
     find('[data-key="start"]').textContent=item.port==='wolkensaat'?'Zum Leuchtstein':'Neustart';
   }
   find('p').textContent=(item.port==='chip8'&&item.system==='chip8'&&!ownChip?item.authors.join(', ')+' · CC0. ':'')+(item.description||
      (sega?'Steuerkreuz, A für 1, B für 2 und Start für Start oder Spielpause.':
       'Steuerkreuz, A und B, Start und Select.'+(gba?' L und R über Trigger oder Q und E.':'')))+
      (item.port?'':' Nur eigene .zsave-Dateien laden. Erst „Speichern“ ersetzt den lokalen Stand.')+
      (eco?' Sparmodus mit halber Bildrate.':'')+' Weiter mit Esc oder L.';
   const engine=core?window.ZCores.create(item.system,bytes,screen,audioQueue(48000),encodeBytes):
     item.port?original(item,screen):gb?gbEngine(bytes,screen):nesEngine(bytes,screen);
   let running=true,paused=false,sound=false,last=null,request,slot=0,busy=false,switching=false;
   const controls=Array.from(panel.querySelectorAll('button'));
   const select=i=>{
     slot=(i+controls.length)%controls.length;
     controls.forEach((b,j)=>b.classList.toggle('chosen',slot===j));
     controls[slot].scrollIntoView({block:'nearest'});
   };
   const presses=new Map(),latch=new Map();
   // A complete hexadecimal pad, also navigable with a physical controller.
   const padKeys=Array.from('123c456d789ea0bf',c=>'hex'+c);
   let keypad=false,cursor=0;
   const pad=document.createElement('div'),letters=find('.letters');
   if(ownChip){
     pad.className='hex-pad';pad.hidden=true;
     for(const key of padKeys){
       const button=document.createElement('button');
       button.dataset.key=key;button.textContent=key.slice(-1).toUpperCase();
       pad.appendChild(button);
     }
     letters.after(pad);
     find('[data-key="select"]').textContent='0–F';
   }
   const locate=()=>{
     Array.from(pad.children).forEach((el,i)=>el.classList.toggle('hex-focus',i===cursor));
   };
   function togglePad(){
     for(const k of new Set([...presses.values(),...latch.keys()])){
       engine.input(k,false);find('[data-key="'+k+'"]').classList.remove('lit');
     }
     presses.clear();latch.clear();
     keypad=!keypad;pad.hidden=!keypad;letters.hidden=keypad;
     find('[data-key="select"]').textContent=keypad?'A / B':'0–F';locate();
   }
   function input(k,down,source='pad'){
     if(!running||(!activeKeys.includes(k)&&!(ownChip&&padKeys.includes(k))))return;
     const key=source+'_'+k;
     if(ownChip&&down&&!paused){
       if(k==='select'||keypad&&k==='b')return togglePad();
       if(keypad&&['left','right','up','down'].includes(k)){
         const delta={left:-1,right:1,up:-4,down:4}[k];
         cursor=(cursor+delta+16)%16;locate();return;
       }
       if(keypad&&k==='a')k=presses.get(key)||padKeys[cursor];
     }
     if(!down)k=presses.get(key)||k;
     if(down&&!paused)presses.set(key,k);else presses.delete(key);
     const held=[...presses.values()].includes(k);
     if(held){engine.input(k,true);latch.set(k,2)}
     else if(paused||!latch.has(k))engine.input(k,false);
     find('[data-key="'+k+'"]').classList.toggle('lit',held);
   }
   function fail(){stop('Das Modul konnte nicht weiterlaufen. Prüfe die Spieldatei und das ausgewählte System.')}
   function stop(error){
     if(!running)return;
     running=false;cancelAnimationFrame(request);
     document.removeEventListener('visibilitychange',hidden);
     window.removeEventListener('blur',blur);
     if(own&&!error&&!cover(item.id)&&count>=120)setCover(item.id,screen,true).catch(()=>{});
     engine.destroy?.();active=null;root.remove();exit(error);
   }
   function soundLabels(){
     for(const b of root.querySelectorAll('[data-fn=sound],[data-fn=audio]')){
       b.textContent=sound?'Ton an':'Ton aus';
       b.setAttribute('aria-pressed',String(sound));
     }
   }
   const soundPref='zocko.cartridge.audio.v1';
   async function toggleSound(remember=true){
     if(!engine.sound||switching)return;
     switching=true;
     const enable=!sound;
     try{
       await engine.sound(enable);
       if(!running)return;
       if(enable&&paused)await engine.sound(false);
       sound=enable;
       if(remember)try{localStorage.setItem(soundPref,sound?'on':'off')}catch{}
     }catch{
       sound=false;notice('Audio ist auf diesem Gerät nicht verfügbar.');
     }finally{switching=false;soundLabels()}
   }
   function notice(message){
     const label=find('small');label.textContent=message;
     if(paused)label.scrollIntoView({block:'nearest'});
   }
   function pause(value){
     if(!running||paused===value)return;
     paused=value;panel.hidden=!value;last=null;frames.reset();
     if(paused){
       cancelAnimationFrame(request);
       latch.clear();presses.clear();
       for(const k of (ownChip?activeKeys.concat(padKeys):activeKeys))input(k,false);
       find('small').textContent='';
       const stat=frames.latest;
       find('[data-summary]').textContent=stat?
         stat.fps.toFixed(1)+' FPS · Ø '+stat.ms.toFixed(1)+' ms · P95 '+stat.p95.toFixed(1)+' ms'+
         (sound?' · Audio-Neustarts '+engine.resyncs():''):'';
       select(0);
     }else request=requestAnimationFrame(tick);
     if(sound)engine.sound(!paused).catch(()=>{sound=false;soundLabels()});
   }
   const hidden=()=>{if(document.hidden)pause(true)};
   const blur=()=>pause(true);
   document.addEventListener('visibilitychange',hidden);
   window.addEventListener('blur',blur);
   const id=item.saveId||item.id;
   const picker=find('input[type=file]');
   picker?.addEventListener('change',async()=>{
     const file=picker.files[0];picker.value='';
     if(!running||!paused||!file||busy)return;
     busy=true;
     try{
       const state=await importFile(file,bytes,item.system);
       if(running&&paused)restore(state);
     }catch{notice('Datei beschädigt oder für ein anderes Spiel. Lokale Spielstände bleiben erhalten.')}
     finally{busy=false}
   });
   function restore(state){
     engine.load(state);
     for(const key of activeKeys)engine.input(key,false);
     pause(false);
   }
   async function action(fn){
     if(!running)return;
     if(fn==='quit')return stop();
     if(fn==='pause'||fn==='resume')return pause(fn==='pause');
     if(fn==='sound'||fn==='audio')return toggleSound();
     if(fn==='metrics'){
       metrics=!metrics;refreshTitle(frames.latest);
       return;
     }
     if(!paused||busy)return;
     if(fn==='cover'&&own){
       busy=true;
       try{
         await setCover(item.id,screen);
         notice('Diese Spielszene ist jetzt dein Titelbild auf diesem Gerät.');
       }catch{notice('Titelbild konnte nicht gespeichert werden.')}
       finally{busy=false}
       return;
     }
     if(!engine.save)return;
     if(fn==='import')return picker.click();
     busy=true;
     try{
       if(fn==='save'){
         await saveWithBackup(id,engine.save());
         notice('Spielstand gespeichert. Der letzte Stand bleibt unter „Vorheriger“ erhalten.');
       }else if(fn==='load'||fn==='previous'){
         const state=await read('states',fn==='previous'?[id,'previous']:id);
         if(!state)return notice(fn==='load'?'Noch kein Spielstand vorhanden.':'Noch kein vorheriger Spielstand.');
         if(running&&paused)restore(state);
       }else if(fn==='export'){
         await exportFile(bytes,item.system,engine.save());
         notice('Export des aktuellen Spielstands angefordert.');
       }
     }catch{notice('Spielstand nicht verfügbar.')}
     finally{busy=false}
   }
   // Capture each finger separately so the thumb can slide, including
   // diagonals, without interrupting A/B presses on the other side.
   const arrows=find('.arrows'),touches=new Map();
   function slide(e){
     const prior=touches.get(e.pointerId);
     if(!prior)return;
     const r=arrows.getBoundingClientRect();
     const dx=(e.clientX-r.left)/r.width-.5,dy=(e.clientY-r.top)/r.height-.5;
     const next=[];
     if(Math.abs(dx)>.13)next.push(dx<0?'left':'right');
     if(Math.abs(dy)>.13)next.push(dy<0?'up':'down');
     for(const k of prior)if(!next.includes(k))input(k,false,e.pointerId);
     for(const k of next)if(!prior.includes(k))input(k,true,e.pointerId);
     touches.set(e.pointerId,next);
   }
   arrows.addEventListener('pointerdown',e=>{
     arrows.setPointerCapture(e.pointerId);
     touches.set(e.pointerId,[]);slide(e);
   });
   arrows.addEventListener('pointermove',slide);
   root.addEventListener('pointerdown',e=>{
     const b=e.target.closest('button[data-key]');if(!b||arrows.contains(b))return;
     b.setPointerCapture(e.pointerId);input(b.dataset.key,true,e.pointerId);
   });
   root.addEventListener('lostpointercapture',e=>{
     for(const k of touches.get(e.pointerId)||[])input(k,false,e.pointerId);
     touches.delete(e.pointerId);
     if(e.target.dataset.key)input(e.target.dataset.key,false,e.pointerId);
   });
   root.addEventListener('click',e=>{
     const fn=e.target.closest('button')?.dataset.fn;
     if(fn)action(fn);
   });
   const period=1000/(item.port||sega?60:gb||core?4194304/70224:60.1);
   let count=0;
   function tick(now){
     if(!running||paused)return;
     if(now>=checkAt){
       eco=(window.ZockoQuality?.settings?.()?.mode||settings.mode)==='eco';
       checkAt=now+5000;
     }
     if(last===null)last=now-period;
     const due=Math.floor((now-last+.1)/period);
     // No more than 3 catch-up steps after a stall. Retain the fractional
     // phase on 60/90/120 Hz screens. Only the final step needs painting.
     const steps=Math.min(3,due);
     if(due>steps)last+=(due-steps)*period;
     try{
       for(let i=0;i<steps;i++){
         const present=i===steps-1&&(!eco||steps>1||count%2===0);
         engine.frame(present);last+=period;count++;
         if(present){
           const stat=frames.sample(now);
           if(stat)window.ZockoQuality?.record?.(stat.fps,stat.p95);
           if(stat&&metrics)refreshTitle(stat);
         }
         for(const [k,n] of latch){
           if(n>1)latch.set(k,n-1);
           else{latch.delete(k);if(![...presses.values()].includes(k))engine.input(k,false)}
         }
       }
     }catch{return fail()}
     request=requestAnimationFrame(tick);
   }
   active={
     key(k,down){
       if(!down)return input(k,false);
       if(k==='l'||k==='menu')return pause(!paused);
       if(!paused)return input(k,true);
       if(k==='b')pause(false);
       if(k==='a')action(controls[slot].dataset.fn);
       if(['up','left'].includes(k))select(slot-1);
       if(['down','right'].includes(k))select(slot+1);
     }
   };
   document.body.append(root);
   if(engine.sound){
     let silent=false;
     try{silent=localStorage.getItem(soundPref)==='off'}catch{}
     if(!silent)toggleSound(false);
   }
   request=requestAnimationFrame(tick);
 }
 window.Retro={preview,cover,forgetCover,list,add,forget,unpack,start,get active(){return active}};
})();
