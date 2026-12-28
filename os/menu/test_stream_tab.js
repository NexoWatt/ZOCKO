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
 const doc={hidden:false,querySelector:()=>null,querySelectorAll:()=>[heading],addEventListener(){}};
 const sendMessage=async m=>chrome.runtime.onMessage.send(m,{id:'local',frameId:0,tab});
 vm.runInNewContext(read('discovery.js'),{document:doc,window:{addEventListener(){}},URL,location:new URL(tab.url),
    setTimeout:f=>timers.push(f),clearTimeout:()=>{},chrome:{runtime:{sendMessage}}});
 timers.forEach(f=>f());
 assert.deepEqual(events.at(-1),{fresh:[sampleURL]});
 const total=events.length;
 heading.textContent='Meine Spiele';
 links[0]='https://luna.amazon.de/game/no';
 timers.forEach(f=>f());
 assert.equal(total,events.length);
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
 let tick,now=0;
 const video={clientWidth:960,videoWidth:1280,getVideoPlaybackQuality:()=>({totalVideoFrames:now*60/1000,droppedVideoFrames:now*3/1000})};
 const document={hidden:false,querySelectorAll:()=>[video]};
 vm.runInNewContext(read('quality.js'),{document,innerWidth:1280,innerHeight:720,location:{hostname:'play.xbox.com'},performance:{now:()=>now},setInterval:cb=>{tick=cb},chrome:{runtime:{sendMessage:async msg=>events.push(JSON.parse(JSON.stringify(msg)))}}});
 tick();now=4000;tick();
 assert.deepEqual(events.at(-1),{video:[57,5]});
 const count=events.length;document.hidden=true;now=8000;tick();
 assert.equal(events.length,count);
 // A file trailer with the same frame rate must not become a played game.
 document.hidden=false;
 const sample=()=>{now+=4000;tick()};
 sample();sample();
 assert.deepEqual(events.at(-1),{video:[57,5]});
 const track={readyState:'live',enabled:true,muted:false};
 video.readyState=4;
 video.srcObject={active:true,getVideoTracks:()=>[track]};
 video.getBoundingClientRect=()=>({left:0,top:0,right:1190,bottom:690});
 sample();assert.equal(events.at(-1).live,undefined);
 sample();assert.deepEqual(events.at(-1),{video:[57,5],live:true});
 const confirmed=events.at(-1);
 track.muted=true;sample();assert.equal(events.at(-1).live,undefined);
 track.muted=false;video.getBoundingClientRect=()=>({left:0,top:0,right:480,bottom:280});
 sample();sample();assert.equal(events.at(-1).live,undefined);

 const visit=url=>{tab.url=url;chrome.tabs.onUpdated.send(tab.id,{url},tab)};
 const report=(msg=confirmed,source=tab)=>chrome.runtime.onMessage.send(msg,{id:'local',frameId:0,tab:source});
 visit(original+'?token=private');
 report({video:[57,5]});assert.deepEqual(events.at(-1),{video:[57,5]});
 visit('https://luna.amazon.de/player/session?token=private');
 const before=events.length;
 report(confirmed,{...tab,id:83});assert.equal(events.length,before);
 report();assert.deepEqual(events.at(-1),{video:[57,5],playing:original});
 visit('https://luna.amazon.de/launch/B0ABC00000');
 report();assert.deepEqual(events.at(-1),{video:[57,5]});
 visit(original);visit('https://luna.amazon.de/library');visit('https://luna.amazon.de/player/session');
 report();assert.deepEqual(events.at(-1),{video:[57,5]});
 const xbox='https://www.xbox.com/de-de/play/games/testspiel/9PH9X0760B0T';
 tab.id=84;tab.url=xbox;
 chrome.tabs.onRemoved.send(81);
 await new Promise(resolve=>setImmediate(resolve));
 visit('https://www.xbox.com/de-de/play/launch/testspiel/9PH9X0760B0T');
 report();assert.deepEqual(events.at(-1),{video:[57,5],playing:xbox});
 visit('https://www.xbox.com/de-de/play/launch/testspiel/BT5P2X999VH2');
 report();assert.deepEqual(events.at(-1),{video:[57,5]});
 assert.ok(!JSON.stringify(events).includes('private'));
 console.log('OK · Same window and tab across 40 switches, deep link, privacy and frame counters');
}
test().catch(error=>{console.error(error);process.exitCode=1});
