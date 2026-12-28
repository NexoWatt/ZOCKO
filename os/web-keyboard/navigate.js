'use strict';
// Commands originate only on the dedicated native port. Never relay a URL,
// title, form value or any other information about the current page to the OS.
(() => {
  function address(value) {
    if (typeof value !== 'string' || value.length > 2048 || /[^\x21-\x7e]|\\/.test(value) ||
        /%(?![0-9a-f]{2})|%(?:[01][0-9a-f]|7f)/i.test(value) ||
        !/^https:\/\/[^@/?#]+(?:[/?#]|$)/.test(value)) return;
    try {
      const url = new URL(value);
      if (url.protocol === 'https:' && url.port !== '0' && !url.username && !url.password) return url.href;
    } catch {}
  }

  async function navigate(url, active) {
    // The minimized download keeper and sign-in popups are not web windows.
    const all = await chrome.tabs.query({windowType:'normal'});
    if (!active()) return false;
    if (!all.length) {
      await chrome.windows.create({url, state:'fullscreen', type:'normal'});
      return true;
    }
    const selected = all.filter(t => t.active && !t.incognito);
    if (!selected.length) return false;
    let tab = selected[0];
    if (selected.length > 1) {
      const last = await chrome.windows.getLastFocused({windowTypes:['normal']});
      tab = selected.find(t => t.windowId === last.id);
    }
    if (!tab || !active()) return false;
    let same = false;
    try {
      same = await chrome.tabs.sendMessage(tab.id, {sameUrl:url}, {frameId:0}) === true;
    } catch {} // No content script on internal Chromium or network error pages.
    if (!active()) return false;
    const current = await chrome.tabs.get(tab.id);
    if (!active() || !current.active || current.windowId !== tab.windowId) return false;
    if (!same) await chrome.tabs.update(tab.id, {url,active:true});
    if (!active()) return false;
    await chrome.windows.update(tab.windowId, {focused:true});
    if (!active()) return false;
    await chrome.windows.update(tab.windowId, {state:'fullscreen'});
    return true;
  }

  let started = false, backoff = 1000;
  function connect() {
    let port;
    try { port = chrome.runtime.connectNative('org.zocko.web'); } catch { return; }
    let ready = false, closed = false, busy = false, lastSeq = 0;
    port.onDisconnect.addListener(() => {
      void chrome.runtime.lastError;
      closed = true;
      // The host rejects Luna and Xbox profiles before the initial handshake.
      if (ready) {
        setTimeout(connect, backoff);
        backoff = Math.min(16000, backoff * 2);
      }
    });
    function reply(seq, ok) {
      if (!closed) {
        try { port.postMessage({seq,ok}); } catch {}
      }
    }
    port.onMessage.addListener(command => {
      if (closed) return;
      if (!ready) {
        ready = command?.ready === true && Object.keys(command).length === 1;
        return;
      }
      const seq = command?.seq;
      if (!Number.isSafeInteger(seq) || seq < 1) return;
      if (seq <= lastSeq) return reply(seq, false);
      lastSeq = seq;
      const url = address(command.url);
      if (busy || !url || Object.keys(command).length !== 2) return reply(seq, false);
      busy = true;
      let done = false;
      const finish = ok => {
        if (done) return;
        done = true;
        clearTimeout(timeout);
        busy = false;
        if (ok) backoff = 1000;
        reply(seq, ok);
      };
      // Allow enough time for the native host's 1.5 s acknowledgment.
      // Check the deadline even if Chromium has deferred the worker's timer.
      const deadline = Date.now() + 1100;
      const timeout = setTimeout(() => finish(false), 1100);
      navigate(url, () => !closed && !done && Date.now() < deadline).then(finish, () => finish(false));
    });
  }
  // Start also on a profile restart before the first keyboard interaction.
  function start() {
    if (started) return;
    started = true;
    connect();
  }
  chrome.runtime.onStartup.addListener(start);
  start();
})();
