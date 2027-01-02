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
// The PC menu should sleep only for an empty browser list. A press
// exposing the device must count immediately, even before a new frame.
const idleStart=reads;
connected=false;run(frames,t+=33);
assert.equal(frames.size,0);
events.focus();
assert.equal(frames.size,0);
for(let i=0;i<4;i++)run(timers,t+=200,200);
assert.equal(reads-idleStart,5);
assert.equal(frames.size,0);
const hotplug={type:'gamepadconnected'};
pad.buttons[0].pressed=true;
connected=true;events.gamepadconnected(hotplug);
assert.equal(keys.at(-1),'+a');
events.gamepadconnected(hotplug);
assert.equal(frames.size,1);
assert.equal(timers.size,0);
pad.buttons[0].pressed=false;
run(frames,t+=16);
assert.equal(keys.at(-1),'-a');
// A controller which appears a frame after the event, and a controller
// with no event, must both resume the single frame loop.
connected=false;run(frames,t+=16);
events.gamepadconnected(hotplug);
connected=true;run(frames,t+=16);
assert.equal(frames.size,1);
connected=false;run(frames,t+=16);
connected=true;run(timers,t+=200,200);
assert.equal(frames.size,1);
const neutral=reads;
for(let i=0;i<60;i++)run(frames,t+=16);
assert.equal(reads-neutral,60);
// A permanently zero timestamp must not mask stick and trigger changes.
pad.timestamp=0;
pad.axes[0]=.25;
run(frames,t+=16);
assert.ok(window.ZPad.read().lx>0);
pad.axes[0]=0;
pad.buttons[6]={value:.35};
run(frames,t+=16);
assert.equal(window.ZPad.read().lt,.35);
pad.buttons[6].value=0;
run(frames,t+=16);
assert.equal(window.ZPad.read().lt,0);
connected=false;run(frames,t+=16);
events.blur();
assert.equal(timers.size+frames.size,0);
events.gamepadconnected(hotplug);
assert.equal(timers.size+frames.size,0);
pc=false;
events.focus();
run(frames,t+=16);
assert.equal(frames.size,1);
pc=true;game=true;
run(frames,t+=16);
assert.equal(frames.size,1);
game=false;connected=true;
events.blur();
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
console.log('OK · empty PC idle, hotplug, 30/60 Hz taps, PC holds, layout, focus, games and dialogs');

// Shuffled markup, a wide search field, a partially filled row and a
// separate header. Directions refer to the layout, not the DOM index.
{
  const tile=(name,left,top,width=80,height=48)=>({
    name,closest:selector=>selector==='header'&&name==='power'?{}:null,
    getBoundingClientRect:()=>({left,top,width,height}),
    scrollIntoView:()=>{},classList:{add(){},remove(){}}
  });
  const a=tile('a',0,80),b=tile('b',90,80),c=tile('c',180,80),
        field=tile('field',0,20,260),d=tile('d',0,140),e=tile('e',90,140);
  const items=[tile('power',300,-40),e,field,d,c,a,b,
    {...tile('disabled',42,80),disabled:true},tile('hidden',280,80,0,0)];
  const ctx=vm.createContext({selection:b,host:'linux',window:{zockoMenuPad:()=>true},
    hub:{profile:()=>({arch:'arm64'})},modal:{hidden:true},
    menuCandidates:()=>items,previewsPaused:false,searchField:()=>null});
  vm.runInContext(navigation,ctx);
  for(const [key,expected] of [['up',field],['down',b],['right',c],['right',c],
      ['down',e],['left',d],['left',d],['up',a],['left',a],['right',b]]){
    ctx.move(key);
    assert.equal(ctx.selection.name,expected.name,key);
  }
  console.log('OK · 4-way focus, partial rows, wide search field and edges');
}
