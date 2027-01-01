'use strict';
// Synthetic frame timestamps exercise the real gamepad reader. No browser
// timer, physical pad or animation loop is needed for the short-tap test.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../../retro/controller.js'),'utf8');
const frames=new Map(),timers=new Map(),events={},keys=[];
let id=0,reads=0,focus=true,game=false,menu=true,testing=false,connected=true;
const pad={id:'Gamepad',index:0,buttons:[{pressed:false}],axes:[0,0],mapping:'standard'};
const window={zockoMenuPad:()=>true,addEventListener:(k,fn)=>events[k]=fn,removeEventListener(){}};
const document={hidden:false,hasFocus:()=>focus,addEventListener(){},removeEventListener(){}};
vm.runInNewContext(source,{window,document,
  navigator:{getGamepads(){reads++;return connected?[pad]:[]}},
  localStorage:{getItem(){return null}},
  requestAnimationFrame:fn=>{frames.set(++id,fn);return id},cancelAnimationFrame:key=>frames.delete(key),
  setTimeout:(fn,ms)=>{assert.equal(ms,16);timers.set(++id,fn);return id},
  clearTimeout:key=>timers.delete(key)});
const controller=window.ZPad.create({down:key=>keys.push('+'+key),up:key=>keys.push('-'+key),
  isGame:()=>game,isTest:()=>testing,isMenu:()=>menu});
function run(queue,t){
  assert.equal(queue.size,1);
  const [key,fn]=queue.entries().next().value;
  queue.delete(key);
  fn(t);
}
for(const t of [0,16,33,50,67])run(frames,t);
assert.equal(timers.size,0);
assert.equal(reads,5);
run(frames,100);
pad.buttons[0].pressed=true;
run(timers,116);
assert.deepEqual(keys,['+a']);
pad.buttons[0].pressed=false;
run(frames,133);
assert.deepEqual(keys,['+a','-a']);
pad.buttons[0].pressed=true;
run(timers,149);
run(frames,166);
run(timers,182);
pad.buttons[0].pressed=false;
run(frames,199);
assert.deepEqual(keys,['+a','-a','+a','-a']);
run(frames,215);
assert.equal(timers.size,0);
let t=215;
for(const set of [b=>menu=!b,b=>game=b,b=>testing=b,b=>document.hidden=b,b=>focus=!b]){
  run(frames,t+=33);
  const before=reads;
  set(true);
  run(timers,t+16);
  assert.equal(reads,before);
  run(frames,t+=33);
  assert.equal(timers.size,0);
  set(false);
}
connected=false;run(frames,t+=33);
assert.equal(timers.size,0);
connected=true;run(frames,t+=33);
events.blur();
assert.equal(timers.size+frames.size,0);
events.focus();
run(frames,t+=33);
assert.equal(timers.size,0);
delete window.zockoMenuPad;
run(frames,t+=33);
assert.equal(timers.size,0);
controller.destroy();
assert.equal(timers.size+frames.size,0);
console.log('OK · short tap between 30 Hz frames, held keys, focus, games, dialogs and 60 Hz');
