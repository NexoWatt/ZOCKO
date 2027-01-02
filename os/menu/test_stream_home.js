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
async function checkIntel(){
 const choices=new Map(), modal={hidden:false,firstChild:{classList:{add(){}}}};
 const data={ok:true,networkHealth:{luna:[4,0,6,1280,720,60],xbox:[4,0,7,1920,1080,30]}};
 const probes=[];
 let popup;
 const device=(intelCompact,arch='x86_64',compactGPU=false)=>vm.runInNewContext(code,{...args,modal,
   hub:{profile:()=>({model:'ZOCKO PC',arch,intelCompact,compactGPU})},
   read:(k,d)=>choices.get(k)??d,write:(k,v)=>choices.set(k,v),
   dialog:(title,hint,options=[])=>{popup={title,hint,labels:Object.fromEntries(options)}},
   hostAPI:async(_,q)=>{
     if(['display-mode','hdmi-status'].includes(q?.action)){
       probes.push(q.action);
       return {ok:true,display:{width:1920,height:1080,hz:60}};
     }
     return q?.action==='stream-library'?data:{ok:true,sessions:[],running:0};
   }
 });
 const ak1=device(true);
 assert.equal(ak1.preferHD(),true);
 assert.equal(ak1.launchId('screen:xbox'),'screen:direct:xbox');
 await ak1.open('buffer');
 assert.match(popup.hint,/Standard 720p · Ziel 60 FPS/);
 assert.match(popup.hint,/Luna · Empfangen 1280 × 720 · 60 FPS/);
 assert.equal(popup.labels['cloud:buffer-video'],'Spielvideo · 720p');
 await ak1.open('buffer-video');
 assert.equal(popup.labels['cloud:buffer-intel-auto'],'✓ Intel-Optimierung · Automatisch');
 await ak1.open('buffer-intel-off');
 assert.equal(popup.labels['cloud:buffer-intel-off'],'✓ Intel-Optimierung · Aus');
 assert.equal(ak1.launchId('screen:geforcenow'),'screen:stock:direct:geforcenow');
 await ak1.open('buffer-video-native');
 assert.equal(popup.labels['cloud:buffer-video'],'Spielvideo · Anbieter');
 const amd=device(false,'x86_64',true);
 assert.equal(amd.launchId('screen:luna'),'screen:native:direct:luna');
 await amd.open('buffer-video');
 assert.equal(popup.labels['cloud:buffer-intel-auto'],'✓ PC-Optimierung · Automatisch');
 await amd.open('buffer-intel-off');
 assert.equal(amd.launchId('screen:luna'),'screen:stock:native:direct:luna');
 await amd.open('buffer-intel-auto');
 const reboot=device(true);
 assert.equal(reboot.launchId('screen:luna'),'screen:stock:native:direct:luna');
 assert.equal(reboot.launchId('screen:luna-compat'),'screen:luna-compat');
 for(const [arch,id] of [['arm64',true],['x86_64',false],['x86_64','true']]){
   const other=device(id,arch);
   await other.open('buffer');
   assert.equal(popup.labels['cloud:buffer-video'],undefined);
   assert.equal(other.launchId('screen:xbox'),arch==='arm64'?'screen:xbox':'screen:direct:xbox');
 }
 choices.set('streamMode','buffer');
 assert.equal(reboot.launchId('screen:xbox'),'screen:stock:native:buffer:xbox');
 await reboot.open('buffer-intel-auto');
 assert.equal(reboot.launchId('screen:xbox'),'screen:native:buffer:xbox');
 await reboot.open('buffer-video-hd');
 assert.equal(reboot.launchId('screen:xbox'),'screen:buffer:xbox');
 assert.deepEqual(probes,[]);
 await reboot.open('buffer-details');
 assert.deepEqual(probes,['display-mode']);
 assert.match(popup.hint,/Ausgabe 1920 × 1080 · ca. 60 Hz/);
 assert.doesNotMatch(popup.hint,/Intel-Videoeinheit/);
 assert.match(popup.hint,/Decoder unbekannt/);
 data.decoder={luna:[1,2],xbox:[2,1]};
 await reboot.open('buffer-details');
 assert.match(popup.hint,/Decoder VA-API · energieeffizient laut Browser/);
 assert.match(popup.hint,/Decoder FFmpeg · laut Browser nicht energieeffizient/);
 data.decoder={luna:['<img>',2],xbox:[11,0]};
 await reboot.open('buffer-details');
 assert.equal(popup.hint.match(/Decoder unbekannt/g).length,2);
 assert.doesNotMatch(popup.hint,/<img>|energieeffizient/);
 data.intelVideo={xbox:true,luna:'true'};
 data.networkHealth={luna:[4,0,19,1280,720,60]};
 await reboot.open('buffer-details');
 assert.match(popup.hint,/Xbox · Intel-Videoeinheit im Cloud-Browser aktiv/);
 assert.equal(popup.hint.match(/Intel-Videoeinheit/g).length,1);
 assert.match(popup.hint,/Dekodierung dauert mindestens ein Bildintervall/);
 assert.doesNotMatch(popup.hint,/720p testen/);
}
async function checkFocus(){
 let focus,paints=0,queries=0;
 const shelf=vm.runInNewContext(code,{...args,window:{addEventListener(key,fn){if(key==='focus')focus=fn}},
   render(){paints++},hostAPI:async()=>{queries++;return {ok:true}}});
 await focus();
 assert.equal(queries,1);
 assert.equal(paints,0);
 for(const game of base.slice(1,6))shelf.stamp(game.id);
 shelf.stamp('xbox');
 assert.match(shelf.heading(),/1 \/ 2/);
 await shelf.open('more');
 assert.match(shelf.heading(),/2 \/ 2/);
 assert.equal(paints,1);
 await focus();
 assert.match(shelf.heading(),/1 \/ 2/);
 assert.equal(paints,2);
 await focus();
 assert.equal(paints,2);
 assert.equal(queries,2);
 state.clear();
}
async function check(){
 await checkIntel();
 await checkFocus();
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
 assert.equal(recent(),'Moonlight|Port|Steam game|GBA|PS2|');
 shelf.stamp('xbox');
 assert.equal(recent(),'Xbox|Moonlight|Port|Steam game|GBA|');
 await shelf.open('more');
 assert.equal(recent(),'PS2|');
 shelf.forgetId('xbox');
 shelf.stamp('rom:abc');
 assert.equal(recent(),'GBA|Moonlight|Port|Steam game|PS2|');
 shelf=boot();
 assert.equal(recent(),'GBA|Moonlight|Port|Steam game|PS2|');
 const game={provider:'luna',id:'a'.repeat(24),name:'Example',played:++now};
 library.played=[game];library.games=[game];
 await shelf.refresh();
 assert.equal(recent(),'Example|GBA|Moonlight|Port|Steam game|');
 assert.equal(shelf.liveTitle('screen:luna'),undefined);
 library.playing={luna:game.id};
 await shelf.refresh();
 assert.equal(shelf.liveTitle('screen:luna'),'Example');
 assert.equal(shelf.liveTitle('screen:xbox'),undefined);
 delete library.playing;
 await shelf.refresh();
 assert.equal(shelf.liveTitle('screen:luna'),undefined);
 shelf.stamp('jet');
 assert.equal(recent(),'Example|GBA|Moonlight|Port|Steam game|');
 base.push({id:'rom:b',system:'ps1',name:'Fresh'});
 assert.match(shelf.homeTitles([],()=>''),/Neu bei dir.*Fresh/);
 base.splice(2,1);
 assert.equal(recent(),'Example|Moonlight|Port|Steam game|PS2|');
 await shelf.open('clear');
 assert.equal(recent(),'Moonlight|Port|Steam game|PS2|');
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
 console.log('OK · Intel controls, stream diagnostics, focus, history, pagination, reload, local additions, clear');
}
check().catch(error=>{console.error(error);process.exitCode=1});
