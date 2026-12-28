'use strict';
// Exercise the real service-worker module with deterministic native ports and
// clocks. Never connect to a user's Chromium profile or to the network.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const assert = require('node:assert/strict');
const read = file => fs.readFileSync(path.join(__dirname, '../web-keyboard', file), 'utf8');
const plain = value => JSON.parse(JSON.stringify(value));
const tick = () => new Promise(resolve => setImmediate(resolve));
const url = 'https://store.steampowered.com/login/';
const active = {id:14, windowId:3, active:true};
function event() {
  const handlers = [];
  return {addListener: cb => handlers.push(cb), send: msg => handlers.forEach(cb => cb(msg))};
}

function setup() {
  const ports = [], writes = [], timers = new Map(), reads = [];
  const runtime = {
    onStartup:event(),
    connectNative(name) {
      const port = {
        name, onMessage:event(), onDisconnect:event(), replies:[],
        postMessage(object) { this.replies.push(plain(object)); }
      };
      ports.push(port);
      return port;
    }
  };
  const tabs = {
    query: async options => {
      reads.push(plain(options));
      return [active];
    },
    get: async () => active,
    sendMessage: async (id, message, options) => {
      reads.push(plain([id,message,options]));
      return false;
    },
    update: async (...args) => {writes.push(['tab', ...plain(args)]);}
  };
  const windows = {
    getLastFocused:async()=>({id:3}),
    update: async (...args) => {writes.push(['window', ...plain(args)]);},
    create: async options => {writes.push(['create', plain(options)]);}
  };
  let timer = 0;
  vm.runInNewContext(read('navigate.js'), {
    URL, chrome:{runtime,tabs,windows},
    setTimeout(cb, delay) {timers.set(++timer, {cb, delay});return timer;},
    clearTimeout(id) {timers.delete(id);}
  });
  assert.equal(ports.length, 1);
  assert.equal(ports[0].name, 'org.zocko.web');
  return {
    ports, port:ports[0], writes, timers, reads, tabs, windows, runtime,
    expire() {
      assert.equal(timers.size, 1);
      const [[id, {cb, delay}]] = timers;
      timers.delete(id);
      cb();
      return delay;
    }
  };
}

async function test() {
  const manifest = JSON.parse(read('manifest.json'));
  assert.deepEqual(manifest.permissions, ['nativeMessaging']);
  assert(!manifest.host_permissions);
  assert(read('worker.js').includes("importScripts('navigate.js')"));
  const stream = setup();
  stream.runtime.onStartup.send();
  stream.port.onMessage.send({seq:1,url});
  stream.port.onDisconnect.send();
  stream.port.onMessage.send({ready:true});
  stream.port.onMessage.send({seq:2,url});
  await tick();
  assert.equal(stream.ports.length, 1);
  assert.equal(stream.timers.size, 0);
  assert.deepEqual(stream.port.replies, []);
  assert.deepEqual(stream.writes, []);

  const x = setup();
  x.port.onMessage.send({ready:true});
  let seq = 0;
  async function send(command, ok) {
    const n = ++seq;
    x.port.onMessage.send({seq:n, ...command});
    await tick();
    assert.deepEqual(x.port.replies.splice(0), [{seq:n,ok}]);
    assert.equal(x.timers.size, 0);
  }
  for (const bad of [null, true, [], 'file:///local', 'http://example.test/', 'https:///host',
                     'https://host:0/', 'https://host/%0a', 'https://host/%zz', 'https://me:password@host/', 'https://@host', 'https://host/foo bar',
                     'https://host/\n', 'https://host/ä', 'https://host/\\other', 'javascript:1',
                     'https://host/'+'a'.repeat(2048)]) await send({url:bad}, false);
  await send({url, other:true}, false);
  for (const bad of [-1,0,1.2,'1',Number.MAX_SAFE_INTEGER+1])
    x.port.onMessage.send({seq:bad,url});
  assert.deepEqual(x.reads, []);
  assert.deepEqual(x.writes, []);

  await send({url}, true);
  assert.deepEqual(x.reads, [{windowType:'normal'},[14,{sameUrl:url},{frameId:0}]]);
  const focus = [['window',3,{focused:true}], ['window',3,{state:'fullscreen'}]];
  assert.deepEqual(x.writes.splice(0), [['tab',14,{url,active:true}],...focus]);
  x.port.onMessage.send({seq,url});
  await tick();
  assert.deepEqual(x.port.replies.splice(0), [{seq,ok:false}]);
  assert.deepEqual(x.writes, []);

  // Reopening the exact same URL only refocuses the correct normal window.
  x.tabs.query = async () => [{windowId:4,id:1,active:true}, {...active,active:false,id:2}, active];
  x.tabs.sendMessage = async id => id === 14;
  await send({url}, true);
  assert.deepEqual(x.writes.splice(0), focus);
  x.tabs.query = async () => [{...active,incognito:true}];
  await send({url}, false);
  assert.deepEqual(x.writes, []);

  // A minimized download keeper is the last window. Create a full-size
  // window once, never a new tab in the keeper.
  x.tabs.query = async () => [];
  await send({url}, true);
  assert.deepEqual(x.writes.splice(0), [['create',{url,state:'fullscreen',type:'normal'}]]);
  x.tabs.query = async () => [active];
  x.tabs.get = async () => ({...active,active:false});
  await send({url}, false);
  x.tabs.get = async () => active;
  x.tabs.sendMessage = async () => { throw Error('internal page'); };
  x.tabs.update = async () => { throw Error('gone'); };
  await send({url}, false);
  assert.deepEqual(x.writes, []);

  // Timeout or disconnect must not turn a delayed query into a second launch.
  let resume;
  x.tabs.query = () => new Promise(resolve => { resume = resolve; });
  const slow = ++seq;
  x.port.onMessage.send({seq:slow,url});
  x.port.onMessage.send({seq:++seq,url});
  const delay = x.expire();
  assert(delay > 0 && delay < 1500);
  resume([]);
  await tick();
  assert.deepEqual(x.port.replies.splice(0), [{seq,ok:false},{seq:slow,ok:false}]);
  assert.deepEqual(x.writes, []);
  x.port.onMessage.send({seq:++seq,url});
  x.port.onDisconnect.send();
  resume([]);
  await tick();
  assert.deepEqual(x.port.replies, []);
  assert.deepEqual(x.writes, []);
  const first = x.expire();
  const next = x.ports[1];
  next.onMessage.send({ready:true});
  next.onDisconnect.send();
  assert(x.expire() > first);
  x.ports[2].onDisconnect.send();
  assert.equal(x.timers.size, 0);
}
test().then(()=>console.log('Native web navigation OK'), error=>{
  console.error(error); process.exitCode = 1;
});
