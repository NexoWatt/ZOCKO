'use strict';
// Only a confirmed preference is persistent. Keep the public return path in
// extension session storage, bound to the initiating tab and origin. Never
// accept a destination, account identifier or query parameters from a message.
const settings='/settings?subNav=audio_video_quality#zocko-hd';
const sites=new Set(['https://luna.amazon.de','https://luna.amazon.com']);
const entry=path=>path==='/'||/^\/game\/[A-Za-z0-9_-]{1,100}(?:\/[A-Z0-9]{10})?\/?$/.test(path);

async function processRequest(action,sender){
  if(sender.id!==chrome.runtime.id||sender.frameId!==0||!sender.tab?.active||
     !Number.isInteger(sender.tab.id)||typeof sender.url!=='string')return;
  const u=new URL(sender.url);
  if(!sites.has(u.origin)||u.username||u.password)return;
  const key=u.hostname, tab=sender.tab.id, url=u.href.slice(u.origin.length);
  const {local,session}=chrome.storage;
  const pending=(await session.get(key))[key];
  if(action==='ready'||action==='start'){
    if(!entry(url)||pending||(await local.get(key))[key]===true)return;
    if(action==='ready')return true;
    await session.set({[key]:{tab,path:url,at:Date.now(),phase:'open'}});
    return settings;
  }
  if(url!==settings||pending?.tab!==tab||!entry(pending.path)||
     !Number.isSafeInteger(pending.at)||Date.now()-pending.at>60000||Date.now()<pending.at)return;
  if(action==='phase')return pending.phase;
  if(action==='verify'&&pending.phase==='open'){
    await session.set({[key]:{...pending,phase:'verify'}});
    return true;
  }
  if(action!=='confirmed'&&action!=='unavailable')return;
  // At most one attempt per browser session, even on an unsupported page.
  await session.set({[key]:{attempted:true}});
  if(action==='confirmed')await local.set({[key]:true});
  return pending.path;
}

// Serialize competing tabs so a second page cannot replace a pending return.
let queue=Promise.resolve();
chrome.runtime.onMessage.addListener((action,sender,reply)=>{
  queue=queue.then(()=>processRequest(action,sender)).then(value=>reply(value??null),()=>reply(null)).catch(()=>{});
  return true;
});
