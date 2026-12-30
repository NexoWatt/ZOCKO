'use strict';
// Offline contracts for the page-world navigation script and its isolated
// keyboard bridge. The actual Chromium clicks and POSTs run in test_web_keyboard.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const assert = require('node:assert/strict');
const read = file => fs.readFileSync(path.join(__dirname, '../web-keyboard', file), 'utf8');
const manifest = JSON.parse(read('manifest.json'));
const script = manifest.content_scripts.find(s => s.js.includes('page.js'));
assert.equal(script.world, 'MAIN');
assert.equal(script.run_at, 'document_start');
assert(!script.all_frames);
assert.deepEqual(script.matches, ['https://*/*','http://*/*']);
assert.deepEqual(manifest.permissions, ['nativeMessaging']);

const listeners = {}, calls = [], timers = [];
const window = {
  addEventListener(name, callback, capture) { assert(capture); listeners[name] = callback; },
  open(...args) { calls.push(args); return 'native'; }
};
const navigator = {userActivation:{isActive:true}};
const document = {
  baseURI: 'https://test.invalid/',
  querySelector() { return null; },
  querySelectorAll() { return [{name:'payment-frame'}]; }
};
class Anchor {
  constructor(target = '_blank') { this.target = target; this.href = '/store'; }
  hasAttribute(key) { return key in this; }
  getAttribute(key) { return this[key] ?? null; }
  setAttribute(key, value) { this[key] = value; }
  removeAttribute(key) { delete this[key]; }
}
vm.runInNewContext(read('page.js'), {
  window, navigator, document, URL, setTimeout: cb => timers.push(cb),
  HTMLAnchorElement: Anchor, HTMLAreaElement: class {}, HTMLFormElement: class {}
});
function checkOpen(url, target, features, redirect) {
  const result = window.open(url, target, features);
  assert.equal(result, redirect ? null : 'native');
  assert.deepEqual(calls.splice(0), [[url, redirect ? '_self' : target, features]]);
}
checkOpen('/store', '_blank', undefined, true);
checkOpen('https://store.steampowered.com/login/', 'shop', '', true);
checkOpen('/game', '', 'width=1024,height=600', true);
checkOpen('/oauth2/authorize', 'signin', 'popup', false);
checkOpen('/login', '_blank', 'width=640', false);
for (const url of ['https://accounts.google.com/AccountChooser','https://connect.ubisoft.com/#/login/', 'https://account.ubisoft.com/',
                   'https://account.xbox.com/', 'https://login.live.com/']) {
  checkOpen(url, 'signin', 'width=640,height=600', false);
  checkOpen(url, '_blank', 'noreferrer', true);
}
checkOpen('https://connect.ubisoft.com.example.org/#/login/', 'signin', '', true);
checkOpen('http://connect.ubisoft.com/#/login/', 'signin', '', true);
checkOpen('https://login.live.com/authorize', '_blank', 'noopener', true);
for (const target of ['_self','_parent','_top','payment-frame']) checkOpen('/store', target, '', false);
for (const url of ['', 'about:blank', 'data:,text', 'file:///local', 'https://name@test.invalid/'])
  checkOpen(url, '_blank', '', false);
navigator.userActivation.isActive = false;
checkOpen('/unrequested', '_blank', '', false);

const click = (node, defaultPrevented = false) => listeners.click({type:'click', defaultPrevented, composedPath:()=>[node]});
const link = new Anchor();
click(link);
assert.equal(link.target, '_self');
timers.shift()();
assert.equal(link.target, '_blank');
link.href = 'https://login.live.com/authorize';
click(link);
assert.equal(link.target, '_self');
link.target = 'changed-by-app';
timers.shift()();
assert.equal(link.target, 'changed-by-app');
link.relList = {contains: relation => relation === 'opener'};
click(link);
const named = Object.assign(new Anchor('signin'), {href:'https://connect.ubisoft.com/#/login/'});
click(named);
assert.equal(named.target, 'signin');
click(Object.assign(new Anchor(), {download:''}));
click(new Anchor(), true);
click(new Anchor('payment-frame'));
assert.equal(timers.length, 0);

async function keyboard() {
  let receiver;
  const messages = [];
  const tab = {id:1, active:true, windowId:3};
  const sender = {id:'self', tab:{...tab},frameId:2,documentId:'login'};
  let confirm=true, activated;
  const checks=[];
  const chrome = {
    runtime: {
      id:'self', onMessage:{addListener(cb){receiver=cb;}},
      sendNativeMessage: async (name, data) => {messages.push([name,JSON.stringify(data)]);return true;}
    },
    tabs:{get:async()=>tab,onActivated:{addListener(cb){activated=cb;}},
      sendMessage:async(id,message,options)=>{
        checks.push([id,message,options.documentId,options.frameId]);
        if(confirm==='stale')throw Error('navigated');
        if(confirm==='switched'){tab.active=false;return true;}
        return confirm;
      }},
    windows:{get:async()=>({focused:true})}
  };
  vm.runInNewContext(read('worker.js'), {chrome, URL, importScripts:file=>assert.equal(file,'navigate.js')});
  const send = (msg, source = sender) => new Promise(resolve => {
    if (!receiver(msg, source, resolve)) resolve(false);
  });
  assert.equal(await send('show',{...sender,documentId:undefined}),false);
  assert.equal(await send('show',{...sender,frameId:-1}),false);
  assert(await send('show'));
  assert.deepEqual(checks,[[1,'confirmField','login',2]]);
  assert.equal(await send('hide',{...sender,frameId:0}),false);
  assert.equal(await send('hide',{...sender,documentId:'old'}),false);
  // The next sign-in step may replace the document in the very same frame.
  const next={...sender,documentId:'password-step'};
  assert(await send('show',next));
  assert.equal(await send('hide'),false);
  assert(await send('hide',next));
  for(confirm of [false,'stale','switched'])assert.equal(await send('show'),false);
  assert.equal(tab.active,false);
  tab.active=true;
  confirm=true;
  assert(await send('show'));
  await activated({tabId:1,windowId:3});
  await activated({tabId:2,windowId:3});
  assert(await send('menu'));
  assert.equal(await send('menu',{...sender,id:'other'}), false);
  assert.equal(await send({menu:true}), false);
  assert.equal(await send('page'), false);
  tab.active = false;
  assert.equal(await send('show'), false);
  tab.active = true; tab.windowId++;
  assert.equal(await send('menu'), false);
  assert.deepEqual(messages, [
    ['org.zocko.keyboard','{"show":true}'],
    ['org.zocko.keyboard','{"show":true}'], ['org.zocko.keyboard','{"hide":true}'],
    ['org.zocko.keyboard','{"show":true}'], ['org.zocko.keyboard','{"hide":true}'],
    ['org.zocko.keyboard','{"menu":true}']
  ]);
  messages.length=0;
  tab.windowId--;
  const origin='https://accounts.google.com';
  const account={...sender,frameId:0,origin,url:origin+'/AccountChooser?private=1'};
  for(const bad of [{frameId:-1},{id:'other'},{documentId:''},{origin:'null'},
                     {url:origin+'.invalid/'},{url:origin+':8080/'},{url:'http://accounts.google.com/'},
                     {url:'https://user@accounts.google.com/'},{url:'https://login.live.com/'}])
    assert.equal(await send('auth',{...account,...bad}),false);
  assert.equal(await send({auth:true},account),false);
  for(confirm of [false,'stale','switched'])assert.equal(await send('auth',account),false);
  confirm=true;
  tab.active=true;
  assert(await send('auth',account));
  assert.deepEqual(checks.at(-1),[1,'confirmLogin','login',0]);
  assert.deepEqual(messages,[['org.zocko.keyboard','{"auth":true}']]);
}
keyboard().then(()=>console.log('Single-page navigation and keyboard bridge OK'), error=>{
  console.error(error); process.exitCode = 1;
});
