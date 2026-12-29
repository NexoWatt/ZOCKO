// Only the host opens a software-rendering core. The kiosk receives local
// pixels and PCM from the temporary worker, never the source cartridge.
const premiumCore=(()=>{
 const formats={snes:['sfc','smc','fig'],n64:['z64','n64','v64'],psx:['chd','pbp','exe']};
 const names={snes:'SNES',n64:'N64',psx:'PlayStation'};
 const matches=a=>!!a&&/^rom:[a-f0-9]{32}$/.test(a.id)&&Object.hasOwn(formats,a.system)&&formats[a.system].includes(a.ext);
 const label=a=>names[a.system]+' · Testbetrieb · bis '+(a.system==='n64'?4:2)+' Spieler';
 const instructions=a=>label(a)+'. Nur Einzeldateien mit kompatiblem Spielkern. Spielstände dieser Partie werden beim Beenden verworfen. L öffnet die Party, R wechselt die Ansicht. LT und RT übernehmen im Spiel L und R.'+
   (a.system==='psx'?' Je nach Spielkern ist ein eigenes BIOS erforderlich.':a.system==='n64'?' Das Steuerkreuz lenkt auch den Analogstick. Nur Software-Rendering.':'');
 const call=async data=>{
   const r=await hostAPI('premium-core',data).catch(()=>null);
   if(!r?.ok)throw Error(r?.error||'Der Spielkern hat nicht geantwortet.');
   return r;
 };
 function decode(encoded){
   const text=atob(encoded),raw=new Uint8Array(text.length);
   for(let i=0;i<text.length;i++)raw[i]=text.charCodeAt(i);
   return raw;
 }
 function draw(canvas){
   const screen=canvas.getContext('2d',{alpha:false});
   const raster=document.createElement('canvas'),out=raster.getContext('2d',{alpha:false});
   screen.imageSmoothingEnabled=false;
   let image;
   return frame=>{
     const {w,h,fmt}=frame;
     if(!image||w!==raster.width||h!==raster.height){
       raster.width=w;raster.height=h;
       image=out.createImageData(w,h);
     }
     const bytes=decode(frame.pixels),rgba=image.data;
     if(bytes.length!==w*h*(fmt===1?4:2))throw Error('Das Bildformat wird nicht unterstützt.');
     if(fmt===1){
       for(let i=0;i<bytes.length;i+=4){
         rgba[i]=bytes[i+2];rgba[i+1]=bytes[i+1];rgba[i+2]=bytes[i];rgba[i+3]=255;
       }
     }else{
       const rgb=new Uint16Array(bytes.buffer),green=fmt===2?63:31,bits=fmt===2?11:10;
       for(let i=0,j=0;i<rgb.length;i++,j+=4){
         const c=rgb[i];
         rgba[j]=((c>>bits)&31)*255/31;
         rgba[j+1]=((c>>5)&green)*255/green;
         rgba[j+2]=(c&31)*255/31;
         rgba[j+3]=255;
       }
     }
     out.putImageData(image,0,0);
     screen.drawImage(raster,0,0,canvas.width,canvas.height);
   };
 }
 async function start(a,fail){
   if(!matches(a))throw Error('Unbekannter Spieleintrag.');
   const first=await call({action:'open',id:a.id,confirm:'yes'});
   const id=first.session;
   const cmd=(action,body={})=>call({action,session:id,...body});
   const canvas=document.createElement('canvas');
   canvas.width=640;canvas.height=480;
   const present=draw(canvas);
   let audio,sink,clock=0,stopped=false,paused=true,busy=false,timer,keep,epoch=0;
   const pads=[0,0,0,0],pressed=[0,0,0,0];
   let next=0,fps=first.fps/1000;
   function stop(){
     if(stopped)return;
     stopped=paused=true;
     clearInterval(keep);clearTimeout(timer);
     sink?.stream.getTracks().forEach(t=>t.stop());
     audio?.close().catch(()=>{});
     void cmd('stop').catch(()=>{});
   }
   function keys(mask,seat){
     if(paused||stopped||seat<1||seat>4)return;
     pressed[seat-1]|=mask&~pads[seat-1];pads[seat-1]=mask;
   }
   function release(seat){pads[seat-1]=pressed[seat-1]=0}
   function play(frame){
     if(!audio||!sink||audio.state!=='running'||!frame.audio)return;
     const pcm=new Int16Array(decode(frame.audio).buffer);
     const data=audio.createBuffer(2,pcm.length/2,frame.rate);
     for(let c=0;c<2;c++){
       const ch=data.getChannelData(c);
       for(let i=0;i<ch.length;i++)ch[i]=pcm[2*i+c]/32768;
     }
     if(clock<audio.currentTime||clock>audio.currentTime+.18)clock=audio.currentTime+.025;
     const src=audio.createBufferSource();
     src.buffer=data;src.connect(audio.destination);src.connect(sink);src.start(clock);clock+=data.duration;
   }
   function lost(err){if(!stopped){stop();fail(err.message)}}
   async function tick(){
     if(stopped||paused||busy)return;
     busy=true;
     const sent=epoch,steps=fps>45?2:1;
     const masks=pads.map((mask,i)=>mask|pressed[i]);
     pressed.fill(0);
     try{
       const frame=await cmd('frame',{pads:masks,steps});
       if(!stopped&&sent===epoch&&!paused){
         present(frame);play(frame);fps=frame.fps/1000;
         next+=steps*1000/fps;
       }
     }catch(err){lost(err)}
     finally{
       busy=false;
       if(!stopped&&!paused){
         const now=performance.now();
         if(next<now-60)next=now;
         timer=setTimeout(tick,Math.max(0,next-now));
       }
     }
   }
   function pause(value){
     if(stopped||paused===value)return;
     paused=value;epoch++;clearTimeout(timer);
     pads.fill(0);pressed.fill(0);
     if(paused)audio?.suspend().catch(()=>{});
     else{
       audio?.resume().catch(()=>{});
       next=performance.now();void tick();
     }
   }
   try{
     if(first.system!==a.system)throw Error('Die Bibliothek hat sich geändert. Bitte neu laden.');
     present(first);
     try{audio=new AudioContext();sink=audio.createMediaStreamDestination()}catch{/* Play silently. */}
     keep=setInterval(()=>{if(paused&&!stopped)void cmd('hold').catch(lost)},7000);
     return {canvas,keys,release,pause,paused:()=>paused,stop,audio:()=>sink?.stream.getAudioTracks()[0]||null};
   }catch(error){stop();throw error}
 }
 return {matches,label,instructions,start};
})();
