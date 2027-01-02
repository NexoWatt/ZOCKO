'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const code=fs.readFileSync(path.join(__dirname,'..','stream-buffer','buffer.js'),'utf8');
const directCode=fs.readFileSync(path.join(__dirname,'..','stream-buffer','direct.js'),'utf8');

function fixture(initial=null,direct=false){
  const timers=new Set(), reports=[], writes=[], delays=[];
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
    setTimeout(fn,delay){assert.ok(delay===2000||(direct&&delay===750));delays.push(delay);timers.add(fn);return fn},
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
  function sample(ms,extra={},codec,network=[]){
    n++;
    const video={type:'inbound-rtp',kind:'video',id:'private-id',ssrc:9876543,trackIdentifier:'private-track',
      jitter:ms/1000,packetsReceived:98*n,packetsLost:direct?0:2*n,framesDecoded:60*n,
      totalDecodeTime:.18*n,timestamp:2000*n,frameWidth:1280,frameHeight:720,...extra};
    rx.stats=new Map([
      ['audio',{...video,kind:'audio',packetsReceived:1e6,jitter:.1}],
      ['out',{...video,type:'outbound-rtp',packetsReceived:1e6,jitter:.1}],
      ['small',{...video,packetsReceived:0,jitter:0,codecId:'other-codec'}],
      ['other-codec',{type:'codec',mimeType:'video/VP9'}],
      ['other-pair',{type:'candidate-pair',currentRoundTripTime:.999}],
      ...network,
      ['in',video]
    ]);
    if(codec)rx.stats.set('private-codec',codec);
    return tick();
  }
  async function series(...values){for(const ms of values)await sample(ms)}
  function end(){
    track.readyState='ended';
    track.dispatchEvent(new Event('ended'));
  }
  return {rx,pc,track,writes,timers,delays,reports,sample,series,end,tick,attach,document};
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
    // A brief rise at the 8 ms boundary should not restart buffering.
    // A second rise needs two fresh low-jitter intervals to qualify.
    const {sample,writes}=fixture(null,true);
    const read=ms=>sample(ms,{framesDropped:2,freezeCount:1});
    for(const ms of [3,3,9,3])await read(ms);
    assert.deepEqual(writes,[]);
    for(const ms of [3,8,3,3,11.9,3])await read(ms);
    assert.deepEqual(writes,[0]);
    await read(9);
    assert.deepEqual(writes,[0,null]);
    for(const ms of [2,3,9,9])await read(ms);
    assert.deepEqual(writes,[0,null,0,null]);
  }
  for(const [ms,change] of [[12,{}],[9,{packetsLost:1}],[8,{framesDropped:3}],
        [10,{freezeCount:2}],[10,{freezeCount:undefined}],[8,{framesDropped:undefined}],
        [9,{framesDecoded:180}],[9,{ssrc:2}],[9,{timestamp:10000}]]){
    const {sample,writes}=fixture(null,true);
    const stats={framesDropped:2,freezeCount:1};
    for(let i=0;i<3;i++)await sample(2,stats);
    await sample(ms,{...stats,...change});
    assert.deepEqual(writes,[0,null]);
  }
  {
    // Lack of network loss does not guarantee smooth video. A single
    // dropped frame is tolerated. A burst (at least 5%) or freeze is not.
    const {sample,writes}=fixture(null,true);
    const read=(framesDropped,freezeCount=0)=>sample(3,{framesDropped,freezeCount});
    await read(0);await read(0);await read(1);await read(4);
    assert.deepEqual(writes,[0]);
    await read(8);
    assert.deepEqual(writes,[0,null]);
    await read(8);await read(8);await read(8,1);
    assert.deepEqual(writes,[0,null,0,null]);
    await read(8,1);await read(8,1);
    assert.deepEqual(writes,[0,null,0,null,0]);
  }
  for(const direct of [true,false]){
    const {rx,series,writes,timers,track,pc,end}=fixture(null,direct);
    const stable=direct?[1,1,1]:[31,31];
    await series(...stable);
    const target=direct?0:48;
    for(const state of ['mute','disconnect']){
      const event=state==='mute'?track:pc;
      if(event===track)track.muted=true;
      else pc.connectionState='disconnected';
      event.dispatchEvent(new Event(event===track?'mute':'connectionstatechange'));
      assert.equal(timers.size,0);
      assert.equal(rx.target,null);
      track.muted=false;pc.connectionState='connected';
      event.dispatchEvent(new Event(event===track?'unmute':'connectionstatechange'));
      await new Promise(setImmediate);
      assert.equal(timers.size,1);
      assert.equal(rx.target,null);
      await series(...stable.slice(1));
      assert.equal(rx.target,target);
    }
    track.muted=true;
    track.dispatchEvent(new Event('mute'));
    end();
    track.muted=false;
    track.dispatchEvent(new Event('unmute'));
    assert.equal(timers.size,0);
    assert.deepEqual(writes,[target,null,target,null,target,null]);
  }
  for(const reject of [true,false]){
    // A stats promise from before a pause may settle after the new baseline.
    const {rx,series,tick,track,timers,writes}=fixture(null,true);
    await series(1,1,1);
    let finish;
    rx.getStats=()=>new Promise((resolve,fail)=>{finish=reject?fail:resolve});
    const pending=tick();
    track.muted=true;track.dispatchEvent(new Event('mute'));
    delete rx.getStats;
    track.muted=false;track.dispatchEvent(new Event('unmute'));
    await new Promise(setImmediate);
    finish(rx.stats);
    await pending;
    assert.equal(timers.size,1);
    await series(1,1);
    assert.deepEqual(writes,[0,null,0]);
  }
  {
    const {series,writes,timers,delays,track,pc}=fixture(null,true);
    await series(2,2,2);
    assert.deepEqual(delays,[750,750,750,750]);
    track.muted=true;
    await series(...Array(11).fill(1));
    assert.deepEqual(writes,[0,null]);
    assert.equal(delays.at(-1),2000);
    assert.equal(timers.size,1);
    track.muted=false;
    await series(2,2);
    assert.deepEqual(writes,[0,null]);
    await series(2);
    assert.deepEqual(writes,[0,null,0]);
    pc.connectionState='closed';
    pc.dispatchEvent(new Event('connectionstatechange'));
    assert.equal(timers.size,0);
    assert.deepEqual(writes,[0,null,0,null]);
  }
  {
    const {sample,writes,end}=fixture(null,true);
    for(const timestamp of [750,1500,7500,8250])await sample(2,{timestamp});
    assert.deepEqual(writes,[]);
    await sample(2,{timestamp:9000});
    assert.deepEqual(writes,[0]);
    await sample(2,{timestamp:9100});
    assert.deepEqual(writes,[0,null]);
    end();
  }
  for(const direct of [true,false]){
    for(const hint of [0,.08]){
      const {series,rx,writes,delays,end}=fixture(null,direct);
      rx.playoutDelayHint=hint;
      await series(23,24,24,1,1,1);
      end();
      assert.deepEqual(writes,[]);
      assert.deepEqual(delays,[direct?750:2000,...Array(6).fill(2000)]);
      const active=fixture(null,direct);
      await active.series(...(direct?[1,1,1]:[31,31]));
      active.rx.playoutDelayHint=hint;
      active.end();
      assert.deepEqual(active.writes,[direct?0:48]);
    }
  }
  {
    const {sample,reports}=fixture();
    const link={transportId:'private-transport',codecId:'private-codec'};
    const transport={type:'transport',selectedCandidatePairId:'private-pair'};
    const h264={type:'codec',mimeType:'video/H264'};
    const pair={type:'candidate-pair',localCandidateId:'private-local',remoteCandidateId:'private-remote'};
    async function read(rtt,codec,t=transport,p=pair,extra={}){
      await sample(5,{...link,...extra},codec,[
        ['private-transport',t],['private-pair',{...p,currentRoundTripTime:rtt}]
      ]);
      return reports.at(-1)?.[1];
    }
    await read(.02);
    assert.deepEqual(await read(.0426),[5,20,3,1280,720,30,-1,0,43]);
    assert.deepEqual(await read(0,h264),[5,20,3,1280,720,30,-1,1,0]);
    assert.deepEqual(await read(10,h264),[5,20,3,1280,720,30,-1,1,10000]);
    for(const invalid of [-.001,10.001,NaN,Infinity,'0.02',null,undefined]){
      assert.deepEqual(await read(invalid,h264),[5,20,3,1280,720,30,-1,1]);
    }
    for(const t of [{...transport,type:'codec'},{type:'transport'},{...transport,selectedCandidatePairId:'missing'}]){
      assert.deepEqual(await read(.07,undefined,t),[5,20,3,1280,720,30]);
    }
    assert.deepEqual(await read(.07,undefined,transport,{type:'transport'}),[5,20,3,1280,720,30]);
    const buffered=n=>read(.1,h264,transport,pair,{jitterBufferDelay:n*.25,jitterBufferEmittedCount:n*10});
    await buffered(1);
    assert.deepEqual(await buffered(2),[5,20,3,1280,720,30,25,1,100]);
    assert.ok(!JSON.stringify(reports).includes('private'));
  }
  {
    const {sample,reports}=fixture();
    const input={codecId:'private-codec'};
    await sample(4,input);
    for(const [mimeType,id] of [['video/H264',1],['video/H265',2],['video/HEVC',2],
                               ['video/vp8',3],['VIDEO/VP9',4],['video/AV1',5]]){
      await sample(4,input,{type:'codec',mimeType,id:'private-codec',sdpFmtpLine:'private-details'});
      assert.deepEqual(reports.at(-1),['zocko-stream-health',[4,20,3,1280,720,30,-1,id]]);
    }
    for(const codec of [undefined,{type:'transport',mimeType:'video/H264'},
        {type:'codec',mimeType:'audio/opus'},{type:'codec',mimeType:'video/H264;private'},
        {type:'codec',mimeType:'video/rtx'},{type:'codec',mimeType:42}]){
      await sample(4,input,codec);
      assert.deepEqual(reports.at(-1)[1],[4,20,3,1280,720,30]);
    }
    const read=(n,mimeType)=>sample(4,{...input,jitterBufferDelay:n*.18,jitterBufferEmittedCount:n*10},
      {type:'codec',mimeType});
    await read(1,'video/H264');
    await read(2,'video/H264');
    assert.deepEqual(reports.at(-1)[1],[4,20,3,1280,720,30,18,1]);
    await read(3,'video/unknown');
    assert.deepEqual(reports.at(-1)[1],[4,20,3,1280,720,30,18]);
    assert.ok(!JSON.stringify(reports).includes('private'));
  }
  {
    // The pair is an optional suffix on the same measurement. Unknown labels,
    // driver details, IDs and arbitrary page-provided text must not escape.
    const {sample,reports,writes}=fixture(null,true);
    await sample(4);
    for(const [decoderImplementation,powerEfficientDecoder,expected] of [
        ['ExternalDecoder (VaapiVideoDecoder)',true,[1,2]],['FFmpeg',false,[2,1]],
        ['libvpx',undefined,[3,0]],['dav1d',true,[4,2]],['OpenH264',false,[5,1]],
        ['libaom',undefined,[6,0]],['ExternalDecoder',true,[7,2]],
        ['ExternalDecoder (MojoVideoDecoder)',true,[8,2]],['VDAVideoDecoder',false,[9,1]],
        ['V4L2VideoDecoder',undefined,[10,0]],['private-device-42',false,[0,1]],
        ['FFmpeg (fallback from: ExternalDecoder (VaapiVideoDecoder))',false,[2,1]],
        ['private (fallback from: ExternalDecoder (VaapiVideoDecoder))',true,[0,2]],
        [null,true,[0,2]],['VAAPI private','true'],['FFmpeg'+' '.repeat(60),1],
        [undefined,undefined],[{},null],['ExternalDecoder (VaapiVideoDecoder) private',undefined]]){
      await sample(4,{decoderImplementation,powerEfficientDecoder});
      const base=[4,0,3,1280,720,30];
      assert.deepEqual(reports.at(-1),['zocko-stream-health',expected?[...base,expected]:base]);
    }
    assert.deepEqual(writes,[0]);
    assert.ok(!JSON.stringify(reports).includes('private'));
  }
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
    const {series,writes,sample,rx,delays,end}=fixture(null,true);
    for(let i=0;i<4;i++)await sample(2,{packetsLost:undefined});
    assert.deepEqual(writes,[]);
    await series(2,2,2);
    assert.equal(delays.at(-1),750);
    rx.target=60;
    await series(40,40,2,2,2);
    end();
    assert.deepEqual(delays.slice(-5),Array(5).fill(2000));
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
    const {series,writes,reports,delays,end}=fixture(initial,direct);
    await series(40,40,1,1,1);
    end();
    assert.deepEqual(writes,[]);
    assert.equal(reports.length,4);
    assert.deepEqual(delays,Array(6).fill(2000));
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
  console.log('OK · WebRTC jitter, direct mode, measured delay, negotiated codecs, idle padding, SSRC, privacy, lifecycle and provider settings');
}
check().catch(error=>{console.error(error);process.exitCode=1});
