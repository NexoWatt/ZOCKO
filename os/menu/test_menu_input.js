'use strict';
// Synthetic frame timestamps exercise the real gamepad reader. No browser
// timer, physical pad or animation loop is needed for the short-tap test.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../../retro/controller.js'),'utf8');
const frames=new Map(),timers=new Map(),events={},keys=[];
let id=0,reads=0,focus=true,game=false,menu=true,testing=false,connected=true,pc=true,delay;
const pad={id:'Gamepad',index:0,buttons:[{pressed:false}],axes:[0,0],mapping:'standard'};
const window={zockoMenuPad:()=>true,addEventListener:(k,fn)=>events[k]=fn,removeEventListener(){}};
const document={hidden:false,hasFocus:()=>focus,addEventListener(){},removeEventListener(){}};
vm.runInNewContext(source,{window,document,
  navigator:{getGamepads(){reads++;return connected?[pad]:[]}},
  localStorage:{getItem(){return null}},
  requestAnimationFrame:fn=>{frames.set(++id,fn);return id},cancelAnimationFrame:key=>frames.delete(key),
  setTimeout:(fn,ms)=>{delay=ms;timers.set(++id,fn);return id},
  clearTimeout:key=>timers.delete(key)});
const controller=window.ZPad.create({down:key=>keys.push('+'+key),up:key=>keys.push('-'+key),
  isGame:()=>game,isTest:()=>testing,isMenu:()=>menu,isPCMenu:()=>pc&&menu});
function run(queue,t,expected=16){
  assert.equal(queue.size,1);
  if(queue===timers)assert.equal(delay,expected);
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
// At 60 Hz short presses are still immediate, with no repeating after
// release. Only a directional hold in an active PC menu repeats sooner.
const pos=keys.length;
pad.axes[0]=1;run(frames,t+=16);
assert.deepEqual(keys.slice(pos),['+right']);
pad.axes[0]=0;run(frames,t+=17);
assert.deepEqual(keys.slice(pos),['+right','-right']);
assert.equal(timers.size,0);
pad.buttons[13]={pressed:true};
run(frames,t+=17);
run(timers,0,290);
run(timers,0,90);
assert.deepEqual(keys.slice(pos+2),['+down','+down','+down']);
menu=false;
run(timers,0,90);
assert.equal(timers.size,0);
assert.equal(keys.length,pos+5);
pad.buttons[13].pressed=false;
run(frames,t+=16);
for(const active of [false,true]){
  pc=!active;menu=active;
  pad.axes[0]=-1;run(frames,t+=17);
  run(timers,0,390);
  run(timers,0,110);
  pad.axes[0]=0;run(frames,t+=16);
  assert.equal(timers.size,0);
}
delete window.zockoMenuPad;
run(frames,t+=33);
assert.equal(timers.size,0);
controller.destroy();
assert.equal(timers.size+frames.size,0);

// Exercise the real direction scoring and selection code. The PC must
// reveal the same target before class/footer writes invalidate layout.
const app=fs.readFileSync(path.join(__dirname,'../../main.js'),'utf8');
const navigation=app.slice(app.indexOf('const pcMenu='),app.indexOf('function preferred()'))+
  app.slice(app.indexOf('function move(key){'),app.indexOf('window.padNotice='));
for(const arch of ['x86_64','arm64']){
  const trace=[];
  const button=left=>({
    closest:()=>null,
    getBoundingClientRect:()=>({left,top:0,width:20,height:30}),
    scrollIntoView:options=>{assert.equal(options.block,'nearest');trace.push('scroll '+left)},
    classList:{add:()=>trace.push('add '+left),remove:()=>trace.push('remove '+left)}
  });
  const buttons=[button(0),button(70),button(35)];
  vm.runInNewContext(navigation+"\nmove('right')",{selection:buttons[0],host:'linux',
    window:{zockoMenuPad:()=>true},hub:{profile:()=>({arch})},modal:{hidden:true},
    menuCandidates:()=>buttons,previewsPaused:false,searchField:()=>null});
  assert.deepEqual(trace,arch==='x86_64'?['scroll 35','remove 0','add 35']:['remove 0','add 35','scroll 35']);
}
console.log('OK · 30/60 Hz taps, PC hold timing, layout order, focus, games and dialogs');
