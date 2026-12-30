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
let owner, pending=Promise.resolve();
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
const loginOrigins=new Set(['https://accounts.google.com','https://login.live.com',
  'https://account.live.com','https://login.microsoftonline.com','https://account.xbox.com']);
async function loginRequest({tab,frameId,documentId,origin,url}) {
  if(!Number.isInteger(frameId)||frameId<0||typeof documentId!=='string'||!documentId||!loginOrigins.has(origin))return false;
  const page=new URL(url);
  if(page.protocol!=='https:'||page.origin!==origin||page.username||page.password||
     !await foreground(tab)||
     await chrome.tabs.sendMessage(tab.id,'confirmLogin',{documentId,frameId})!==true||
     !await foreground(tab))return false;
  return keyboard({auth:true});
}
async function fieldRequest(message,sender) {
  const {tab,documentId,frameId}=sender;
  if(typeof documentId!=='string'||!documentId||!Number.isInteger(frameId)||frameId<0)return false;
  if(message==='hide') {
    if(owner && (owner.tab!==tab.id||owner.window!==tab.windowId||
        owner.documentId!==documentId||owner.frameId!==frameId))return false;
    if(!await foreground(tab))return false;
    owner=undefined;
    return keyboard({hide:true});
  }
  // Ask the isolated content script, never page JS. Do not query field values,
  // URLs, titles, or the document's contents. Navigation invalidates documentId.
  if(!await foreground(tab)||
     await chrome.tabs.sendMessage(tab.id,'confirmField',{documentId,frameId})!==true||
     !await foreground(tab))return false;
  const accepted=await keyboard({show:true});
  if(accepted===true)owner={tab:tab.id,window:tab.windowId,documentId,frameId};
  return accepted;
}

chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  if(sender.id!==chrome.runtime.id||!sender.tab?.active)return;
  const tab=sender.tab;
  const steam=steamRequest(message,sender);
  if(!steam&&!['show','hide','menu','auth'].includes(message))return;
  queue(async()=>{
    if(message==='auth')return loginRequest(sender);
    if(message==='show'||message==='hide')return fieldRequest(message,sender);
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
