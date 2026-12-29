'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'premium_rewind.js'),'utf8');
const pref='zocko.rewind.enabled.v1';

function harness(){
 const h={paid:false,prefs:new Map(),reads:0,controls:[],actions:[],restored:[],frames:0,saves:0,notices:[]};
 const context={window:{},TextEncoder,TextDecoder,
   premium:{active:()=>h.paid,panel(title,text,actions,body){
     h.title=title;h.text=text+' '+body;h.actions=Array.from(actions,b=>b[0]);
   }},
   localStorage:{
     getItem(k){h.reads++;return h.prefs.get(k)??null},
     setItem(k,v){if(h.full)throw Error('quota');h.prefs.set(k,v)},
     removeItem(k){h.prefs.delete(k)}
   },
   document:{createElement(){return {dataset:{},setAttribute(k,v){this[k]=v}}}},
   modal:{querySelector:q=>h.actions.includes(q.split('"')[1])}
 };
 h.api=vm.runInNewContext(src+'\npremiumRewind',context);
 h.go=key=>h.api.action(key?'rewind:'+key:'rewind');
 h.enable=()=>{h.paid=true;h.go();h.go('on')};
 const panel={querySelector(q){
   assert.equal(q,'[data-fn="metrics"]');
   return {before(...buttons){h.controls=buttons}};
 }};
 const memory={tick:0,pad:[0]};
 const engine={load(){},save(){
   h.saves++;
   if(h.throws)throw Error('unsupported');
   memory.tick=h.frames;
   memory.pad[0]=h.frames;
   return h.big?{data:'x'.repeat(1024*1024)}:memory;
 }};
 h.start=(system='nes',port)=>context.window.zockoRewind({system,port},engine,panel,
   notice=>h.notices.push(notice),state=>{
     if(h.fail)throw Error('format');
     h.restored.push(state);
     assert.equal(state.tick,state.pad[0]);
   });
 h.advance=(session,ms)=>{
   for(let i=0;i<ms/10;i++){h.frames++;session.frame(10)}
 };
 return h;
}

const h=harness();
h.go();assert.match(h.title,/Vorschau/);assert.deepEqual(h.actions,['premium:home']);
h.go('on');assert.equal(h.start(),undefined);assert.equal(h.prefs.size,0);assert.equal(h.reads,0);
h.paid=true;assert.equal(h.start(),undefined);
h.full=true;h.go();h.go('on');assert.match(h.text,/nicht gespeichert/);assert.equal(h.start(),undefined);
h.full=false;h.enable();assert.deepEqual([...h.prefs],[[pref,'1']]);
for(const id of ['steam','n64','gba','gbc','chip8','sms'])assert.equal(h.start(id),undefined);
assert.equal(h.start('nes','port'),undefined);
const s=h.start();
assert.deepEqual(h.controls.map(b=>b.dataset.fn),['rewind5','rewind10']);
h.advance(s,4500);s.pause();s.jump('rewind5');
assert.equal(h.restored.length,0);assert.match(h.notices.at(-1),/1 s/);
assert.equal(h.controls[0]['aria-disabled'],'true');
h.advance(s,500);s.pause();
assert.equal(h.controls[0]['aria-disabled'],'false');assert.equal(h.controls[1]['aria-disabled'],'true');
h.advance(s,7500);s.pause();s.jump('rewind10');
assert.equal(h.restored.at(-1).tick,250);
s.pause();s.jump('rewind5');assert.equal(h.restored.length,1);
h.advance(s,7500);s.jump('rewind5');
assert.equal(h.restored.at(-1).tick,1500); // New branch, no replay of the discarded future.
s.reset();s.jump('rewind5');assert.equal(h.restored.length,2);
h.advance(s,60000);
assert.ok(h.saves<70,'do not take a snapshot each frame');
s.jump('rewind10');assert.equal(h.restored.at(-1).tick,7000);
s.dispose();const saved=h.saves;h.advance(s,2000);s.jump('rewind5');
assert.equal(h.saves,saved);assert.equal(h.restored.length,3);
assert.deepEqual([...h.prefs],[[pref,'1']]);
const gb=h.start('gb');h.advance(gb,7500);gb.jump('rewind5');
assert.equal(h.restored.at(-1).tick,h.frames-500);
h.go();h.go('off');assert.equal(h.prefs.size,0);
h.advance(gb,10000);gb.jump('rewind10');assert.equal(h.restored.length,4);
h.enable();
const revoked=h.start();h.advance(revoked,11500);h.paid=false;revoked.jump('rewind10');h.paid=true;
revoked.jump('rewind5');assert.equal(h.restored.length,4);
for(const issue of ['big','throws','fail']){
 const x=h.start();h[issue]=true;
 h.advance(x,11000);x.pause();x.jump('rewind5');h[issue]=false;
 assert.equal(h.restored.length,4);assert.match(h.notices.at(-1),/zu groß|fehlgeschlagen/);
}
const first=h.start();h.advance(first,12000);const second=h.start();
first.jump('rewind10');second.jump('rewind5');assert.equal(h.restored.length,4);
h.api.clear();
console.log('OK · Rewind opt-in, timed snapshots, branching, lifecycle, size cap and failed capture/restore');
