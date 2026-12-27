'use strict';
// Run the actual extension worker against controlled Chromium events.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, 'download-keeper');
const manifest = JSON.parse(fs.readFileSync(path.join(root, 'manifest.json')));
assert.deepEqual(manifest.permissions, ['downloads', 'storage']);
assert(!manifest.host_permissions && !manifest.content_scripts);
const code = fs.readFileSync(path.join(root, manifest.background.service_worker), 'utf8');
const records = new Map(), stats = {}, tabs = [], calls = [], timers = new Set();
const event = () => ({addListener(f){this.run=f}});
const chrome = {
  runtime:{
    getURL: name => 'chrome-extension://test/' + name,
    async getContexts({documentUrls}){return tabs.filter(t => documentUrls.includes(t.url))},
    async sendMessage(message){if(message==='idle')tabs.length=0},
    onMessage:event(),onStartup:event()
  },
  downloads:{
    onCreated:event(),onChanged:event(),onErased:event(),
    async search(query){
      if(query.id!==undefined)return [records.get(query.id)];
      return Array.from(records.values()).filter(r=>r.state===query.state).slice(0,query.limit);
    },
    async resume(id){calls.push(id); records.get(id).state='in_progress'}
  },
  windows:{async create(window){tabs.push(window)}},
  storage:{session:{async get(key){return {[key]:stats[key]}},
                    async set(data){Object.assign(stats,data)},async remove(key){delete stats[key]}}}
};
const sandbox = vm.createContext({chrome, setTimeout(fn){timers.add(fn);return fn},
  clearTimeout(fn){timers.delete(fn)}});
vm.runInContext(code,sandbox);
const flush = () => vm.runInContext('jobs',sandbox);
async function start(id) {
  records.set(id, {id,state:'in_progress',danger:'safe'});
  chrome.downloads.onCreated.run(records.get(id));
  await flush();
  if (tabs.length) chrome.runtime.onMessage.run('ready',tabs[0]);
  await flush();
}
async function set(id,state,data={}) {
  Object.assign(records.get(id), {state}, data);
  chrome.downloads.onChanged.run({id,state:{current:state}});
  await flush();
}
async function fail(id, data={}) {
  await set(id,'interrupted',{canResume:true,error:'NETWORK_DISCONNECTED', ...data});
}
async function advance() {
  for (const fn of timers) {timers.delete(fn);fn()}
  await flush();
}

(async()=>{
  await Promise.all([start(1),start(2)]);
  assert.equal(tabs.length,1);
  assert.equal(tabs[0].state,'minimized');
  assert.equal(tabs[0].focused,false);
  await set(1,'complete');
  assert.equal(tabs.length,1);
  await fail(2);
  assert.equal(timers.size,1);
  assert.equal(tabs.length,1);
  await advance();
  assert.deepEqual(calls,[2]);
  await fail(2);
  await advance();
  await fail(2);
  await advance();
  assert.deepEqual(calls,[2,2]);
  assert.equal(tabs.length,0);
  for(const params of [{error:'USER_CANCELED'}, {error:'FILE_NO_SPACE'}, {danger:'uncommon'},
                       {canResume:false}, {paused:true}]) {
    await start(3);
    await fail(3,params);
    await advance();
    assert.equal(tabs.length,0);
  }
  await start(4);
  await fail(4);
  records.get(4).error='USER_CANCELED'; // user cancelled during the delay
  await advance();
  assert.deepEqual(calls,[2,2]);
  assert.equal(tabs.length,0);
  await start(5);
  await fail(5);
  await set(5,'in_progress'); // Chromium resumed on its own
  await advance();
  assert.deepEqual(calls,[2,2]);
  await set(5,'complete');
  assert.equal(tabs.length,0);
  console.log('OK · ZOCKO Web background transfers and bounded resume');
})().catch(err=>{console.error(err);process.exitCode=1});
