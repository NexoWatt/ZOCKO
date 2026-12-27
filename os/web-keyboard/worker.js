chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message !== 'show' || sender.id !== chrome.runtime.id || !sender.tab?.active) return;
  const tab = sender.tab;
  // No "tabs" permission. Only confirm foreground state before signalling.
  Promise.all([chrome.windows.get(tab.windowId), chrome.tabs.get(tab.id)])
    .then(([window, current]) => {
      if (!window.focused || !current.active || current.windowId !== tab.windowId) return false;
      return chrome.runtime.sendNativeMessage('org.zocko.keyboard', {show:true});
    }).then(reply, () => reply(false));
  return true;
});
