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

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || !sender.tab?.active) return;
  const tab = sender.tab;
  const steam = steamRequest(message, sender);
  if (!steam && message !== 'show' && message !== 'menu') return;
  // No "tabs" permission. Only confirm foreground state before signalling.
  Promise.all([chrome.windows.get(tab.windowId), chrome.tabs.get(tab.id)])
    .then(([window, current]) => {
      if (!window.focused || !current.active || current.windowId !== tab.windowId) return false;
      if (steam) return chrome.runtime.sendNativeMessage('org.zocko.steam', {steam:message.steam});
      return chrome.runtime.sendNativeMessage('org.zocko.keyboard', message === 'menu' ? {menu:true} : {show:true});
    }).then(result => reply(result === true), () => reply(false));
  return true;
});
