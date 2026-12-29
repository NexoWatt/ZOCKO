'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
let paid=false,data=new Map();
const game={id:'demo:lichtspur',system:'gb',name:'Lichtspur'};
const test={
  window:{},premiumSlot:0,
  localStorage:{getItem:key=>data.get(key)||null},
  premium:{active:()=>paid},
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'premium_pad_pro.js'),'utf8'),test);
const profile=test.window.zockoPadProfile;
const stored={keys:['x','a','start','select','b','y','r'],tune:{dead:20,sens:145}};
const store=(v,id=game.id)=>data.set('zocko.padPro',JSON.stringify({[id]:v}));
store(stored);
assert.equal(profile(game),null);
paid=true;
const session=profile(game);
assert.equal(session.buttons.x,'a');
assert.equal(session.buttons.a,'b');
assert.equal(session.buttons.b,'x');
assert.equal(session.buttons.l,undefined);
assert.equal(session.tune.dead,20);
assert.equal(session.enabled(),true);
assert.equal(profile({...game,id:'demo:mondkurier'}),null);
test.premiumSlot=1;
assert.equal(session.enabled(),false);
assert.equal(profile(game),null);
test.premiumSlot=0;paid=false;
assert.equal(session.enabled(),false);
paid=true;
for(const tune of [false,{},'default',{dead:-1,sens:50},{dead:41,sens:120},{dead:10,sens:210},{dead:15.5,sens:90}]){
  store({...stored,tune});
  assert.equal(profile(game),null);
}
for(const key of ['a','l','menu','up','lt','__proto__',null,{}]){
  store({...stored,keys:[key,...stored.keys.slice(1)]});
  assert.equal(profile(game),null);
}
for(const invalid of ['null','{','[]','"string"']){
  data.set('zocko.padPro',invalid);
  assert.equal(profile(game),null);
}
const gba={id:'cart:'+'c'.repeat(64),system:'gba'};
const cfg={keys:['a','b','start','select','rt','lt','x','y','r'],tune:null};
store(cfg,gba.id);
assert.equal(profile(gba).buttons.lt,'rt');
assert.equal(profile(gba).buttons.rt,'lt');
assert.equal(profile({...gba,system:'ps2'}),null);
assert.equal(profile({...gba,system:'gb'}),null);
test.localStorage.getItem=()=>{throw Error('Storage disabled')};
assert.equal(profile(gba),null);
assert.equal(session.buttons.x,'a');
console.log('OK · Controller Pro per title and player, receipt, malformed profiles, reserved buttons and GBA triggers');
