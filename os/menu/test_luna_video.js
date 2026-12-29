'use strict';
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const assert=require('node:assert/strict');
const read=f=>fs.readFileSync(path.join(__dirname,'../luna-video',f),'utf8');

async function check(){
  const manifest=JSON.parse(read('manifest.json'));
  assert.deepEqual(manifest.permissions,['storage']);
  assert.equal(manifest.host_permissions,undefined);
  assert.deepEqual(manifest.content_scripts,[{matches:['https://luna.amazon.de/*','https://luna.amazon.com/*'],
    js:['video.js'],run_at:'document_start'}]);
  new vm.Script(read('video.js'));
  const storage=()=>{
    const store={};
    return {get:async k=>({[k]:store[k]}),set:async update=>Object.assign(store,update),store};
  };
  const host='https://luna.amazon.de',other='https://luna.amazon.com';
  const page='/settings?subNav=audio_video_quality#zocko-hd';
  const game='/game/example/B012345678';
  const local=storage(),session=storage();
  let listener, now=19000;
  const chrome={storage:{local,session},runtime:{id:'local',onMessage:{addListener:cb=>listener=cb}}};
  vm.runInNewContext(read('worker.js'),{chrome,URL,Date:{now:()=>now}});
  const send=(action,url,tab=77,fields={})=>new Promise(resolve=>{
    assert.equal(listener(action,{id:'local',frameId:0,tab:{id:tab,active:true},url,...fields},resolve),true);
  });
  for(const url of ['http://luna.amazon.de/',host+'.example/',host+'/?key=1',host+'/game/a#private',
        host+'/play/a',host+'/settings',host+'/game/test/xyz',host+'//other.example/',
        'https://name@luna.amazon.de/',host+':123/',host+page,host+'/game/a%2Fb']){
    assert.equal(await send('start',url),null);
  }
  for(const fields of [{frameId:7},{id:'other'},{tab:{id:77,active:false}}]){
    assert.equal(await send('start',host+'/',77,fields),null);
  }
  assert.equal(await send('phase',host+page),null);
  assert.equal(await send('ready',host+game),true);
  assert.deepEqual(await Promise.all([send('start',host+game),send('start',host+'/',8)]),[page,null]);
  for(const action of ['phase','verify','confirmed','unavailable']){
    assert.equal(await send(action,host+page,8),null);
    assert.equal(await send(action,other+page),null);
    assert.equal(await send(action,host+game),null);
  }
  assert.equal(await send('phase',host+page),'open');
  assert.equal(await send('verify',host+page),true);
  assert.equal(await send('verify',host+page),null);
  assert.equal(await send('phase',host+page),'verify');
  assert.equal(await send('confirmed',host+page),game);
  assert.equal(await send('confirmed',host+page),null);
  assert.deepEqual(local.store,{'luna.amazon.de':true});
  assert.ok(!JSON.stringify(session.store).includes(game));
  delete session.store['luna.amazon.de'];
  assert.equal(await send('ready',host+game),null);
  assert.equal(await send('start',host+game),null);
  assert.equal(await send('start',other+'/'),page);
  assert.equal(await send('unavailable',other+page),'/');
  assert.equal(await send('start',other+'/'),null);
  delete session.store['luna.amazon.com'];
  assert.equal(await send('start',other+'/'),page);
  now+=61000;
  assert.equal(await send('phase',other+page),null);
  assert.equal(await send('confirmed',other+page),null);
  assert.deepEqual(local.store,{'luna.amazon.de':true});
  console.log('OK · Luna video setup, origin, active tab, deep links, expiry, retry and manual override');
}
check().catch(err=>{console.error(err);process.exitCode=1});
