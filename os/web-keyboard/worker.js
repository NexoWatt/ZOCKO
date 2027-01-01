'use strict';
importScripts('navigate.js');

function steamRequest(message, sender) {
  const id = message?.steam;
  if (typeof id !== 'string' || Object.keys(message).length !== 1 || sender.frameId !== 0 ||
      !/^[1-9][0-9]{0,9}$/.test(id) || Number(id) >= 4294967295) return false;
  try {
    const page = new URL(sender.url);
    return page.origin === 'https://store.steampowered.com' && !page.username && !page.password &&
      page.pathname.startsWith('/app/' + id + '/');
  } catch { return false; }
}

// Keep at most one owner in the worker's memory. A late blur in a login
// iframe must never dismiss a newer request from another document.
let owner, frameGuard, pending=Promise.resolve();
function queue(task) {
  const operation=pending.then(task);
  pending=operation.catch(()=>false);
  return pending;
}
async function foreground(tab) {
  const [window,current]=await Promise.all([chrome.windows.get(tab.windowId),chrome.tabs.get(tab.id)]);
  return window.focused && current.active && current.windowId===tab.windowId;
}
function keyboard(payload) {
  return chrome.runtime.sendNativeMessage('org.zocko.keyboard',payload);
}
// Use Chromium's sender metadata and re-confirm the same live document.
// Only the fixed mode hint crosses the native boundary.
const microsoft=new Set(['https://login.live.com','https://account.live.com',
  'https://login.microsoftonline.com','https://account.xbox.com']);
const loginOrigins=new Set(['https://accounts.google.com',...microsoft,
  'https://account.microsoft.com','https://support.microsoft.com','https://privacy.microsoft.com',
  'https://www.microsoft.com','https://support.xbox.com']);
const xboxOrigins=new Set(['https://www.xbox.com','https://play.xbox.com']);
// A sign-in iframe's DOM events do not reach the Xbox page. Relay just
// the keyboard state. The receiving content script checks its own origin.
async function frameHint({tab,frameId,origin},visible) {
  if(frameId>0 && (loginOrigins.has(origin)||xboxOrigins.has(origin))) {
    try { await chrome.tabs.sendMessage(tab.id,visible?'frameTyping':'frameDone',{frameId:0}); }
    catch {} // Top document navigated or has no content script.
  }
}
async function modeRequest(message,{tab,frameId,documentId,origin,url}) {
  const login=message==='auth';
  if(!Number.isInteger(frameId)||frameId<0||typeof documentId!=='string'||!documentId||
     !(login?loginOrigins.has(origin):frameId===0&&xboxOrigins.has(origin)))return false;
  const page=new URL(url);
  const confirm=login?'confirmLogin':message==='dialog'?'confirmDialog':'confirmDismissed';
  if(page.protocol!=='https:'||page.origin!==origin||page.username||page.password||
     !await foreground(tab)||
     await chrome.tabs.sendMessage(tab.id,confirm,{documentId,frameId})!==true||
     !await foreground(tab))return false;
  return keyboard(login?{auth:true}:message==='dialog'?{dlog:true}:{done:true});
}
async function fieldRequest(message,sender) {
  const {tab,documentId,frameId}=sender;
  if(typeof documentId!=='string'||!documentId||!Number.isInteger(frameId)||frameId<0)return false;
  const sameFrame=state=>state && state.tab===tab.id && state.window===tab.windowId &&
    state.documentId===documentId && state.frameId===frameId;
  if(message==='frameDone') {
    // Release only an unacknowledged show from the exact same document.
    // Never dismiss a manual keyboard or a newer iframe's controls.
    if(!sameFrame(frameGuard)||!microsoft.has(sender.origin))return false;
    frameGuard=undefined;
    await frameHint(sender,false);
    return true;
  }
  if(message==='hide') {
    if(owner && !sameFrame(owner))return false;
    if(!await foreground(tab))return false;
    owner=undefined;
    if(sameFrame(frameGuard))frameGuard=undefined;
    const hidden=await keyboard({hide:true});
    if(!frameGuard)await frameHint(sender,false);
    return hidden;
  }
  // Ask the isolated content script, never page JS. Do not query field values,
  // URLs, titles, or the document's contents. Navigation invalidates documentId.
  if(!await foreground(tab)||
     await chrome.tabs.sendMessage(tab.id,'confirmField',{documentId,frameId})!==true||
     !await foreground(tab))return false;
  let mail=false;
  if(sender.origin==='https://accounts.google.com') {
    const page=new URL(sender.url);
    if(page.origin!==sender.origin||page.username||page.password)return false;
    mail=await chrome.tabs.sendMessage(tab.id,'confirmGoogleMail',{documentId,frameId})===true;
    if(!await foreground(tab))return false;
  }
  const current={tab:tab.id,window:tab.windowId,documentId,frameId};
  // Park the outer Xbox page before native startup. The physical pad also
  // belongs to a manually opened keyboard when auto-show is unavailable.
  const early=frameId>0 && microsoft.has(sender.origin);
  if(early)frameGuard=current;
  const parked=early && frameHint(sender,true);
  const accepted=await keyboard(mail?{mail:true}:{show:true});
  if(accepted===true) {
    owner=current;
    frameGuard=undefined;
    if(!early)await frameHint(sender,true);
  }
  if(parked)await parked;
  return accepted;
}

chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  if(sender.id!==chrome.runtime.id||!sender.tab?.active)return;
  const tab=sender.tab;
  const steam=steamRequest(message,sender);
  if(!steam&&!['show','hide','menu','auth','dialog','dismissed','frameRemoved','frameDone'].includes(message))return;
  queue(async()=>{
    if(message==='frameRemoved'){
      if(sender.frameId!==0||!xboxOrigins.has(sender.origin)||!await foreground(tab))return false;
      if(frameGuard?.tab===tab.id && frameGuard.window===tab.windowId)frameGuard=undefined;
      if(owner && owner.tab===tab.id && owner.window===tab.windowId && owner.frameId>0){
        owner=undefined;
        await keyboard({hide:true});
      }
      return foreground(tab);
    }
    if(message==='auth'||message==='dialog'||message==='dismissed')return modeRequest(message,sender);
    if(message==='show'||message==='hide'||message==='frameDone')return fieldRequest(message,sender);
    if(!await foreground(tab))return false;
    if(steam)return chrome.runtime.sendNativeMessage('org.zocko.steam',{steam:message.steam});
    return keyboard({menu:true});
  }).then(result=>reply(result===true));
  return true;
});

// A browser tab switch often leaves the X11 window itself unchanged.
chrome.tabs.onActivated?.addListener(({tabId,windowId})=>queue(async()=>{
  if(!owner||owner.window!==windowId||owner.tab===tabId)return;
  owner=undefined;
  if(await foreground({id:tabId,windowId}))await keyboard({hide:true});
}));
