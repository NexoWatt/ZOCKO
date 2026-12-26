/* Run with node tests/check_chip8.js. No browser, download or dependencies required. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../retro/chip8.js'),'utf8');
const {games}=require('../retro/archive8.json');

function run(item){
  // Identical random streams let us compare a control run to a game with input.
  let seed=1;
  const math=Object.create(Math);
  math.random=()=>((seed= Math.imul(1664525,seed)+1013904223>>>0)/4294967296);
  const window={};
  vm.runInNewContext(source,{window,Math:math,atob});
  const screen=new Uint8Array(64*32);
  const ctx={
    fillRect(x,y,w,h){
      if(this.fillStyle===item.paper){screen.fill(0);return}
      if(this.fillStyle!==item.ink)return;
      assert.equal(h,6);assert.equal(x%6,0);assert.equal(y%6,0);assert.equal(w%6,0);
      assert(x>=0&&x+w<=384&&y>=24&&y<216);
      const start=(y-24)/6*64+x/6;
      screen.fill(1,start,start+w/6);
    }
  };
  const canvas={getContext:()=>ctx};
  const game=window.ZChip.create(canvas,item);
  assert.equal(canvas.width,384);assert.equal(canvas.height,240);
  return {...game,screen};
}

// Wait for keys 5 and 0, including two physical buttons mapped to 5.
// Draw adjacent pixels wrapped across both ends of the bottom row.
const rom=Buffer.from('f00a30051200f10a31001200623f631fa216d2311200c0','hex');
const probe=run({data:rom.toString('base64'),paper:'white',ink:'black',ticks:10,remap:{a:5,b:0}});
probe.input('up',true);probe.input('a',true);probe.input('a',false);probe.frame();
probe.input('up',false);probe.frame();
assert(!probe.screen.some(Boolean));
probe.input('b',true);probe.input('b',false);probe.frame();
assert(probe.screen[31*64]&&probe.screen[2047]);
probe.input('start',true);probe.frame();
assert(!probe.screen.some(Boolean));
probe.destroy();

const sequence=['a','right','down','left','a','up','a','right','b','a','left','select'];
assert.equal(games.length,10);
for(const item of games){
  const active=run(item),idle=run(item);
  let changed=false,visible=false;
  // Flight Runner recursively restarts after losing. Exercise many game-overs.
  const length=item.id==='flightrunner'?36000:4800;
  for(let f=0;f<length;f++){
    const key=sequence[Math.floor(f/24)%sequence.length];
    if(f%24===0)active.input(key,true);
    if(f%24===17)active.input(key,false);
    active.frame();
    if(f%12===0&&active.screen.some(Boolean))visible=true;
    if(!changed){
      idle.frame();
      if(f%12===0)changed=active.screen.some((p,i)=>p!==idle.screen[i]);
    }
  }
  assert(visible,item.id+' rendered no pixels');
  assert(changed,item.id+' identical to idle run');
  active.destroy();idle.destroy();
  console.log('OK',item.id,length,'frames');
}
