'use strict';
// Local fixtures only. No account, store request or client action.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const assert = require('node:assert/strict');
const read = file => fs.readFileSync(path.join(__dirname, '../web-keyboard', file), 'utf8');
const plain = value => JSON.parse(JSON.stringify(value));
const tick = () => new Promise(resolve => setImmediate(resolve));
const url = 'https://store.steampowered.com/app/730/Example/';
const id = '730';
const manifest = JSON.parse(read('manifest.json'));
const native = JSON.parse(read('org.zocko.steam.json'));
assert.equal(native.name, 'org.zocko.steam');
assert.deepEqual(native.allowed_origins, JSON.parse(read('org.zocko.keyboard.json')).allowed_origins);
const script = manifest.content_scripts.find(s=>s.js.includes('steam.js'));
assert.deepEqual(script.matches, ['https://store.steampowered.com/app/*']);
assert(!script.all_frames);
assert(!script.world || script.world === 'ISOLATED');
assert.deepEqual(manifest.permissions, ['nativeMessaging']);
const playScript=manifest.content_scripts.find(s=>s.js.includes('play.js'));
assert.deepEqual(playScript.matches, ['https://play.google.com/*']);
assert(!playScript.all_frames);
assert.equal(playScript.world,'ISOLATED');

async function testWorker() {
  const calls = [];
  let listener, active = true, focused = true, fail = false, confirm = true;
  const tab = {id:5,windowId:3,active:true};
  const source = {url,id:'self',frameId:0,tab};
  const chrome = {
    runtime:{
      id:'self', onMessage:{addListener(cb){listener=cb;}},
      sendNativeMessage:async (name, data) => {
        if (fail) throw Error('unavailable');
        calls.push([name,plain(data)]);
        return true;
      }
    },
    tabs:{get:async()=>({...tab,active}),sendMessage:async (id,msg,opts)=>{
      assert.equal(id,tab.id);
      assert.equal(msg,'confirm-play-openttd');
      assert.deepEqual(plain(opts),{frameId:0,documentId:'play-doc'});
      return confirm;
    }},
    windows:{get:async()=>({focused})}
  };
  vm.runInNewContext(read('worker.js'), {chrome,URL,importScripts(){}});
  function send(message, overrides={}) {
    return new Promise(resolve=>{
      if (!listener(message, {...source,...overrides}, resolve)) resolve(false);
    });
  }
  for (const bad of [0,730,null,[], '0','0730','１２','+730','1e2','730/','4294967295','4294967296'])
    assert.equal(await send({steam:bad},{url:'https://store.steampowered.com/app/'+bad+'/'}), false);
  for (const bad of [{id:'other'},{frameId:1},{tab:{...tab,active:false}},{url:undefined},
                     {url:'http://store.steampowered.com/app/730/'},{url:url.replace('730','7300')},
                     {url:url.replace('store','notstore')},{url:url.replace('store','user@store')},
                     {url:url.replace('.com/', '.com.invalid/')},{url:url.replace('.com/', '.com:8080/')},
                     {url:url.replace('app/', 'sub/')}])
    assert.equal(await send({steam:id},bad), false);
  assert.equal(await send({steam:id,url}), false);
  focused=false;
  assert.equal(await send({steam:id}), false);
  focused=true; active=false;
  assert.equal(await send({steam:id}), false);
  active=true; fail=true;
  assert.equal(await send({steam:id}), false);
  fail=false;
  assert.equal(await send({steam:id}), true);
  assert.equal(await send({steam:'4294967294'},{url:url.replace(id,'4294967294')}), true);
  assert.deepEqual(calls, [
    ['org.zocko.steam',{steam:'730'}],
    ['org.zocko.steam',{steam:'4294967294'}]
  ]);
  const detail='https://play.google.com/store/apps/details?id=org.openttd.sdl';
  const play={url:detail,documentId:'play-doc'};
  const review='play-openttd';
  for(const bad of [{id:'other'},{frameId:1},{tab:{...tab,active:false}},{documentId:''},
       ...[detail.replace('https','http'),detail.replace('play.','play.evil.'),
           detail.replace('play.','user@play.'),detail.replace('.com/', '.com:8080/'),
           detail.replace('details','details/'),detail+'.other',detail+'&id=org.openttd.sdl',
           detail.replace('?id','#id'),url].map(url=>({url}))])
    assert.equal(await send(review,{...play,...bad}),false);
  for(const invalid of [{play:'openttd'},'play-other',review+':launch'])
    assert.equal(await send(invalid,play),false);
  focused=false; assert.equal(await send(review,play),false);
  focused=true; active=false; assert.equal(await send(review,play),false);
  active=true; confirm=false; assert.equal(await send(review,play),false);
  assert.equal(calls.length,2);
  confirm=true;
  assert.equal(await send(review,{...play,url:detail+'&hl=de&token=private#example'}),true);
  assert.deepEqual(calls.slice(2),[['org.zocko.steam',{play:'openttd'}]]);
}

class Element {
  constructor() {this.style={}; this.events={};}
  attachShadow() {return this.shadow = new Element();}
  append(...children) {this.children=children;}
  prepend(child) {this.first=child;}
  setAttribute(name, value) {this[name]=value;}
  getAttribute(name) {return this[name] ?? null;}
  addEventListener(name, fn) {this.events[name]=fn;}
  closest(query) {return query==='form' ? this.form : this.purchase;}
  remove() {this.removed=true;}
}
class Anchor extends Element {}
class Button extends Element {}
function page(href=url, child=false) {
  const window = new Element(), body = new Element(), calls=[];
  window.top = child ? {} : window;
  const document = {
    visibilityState:'visible', hasFocus:()=>true, body, getElementById:()=>null,
    createElement:tag=>tag==='button' ? new Button() : new Element()
  };
  const chrome = {runtime:{sendMessage:async msg=>{calls.push(plain(msg));return true;}}};
  vm.runInNewContext(read('steam.js'), {
    window,document,location:new URL(href),chrome,HTMLAnchorElement:Anchor,
    HTMLButtonElement:Button,CSSStyleSheet:class{replaceSync(){}}
  });
  return {window,document,host:body.first,calls};
}
function click(element, target, overrides={}) {
  let prevented=false;
  element.events.click({
    button:0, isTrusted:true, preventDefault(){prevented=true;},
    stopImmediatePropagation(){}, composedPath:()=>[target], ...overrides
  });
  return prevented;
}

async function testPage() {
  for (const bad of [url.replace('app/', 'news/'),url.replace(id,'0'),url.replace(id,'4294967295'),
                     url.replace('store.','cart.'),url.replace('https','http')])
    assert.equal(page(bad).host, undefined);
  assert.equal(page(url,true).host, undefined);
  const {window,document,host,calls}=page();
  const [open,close]=host.shadow.children[0].children;
  assert.equal(open.textContent,'In ZOCKO öffnen');
  click(close,close,{isTrusted:false});
  assert(!host.removed);
  for (const gesture of [{isTrusted:false},{button:1},{defaultPrevented:true},{ctrlKey:true}])
    assert(!click(open,open,gesture));
  document.visibilityState='hidden';
  assert(!click(open,open));
  document.visibilityState='visible';
  const link = new Anchor();
  link.purchase = true;
  for (const href of ['steam://run/730/foo','steam://run/731','steam://install/730?opt=1',
                      'steam://install/0730','javascript:AddToCart(730)','/login/','/checkout/',
                      "javascript:ShowGotSteamModal( 731, 'steam://run/731' )",
                      "javascript:ShowGotSteamModal( 730, 'steam://run/731' )",
                      "javascript:ShowGotSteamModal('steam://install/730', AddToCart(730))",
                      "javascript:ShowGotSteamModal('steam://run/730', 'Name', 'Play');Buy(730)"]) {
    link.href=href;
    assert(!click(window,link));
  }
  link.href='steam://run/730'; link.onclick='AddToCart(730)';
  assert(!click(window,link));
  link.onclick='';
  assert(!click(window,link,{isTrusted:false}));
  assert.deepEqual(calls,[]);
  assert(click(open,open));
  click(open,open); // Only one pending confirmation.
  await tick();
  assert.equal(calls.length,1);
  for (const href of ['steam://run/730','steam://install/730',
                      "javascript:ShowGotSteamModal( 730, 'steam://run/730' )",
                      "javascript:ShowGotSteamModal('steam://install/730',%20'Example',%20'Los')",
                      'javascript:ShowGotSteamModal( "steam://run/730", "Example", "Play" )']) {
    link.href=href;
    assert(click(window,link));
    await tick();
  }
  link.form=true;
  assert(!click(window,link));
  assert.deepEqual(calls, Array(6).fill({steam:'730'}));
  click(close,close);
  assert(host.removed);
}
Promise.all([testWorker(), testPage()]).then(()=>console.log('Steam and Google Play store hand-offs OK'), err=>{
  console.error(err); process.exitCode = 1;
});
