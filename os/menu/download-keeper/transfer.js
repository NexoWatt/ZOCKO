'use strict';
chrome.runtime.onMessage.addListener((message, sender) => {
  if (sender.id === chrome.runtime.id && message === 'idle') window.close();
});
chrome.runtime.sendMessage('ready').catch(() => {});
