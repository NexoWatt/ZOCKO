/* Each local cartridge runs in a new, bounded WebAssembly memory. Only the
   compiled code is shared across games. No filesystem, network or firmware. */
(() => {
 'use strict';
 const modules = new Map();
 const assets = {mgba:'__ZOCKO_MGBA_BASE64__', sms:'__ZOCKO_SMS_BASE64__'};
 const systems = new Map([
   ['gbc',      {core:'mgba',hint:0,width:160,height:144,limit:8<<20}],
   ['gba',      {core:'mgba',hint:1,width:240,height:160,limit:32<<20}],
   ['sms',      {core:'sms',hint:0,width:256,height:192,limit:1<<20}],
   ['gamegear', {core:'sms',hint:1,width:160,height:144,limit:1<<20}],
   ['sg1000',   {core:'sms',hint:2,width:256,height:192,limit:64<<10}]
 ]);
 const get = system=>systems.get(system);
 function valid(system,data){
   const config=get(system);
   if(!config||!(data instanceof Uint8Array)||data.length>config.limit)return false;
   function checksum(from,to){
     let sum=-25;
     for(let i=from;i<to;i++)sum-=data[i];
     return (sum&255)===data[to];
   }
   if(system==='gba')return data.length>=192&&data[3]===0xea&&data[0xb2]===0x96&&checksum(0xa0,0xbd);
   if(system==='gbc')return data.length>=32768&&(data[0x143]&128)!==0&&data[0x148]<=8&&
     data.length===(32768<<data[0x148])&&checksum(0x134,0x14d);
   // Older Sega cartridges can be headerless. TotalSMS recognizes these
   // against its local cartridge database and checks the actual system.
   if(data.length<8192||data.length%1024||!data.some(v=>v!==data[0]))return false;
   if(system==='sg1000')return true;
   for(const offset of [0x7ff0,0x3ff0,0x1ff0]){
     if(String.fromCharCode(...data.subarray(offset,offset+8))==='TMR SEGA'){
       const region=data[offset+15]>>4;
       return system==='sms'?region===3||region===4:region>=5&&region<=7;
     }
   }
   return true;
 }

 function decode(text){
   const raw=atob(text),bytes=new Uint8Array(raw.length);
   for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
   return bytes;
 }
 function instantiate(core){
   if(!window.WebAssembly)throw Error('Dieses Gerät benötigt eine aktuelle WebView mit WebAssembly.');
   if(!modules.has(core))modules.set(core,new WebAssembly.Module(decode(assets[core])));
   let emulator;
   const denied=()=>8; // WASI EBADF, no file descriptors are exposed
   const wasi={
     environ_get:()=>0,
     environ_sizes_get:(count,size)=>{
       const view=new DataView(emulator.memory.buffer);
       view.setUint32(count,0,true);view.setUint32(size,0,true);
       return 0;
     },
     clock_time_get:(id,precision,ptr)=>{
       const ms=id===0?Date.now():performance.now();
       new DataView(emulator.memory.buffer).setBigUint64(ptr,BigInt(Math.floor(ms*1e6)),true);
       return 0;
     },
     fd_close:denied,fd_fdstat_get:denied,fd_prestat_get:denied,
     fd_prestat_dir_name:denied,fd_seek:denied,fd_write:denied,
     proc_exit:()=>{throw Error('Emulation beendet.')}
   };
   emulator=new WebAssembly.Instance(modules.get(core),{wasi_snapshot_preview1:wasi}).exports;
   emulator._initialize();
   return emulator;
 }
 function create(system,rom,canvas,audio,encode){
   if(!valid(system,rom))throw Error('Ungültige Spieldatei.');
   const {core,hint,width,height}=get(system);
   const em=instantiate(core);
   const offset=em.zbuffer(rom.length);
   if(!offset)throw Error('Zu wenig Speicher für das Spiel.');
   new Uint8Array(em.memory.buffer,offset,rom.length).set(rom);
   if(!em.zstart(hint,rom.length))throw Error('Modul oder Speichertyp nicht unterstützt.');
   const ctx=canvas.getContext('2d',{alpha:false});
   const image=ctx.createImageData(width,height),output=new Uint32Array(image.data.buffer);
   const buttons=['a','b','select','start','right','left','up','down','rt','lt'];
   let mask=0;
   function input(key,down){
     const n=buttons.indexOf(key);
     if(n>=0)mask=down?mask|(1<<n):mask&~(1<<n);
   }
   function frame(present=true){
     const count=em.zframe(mask);
     if(count<0||count>2048)throw Error('Ungültige Audiolänge.');
     const samples=new Int16Array(em.memory.buffer,em.zaudio(),count*2);
     for(let i=0;i<samples.length;i+=2)audio.sample((samples[i]+samples[i+1])/65536);
     if(!present)return;
     // Memory can grow during emulation. Never keep a view across frames.
     const src=new Uint32Array(em.memory.buffer,em.zvideo(),output.length);
     for(let i=0;i<src.length;i++)output[i]=src[i]|0xff000000;
     ctx.putImageData(image,0,0);
   }
   const format=system+(core==='mgba'?'-mgba-0.10.5':'-totalsms-8b51c351');
   const size=em.zsize();
   const state=()=>new Uint8Array(em.memory.buffer,em.zstate(),size);
   function save(){
     if(!em.zsave())throw Error('Speichern fehlgeschlagen.');
     return {format,data:encode(state())};
   }
   function load(snapshot){
     if(snapshot?.format!==format||typeof snapshot.data!=='string'||
        snapshot.data.length!==4*Math.ceil(size/3))throw Error('Unpassender Spielstand.');
     const value=decode(snapshot.data);
     if(value.length!==size||!em.zsave())throw Error('Ungültiger Spielstand.');
     const backup=state().slice();
     // Both cores put a magic and version word first. Do not silently
     // downgrade to a legacy snapshot layout from another core revision.
     for(let i=0;i<4;i++)if(value[i]!==backup[i])throw Error('Unpassende Version.');
     state().set(value);
     try{
       if(!em.zload())throw Error('Ungültiger Spielstand.');
       mask=0;
     }catch(error){
       state().set(backup);em.zload();throw error;
     }
   }
   return {frame,input,save,load,sound:audio.sound,resyncs:audio.resyncs,destroy:audio.destroy};
 }
 window.ZCores={get,valid,create};
})();
