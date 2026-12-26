/* node tests/check_schip.js — offline conformance, imports and both end states. */
'use strict';
const assert=require('node:assert/strict');
global.window={};
require('../retro/chip8.js');
require('../retro/schip-demo.js');
require('../retro/player.js');
const {ZChip,Retro,ZSchipDemo}=window;
const hex=h=>Uint8Array.from(Buffer.from(h.replace(/ /g,''),'hex'));
function exercise(bytes,options={}){
  const item={bytes,system:'schip',paper:'black',ink:'mint',ticks:40,...options};
  const image=new Uint8Array(128*64);
  const surface={
    fillRect(x,y,w,h){
      if(this.fillStyle===item.paper)image.fill(0);
      if(this.fillStyle!==item.ink)return;
      assert(x>=0&&y>=24&&x+w<=384&&y+h<=216);
      assert.equal(x%3+y%3+w%3+h%3,0);
      for(let row=(y-24)/3;row<(y-24+h)/3;row++){
        const at=row*128+x/3;
        image.fill(1,at,at+w/3);
      }
    }
  };
  const screen={getContext:()=>surface};
  const player=ZChip.create(screen,item);
  const line=(y,x=0,n=128-x)=>image.slice(y*128+x,y*128+x+n);
  return {...player,image,line,advance(n){while(n--)player.frame()}};
}

// A program with one trailing sprite byte is valid. Empty and oversized
// programs and known archive formats must be rejected before insertion.
assert(ZChip.validate(hex('00e0 1202 ff'),false));
assert(ZChip.validate(new Uint8Array([...hex('1200'),...new Uint8Array(3582)]),true));
assert(!ZChip.validate(hex('00ff 1202'),false));
assert(ZChip.validate(hex('00ff 1202'),true));
for(const invalid of [hex(''),hex('ff'),hex('00ee'),hex('00ff00e0').slice(0,1),
  hex('ffff'),hex('1202'),hex('504b0304'),hex('7f454c46'),hex('4e45531a'),
  hex('89504e47'),new Uint8Array(3585),new Uint8Array(4),null]){
  assert(!ZChip.validate(invalid,true));
}
// Scroll right then down. Dropped pixels may never reappear on another row.
const scrolled=exercise(hex('00ff 607b 6102 a210 d011 00fb 00c3 00fd c0'));
assert.equal(scrolled.line(5)[127],1);
assert.equal(scrolled.image.filter(Boolean).length,1);
const clipped=exercise(hex('00ff 607f 613f a20c d012 00fd ffff'));
assert.equal(clipped.image.filter(Boolean).length,1);
const moved=exercise(hex('00ff 6004 6102 a20e d011 00fc 00fd 80'));
assert.equal(moved.line(2)[0],1);
// A 16x16 sprite occupies both bytes of each row in either resolution.
for(const [mode,scale] of [['00ff',1],['00fe',2]]){
  const wide=exercise(hex(mode+' a208 d000 00fd 8001'+'0000'.repeat(14)+' 0001'));
  assert.equal(wide.line(0)[15*scale],1);
  assert.equal(wide.line(15*scale)[15*scale],1);
  assert.equal(wide.image.filter(Boolean).length,3*scale*scale);
}
const cleared=exercise(hex('00ff a20a d001 00fe 00fd ff'));
assert(!cleared.image.some(Boolean));
const chars=exercise(hex('00ff 600a f030 d11a 00fd'));
assert(chars.line(0).some(Boolean)&&chars.line(9).some(Boolean));
// Accumulated XOR collision, RPL flags, unchanged I and VX shifts.
const check=exercise(hex('00ff a226 d001 d001 3f01 00fd 6006 6104 f175 6000 6100 f185 a300 f155 6000 f165 8016 d011 00fd 80'));
// RAM at 0x300 contains 06. Shifted 06 gives x=3 in the modern profile.
assert.equal(check.line(4,3,8).join(''),'00000110');
const halted=exercise(hex('00ff 1202'),{ticks:100000});
halted.advance(10);halted.destroy();
// A full set of hex keys can satisfy a wait-for-release instruction.
for(let digit=0;digit<16;digit++){
  const probe=exercise(hex('00ff f00a a20a d011 00fd 80'));
  const key='hex'+digit.toString(16);
  probe.input(key,true);probe.frame();assert(!probe.image.some(Boolean));
  probe.input(key,false);probe.frame();assert.equal(probe.line(0)[digit],1);
  probe.destroy();
}

// The original program must run as bytecode, not as a separate JS minigame.
const raw=Uint8Array.from(Buffer.from(ZSchipDemo.data,'base64'));
assert(ZChip.validate(raw,true));
const random=Math.random;
try{
  Math.random=()=>.125;
  const game=exercise(raw,ZSchipDemo);
  assert.equal(game.line(47).indexOf(1),56);
  game.advance(320);
  assert(!game.line(4,96).some(Boolean),'misses did not deplete hearts');
  game.input('start',true);game.input('start',false);
  game.input('left',true);game.advance(22);game.input('left',false);
  assert.equal(game.line(47).indexOf(1),28);
  game.advance(720);
  assert.equal(game.line(31,56,16).join(''),'0001111111111000','trophy not visible');
  assert(game.line(4,96).some(Boolean),'unexpected missed spark');
  game.destroy();
}finally{Math.random=random}

async function imports(){
  // Minimal IDB transaction stub to check validation, separate identities
  // for both dialects, and copies of the original user-provided bytes.
  const stores={titles:new Map(),data:new Map(),states:new Map()};
  if(!global.crypto)global.crypto=require('node:crypto').webcrypto;
  global.indexedDB={open(){
    const database={transaction(){
      const tx={objectStore:name=>({
        put:(value,key)=>stores[name].set(key,value),
        get:key=>({result:stores[name].get(key)}),
        getAll:()=>({result:[...stores[name].values()]}),
        delete:key=>stores[name].delete(key)
      })};
      queueMicrotask(()=>tx.oncomplete());
      return tx;
    }};
    const req={result:database};
    queueMicrotask(()=>req.onsuccess());
    return req;
  }};
  const file=(name,bytes)=>({name,size:bytes.length,arrayBuffer:async()=>bytes.buffer});
  for(const name of ['demo.sc8.zip','sc8','game.ch8.js','demo.zip']){
    await assert.rejects(Retro.add(file(name,raw)));
  }
  for(const len of [0,1,3585,4194305]){
    let read=false;
    await assert.rejects(Retro.add({name:'demo.ch8',size:len,arrayBuffer:()=>{read=true}}));
    assert(!read);
  }
  await assert.rejects(Retro.add(file('wrong.CH8',raw)));
  await assert.rejects(Retro.add(file('archive.SC8',hex('504b0304'))));
  assert.equal((await Retro.list()).length,0);
  const id=await Retro.add(file('Leuchtfang.SC8',raw));
  const title=(await Retro.list())[0];
  assert.deepEqual(title,{id,name:'Leuchtfang',system:'schip'});
  assert.deepEqual(await Retro.unpack(title),raw);
  await Retro.forget(id);assert.equal((await Retro.list()).length,0);
  assert.notEqual(await Retro.add(file('Test.ch8',hex('1200'))),await Retro.add(file('Test.sc8',hex('1200'))));
  assert.equal((await Retro.list()).length,2);
}
imports().then(()=>console.log('OK · SUPER-CHIP display, flags, keypad, Leuchtfang, CHIP-8 / SUPER-CHIP import limits and storage'))
  .catch(error=>{console.error(error);process.exitCode=1});
