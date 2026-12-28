'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const code=fs.readFileSync(path.join(__dirname,'..','stream-buffer','buffer.js'),'utf8');
const directCode=fs.readFileSync(path.join(__dirname,'..','stream-buffer','direct.js'),'utf8');

function fixture(initial=null,direct=false){
  const timers=new Set(), reports=[], writes=[];
  const document={dispatchEvent(event){reports.push([event.type,JSON.parse(event.detail)])}};
  class Peer extends EventTarget{
    setRemoteDescription(...args){this.received=args;return this.answer}
  }
  class Receiver{
    get jitterBufferTarget(){return this.target}
    set jitterBufferTarget(value){writes.push(value);this.target=value}
    getStats(){return Promise.resolve(this.stats)}
  }
  const original=Peer.prototype.setRemoteDescription;
  const context=vm.createContext({
    RTCPeerConnection:Peer,RTCRtpReceiver:Receiver,
    setTimeout(fn,delay){assert.equal(delay,2000);timers.add(fn);return fn},
    clearTimeout(fn){timers.delete(fn)},
    CustomEvent:class{constructor(type,{detail}){this.type=type;this.detail=detail}},
    document
  });
  if(direct){
    vm.runInContext(directCode,context);
    assert.equal(vm.runInContext("globalThis[Symbol.for('zocko-direct')]",context),true);
  }
  vm.runInContext(code,context);
  assert.equal(vm.runInContext("Symbol.for('zocko-direct') in globalThis",context),false);
  const pc=new Peer(), rx=new Receiver();
  rx.target=initial;
  pc.answer=Promise.resolve();
  const description={type:'offer',sdp:'private-session'};
  assert.notEqual(Peer.prototype.setRemoteDescription,original);
  assert.equal(pc.setRemoteDescription(description,42),pc.answer);
  assert.equal(pc.received[0],description);
  assert.equal(pc.received[1],42);
  pc.setRemoteDescription(description);
  const track=Object.assign(new EventTarget(),{kind:'video',readyState:'live',muted:false});
  function attach(source=track){
    pc.dispatchEvent(Object.assign(new Event('track'),{receiver:rx,track:source}));
  }
  attach({kind:'audio'});
  assert.equal(timers.size,0);
  attach();attach();
  assert.equal(timers.size,1);
  function tick(){
    assert.equal(timers.size,1);
    const [fn]=timers;
    timers.delete(fn);
    return fn();
  }
  let n=0;
  function sample(ms,extra={}){
    n++;
    const video={type:'inbound-rtp',kind:'video',id:'private-id',ssrc:9876543,trackIdentifier:'private-track',
      jitter:ms/1000,packetsReceived:98*n,packetsLost:direct?0:2*n,framesDecoded:60*n,
      totalDecodeTime:.18*n,timestamp:2000*n,frameWidth:1280,frameHeight:720,...extra};
    rx.stats=new Map([
      ['audio',{...video,kind:'audio',packetsReceived:1e6,jitter:.1}],
      ['out',{...video,type:'outbound-rtp',packetsReceived:1e6,jitter:.1}],
      ['small',{...video,packetsReceived:0,jitter:0}],
      ['in',video]
    ]);
    return tick();
  }
  async function series(...values){for(const ms of values)await sample(ms)}
  function end(){
    track.readyState='ended';
    track.dispatchEvent(new Event('ended'));
  }
  return {rx,track,writes,timers,reports,sample,series,end,tick,attach,document};
}

function unsupported(){
  const empty=vm.createContext({});
  vm.runInContext(directCode,empty);
  vm.runInContext(code,empty);
  assert.equal(vm.runInContext("Symbol.for('zocko-direct') in globalThis",empty),false);
  for(const rx of [undefined,{}, {getStats(){}},{jitterBufferTarget:null}]){
    const original=()=>{};
    const pc={prototype:{setRemoteDescription:original}};
    vm.runInNewContext(code,{RTCPeerConnection:pc,RTCRtpReceiver:{prototype:rx}});
    assert.equal(pc.prototype.setRemoteDescription,original);
  }
  const rx={prototype:{getStats(){},jitterBufferTarget:null}};
  for(const pc of [{},Object.freeze({setRemoteDescription(){}})]){
    const original=pc.setRemoteDescription;
    vm.runInNewContext(code,{RTCPeerConnection:{prototype:pc},RTCRtpReceiver:rx});
    assert.equal(pc.setRemoteDescription,original);
  }
}

async function check(){
  unsupported();
  {
    // The seventh value is the actual delay per emitted frame over the interval.
    // Invalid deltas must leave a usable six-field report.
    const {sample,reports}=fixture();
    const read=(delay,emitted)=>sample(4,{jitterBufferDelay:delay,jitterBufferEmittedCount:emitted});
    await read(30,100);
    await read(30.316,110);
    await read(30.316,120);
    await read(70.316,130);
    await read(111,140);
    await read(115,140);
    await read(110,150);
    await read(undefined,160);
    assert.deepEqual(reports.map(([,row])=>row[6]),[32,0,4000,undefined,undefined,undefined,undefined]);
    assert.deepEqual(reports.map(([,row])=>row.length),[7,7,7,6,6,6,6]);
    assert.deepEqual(reports[0][1],[4,20,3,1280,720,30,32]);
  }
  {
    // Two complete stable intervals require a baseline plus two readings.
    const {series,writes,sample,end}=fixture(null,true);
    await series(1,2);
    assert.deepEqual(writes,[]);
    await series(7,7);
    assert.deepEqual(writes,[0]);
    await series(8,28,30,32);
    assert.deepEqual(writes,[0,null]);
    await series(2,2);
    await sample(2,{packetsLost:1});
    assert.deepEqual(writes,[0,null,0,null]);
    await sample(2,{packetsLost:1});
    await sample(2,{packetsLost:1});
    end();
    assert.deepEqual(writes,[0,null,0,null,0,null]);
  }
  {
    const {series,writes,sample}=fixture(null,true);
    await series(2,2,2);
    await sample(2,{framesDecoded:180});
    assert.deepEqual(writes,[0,null]);
    await series(3,3);
    assert.deepEqual(writes,[0,null]);
    await series(3);
    await sample(2,{ssrc:2});
    assert.deepEqual(writes,[0,null,0,null]);
    for(let i=0;i<5;i++)await sample(2,{ssrc:2,framesDecoded:undefined});
    assert.deepEqual(writes,[0,null,0,null]);
  }
  {
    const {series,writes,sample,rx,end}=fixture(null,true);
    for(let i=0;i<4;i++)await sample(2,{packetsLost:undefined});
    assert.deepEqual(writes,[]);
    await series(2,2,2);
    rx.target=60;
    await series(40,40,2,2,2);
    end();
    assert.deepEqual(writes,[0]);
    assert.equal(rx.target,60);
  }
  {
    const {series,writes,end}=fixture();
    await series(0,7,12,11,12);
    assert.deepEqual(writes,[]);
    await series(12,25,23,25,23,24);
    assert.deepEqual(writes,[32]);
    await series(24,23,25,23,20,19,21);
    assert.deepEqual(writes,[32,48]);
    await series(19,19,7,7,8,7,7);
    assert.deepEqual(writes,[32,48,32]);
    await series(7);
    end();
    assert.deepEqual(writes,[32,48,32,null]);
  }
  {
    const {sample,reports,writes}=fixture();
    await sample(18);
    await sample(16.2);
    // Only the six rounded health values may leave the receiver.
    assert.deepEqual(reports,[['zocko-stream-health',[16,20,3,1280,720,30]]]);
    await sample(30,{ssrc:90,framesDecoded:120,packetsReceived:196});
    assert.equal(reports.length,1);
    await sample(30,{ssrc:90,framesDecoded:180,packetsReceived:294});
    assert.deepEqual(writes,[32,48]);
    assert.equal(reports.length,2);
    await sample(30,{ssrc:90,frameWidth:undefined});
    assert.equal(reports.length,2);
  }
  {
    // A counter reset on a new SSRC starts a fresh sampling interval.
    const {sample,writes}=fixture();
    await sample(28);
    await sample(28,{ssrc:5,framesDecoded:60,packetsReceived:98});
    assert.deepEqual(writes,[]);
    await sample(28,{ssrc:5});
    assert.deepEqual(writes,[48]);
  }
  {
    const {series,sample,writes,timers,reports}=fixture();
    await series(30,30);
    for(let i=0;i<4;i++)await sample(30,{framesDecoded:120});
    assert.deepEqual(writes,[48]);
    // Padding increments packetsReceived even after the last decoded frame.
    await sample(30,{framesDecoded:120});
    assert.deepEqual(writes,[48,null]);
    assert.equal(reports.length,1);
    assert.equal(timers.size,0);
  }
  {
    const {sample,writes,timers,track}=fixture();
    const partial={framesDecoded:undefined};
    await sample(35,partial);await sample(35,partial);
    assert.deepEqual(writes,[48]);
    await sample(35,{...partial,packetsReceived:196});
    track.muted=true;
    for(let i=0;i<4;i++)await sample(35,partial);
    assert.deepEqual(writes,[48,null]);
    assert.equal(timers.size,0);
  }
  for(const direct of [false,true])for(const initial of [0,75]){
    const {series,writes,reports,end}=fixture(initial,direct);
    await series(40,40,1,1,1);
    end();
    assert.deepEqual(writes,[]);
    assert.equal(reports.length,4);
  }
  {
    const {rx,series,writes,end}=fixture();
    await series(36,36);
    rx.target=70;
    await series(15,15,2,2,2);
    end();
    assert.deepEqual(writes,[48]);
    assert.equal(rx.target,70);
  }
  {
    // A listener can close the stream synchronously while handling a report.
    const {series,writes,timers,end,document}=fixture();
    document.dispatchEvent=end;
    await series(30,30);
    assert.deepEqual(writes,[]);
    assert.equal(timers.size,0);
  }
  {
    const {rx,series,tick,writes,timers,end,attach}=fixture();
    await series(30,30);
    let resolve;
    rx.getStats=()=>new Promise(done=>{resolve=done});
    const pending=tick();
    end();
    assert.deepEqual(writes,[48,null]);
    attach(Object.assign(new EventTarget(),{kind:'video',readyState:'live'}));
    resolve(rx.stats);
    await pending;
    assert.equal(timers.size,1);
    assert.deepEqual(writes,[48,null]);
  }
  {
    const {rx,series,tick,timers,writes}=fixture();
    await series(15,15);
    rx.getStats=()=>Promise.reject(Error('connection closed'));
    await tick();
    assert.equal(timers.size,0);
    assert.deepEqual(writes,[32,null]);
  }
  console.log('OK · WebRTC jitter, direct mode, measured delay, idle padding, SSRC, privacy, lifecycle and provider settings');
}
check().catch(error=>{console.error(error);process.exitCode=1});
