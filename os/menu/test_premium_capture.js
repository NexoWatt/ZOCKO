'use strict';
// Fast lifecycle and storage guards. check_premium_capture.py verifies real
// browser media, IndexedDB and navigation through the staged ZOCKO player.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'premium_capture.js'),'utf8');
const MiB=1024*1024;
function harness(){
 const t={owned:true,buttons:[],rows:[],timers:new Map(),opens:0,streams:0,stops:0};
 const panel={hidden:false,querySelector:()=>({before:b=>t.buttons.push(b.dataset.fn),after(){}})};
 const data=new Blob(['frame'],{type:'image/png'});
 const screen={toBlob(cb){cb(t.image||data)},captureStream(rate){
   t.streams++;assert.equal(rate,24);
   const track={stop(){t.stops++}};
   return {getTracks:()=>[track],getVideoTracks:()=>[track],getAudioTracks:()=>[]};
 }};
 const root={id:'console',isConnected:true,querySelector:q=>q==='canvas'?screen:panel,appendChild:b=>{t.badge=b}};
 class Recorder {
   static isTypeSupported(type){return !t.unsupported&&type.startsWith('video/webm')}
   constructor(){t.recorder=this}
   start(){this.state='recording'}
   stop(){
     this.state='inactive';
     this.ondataavailable({data:new Blob(['clip'])});
     queueMicrotask(()=>this.onstop());
   }
 }
 const indexedDB={open(){
   t.opens++;
   const req={result:{
     close(){},transaction(){
       const tx={abort(){tx.aborted=true;tx.onabort()},objectStore(){return {
         getAll(){
           const read={result:[...t.rows]};
           queueMicrotask(()=>{read.onsuccess();if(!tx.aborted)tx.oncomplete()});
           return read;
         },
         add(value){t.rows.push({...value,id:t.rows.length+1})}
       }}};
       return tx;
     }
   }};
   queueMicrotask(()=>req.onsuccess());return req;
 }};
 const sys={Blob,window:{},premium:{active:()=>t.owned},indexedDB,MediaRecorder:Recorder,
   document:{createElement:()=>({dataset:{}})},
   setTimeout:(f,n)=>{t.timers.set(n,f);return n},clearTimeout:k=>t.timers.delete(k)
 };
 vm.runInNewContext(source,sys);
 t.attach=()=>sys.window.ZCapture.attach({root,screen,item:{name:'Spieltitel'},resume(){panel.hidden=true},notice:s=>{t.message=s}});
 t.pause=()=>{panel.hidden=false;t.session.stop()};
 t.shot=()=>t.session.action('capture-shot');
 t.clip=()=>t.session.action('capture-clip');
 t.fill=(n,blob=data)=>{t.rows=Array.from({length:n},(_,i)=>({id:i+1,time:1,data:blob}))};
 return t;
}
const idle=()=>new Promise(resolve=>setImmediate(resolve));
async function check(){
 const t=harness();t.owned=false;assert.equal(t.attach(),undefined);
 assert.equal(t.buttons.length+t.opens+t.streams,0);
 t.owned=true;t.session=t.attach();assert.deepEqual(t.buttons,['capture-shot','capture-clip']);
 assert.equal(t.opens+t.streams,0);
 await Promise.all([t.shot(),t.shot()]);await idle();assert.equal(t.rows.length,1);
 await t.clip();assert.equal(t.streams,1);assert.ok(t.timers.has(15000));
 t.timers.get(15000)();await idle();assert.equal(t.rows[1].data.type,'video/webm');assert.ok(t.stops>0);
 t.pause();await t.clip();t.pause();await idle();assert.equal(t.rows.length,3);
 assert.ok(!t.timers.has(15000));assert.match(t.message,/Clip/);
 t.owned=false;await t.shot();assert.equal(t.rows.length,3);
 t.owned=true;t.fill(24);await t.clip();assert.match(t.message,/voll/);
 assert.equal(t.streams,2);assert.equal(t.rows.length,24);
 t.fill(6,new Blob([new Uint8Array(8*MiB)],{type:'video/webm'}));
 await t.shot();await idle();assert.equal(t.rows.length,6);assert.match(t.message,/voll/);
 t.fill(0);t.image=new Blob([new Uint8Array(4*MiB+1)],{type:'image/png'});
 await t.shot();await idle();assert.equal(t.rows.length,0);assert.match(t.message,/groß/);
 t.session.dispose();await t.clip();assert.equal(t.streams,2);
 const no=harness();no.unsupported=true;no.session=no.attach();
 assert.deepEqual(no.buttons,['capture-shot']);await no.clip();assert.equal(no.streams,0);
 console.log('Capture · Freischaltung, manuelle Aufnahme, Zeitlimit, Pause, Größen- und Dateilimits geprüft.');
}
check().catch(e=>{console.error(e);process.exitCode=1});
