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
 const list=()=>transaction(['titles'],'readonly',s=>s('titles').getAll());
 const forget=id=>transaction(['titles','data','states'],'readwrite',s=>{
   for(const table of ['data','titles','states'])s(table).delete(id);
 });
 const unpack=title=>title.data?Uint8Array.from(atob(title.data),c=>c.charCodeAt(0)):read('data',title.id);
 function check(system,data){
   const invalid=()=>{throw Error('Ungültige oder nicht unterstützte Spieldatei.')};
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
 async function add(file){
   const ext=/\.(nes|gb|ch8|sc8)$/i.exec(file.name)?.[1]?.toLowerCase();
   const system=ext==='ch8'?'chip8':ext==='sc8'?'schip':ext;
   const chip=system==='chip8'||system==='schip';
   if(!ext||file.size>(chip?3584:4194304)||(chip&&file.size<2))throw Error('Format oder Größe nicht unterstützt.');
   const bytes=new Uint8Array(await file.arrayBuffer());
   check(system,bytes);
   // The same bytecode can be loaded in either dialect with different semantics.
   const material=chip?Uint8Array.of(system==='schip'?83:67,...bytes):bytes;
   const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',material));
   const id='cart:'+Array.from(digest,c=>c.toString(16).padStart(2,'0')).join('');
   const name=file.name.replace(/\.(nes|gb|ch8|sc8)$/i,'').trim().slice(0,100)||'Spiel';
   await transaction(['data','titles'],'readwrite',s=>{
     s('titles').put({id,system,name},id);
     s('data').put(bytes,id);
   });
   return id;
 }
 const keys=['a','b','select','start','up','down','left','right'];
 function gbEngine(data,canvas){
   const em=zGameBoy();
   em.loadGame(data.buffer);
   em.cpu.initialize();em.memory.reset();em.memory.writeByte(0xff40,131);
   const ctx=canvas.getContext('2d',{alpha:false});
   let cycles=0;
   return {
     input(key,down){em.input['isPressing'+key[0].toUpperCase()+key.slice(1)]=down},
     frame(){
       // The core can report zero cycles on a taken branch. Limit instructions
       // per frame instead of rejecting an isolated zero-cycle step.
       let budget=80000;
       while(cycles<70224){
         const n=em.cpu.tick();
         if(!Number.isFinite(n)||n<0||--budget<0)throw Error('Fehler im Modul.');
         em.gpu.tick(n);cycles+=n;
       }
       cycles-=70224;
       ctx.putImageData(em.gpu.screen,0,0);
     }
   };
 }
 function nesEngine(data,canvas){
   const ctx=canvas.getContext('2d',{alpha:false}), img=ctx.createImageData(256,240);
   const pixels=new Uint32Array(img.data.buffer);
   let audio, pos=0, next=0, buffer;
   const nes=new jsnes.NES({
     onFrame(src){
       for(let i=0;i<pixels.length;i++)pixels[i]=src[i]|0xff000000;
       ctx.putImageData(img,0,0);
     },
     sampleRate:48000,
     onAudioSample(l,r){
       if(!audio||audio.state!=='running')return;
       if(!pos)buffer=audio.createBuffer(1,1024,48000);
       buffer.getChannelData(0)[pos++]=(l+r)*.3;
       if(pos===1024){
         pos=0;
         if(next>audio.currentTime+.12)return;
         const node=audio.createBufferSource();
         node.buffer=buffer;node.connect(audio.destination);
         next=Math.max(next,audio.currentTime+.018);
         node.start(next);next+=buffer.duration;
       }
     }
   });
   nes.loadROM(data);
   return {
     input(k,d){nes[d?'buttonDown':'buttonUp'](1,keys.indexOf(k))},
     frame(){nes.frame()},
     async sound(enabled){
       if(enabled){
         if(!audio)audio=new AudioContext();
         await audio.resume();
       }else if(audio)await audio.suspend();
     },
     destroy(){audio?.close().catch(()=>{})},
     save(){return nes.toJSON()},load(v){nes.fromJSON(v)}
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
   const engine=item.port?original(item,canvas):(gb?gbEngine:nesEngine)(unpack(item),canvas);
   for(let i=0;i<(item.port==='chip8'?75:18);i++)engine.frame();
   if(item.port)engine.destroy?.();
   return canvas;
 }
 let active=null;
 function start(item,bytes,exit){
   if(active)return;
   if(!item.port)check(item.system,bytes);
   const ownChip=!item.port&&(item.system==='chip8'||item.system==='schip');
   if(ownChip)item={...item,port:'chip8',bytes,ticks:item.system==='schip'?30:12,
     ink:'#dfff54',paper:'#101728',description:'Links 7, rechts 9, hoch 5, runter 8, A 6 und B 4. Mit Select öffnest du die 16 Tasten. Tippe eine Zahl an oder wähle sie mit dem Steuerkreuz und drücke A. B schließt die Tastatur. Ohne Ton.'};
   const gb=item.system==='gb';
   const root=document.createElement('section');
   root.id='console';
   root.innerHTML=`
    <div class="deck-top"><button data-fn="quit">‹ Menü</button><strong></strong>
      <button data-fn="pause">Pause</button></div>
    <div class="joy"><div class="arrows">
      <button data-key="up">▲</button><button data-key="left">◀</button><button data-key="right">▶</button><button data-key="down">▼</button>
    </div></div>
    <canvas width="${item.port?384:gb?160:256}" height="${gb?144:240}"></canvas>
    <div class="joy"><div class="letters"><button data-key="b">B</button><button data-key="a">A</button></div></div>
    <div class="deck-bottom"><button data-key="select">Select</button><button data-key="start">Start</button>
      ${gb||item.port?'': '<button data-fn="sound">Ton aus</button>'}</div>
    <div class="pausepanel" hidden><div class="dialog"><h2>Pause</h2><p></p><div class="actions">
      <button class="main" data-fn="resume">Weiter</button>
      ${gb||item.port?'':'<button class="plain" data-fn="save">Speichern</button><button class="plain" data-fn="load">Laden</button>'}
      <button class="plain" data-fn="quit">Zum Menü</button></div><small role="status"></small></div></div>`;
   const find=selector=>root.querySelector(selector);
   const panel=find('.pausepanel'), title=find('strong'), screen=find('canvas');
   title.textContent=item.name;
   if(item.port){
     root.classList.add('wide-game');
     find('[data-key="select"]').hidden=!ownChip&&item.key!=='octorancher';
     find('[data-key="start"]').textContent=item.port==='wolkensaat'?'Zum Leuchtstein':'Neustart';
   }
   find('p').textContent=(item.port==='chip8'&&item.system==='chip8'&&!ownChip?item.authors.join(', ')+' · CC0. ':'')+(item.description||'Steuerkreuz, A und B, Start und Select.')+
      (item.port?'':gb?' Game-Boy-Testmodus ohne Ton und Spielstände.':' Ein lokaler Speicherplatz pro Spiel.')+' Mit Esc oder L öffnest du die Pause.';
   const engine=item.port?original(item,screen):gb?gbEngine(bytes,screen):nesEngine(bytes,screen);
   let running=true,paused=false,sound=false,last=0,request,slot=0;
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
     if(!running||(!keys.includes(k)&&!(ownChip&&padKeys.includes(k))))return;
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
   function fail(){stop('Das Modul konnte nicht weiterlaufen. Versuche einen externen Emulator.')}
   function stop(error){
     if(!running)return;
     running=false;cancelAnimationFrame(request);
     document.removeEventListener('visibilitychange',hidden);
     window.removeEventListener('blur',blur);
     engine.destroy?.();active=null;root.remove();exit(error);
   }
   function pause(value){
     paused=value;panel.hidden=!value;last=0;
     if(paused){
       latch.clear();presses.clear();for(const k of (ownChip?keys.concat(padKeys):keys))input(k,false);
       find('small').textContent='';select(0);
     }
     if(sound)engine.sound(!paused).catch(()=>{});
   }
   const hidden=()=>{if(document.hidden)pause(true)};
   const blur=()=>pause(true);
   document.addEventListener('visibilitychange',hidden);
   window.addEventListener('blur',blur);
   async function action(fn){
     if(fn==='quit')return stop();
     if(fn==='pause'||fn==='resume')return pause(fn==='pause');
     if(fn==='sound'){
       try{
         await engine.sound(!sound);sound=!sound;
         find('[data-fn="sound"]').textContent=sound?'Ton an':'Ton aus';
       }catch{find('[data-fn="sound"]').textContent='Kein Ton'}
       return;
     }
     try{
       if(fn==='save'){
         const state=engine.save();
         await transaction(['states'],'readwrite',s=>s('states').put(state,item.saveId||item.id));
         find('small').textContent='Spielstand gespeichert.';
       }else if(fn==='load'){
         const state=await read('states',item.saveId||item.id);
         if(!state){find('small').textContent='Noch kein Spielstand vorhanden.';return}
         if(running&&paused){engine.load(state);pause(false)}
       }
     }catch{find('small').textContent='Spielstand nicht verfügbar.'}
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
   function tick(now){
     if(!running)return;
     if(!paused){
       const period=1000/(item.port?60:gb?59.73:60.1);
       if(!last||now-last>100)last=now-period;
       try{
         for(let skip=0;skip<3&&now-last>=period-.1;skip++){
           engine.frame();last+=period;
           for(const [k,count] of latch){
             if(count>1)latch.set(k,count-1);
             else{latch.delete(k);if(![...presses.values()].includes(k))engine.input(k,false)}
           }
         }
       }catch{return fail()}
     }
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
   document.body.append(root);request=requestAnimationFrame(tick);
 }
 window.Retro={preview,list,add,forget,unpack,start,get active(){return active}};
})();
