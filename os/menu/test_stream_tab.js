'use strict';
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const read=f=>fs.readFileSync(path.join(__dirname,'../stream-tab',f),'utf8');
const event=()=>{
 const listeners=[];
 return {addListener(cb){listeners.push(cb)},send(...args){return listeners.map(cb=>cb(...args))[0]}};
};
const calls=[],events=[], tab={id:81,windowId:3,active:true,url:'https://luna.amazon.de/'};
const channel={onMessage:event(),onDisconnect:event(),postMessage:o=>events.push(JSON.parse(JSON.stringify(o))),disconnect(){}};
const chrome={
 runtime:{id:'local',onStartup:event(),onMessage:event(),connectNative:name=>{assert.equal(name,'org.zocko.stream');return channel}},
 tabs:{onUpdated:event(),onActivated:event(),onRemoved:event(),get:async()=>tab,query:async()=>[tab],
   update:async(id,o)=>{assert.equal(id,tab.id);calls.push(o);if(o.url)tab.url=o.url}},
 windows:{update:async(id,o)=>{assert.equal(id,tab.windowId);calls.push(o)}}
};
const environment=vm.createContext({chrome,URL,setTimeout,clearTimeout});
const route=url=>vm.runInContext('route('+JSON.stringify(url)+')',environment);
async function test(){
 // Xbox enters the catalogue without a trailing slash. Later navigation
 // to a game can take place inside the same document.
 const catalogue=JSON.parse(fs.readFileSync(path.join(__dirname,'../../linux/catalog.json'),'utf8'));
 const xboxHome=catalogue.apps.find(app=>app.id==='xbox').url;
 for(const path of ['manifest.json','../stream-buffer/manifest.json']){
   const matches=JSON.parse(read(path)).content_scripts[0].matches;
   const xbox=matches.filter(m=>m.includes('xbox.com'));
   assert.deepEqual(xbox,['https://play.xbox.com/*',
     ...['*/',''].flatMap(prefix=>['','?*','/*'].map(suffix=>'https://www.xbox.com/'+prefix+'play'+suffix))]);
   assert.ok(xbox.some(pattern=>pattern.replace('*/','de-DE/')===xboxHome));
 }
 vm.runInContext(read('worker.js'),environment);
 await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(events,[{provider:'luna'}]);
 for(const s of ['http://luna.amazon.de/game/foo','https://user@luna.amazon.de/game/foo','https://luna.amazon.de.evil.test/game/test','file:///game/test'])assert.equal(route(s),undefined);
 assert.equal(route('https://www.xbox.com/play/games/9PH9X0760B0T').provider,'xbox');
 assert.equal(route('https://play.xbox.com/de-de/products/BT5P2X999VH2/fortnite').game,'https://play.xbox.com/de-de/products/BT5P2X999VH2/fortnite');
 const sampleURL='https://luna.amazon.de/game/neues-spiel/B0ABC12345';
 const heading={getClientRects:()=>[1],textContent:'Kürzlich hinzugefügt'};
 const links=[sampleURL+'?private=123#private',sampleURL,'https://evil.example/game/bad','https://luna.amazon.de/user/private'];
 heading.parentElement={querySelectorAll:s=>s==='a[href]'?links.map(href=>({href,getClientRects:()=>[1]})):[heading]};
 const timers=[];
 let videos=[],walks=0;
 const doc={hidden:false,querySelectorAll:s=>{if(s==='video')return videos;walks++;return [heading]},addEventListener(){}};
 const sendMessage=async m=>chrome.runtime.onMessage.send(m,{id:'local',frameId:0,tab});
 vm.runInNewContext(read('discovery.js'),{document:doc,window:{addEventListener(){}},URL,location:new URL(tab.url),
    setTimeout:f=>timers.push(f),clearTimeout:()=>{},chrome:{runtime:{sendMessage}}});
 timers.forEach(f=>f());
 assert.deepEqual(events.at(-1),{fresh:[sampleURL]});
 const initialWalks=walks;
 videos=[{srcObject:{active:true,getVideoTracks:()=>[{}]}}];
 timers.forEach(f=>f());
 assert.equal(walks,initialWalks);
 videos[0].paused=true;
 timers.forEach(f=>f());
 assert.ok(walks>initialWalks);
 const total=events.length;
 heading.textContent='Meine Spiele';
 links[0]='https://luna.amazon.de/game/no';
 timers.forEach(f=>f());
 assert.equal(total,events.length);
 // On a slow Xbox launch, no synchronous catalogue walk during initial
 // rendering, no layout reads for unrelated headings, no duplicate idle job.
 const waitsForIdle=[],idle=[],xboxHomePage=new URL(xboxHome);
 let queries=0;
 const tile={textContent:'Game',getClientRects(){assert.fail('layout read on unrelated tile')}};
 const busyPage={hidden:false,addEventListener(){},querySelectorAll:s=>{
   queries++;return s==='video'?[]:Array(300).fill(tile);
 }};
 vm.runInNewContext(read('discovery.js'),{document:busyPage,window:{addEventListener(){},
   requestIdleCallback(fn,options){assert.ok(options.timeout>0);idle.push(fn)}},
   URL,location:xboxHomePage,setTimeout:fn=>waitsForIdle.push(fn),clearTimeout:()=>{}});
 waitsForIdle.forEach(fn=>fn());
 assert.equal(queries,0);
 assert.equal(idle.length,1);
 idle.shift()();
 assert.equal(queries,2);
 waitsForIdle[0]();
 busyPage.hidden=true;
 idle.shift()();
 assert.equal(queries,2);
 await sendMessage({fresh:['https://www.xbox.com/play/games/9PH9X0760B0T',sampleURL+'?private']});
 assert.equal(total,events.length);
 const original='https://luna.amazon.de/game/testspiel/B0ABC12345';
 tab.url=original+'?token=private#private';
 chrome.tabs.onUpdated.send(tab.id,{status:'complete'},tab);
 assert.deepEqual(events.at(-1),{game:original});
 chrome.tabs.onUpdated.send(99,{status:'complete'},{...tab,id:99,url:'https://luna.amazon.de/game/wrong'});
 for(let n=0;n<40;n++)await channel.onMessage.send({seq:n,url:n%2?original:''});
 assert.equal(calls.filter(c=>c.url).length,0);
 assert.equal(calls.filter(c=>c.state==='fullscreen').length,40);
 for(const url of ['https://play.xbox.com/de-de','https://evil.example/','https://luna.amazon.de/game/test?bad=1']){
    await channel.onMessage.send({seq:42,url});assert.equal(events.at(-1).ok,false);
 }
 await channel.onMessage.send({seq:43,url:'https://luna.amazon.de/game/new'});
 assert.equal(calls.filter(c=>c.url).length,1);
 assert.equal(tab.url,'https://luna.amazon.de/game/new');
 chrome.runtime.onMessage.send({video:[58,3]},{id:'local',frameId:0,tab});
 assert.deepEqual(events.at(-1),{video:[58,3]});
 assert.ok(!JSON.stringify(events).includes('private'));
 let tick,dispatch,now=0;
 const video={clientWidth:960,videoWidth:1280,videoHeight:720,getVideoPlaybackQuality:()=>({totalVideoFrames:now*60/1000,droppedVideoFrames:now*3/1000})};
 const document={hidden:false,querySelectorAll:()=>[video],addEventListener:(name,cb)=>{
    assert.equal(name,'zocko-stream-health');dispatch=cb;
 }};
 class CustomEvent{constructor(detail,target=document){this.detail=detail;this.target=target}}
 const values=[9,2,7,1280,720,60],raw=JSON.stringify(values);
 let callback,timeout;
 const waits=[],location={hostname:'play.xbox.com',pathname:'/play/games/first'};
 vm.runInNewContext(read('quality.js'),{document,CustomEvent,window:{addEventListener(){}},
   setTimeout:(cb,ms)=>{waits.push(ms);timeout=cb;return 1},clearTimeout:()=>{timeout=null},innerWidth:1280,innerHeight:720,location,
   performance:{now:()=>now},setInterval:(cb,ms)=>{assert.equal(ms,4000);tick=cb},
   chrome:{runtime:{sendMessage:async msg=>events.push(JSON.parse(JSON.stringify(msg)))}}});
 tick();now=4000;tick();
 assert.deepEqual(events.at(-1),{video:[57,5]});
 const count=events.length;document.hidden=true;now=8000;tick();
 assert.equal(events.length,count);
 // A file trailer with the same frame rate must not become a played game.
 document.hidden=false;
 const sample=()=>{now+=4000;tick()};
 sample();dispatch(new CustomEvent(raw));sample();
 assert.deepEqual(events.at(-1),{video:[57,5]});
 const track={readyState:'live',enabled:true,muted:false};
 video.readyState=4;
 video.srcObject={active:true,getVideoTracks:()=>[track]};
 video.getBoundingClientRect=()=>({left:0,top:0,right:1190,bottom:690});
 sample();assert.equal(events.at(-1).live,undefined);
 sample();assert.deepEqual(events.at(-1),{video:[57,5],live:true});
 const confirmed=events.at(-1);
 // A ready signal needs actual playback, foreground focus and no text entry.
 document.hasFocus=()=>true;
 const body={closest:()=>null},field={closest:s=>s.includes('input')?{}:null};
 for(const node of [null,field,{...body,isContentEditable:true},
                   {shadowRoot:{activeElement:field}},{closest:s=>s.includes('iframe')?{}:null}]){
   document.activeElement=node;
   sample();assert.deepEqual(events.at(-1),confirmed);
 }
 document.activeElement=body;
 sample();const ready=events.at(-1);
 assert.deepEqual(ready,{...confirmed,padReady:true});
 document.hasFocus=()=>false;
 sample();assert.deepEqual(events.at(-1),{video:[57,5]});
 delete document.hasFocus;delete document.activeElement;sample();sample();
 const trailer={...video,srcObject:null,clientWidth:1280};
 document.querySelectorAll=()=>[trailer,video];
 video.videoWidth=480;video.videoHeight=270;
 sample();
 assert.deepEqual(events.at(-1),confirmed);
 video.videoWidth=1280;video.videoHeight=720;
 document.querySelectorAll=()=>[video];
 const validHealth=[[0],[37],[4000],[-1,0,0],[37,0,48],[-1,1,120],[4000,5,10000],
   ...[1,2,3,4,5].flatMap(codec=>[[-1,codec],[0,codec],[4000,codec]])]
   .map(extra=>values.concat(extra));
 const invalid=[null,{},[],[1,2],values.concat(1,2,3,4),[true,...values.slice(1)],['0',...values.slice(1)],
   ...[-1,4001,0.5,true,'32',null].map(delay=>values.concat(delay)),
   ...[-2,4001,0.5,true,'32',null].map(delay=>values.concat(delay,1)),
   ...[-1,0,6,1.5,true,'1',null].flatMap(codec=>[values.concat(-1,codec),values.concat(37,codec)]),
   ...[-1,10001,1.5,true,'1',null].map(rtt=>values.concat(-1,0,rtt)),
   ...[[-2,0,10],[-1,-1,50],[-1,6,50],[4001,5,0]].map(extra=>values.concat(extra)),
   [1.5,...values.slice(1)],...[4001,1001,2001,8193,8193,241].flatMap((n,i)=>
     [values.map((v,j)=>j===i?n:v),values.map((v,j)=>j===i?(i===3||i===4?0:-1):v)])];
 for(const event of [{detail:raw,target:document},new CustomEvent(raw,video),new CustomEvent(values),
       new CustomEvent(raw.padStart(100)),new CustomEvent('{'),new CustomEvent('[1,2,3,640,480,60]'),
       ...invalid.map(value=>new CustomEvent(JSON.stringify(value)))]){
   dispatch(event);sample();assert.deepEqual(events.at(-1),confirmed);
 }
 const start=events.length;
 for(let i=0;i<2000;i++)dispatch(new CustomEvent(raw));
 assert.equal(events.length,start);
 sample();assert.equal(events.length,start+1);
 const measured={...confirmed,networkHealth:values};
 assert.deepEqual(events.at(-1),measured);
 for(const networkHealth of validHealth){
   dispatch(new CustomEvent(JSON.stringify(networkHealth)));sample();
   assert.deepEqual(events.at(-1),{...confirmed,networkHealth});
 }
 const decoders=[[0,1],[1,2],[2,1],[7,0],[10,2]];
 const badDecoders=[[],[1],[1,2,0],[0,0],[true,1],[1,false],['private',1],[1,'2'],
   [-1,0],[11,2],[1,3],[1,-1],[1.5,1],[1,0.5],[[1],1]];
 for(const decoder of decoders)for(const networkHealth of [values,...validHealth]){
   dispatch(new CustomEvent(JSON.stringify([...networkHealth,decoder])));sample();
   assert.deepEqual(events.at(-1),{...confirmed,networkHealth,decoder});
 }
 for(const decoder of badDecoders){
   dispatch(new CustomEvent(JSON.stringify([...values,decoder])));sample();
   assert.deepEqual(events.at(-1),confirmed);
 }
 dispatch(new CustomEvent(JSON.stringify([...values,[1,2]])));
 location.pathname='/play/games/new';sample();
 assert.deepEqual(events.at(-1),confirmed); // Same player, new game.
 sample();assert.deepEqual(events.at(-1),confirmed); // Never replay a previous sample.
 dispatch(new CustomEvent(raw));document.hidden=true;sample();
 document.hidden=false;sample();sample();assert.deepEqual(events.at(-1),confirmed);
 dispatch(new CustomEvent(raw));
 track.muted=true;sample();assert.equal(events.at(-1).live,undefined);
 assert.equal(events.at(-1).networkHealth,undefined);
 track.muted=false;video.getBoundingClientRect=()=>({left:0,top:0,right:480,bottom:280});
 sample();sample();assert.equal(events.at(-1).live,undefined);

 // The browser timing API is optional. Only a median/peak pair for the same
 // foreground track may be forwarded. Omit partial, invalid or stale data.
 let layouts=0;
 video.getBoundingClientRect=()=>{layouts++;return {left:0,top:0,right:1190,bottom:690}};
 video.requestVideoFrameCallback=fn=>{callback=fn;return 1};
 video.cancelVideoFrameCallback=()=>{callback=null};
 function measure(rows,changePath=false){
   const before=layouts;
   waits.length=0;
   for(const ms of rows){
     callback(now,{receiveTime:now,expectedDisplayTime:now+ms,rtpTimestamp:12345});
     const again=timeout;timeout=null;again?.();
   }
   assert.equal(layouts,before,'no layout reads in video callbacks');
   if(changePath)location.pathname='/play/games/second';
   sample();
 }
 sample();
 video.srcObject.getVideoTracks=()=>[{...track,enabled:false},track];
 measure([2000,29,30,31,16]);
 assert.deepEqual(waits,[800,800,800,800]);
 assert.deepEqual(events.at(-1),{...confirmed,displayDelay:30,displayPeak:2000});
 measure([-1,11,12,-2,13,14,4001,10]);
 assert.deepEqual(waits,[100,800,800,100,800,800,100]);
 assert.deepEqual(events.at(-1),{...confirmed,displayDelay:12,displayPeak:14});
 measure(Array(8).fill(-1));
 assert.equal(timeout,null);
 assert.deepEqual(events.at(-1),confirmed);
 for(const rows of [[30],[12,21,31,-1],[0,2,3,4001],[NaN],[Infinity]]){
   measure(rows);assert.deepEqual(events.at(-1),confirmed);
 }
 const stale=callback;
 sample();
 stale(now,{receiveTime:now,expectedDisplayTime:now+100});
 assert.equal(timeout,null);
 measure([0,0,0,0,0]);
 assert.deepEqual(events.at(-1),{...confirmed,displayDelay:0,displayPeak:0});
 measure([10,14,13,4000,18],true);
 assert.deepEqual(events.at(-1),confirmed);
 measure([10.1,14.4,13.8,4000,18.3]);
 assert.deepEqual(events.at(-1),{...confirmed,displayDelay:14,displayPeak:4000});
 video.srcObject.getVideoTracks=()=>[{...track}];
 sample();
 assert.equal(events.at(-1).live,undefined);

 const visit=url=>{tab.url=url;chrome.tabs.onUpdated.send(tab.id,{url},tab)};
 const report=(msg=confirmed,source=tab)=>chrome.runtime.onMessage.send(msg,{id:'local',frameId:0,tab:source});
 visit(original+'?token=private');
 report({video:[57,5]});assert.deepEqual(events.at(-1),{video:[57,5]});
 visit('https://luna.amazon.de/player/session?token=private');
 const before=events.length;
 report(confirmed,{...tab,id:83});assert.equal(events.length,before);
 report();assert.deepEqual(events.at(-1),{video:[57,5],playing:original});
 report(ready);assert.deepEqual(events.at(-1),{video:[57,5],playing:original,padReady:true});
 report({...ready,padReady:1});assert.deepEqual(events.at(-1),{video:[57,5],playing:original});
 report({...ready,live:false});assert.deepEqual(events.at(-1),{video:[57,5]});
 for(const source of [{id:'foreign',tab,frameId:0},{id:'local',tab,frameId:1},
      {id:'local',tab:{...tab,active:false},frameId:0},{id:'local',tab:{...tab,url:'https://evil.example/'},frameId:0}]){
    const n=events.length;chrome.runtime.onMessage.send(measured,source);assert.equal(events.length,n);
 }
 for(const bad of [...invalid,new Array(6),new Array(7),new Array(8),new Array(9)]){
    report({...confirmed,networkHealth:bad});assert.deepEqual(events.at(-1),{video:[57,5],playing:original});
 }
 report({video:[57,5],networkHealth:values});assert.deepEqual(events.at(-1),{video:[57,5]});
 report({...measured,video:[0,0]});assert.deepEqual(events.at(-1),{video:[0,0]});
 report({...measured,secret:'private'});assert.deepEqual(events.at(-1),{video:[57,5],playing:original,networkHealth:values});
 for(const networkHealth of validHealth){
   report({...confirmed,networkHealth});assert.deepEqual(events.at(-1),{video:[57,5],playing:original,networkHealth});
 }
 for(const decoder of decoders){
   report({...measured,decoder});
   assert.deepEqual(events.at(-1),{video:[57,5],playing:original,networkHealth:values,decoder});
   report({...confirmed,decoder});assert.deepEqual(events.at(-1),{video:[57,5],playing:original});
   report({...measured,decoder,live:false});assert.deepEqual(events.at(-1),{video:[57,5]});
 }
 for(const decoder of [...badDecoders,null,'private',{},new Array(2)]){
   report({...measured,decoder});
   assert.deepEqual(events.at(-1),{video:[57,5],playing:original,networkHealth:values});
 }
 for(const displayDelay of [0,20,4000]){
   report({...confirmed,displayDelay});
   assert.deepEqual(events.at(-1),{video:[57,5],playing:original,displayDelay});
   report({...confirmed,displayDelay,displayPeak:4000});
   assert.deepEqual(events.at(-1),{video:[57,5],playing:original,displayDelay,displayPeak:4000});
 }
 for(const displayDelay of [undefined,true,'12',-1,4001,4.2,Infinity]){
   report({...confirmed,displayDelay,displayPeak:40});
   assert.deepEqual(events.at(-1),{video:[57,5],playing:original});
 }
 for(const displayPeak of [undefined,true,'12',-1,4001,4.2,Infinity,11]){
   report({...confirmed,displayDelay:12,displayPeak});
   assert.deepEqual(events.at(-1),{video:[57,5],playing:original,displayDelay:12});
 }
 report({video:[57,5],displayDelay:12,displayPeak:34});
 assert.deepEqual(events.at(-1),{video:[57,5]});
 visit('https://luna.amazon.de/launch/B0ABC00000');
 report(measured);assert.deepEqual(events.at(-1),{video:[57,5]});
 visit(original);visit('https://luna.amazon.de/library');visit('https://luna.amazon.de/player/session');
 report();assert.deepEqual(events.at(-1),{video:[57,5]});
 const xbox='https://www.xbox.com/de-de/play/games/testspiel/9PH9X0760B0T';
 tab.id=84;tab.url=xbox;
 chrome.tabs.onRemoved.send(81);
 await new Promise(resolve=>setImmediate(resolve));
 visit('https://www.xbox.com/de-de/play/launch/testspiel/9PH9X0760B0T');
 report();assert.deepEqual(events.at(-1),{video:[57,5],playing:xbox});
 report(ready);assert.deepEqual(events.at(-1),{video:[57,5],playing:xbox,padReady:true});
 report(measured);assert.deepEqual(events.at(-1),{video:[57,5],playing:xbox,networkHealth:values});
 visit('https://www.xbox.com/de-de/play/launch/testspiel/BT5P2X999VH2');
 report();assert.deepEqual(events.at(-1),{video:[57,5]});
 visit('https://accounts.google.com/AccountChooser?private=1');
 const direct='https://www.xbox.com/de-de/play/launch/testspiel/9PH9X0760B0T';
 const player=(msg,url=tab.url)=>chrome.runtime.onMessage.send(msg,{id:'local',frameId:0,tab,url});
 visit(direct);
 for(const msg of [confirmed,{...ready,live:false},{...ready,video:[0,0]}]){
   player(msg);assert.deepEqual(events.at(-1),{video:msg.video});
 }
 player(ready,xbox);assert.deepEqual(events.at(-1),{video:[57,5]});
 player(ready);assert.deepEqual(events.at(-1),{video:[57,5],directReady:true});
 visit(direct+'/other');player(ready);assert.deepEqual(events.at(-1),{video:[57,5]});
 await testRemote(visit);
 assert.ok(!JSON.stringify(events).includes('private'));
 console.log('OK · Same window and tab across 40 switches, deep link, privacy and frame counters');
}
async function testRemote(visit){
 // Offline simulation only. No Microsoft account, device or live service.
 const entries=JSON.parse(read('manifest.json')).content_scripts;
 const cloud=JSON.parse(read('../cloud-video/manifest.json')).content_scripts;
 const url='https://www.xbox.com/remoteplay';
 assert.deepEqual(entries[1].js,['quality.js']);
 assert.ok(!entries[1].all_frames);
 // Simulate the literal URL patterns and Chrome glob wildcards used here.
 const scripts=(address,manifest=entries)=>{
   const matches=(patterns,glob=false)=>patterns?.some(pattern=>{
     const body=Array.from(pattern,c=>c==='*'?'.*':c==='?'&&glob?'.':'.?'.includes(c)?'\\'+c:c).join('');
     return new RegExp('^'+body+'$').test(address);
   });
   return manifest.filter(e=>matches(e.matches)&&!matches(e.exclude_matches)&&
      (!e.include_globs||matches(e.include_globs,true))&&!matches(e.exclude_globs,true)).flatMap(e=>e.js);
 };
 for(const host of ['www','play'])for(const prefix of ['','de-DE/','play/','en-US/play/']){
   for(const suffix of ['','/','?token=private','/session/private']){
     const address='https://'+host+'.xbox.com/'+prefix+'remoteplay'+suffix;
     assert.deepEqual(scripts(address),['quality.js'],address);
     assert.deepEqual(scripts(address,cloud),[],address);
     assert.equal(route(address).remote,true);
   }
 }
 for(const address of [url+'back','https://www.xbox.com/arbitrary/remoteplay',
                        'https://other.xbox.com/remoteplay','http://www.xbox.com/remoteplay']){
   assert.deepEqual(scripts(address),[]);
 }
 assert.deepEqual(scripts('https://www.xbox.com/de-DE/play'),['quality.js','discovery.js']);
 assert.deepEqual(scripts('https://www.xbox.com/de-DE/play',cloud),['video.js']);
 const signal=(m,changes={})=>{
   let ack;
   chrome.runtime.onMessage.send(m,{id:'local',url:tab.url,frameId:0,tab,...changes},v=>{ack=v});
   return ack;
 };
 let n=events.length;
 const setup={remote:'setup'},playing={remote:'playing',video:[60,0],live:true,padReady:true};
 for(const path of ['https://www.xbox.com/play','https://www.xbox.com/remoteplayer',
   'https://play.xbox.com/en-US/play/games/remoteplay/console',
   'https://play.xbox.com/remoteplay%2Fconsole','https://www.xbox.com/?path=/remoteplay',
   'https://www.xbox.com:8443/remoteplay','https://evil.example/remoteplay']){
   visit(path);signal(setup);signal(playing);
 }
 assert.equal(events.length,n);
 for(const path of [url,'https://play.xbox.com/remoteplay/',
   'https://www.xbox.com/de-DE/play/remoteplay/private','https://play.xbox.com/en-US/remoteplay?token=private']){
   visit(path);assert.equal(signal(setup),true);
   assert.deepEqual(events.at(-1),setup);
 }
 visit(url+'?token=private');
 n=events.length;
 for(const changes of [{url},{frameId:1},{id:'foreign'},{tab:{...tab,id:83}},{tab:{...tab,active:false}}]){
   signal(setup,changes);signal(playing,changes);
 }
 for(const m of [{...setup,url:'private'}, {fresh:['https://www.xbox.com/play/games/9PH9X0760B0T']},
   {video:[60,0],live:true,padReady:true}, {...playing,video:[0,0]}, {...playing,video:[250,0]},
   {...playing,live:1},{...playing,padReady:false},{...playing,video:[60,101]}])signal(m);
 assert.equal(events.length,n);
 let now=0,focused=false,videos=[],reads=0,stalled=false;
 const timers=[],location=new URL(tab.url),handlers={};
 const body={closest:()=>null};
 const document={hidden:false,hasFocus:()=>focused,activeElement:body,addEventListener(){},
   querySelectorAll:s=>{assert.equal(s,'video','no catalogue or console DOM reads');return videos}};
 const env={document,window:{addEventListener:(name,fn)=>{handlers[name]=fn}},AbortController,
   innerWidth:1280,innerHeight:720,location,performance:{now:()=>now},
   setInterval:()=>assert.fail('no continuous Remote Play poll'),
   setTimeout:(cb,ms)=>timers.push(()=>{now+=ms;cb()}),clearTimeout(){},
   chrome:{runtime:{sendMessage:async m=>signal(m)}}};
 const flush=()=>{let count=0;while(timers.length){assert.ok(++count<8);timers.shift()()}};
 const fire=name=>handlers[name]({isTrusted:true});
 vm.runInNewContext(read('discovery.js'),env);
 flush();
 vm.runInNewContext(read('quality.js'),env);
 flush();assert.equal(events.length,n);
 focused=true;document.hidden=true;fire('focus');flush();assert.equal(events.length,n);
 document.hidden=false;fire('focus');flush();
 assert.deepEqual(events.slice(n),[setup]);
 const track=Object.assign(new EventTarget(),{readyState:'live',enabled:true,muted:false});
 const v=Object.assign(new EventTarget(),{clientWidth:960,videoWidth:1280,videoHeight:720,readyState:4,
   getVideoPlaybackQuality:()=>{reads++;return {totalVideoFrames:stalled?0:Math.round(now*60/1000),droppedVideoFrames:0}},
   getBoundingClientRect:()=>({left:0,top:0,right:1190,bottom:690})});
 videos=[v];
 fire('playing');flush(); // File trailer
 v.srcObject=Object.assign(new EventTarget(),{active:true,getVideoTracks:()=>[track]});
 stalled=true;fire('playing');flush();stalled=false;
 fire('playing');timers.shift()(); // First live sample cannot hand off
 document.activeElement={closest:s=>s.includes('input')?{}:null};
 timers.shift()();timers.shift()(); // The live player is behind a login form
 assert.deepEqual(events.slice(n),[setup]);
 assert.equal(timers.length,1); // Login finishes immediately before the final retry
 document.activeElement=body;
 const start=now;fire('focusout');fire('playing');fire('resize');
 assert.equal(timers.length,1);flush();
 assert.ok(now-start<1000,'fast handoff on confirmed live frames');
 assert.deepEqual(events.slice(n),[setup,{remote:'playing'}]);
 const before=reads;
 v.paused=true;fire('focus');fire('playing');fire('focusout');flush();
 assert.equal(events.length,n+2);
 assert.equal(reads,before,'no game-time reads or relock after a manual switch');
 videos=[];v.srcObject.dispatchEvent(new Event('inactive'));flush();
 assert.deepEqual(events.slice(n),[setup,{remote:'playing'},setup]);
 location.pathname='/account';fire('focus');flush();
 assert.equal(events.length,n+3);
}
test().catch(error=>{console.error(error);process.exitCode=1});
