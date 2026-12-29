'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'premium_saves.js'),'utf8');
const id='demo:mondkurier',gb='demo:lichtspur';
const bank=n=>JSON.stringify([id,'zocko-slots-v1','nes',n]),latest=JSON.stringify(id),previous=JSON.stringify([id,'previous']);
const state=n=>({cpu:{mem:[n]},ppu:{vramMem:[4]},papu:{sampleRate:48000}});

function harness(){
 const saves=new Map([[latest,state(1)],[previous,state(0)]]),modal={};
 const h={saves,modal,opened:0,paid:false,failedWrite:0,actions:[]};
 // Buffer puts until completion, mirroring rollback if any write fails.
 const db={transaction(stores,mode){
   assert.deepEqual(Array.from(stores),['states']);
   const requests=[],pending=new Map();
   let aborted=false;
   const store={
     get(key){const req={result:structuredClone(saves.get(JSON.stringify(key)))};requests.push(req);return req},
     put(value,key){
       assert.equal(mode,'readwrite');
       if(h.failedWrite===pending.size+1)throw Error('quota');
       pending.set(JSON.stringify(key),structuredClone(value));
     }
   };
   const tx={objectStore(name){assert.equal(name,'states');return store},abort(){aborted=true}};
   queueMicrotask(()=>{
     if(mode==='readwrite'&&h.parkDuringWrite)h.parked=true;
     for(const req of requests)req.onsuccess();
     if(aborted)return tx.onabort();
     for(const [k,v] of pending)saves.set(k,v);
     tx.oncomplete();
   });
   return tx;
 }};
 const games=[{id,name:'Mondkurier',system:'nes'},{id:gb,name:'Lichtspur',system:'gb'},
   {id:'demo:chip8:a',name:'Chip',system:'chip8',port:'chip8'},
   {id:'rom:'+'c'.repeat(32),name:'Extern',system:'nes'},
   {id:'cart:'+'a'.repeat(64),name:'<img>',system:'nes'}];
 const context={window:{},Retro:{active:false,premiumDB:async()=>{h.opened++;return db}},
   osSessions:{playing:()=>h.parked},premium:{active:()=>h.paid},modal,get:k=>games.find(a=>a.id===k),all:()=>games,
   crypto:require('node:crypto').webcrypto,TextEncoder,
   btn:(k,t)=>k+' '+t,esc:s=>s.replaceAll('<','&lt;'),
   dialog(title,summary,choices,body){
     if(modal.firstChild)modal.firstChild.isConnected=false;
     modal.firstChild={isConnected:true,dataset:{},classList:{add(){}}};
     h.text=[title,summary,body].join(' ');
     h.actions=Array.from(choices,c=>c[0]);
   }
 };
 h.api=vm.runInNewContext(src+'\npremiumSaves',context);
 h.retro=context.Retro;
 h.go=key=>h.api.action('saves'+(key?':'+key:''));
 h.open=()=>h.go('title:'+id);
 h.ask=async(n,key)=>{await h.go('slot:'+n);await h.go(key);assert.equal(h.actions.at(-1),'premium:saves:confirm')};
 h.commit=()=>h.go('confirm');
 return h;
}

async function test(){
 const h=harness(),{saves}=h;
 await h.go();await h.open();
 assert.match(h.text,/Vorschau/);assert.equal(h.opened,0);
 h.paid=true;
 await h.go();
 assert.match(h.text,/Mondkurier/);assert.match(h.text,/Lichtspur/);assert.match(h.text,/&lt;img>/);
 assert.doesNotMatch(h.text,/title:demo:chip|title:rom:/);
 await h.go('title:rom:'+'c'.repeat(32));assert.equal(h.opened,0);
 await h.open();
 assert.match(h.text,/slot:5/);
 await h.ask(1,'save');
 assert.equal(h.actions[0],'premium:saves:slot:1');
 await h.go('slot:1');await h.commit();assert.equal(saves.size,2);
 for(let n=1;n<=5;n++){
   saves.set(latest,state(n));await h.open();await h.ask(n,'save');await h.commit();
   assert.deepEqual(saves.get(bank(n)).state,state(n));
 }
 assert.deepEqual(saves.get(previous),state(0));
 await h.ask(1,'load');await h.commit();
 assert.deepEqual(saves.get(latest),state(1));
 assert.deepEqual(saves.get(bank('undo')).state,state(5));
 await h.go('undo');await h.commit();
 assert.deepEqual(saves.get(latest),state(5));
 assert.deepEqual(saves.get(bank('undo')).state,state(1));
 await h.ask(2,'save');await h.commit();
 assert.deepEqual(saves.get(bank(2)).state,state(5));
 assert.deepEqual(saves.get(bank('backup')).state,state(2));
 await h.go('backup');await h.commit();
 assert.deepEqual(saves.get(latest),state(2));
 const baseline=structuredClone(saves);
 await h.ask(3,'load');h.failedWrite=2;await h.commit();
 assert.deepEqual(saves,baseline);assert.match(h.text,/Keine Änderung/);h.failedWrite=0;
 await h.open();await h.ask(3,'load');saves.set(latest,state(99));await h.commit();
 assert.deepEqual(saves.get(latest),state(99));assert.deepEqual(saves.get(bank('undo')),baseline.get(bank('undo')));
 await h.open();await h.ask(3,'load');h.modal.firstChild.isConnected=false;await h.commit();
 assert.deepEqual(saves.get(latest),state(99));
 await h.open();await h.ask(3,'load');h.retro.active=true;await h.commit();h.retro.active=false;
 assert.deepEqual(saves.get(latest),state(99));
 await h.open();await h.ask(3,'load');h.parked=true;await h.commit();h.parked=false;
 assert.deepEqual(saves.get(latest),state(99));
 await h.open();await h.ask(3,'load');h.parkDuringWrite=true;await h.commit();
 assert.equal(h.parked,true);h.parked=false;h.parkDuringWrite=false;
 assert.deepEqual(saves.get(latest),state(99));
 await h.open();await h.ask(3,'load');h.paid=false;await h.commit();h.paid=true;
 assert.deepEqual(saves.get(latest),state(99));
 saves.get(bank(3)).state.cpu.mem[0]=42;
 await h.open();await h.ask(3,'load');await h.commit();
 assert.match(h.text,/Keine Änderung/);assert.deepEqual(saves.get(latest),state(99));
 await h.open();await h.ask(3,'save');await h.commit();
 assert.deepEqual(saves.get(bank(3)).state,state(42));
 saves.delete(latest);await h.open();await h.ask(1,'load');await h.commit();
 assert.deepEqual(saves.get(latest),state(1));
 assert.deepEqual(saves.get(previous),state(0));
 console.log('OK · local save slots, previous, undo, backup, cancellation, rollback, stale and damaged saves');
}
test().catch(error=>{console.error(error);process.exitCode=1});
