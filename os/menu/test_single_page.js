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
const microsoft = ['https://login.live.com','https://account.live.com',
  'https://login.microsoftonline.com','https://account.xbox.com'];
const loginFrames = manifest.content_scripts.find(s=>s.js.includes('page.js') && s.all_frames);
assert.deepEqual(loginFrames.matches,microsoft.map(origin=>origin+'/*'));
assert.equal(loginFrames.world,'MAIN');
assert.equal(loginFrames.run_at,'document_start');
for (const match of loginFrames.matches) assert(script.exclude_matches.includes(match));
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
  let confirm=true, activated, nativeOK=true;
  const checks=[];
  const chrome = {
    runtime: {
      id:'self', onMessage:{addListener(cb){receiver=cb;}},
      sendNativeMessage: async (name, data) => {
        if(!nativeOK)assert.equal(checks.at(-1)[1],'frameTyping');
        messages.push([name,JSON.stringify(data)]);return nativeOK;
      }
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
  messages.length=0;
  const xbox='https://www.xbox.com';
  const dialog={...account,origin:xbox,url:xbox+'/de-DE/play'};
  for(const bad of [{frameId:2},{origin:'null'},{documentId:''},{id:'other'},
                     {url:xbox+'.invalid/play'},{url:xbox+':8080/'},{url:'http://www.xbox.com/'}])
    assert.equal(await send('dialog',{...dialog,...bad}),false);
  for(confirm of [false,'stale','switched'])assert.equal(await send('dialog',dialog),false);
  confirm=true;
  tab.active=true;
  assert(await send('dialog',dialog));
  assert.deepEqual(checks.at(-1),[1,'confirmDialog','login',0]);
  assert(await send('dismissed',dialog));
  assert.deepEqual(checks.at(-1),[1,'confirmDismissed','login',0]);
  const ms='https://account.microsoft.com';
  assert(await send('auth',{...account,origin:ms,url:ms+'/private'}));
  assert.deepEqual(messages,[['org.zocko.keyboard','{"dlog":true}'],
    ['org.zocko.keyboard','{"done":true}'],['org.zocko.keyboard','{"auth":true}']]);
  messages.length=0;
  assert(await send('show',account));
  assert.deepEqual(checks.at(-1),[1,'confirmGoogleMail','login',0]);
  assert.equal(await send('show',{...account,url:origin+'.invalid/'}),false);
  assert.deepEqual(messages,[['org.zocko.keyboard','{"mail":true}']]);
  const iframe={...account,frameId:2};
  assert(await send('show',iframe));
  assert.deepEqual(checks.at(-1),[1,'frameTyping',undefined,0]);
  assert.equal(await send('hide',{...iframe,documentId:'other'}), false);
  assert(await send('hide',iframe));
  assert.deepEqual(checks.at(-1),[1,'frameDone',undefined,0]);
  assert.equal(await send('frameRemoved',iframe),false);
  assert.equal(await send('frameRemoved',account),false);
  assert(await send('frameRemoved',dialog));
  // Park the parent even if only the manual keyboard is available. A late
  // blur must not release a newer document or close the manual keyboard.
  const identity={...iframe,origin:microsoft[0],url:microsoft[0]+'/'};
  const newer={...identity,documentId:'newer'};
  nativeOK=false;
  messages.length=0;
  assert.equal(await send('show',identity),false);
  assert.equal(await send('show',newer),false);
  assert.equal(await send('frameDone',identity),false);
  assert.equal(await send('frameDone',{...newer,frameId:3}),false);
  assert.equal(await send('frameDone',{...newer,origin:'null'}),false);
  assert.equal(await send('frameDone',newer),true);
  assert.deepEqual(checks.at(-1),[1,'frameDone',undefined,0]);
  assert.equal(await send('frameDone',newer),false);
  assert.deepEqual(messages.map(x=>x[1]),['{"show":true}','{"show":true}']);
  nativeOK=true;
  assert(await send('show',identity));
  assert.equal(await send('frameDone',identity),false);
  assert(await send('hide',identity));
  assert.deepEqual(checks.at(-1),[1,'frameDone',undefined,0]);
  tab.active=false;
  assert.equal(await send('frameRemoved',dialog),false);
}
keyboard().then(()=>console.log('Single-page navigation and keyboard bridge OK'), error=>{
  console.error(error); process.exitCode = 1;
});

// Both the Xbox client and ZOCKO's keyboard use the same physical controller.
// Keep player slots, swallow the final held press and restore native objects.
function xboxPads(origin, pathname = '/', amazonLogin = false) {
  const handles = new Map(), state = {now:1, focus:true};
  const page = {addEventListener(key,fn) { handles.set(key,fn); }, open() {}};
  page.top = page;
  const pads = [null, {id:'Pad', index:1, connected:true, mapping:'standard',
    buttons:[{pressed:true, value:1}], axes:[1, 0]}, null, null];
  const native = function () { assert.equal(this,nav); return pads; };
  const nav = {getGamepads:native};
  const doc = {hidden:false, hasFocus:()=>state.focus};
  vm.runInNewContext(read('page.js'), {
    window:page, navigator:nav, location:{origin,pathname}, performance:{now:()=>state.now},
    document:doc, HTMLFormElement:class {}
  });
  const held = () => {
    const sample = nav.getGamepads();
    assert.equal(sample.length,4);
    assert.equal(sample[0],null);
    assert.equal(sample[1].index,1);
    assert.equal(sample[1].connected,true);
    assert.equal(sample[1].buttons[0].pressed,false);
    assert.equal(sample[1].axes[0],0);
    assert.equal(pads[1].buttons[0].pressed,true);
  };
  if (!microsoft.includes(origin) && !amazonLogin &&
      origin !== 'https://www.xbox.com' && origin !== 'https://play.xbox.com') {
    assert.equal(nav.getGamepads,native);
    return;
  }
  assert.equal(nav.getGamepads(),pads);
  const event = name => handles.get(name)({target:page});
  // The keyboard may be open manually without a native show acknowledgement.
  for (let i=0;i<6;i++) {
    const target = {tagName:'INPUT',type:'text',maxLength:1,get value(){assert.fail('read field')}};
    doc.activeElement = target;
    handles.get('focusin')({target,isTrusted:true});
    state.now += 750;
    held();
  }
  doc.activeElement = null;
  held();
  state.now += 451;
  // Stick drift expires but a long confirmation press never reaches the page.
  assert.equal(nav.getGamepads()[1].axes[0],1);
  assert.equal(nav.getGamepads()[1].buttons[0].pressed,false);
  pads[1].buttons.push({pressed:true, value:1});
  pads[2] = {...pads[1], index:2};
  assert.equal(nav.getGamepads()[1].buttons[1].pressed,true);
  assert.equal(nav.getGamepads()[2],pads[2]);
  pads[2]=null;
  pads[1].buttons.pop();
  pads[1].buttons[0].pressed=false;
  assert.equal(nav.getGamepads(),pads);
  pads[1].buttons[0].pressed=true;
  assert.equal(nav.getGamepads(),pads);
  const inner = {tagName:'INPUT',type:'text',inputMode:'numeric'};
  doc.activeElement = {shadowRoot:{activeElement:inner}};
  handles.get('focusin')({target:doc.activeElement,isTrusted:true,composedPath:()=>[inner,doc.activeElement]});
  held();
  state.now += 800;
  held();
  doc.activeElement = null;
  event('zocko-dialog-park');
  event('zocko-pad-park');
  held();
  event('zocko-pad-resume');
  state.now += 5000;
  held();
  event('zocko-dialog-resume');
  held();
  pads[1].buttons[0].pressed=false;
  pads[1].axes[0]=0;
  assert.equal(nav.getGamepads(),pads);
  state.focus=false;
  pads[1].buttons[0].pressed=true;
  held();
  state.focus=true;
  held();
  state.now += 451;
  assert.equal(nav.getGamepads()[1].buttons[0].pressed,false);
  pads[1].buttons[0].pressed=false;
  assert.equal(nav.getGamepads(),pads);
  pads[1].buttons[0].pressed=true;
  doc.activeElement = {tagName:'IFRAME'};
  event('zocko-frame-park');
  held();
  // A removed sign-in iframe cannot leave gameplay permanently muted.
  doc.activeElement = null;
  pads[1].buttons[0].pressed=false;
  assert.equal(nav.getGamepads(),pads);
  pads[1].buttons[0].pressed=true;
  event('blur');
  held(); // no background polling while a popup was open
}
for (const origin of ['https://www.xbox.com','https://play.xbox.com',...microsoft,
    'https://www.xbox.com.example.org','http://www.xbox.com','https://accounts.google.com',
    'https://login.live.com.invalid','http://login.live.com','https://login.live.com:4433',
    'https://luna.amazon.de']) xboxPads(origin);
for (const origin of ['https://www.amazon.de','https://www.amazon.com']) {
  for (const path of ['/ap/cvf','/ap/mfa/step','/ap/signin']) xboxPads(origin,path,true);
  for (const path of ['/cart','/ap/mfa-other']) xboxPads(origin,path);
}
xboxPads('https://www.amazon.com.invalid','/ap/mfa');
// The frame injection must never rewrite the frame's links or forms.
const embedded={top:{},open(){},addEventListener(key){assert(!['click','submit'].includes(key))}};
const originalOpen=embedded.open;
vm.runInNewContext(read('page.js'),{window:embedded,navigator:{getGamepads(){return []}},
  location:{origin:microsoft[0]}});
assert.equal(embedded.open,originalOpen);
