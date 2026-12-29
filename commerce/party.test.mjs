// Synthetic SDP only. All HTTP requests stay on the loopback interface.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash, createHmac, randomBytes } from 'node:crypto';
import { request } from 'node:http';
import { once } from 'node:events';
import { createParty } from './party.mjs';

const token = () => randomBytes(32).toString('hex');
const owner = token(), guest = token(), another = token(), third = token(), relay = '93.184.216.34';
const members = [owner,guest,another,third].map((k,i)=>[createHash('sha256').update(k).digest('hex'),i?'guest':'host']);
const config = {
  ZOCKO_PARTY_TURN_HOST:'turn.example.org',
  ZOCKO_PARTY_TURN_IPV4:relay,
  ZOCKO_PARTY_TURN_SECRET:token(),
  ZOCKO_PARTY_MEMBERS:JSON.stringify(Object.fromEntries(members))
};

const candidate = 'a=candidate:1020304 1 udp 15705599 '+relay+' 52085 typ relay raddr 0.0.0.0 rport 0 generation 0 ufrag abcd network-id 2';
function sample(offer) {
  const setup = ['a=ice-ufrag:abcd','a=ice-pwd:fake-chromium-credential','a=fingerprint:sha-256 '+'AB:'.repeat(31)+'AB',
    offer?'a=setup:actpass':'a=setup:active'];
  return ['v=0','o=- 12345 2 IN IP4 127.0.0.1','s=-','t=0 0','a=group:BUNDLE 0 1',
    'm=video 52085 UDP/TLS/RTP/SAVPF 96','c=IN IP4 0.0.0.0','a=rtcp:9 IN IP4 0.0.0.0',
    candidate,...setup,'a=mid:0',offer?'a=sendonly':'a=recvonly','a=rtcp-mux','a=rtpmap:96 VP8/90000',
    'm=application 9 UDP/DTLS/SCTP webrtc-datachannel','c=IN IP4 0.0.0.0',...setup,
    'a=mid:1','a=sctp-port:5000','a=max-message-size:262144',''].join('\r\n');
}
const offer = sample(true), answer = sample(false);
const open = {action:'prepare',role:'host',confirm:'yes'};
const join = code => ({action:'prepare',role:'guest',confirm:'yes',code});
const send = session => ({action:'offer',session,offer});
const respond = session => ({action:'answer',session,answer});
const poll = session => ({action:'poll',session});
const leave = session => ({action:'leave',session});

async function service(t) {
  let now = 1_850_000_000_000;
  const server = createParty(config,()=>now);
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  t.after(()=>new Promise(resolve=>server.close(resolve)));
  const send = (identity, packet, status=200, headers={}, path='/v1/party')=>new Promise((resolve,reject)=>{
    const data = typeof packet === 'string'?packet:JSON.stringify(packet);
    const req = request({hostname:'127.0.0.1',port:server.address().port,path,method:'POST',
      headers:{'Authorization':'Bearer '+identity,'Content-Type':'application/json','Content-Length':Buffer.byteLength(data),...headers}},
      res=>{
        let raw='';
        res.on('data',part=>{raw+=part});
        res.on('error',reject);
        res.on('end',()=>{
          try {
            assert.equal(res.statusCode,status);
            assert.equal(res.headers['cache-control'],'no-store');
            const result = JSON.parse(raw);
            assert.equal(result.ok,status===200);
            if (status!==200) assert.deepEqual(result,{ok:false});
            for(const word of [owner,guest,another,third,config.ZOCKO_PARTY_TURN_SECRET])assert(!raw.includes(word));
            resolve(result);
          } catch(error) {reject(error)}
        });
      });
    req.on('error',reject);
    req.end(data);
  });
  return {post:send,advance:ms=>{now+=ms},time:()=>now};
}

function verify(entry, now) {
  assert.match(entry.session,/^[a-f0-9]{64}$/);
  assert.equal(entry.iceServers.length,1);
  const {urls,username,credential}=entry.iceServers[0];
  assert.equal(urls,'turns:turn.example.org:5349?transport=tcp');
  assert.match(username,/^[0-9]{10}:[a-f0-9]{24}$/);
  assert.equal(+username.slice(0,10),Math.floor(now/1000)+7200);
  assert.equal(credential,createHmac('sha1',config.ZOCKO_PARTY_TURN_SECRET).update(username).digest('base64'));
}

test('three independent pairs, server roles, first guest only and explicit teardown',async t=>{
  const {post,time}=await service(t);
  const codes=new Set(),users=new Set();
  for(const identity of [guest,another,third]){
    const h=await post(owner,open);
    verify(h,time());
    codes.add(h.code);
    assert.match(h.code,/^[0-9]{12}$/);
    await post(identity,join(h.code),410);
    assert.deepEqual(await post(owner,send(h.session)),{ok:true});
    await post(owner,send(h.session),400);
    assert.deepEqual(await post(owner,poll(h.session)),{ok:true,answer:null});
    await post(owner,join(h.code),410);
    const g=await post(identity,join(h.code));
    verify(g,time());
    users.add(h.iceServers[0].username);
    users.add(g.iceServers[0].username);
    assert.equal(g.offer,offer);
    assert.notEqual(h.session,g.session);
    await post(identity,join(h.code),410);
    await post(identity,poll(h.session),410);
    await post(identity,poll(g.session),400);
    await post(owner,respond(h.session),400);
    await post(identity,respond(g.session));
    await post(identity,respond(g.session),400);
    await post(identity,leave(g.session));
    assert.deepEqual(await post(owner,poll(h.session)),{ok:true,answer});
    await post(owner,leave(h.session));
    await post(owner,poll(h.session),410);
  }
  assert.equal(codes.size,3);
  assert.equal(users.size,6);
});

test('one claim wins and pending pairs expire after three minutes',async t=>{
  const {post,advance}=await service(t);
  const h=await post(owner,open);
  await post(owner,send(h.session));
  const g=await post(guest,join(h.code));
  await post(another,join(h.code),410);
  advance(180000);
  await post(owner,poll(h.session),410);
  await post(guest,respond(g.session),410);
  await post(another,join(h.code),410);
  const h2=await post(owner,open);
  await post(owner,send(h2.session));
  const g2=await post(guest,join(h2.code));
  await post(guest,leave(g2.session));
  await post(owner,poll(h2.session),410);
});

test('only media with the exact relay and TLS-controlled port pool',async t=>{
  const {post}=await service(t);
  const h=await post(owner,open);
  for (const changed of [offer.replace('typ relay','typ host'),offer.replace('typ relay','typ srflx'),
      offer.replace('raddr 0.0.0.0','raddr 10.1.1.1'),offer.replace(relay,'8.8.8.8'),offer.replace(relay,'127.0.0.1'),
      offer.replace(relay,'local.local'),offer.replace('c=IN IP4 0.0.0.0','c=IN IP4 10.1.1.1'),
      offer.replace('52085 typ','8888 typ'),offer.replace(candidate,'a=remote-candidates:1 10.0.0.1 5555'),
      offer.replace(candidate,(candidate+'\r\n').repeat(16)+candidate),answer,offer+'a=command:play\r\n',
      offer.replace('a=sendonly','a=sendrecv'),offer.replace('a=ice-ufrag:abcd','a=ice-ufrag:ab\u0000cd')]){
    await post(owner,{...send(h.session),offer:changed},400);
  }
  await post(owner,send(h.session));
  const g=await post(guest,join(h.code));
  await post(guest,{...respond(g.session),answer:answer.replace(relay,'8.8.8.8')},400);
  assert.equal((await post(owner,poll(h.session))).answer,null);
});

test('group membership, host entitlement and request limits',async t=>{
  const {post}=await service(t);
  await post(token(),open,403);
  await post(guest,open,403);
  await post(owner,open,404,{'Origin':'https://example.invalid'});
  await post(owner,open,404,{},'/v1/checkout');
  await post(owner,open,415,{'Content-Type':'text/plain'});
  await post(owner,'x'.repeat(24577),413);
  await post(owner,'{bad',400);
  await post(owner,{...open,confirm:'no'},400);
  await post(owner,{...open,endpoint:'untrusted'},400);
  for(let i=0;i<10;i++)await post(another,join('000000000000'),410);
  await post(another,join('000000000000'),429);
});

test('outstanding and issued allocations are bounded independently',async t=>{
  const {post,advance}=await service(t);
  const sessions=[];
  for(let i=0;i<4;i++)sessions.push((await post(owner,open)).session);
  await post(owner,open,429);
  for(const id of sessions)await post(owner,leave(id));
  advance(60001);
  for(let i=0;i<8;i++){
    const room=await post(owner,open);
    await post(owner,leave(room.session));
  }
  await post(owner,open,429);
  advance(7200000);
  await post(owner,open);
});

test('no fallback if operator has omitted trusted relay or member configuration',()=>{
  for (const changes of [{ZOCKO_PARTY_TURN_SECRET:''},{ZOCKO_PARTY_TURN_HOST:'host:port'},
      {ZOCKO_PARTY_MEMBERS:'{}'},{ZOCKO_PARTY_TURN_IPV4:'127.0.0.1'},{ZOCKO_PARTY_TURN_IPV4:'192.168.10.2'},
      {ZOCKO_PARTY_MEMBERS:JSON.stringify(Object.fromEntries(members.slice(1)))}]){
    assert.throws(()=>createParty({...config,...changes}),/Invalid private Party/);
  }
});
