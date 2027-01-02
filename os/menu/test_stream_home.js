'use strict';
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const state=new Map();
const base=[
 {id:'jet',name:'Jet',kind:'Offline'},
 {id:'pack:ps2',name:'PS2',system:'ps2',available:true},
 {id:'rom:abc',name:'GBA',system:'gba'},
 {id:'steam:5',name:'Steam game',localId:'steam:5'},
 {id:'zlocal:native:hi',name:'Port',isGame:true},
 {id:'moonlight',kind:'Remote',name:'Moonlight'},
 {id:'shop',kind:'Tipp',name:'Shop'},
 {id:'xbox',kind:'Cloud',name:'Xbox'},
 {id:'luna',kind:'Cloud',name:'Luna'}
];
let library={ok:true,played:[],games:[],fresh:[]};
let now=100;
const args={
 hub:{profile:()=>({arch:'arm64',model:'Raspberry Pi 5'})},osSessions:{paint(){}},
 get:id=>base.find(a=>a.id===id),all:()=>base,read:(k,d)=>state.get(k)??d,
 write:(k,v)=>state.set(k,v),host:'linux',recent:[],tab:0,Date:{now:()=>++now},
 modal:{hidden:true},pcOpen:false,$:()=>({inert:false}),render:()=>{},
 document:{addEventListener(){}},window:{addEventListener(){}},ico:s=>s,esc:String,
 btn:(a,b)=>a+b,system:id=>({name:id}),lunaPicks:[],xboxPicks:[],
 hostAPI:async(_,q)=>{if(q.action==='stream-clear')library={ok:true};return library}
};
const code=fs.readFileSync(path.join(__dirname,'stream_shelf.js'),'utf8')+';osStreams';
const boot=()=>vm.runInNewContext(code,{...args});
async function check(){
 let shelf=boot();
 assert.equal(shelf.mode(),'direct');
 for(const [arch,model,automatic] of [
   ['arm64','Raspberry Pi 5',true],['x86_64','Steam Deck LCD',true],['x86_64','Steam Deck OLED',true],
   ['arm64','Steam Deck OLED',false],['x86_64','ZOCKO PC',false],['arm64','ARM',false],['x86_64','Steam Deck',false]
 ]){
   const env=vm.runInNewContext(code,{...args,hub:{profile:()=>({model,arch})}});
   assert.equal(env.preferHD(),automatic);
   for(const p of ['luna','xbox','geforcenow','recent-123456789012345678901234']){
     for(const m of ['buffer','direct','default']){
       const next=(m==='default'?'':m+':')+p;
       state.set('streamMode',m);
       assert.equal(env.launchId('screen:'+p),'screen:'+next);
       state.set('streamVideo','native');
       assert.equal(env.preferHD(),false);
       assert.equal(env.launchId('screen:'+p),'screen:'+(automatic?'native:':'')+next);
       assert.equal(env.launchId('screen:trial:xbox'),automatic?'screen:native:trial:xbox':'screen:trial:xbox');
       assert.equal(env.launchId('screen:luna-compat'),'screen:luna-compat');
       assert.equal(env.launchId('app_steam'),'app_steam');
       state.delete('streamVideo');
     }
   }
   state.delete('streamMode');
 }
 for(const choice of ['buffer','default','direct','malformed']){
   state.set('streamMode',choice);
   assert.equal(shelf.mode(),choice==='malformed'?'default':choice);
 }
 state.delete('streamMode');
 for(const model of ['Linux-PC','Steam Deck']){
   const pc=vm.runInNewContext(code,{...args,hub:{profile:()=>({model,arch:'x86_64'})}});
   assert.equal(pc.mode(),'direct');
   for(const choice of ['buffer','default','direct']){
     state.set('streamMode',choice);
     assert.equal(pc.mode(),choice);
   }
   state.delete('streamMode');
 }
 for(const model of ['Raspberry Pi 4','Linux-Gerät','Raspberry Pi 50']){
   const other=vm.runInNewContext(code,{...args,hub:{profile:()=>({model,arch:'arm64'})}});
   assert.equal(other.mode(),'default');
 }
 const recent=()=>shelf.shortcuts([],a=>a.name+'|');
 assert.equal(shelf.homeTitles([],()=>''),'');
 for(const a of base.slice(0,7))shelf.stamp(a.id);
 assert.equal(recent(),'Moonlight|Port|Steam game|');
 await shelf.open('more');
 assert.equal(recent(),'GBA|PS2|');
 shelf.stamp('rom:abc');
 assert.equal(recent(),'GBA|Moonlight|Port|');
 shelf=boot();
 assert.equal(recent(),'GBA|Moonlight|Port|');
 const game={provider:'luna',id:'a'.repeat(24),name:'Example',played:++now};
 library.played=[game];library.games=[game];
 await shelf.refresh();
 assert.equal(recent(),'Example|GBA|Moonlight|');
 assert.equal(shelf.liveTitle('screen:luna'),undefined);
 library.playing={luna:game.id};
 await shelf.refresh();
 assert.equal(shelf.liveTitle('screen:luna'),'Example');
 assert.equal(shelf.liveTitle('screen:xbox'),undefined);
 delete library.playing;
 await shelf.refresh();
 assert.equal(shelf.liveTitle('screen:luna'),undefined);
 shelf.stamp('jet');
 assert.equal(recent(),'Example|GBA|Moonlight|');
 base.push({id:'rom:b',system:'ps1',name:'Fresh'});
 assert.match(shelf.homeTitles([],()=>''),/Neu bei dir.*Fresh/);
 base.splice(2,1);
 assert.equal(recent(),'Example|Moonlight|Port|');
 await shelf.open('clear');
 assert.equal(recent(),'Moonlight|Port|Steam game|');
 const xbox={id:'pick-x',provider:'xbox',productId:'9ABCDEF12345',name:'Race'};
 const luna={id:'new-y',provider:'luna',productId:'B0ABCD1234',name:'Flight',image:'dynamic'};
 const coverCalls=[];
 const art={image(a,src){
   coverCalls.push([a.productId,src]);
   return a.coverLocal?'poster':(src||'poster');
 }};
 const covered=vm.runInNewContext(code,{...args,tab:2,cloudPage:3,cloudQuery:'',$:()=>null,
    window:{...args.window,ZArt:art},xboxPicks:[xbox],cloudCovers:{[xbox.productId]:'static'},
    osDiscovery:{latest:()=>[],image:(p,id)=>p==='luna'&&id===luna.productId?'discovered':''},
    localImage:a=>a.coverLocal?'local-cover':''});
 assert.match(covered.tile(xbox),/static/);
 assert.match(covered.tile(luna),/discovered/);
 assert.match(covered.tile({...luna,productId:'B0ABCD1235'}),/dynamic/);
 library={ok:true,games:[{...luna,id:'f'.repeat(24)},{...xbox,id:'e'.repeat(24)},
    {...xbox,id:'d'.repeat(24),productId:undefined,image:'untrusted'}]};
 await covered.refresh();
 assert.match(covered.cards(),/cloud-thumb">discovered.*cloud-thumb">static.*cloud-thumb">poster/);
 base.push({id:'rom:c',system:'ps1',name:'Fresh with cover'});
 coverCalls.length=0;
 assert.match(covered.homeTitles([],()=>{}),/static/);
 state.set('cloudNews.auto',false);
 coverCalls.length=0;
 const home=covered.homeTitles([],()=>{});
 assert.match(home,/local-cover/);
 assert.match(home,/poster/);
 assert.doesNotMatch(home,/static|discovered|dynamic|untrusted/);
 assert.deepEqual(coverCalls,[[xbox.productId,undefined]]);
 console.log('OK · mixed launch history, pagination, device reload, removal, local additions, cloud clear');
}
check().catch(error=>{console.error(error);process.exitCode=1});
