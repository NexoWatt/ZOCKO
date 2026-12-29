// Private group signaling. This process knows neither the store nor its receipts.
// Keep only one offer/answer per pairing in RAM, never SDP or tokens in logs.
import { createHash, createHmac, randomBytes, randomInt } from 'node:crypto';
import { createServer } from 'node:http';
import { isIPv4 } from 'node:net';

const lifetime = 180_000;
const turnSeconds = 7200;
const turnName = /^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
const key = /^[0-9a-f]{64}$/;
const fresh = () => randomBytes(32).toString('hex');
const digest = value => createHash('sha256').update(value).digest('hex');
const exact = (obj, ...fields) => obj && typeof obj === 'object' && !Array.isArray(obj) &&
  Object.keys(obj).length === fields.length && fields.every(field => Object.hasOwn(obj, field));

function publicAddress(value) {
  if (typeof value !== 'string' || !isIPv4(value)) return false;
  const [a,b,c] = value.split('.').map(Number);
  return !(a === 0 || a === 10 || a === 127 || a >= 224 ||
    (a === 100 && b >= 64 && b < 128) || (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && (b === 168 || (b === 0 && (c === 0 || c === 2)) || (b === 88 && c === 99))) ||
    (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) ||
    (a === 203 && b === 0 && c === 113));
}

class Refused extends Error {
  constructor(status) {
    super('Party request declined');
    this.status = status;
  }
}
function requireValue(test, status = 400) {
  if (!test) throw new Refused(status);
}

const candidate = /^a=candidate:[A-Za-z0-9+/]{1,32} 1 (?:udp|UDP) [0-9]{1,10} ([0-9.]{7,15}) ([1-9][0-9]{3,4}) typ relay(?: raddr 0\.0\.0\.0 rport 0)?(?: (?:generation [0-9]{1,10}|network-id [0-9]{1,10}|network-cost [0-9]{1,10}|ufrag [A-Za-z0-9+/]{1,256})){0,4}$/;
const attribute = /^a=(?:group|extmap-allow-mixed|msid-semantic|end-of-candidates|ice-ufrag|ice-pwd|ice-options|mid|extmap|msid|rtcp-mux|rtcp-rsize|rtcp-xr|rtpmap|rtcp-fb|fmtp|ssrc|ssrc-group|sctp-port|max-message-size)(?::.*)?$/;

function description(value, offer, relay) {
  requireValue(typeof value === 'string' && value.length <= 16384 && value.endsWith('\r\n'));
  const lines = value.slice(0,-2).split('\r\n');
  requireValue(lines.length <= 384 && lines[0] === 'v=0' &&
    /^o=- [0-9]{1,20} [0-9]{1,20} IN IP4 127\.0\.0\.1$/.test(lines[1]) &&
    lines[2] === 's=-' && lines[3] === 't=0 0');
  let section = '', candidates = 0;
  const media = [], directions = new Set(), setups = new Set(), fingerprints = new Set();
  for (const line of lines.slice(4)) {
    requireValue(/^[ -~]{3,768}$/.test(line));
    if (line.startsWith('m=')) {
      requireValue(/^m=(?:(?:audio|video) [0-9]{1,5} UDP\/TLS\/RTP\/SAVPF(?: [0-9]{1,3}){1,64}|application [0-9]{1,5} UDP\/DTLS\/SCTP webrtc-datachannel)$/.test(line));
      section = line.split(' ')[0].slice(2);
      media.push(section);
    } else if (line.startsWith('a=candidate:')) {
      const match = candidate.exec(line);
      requireValue(section && match && ++candidates <= 16 && match[1] === relay &&
        +match[2] >= 49152 && +match[2] <= 65535);
    } else if (line.startsWith('a=fingerprint:')) {
      requireValue(section && /^a=fingerprint:sha-256 (?:[0-9a-fA-F]{2}:){31}[0-9a-fA-F]{2}$/.test(line));
      fingerprints.add(section);
    } else if (line.startsWith('a=setup:')) {
      requireValue(section && (offer ? line === 'a=setup:actpass' : ['a=setup:active','a=setup:passive'].includes(line)));
      setups.add(section);
    } else if (line === (offer ? 'a=sendonly' : 'a=recvonly')) {
      requireValue(['video','audio'].includes(section) && !directions.has(section));
      directions.add(section);
    } else {
      requireValue(line === 'c=IN IP4 0.0.0.0' || line === 'a=rtcp:9 IN IP4 0.0.0.0' || attribute.test(line));
    }
  }
  requireValue(candidates && ['video,application','video,audio,application'].includes(media.join()) &&
    fingerprints.size === media.length && setups.size === media.length && directions.size === media.length-1);
  return value;
}

async function body(req) {
  requireValue(req.headers['content-type'] === 'application/json' && !req.headers['content-encoding'], 415);
  requireValue(!req.headers['transfer-encoding'] && /^[1-9][0-9]{0,4}$/.test(req.headers['content-length'] || '') &&
    Number(req.headers['content-length']) <= 24576, 413);
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    requireValue(size <= 24576, 413);
    chunks.push(chunk);
  }
  try {
    const data = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    requireValue(data && typeof data === 'object' && !Array.isArray(data) &&
      Object.values(data).every(v => typeof v === 'string'));
    return data;
  } catch {
    throw new Refused(400);
  }
}

export function createParty(env, clock = Date.now) {
  const turn = env.ZOCKO_PARTY_TURN_HOST, relay = env.ZOCKO_PARTY_TURN_IPV4;
  const secret = env.ZOCKO_PARTY_TURN_SECRET;
  const members = new Map(), rooms = new Map(), sessions = new Map();
  try {
    const records = JSON.parse(env.ZOCKO_PARTY_MEMBERS);
    const entries = Object.entries(records);
    requireValue(typeof turn === 'string' && turnName.test(turn) && !/\.(?:local|localhost)$/.test(turn) && publicAddress(relay) &&
      typeof secret === 'string' && key.test(secret) && entries.length >= 2 && entries.length <= 256);
    for (const [hash, role] of entries) {
      requireValue(key.test(hash) && ['host','guest'].includes(role) && hash !== digest(secret));
      members.set(hash, {role, requests:[], prepares:[], grants:[]});
    }
    requireValue(entries.some(([, role]) => role === 'host'));
  } catch {
    throw new Error('Invalid private Party configuration');
  }

  function discard(room) {
    rooms.delete(room.code);
    sessions.delete(room.host);
    sessions.delete(room.guest);
  }
  function clean() {
    const now = clock();
    for (const room of rooms.values()) if (now >= room.until) discard(room);
  }
  function quota(log, duration, max) {
    const now = clock();
    while (log.length && log[0] <= now - duration) log.shift();
    requireValue(log.length < max, 429);
    log.push(now);
  }
  function credentials() {
    // coturn TURN REST authentication. The shared secret stays on the server.
    const username = Math.floor(clock()/1000 + turnSeconds) + ':' + randomBytes(12).toString('hex');
    const credential = createHmac('sha1', secret).update(username).digest('base64');
    return [{urls:'turns:'+turn+':5349?transport=tcp', username, credential}];
  }
  function prepare(member, data) {
    quota(member.prepares, 60_000, 10);
    const host = data.role === 'host';
    requireValue(data.confirm === 'yes' && (host ? exact(data,'action','role','confirm') :
      data.role === 'guest' && exact(data,'action','role','confirm','code') && /^[0-9]{12}$/.test(data.code)));
    requireValue(!host || member.role === 'host', 403);
    requireValue([...sessions.values()].filter(s => s.member === member).length < 4, 429);
    let room;
    if (host) {
      requireValue(rooms.size < 64, 429);
      let code;
      do {code = String(randomInt(1_000_000_000_000)).padStart(12,'0')} while (rooms.has(code));
      room = {code, until:clock()+lifetime, host:fresh(), guest:null, offer:null, answer:null};
    } else {
      room = rooms.get(data.code);
      requireValue(room && room.offer && !room.guest && sessions.get(room.host)?.member !== member, 410);
    }
    quota(member.grants, turnSeconds*1000, 12);
    if (host) rooms.set(room.code, room);
    else room.guest = fresh();
    const session = host ? room.host : room.guest;
    sessions.set(session,{room,member,host});
    return {ok:true,session,iceServers:credentials(),...(host?{code:room.code}:{offer:room.offer})};
  }

  function dispatch(member, data) {
    clean();
    if (data.action === 'prepare') return prepare(member,data);
    const entry = sessions.get(data.session);
    requireValue(entry && entry.member === member, 410);
    const {room,host} = entry;
    if (data.action === 'leave' && exact(data,'action','session')) {
      if (host || !room.answer) discard(room);
      else sessions.delete(room.guest);
    } else if (data.action === 'offer' && host && !room.offer && exact(data,'action','session','offer')) {
      room.offer = description(data.offer,true,relay);
    } else if (data.action === 'answer' && !host && !room.answer && exact(data,'action','session','answer')) {
      room.answer = description(data.answer,false,relay);
    } else if (data.action === 'poll' && host && exact(data,'action','session')) {
      return {ok:true,answer:room.answer};
    } else throw new Refused(400);
    return {ok:true};
  }

  const server = createServer({maxHeaderSize:4096, requestTimeout:8000, headersTimeout:5000}, async (req,res)=>{
    const send = (status, obj) => {
      res.writeHead(status, {'Content-Type':'application/json','Cache-Control':'no-store','Connection':'close',
        'X-Content-Type-Options':'nosniff'});
      res.end(JSON.stringify(obj));
    };
    try {
      requireValue(req.socket.remoteAddress === '127.0.0.1' && req.method === 'POST' &&
        req.url === '/v1/party' && !req.headers.origin && !req.headers['sec-fetch-site'],404);
      const token = /^Bearer ([0-9a-f]{64})$/.exec(req.headers.authorization || '');
      const member = token && members.get(digest(token[1]));
      requireValue(member,403);
      quota(member.requests,60_000,240);
      send(200,dispatch(member,await body(req)));
    } catch (error) {
      send(error instanceof Refused ? error.status : 400,{ok:false});
    }
  });
  const timer = setInterval(clean,1000);
  timer.unref();
  server.maxConnections = 128;
  server.on('close',()=>{clearInterval(timer);rooms.clear();sessions.clear();members.clear()});
  return server;
}

if (import.meta.main) {
  createParty(process.env).listen(8795,'127.0.0.1');
}
