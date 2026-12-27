'use strict';
// The Chromium download manager owns the request even after the last visible
// tab closes. No new request, URL, cookie, host access or debugger is needed.
const page = chrome.runtime.getURL('transfer.html');
const transient = new Set(['NETWORK_FAILED', 'NETWORK_TIMEOUT', 'NETWORK_DISCONNECTED',
                           'NETWORK_SERVER_DOWN', 'SERVER_CONTENT_LENGTH_MISMATCH']);
const waiting = new Map();
let opening = 0;
let jobs = Promise.resolve();

async function keepAlive() {
  const active = waiting.size || (await chrome.downloads.search({state:'in_progress', limit:1})).length;
  const windows = await chrome.runtime.getContexts({contextTypes:['TAB'], documentUrls:[page]});
  if (active && !windows.length && Date.now() >= opening) {
    // Avoid duplicates before the first page finishes loading.
    opening = Date.now() + 5000;
    await chrome.windows.create({url:page, type:'popup', focused:false, state:'minimized'});
  } else if (!active && windows.length) {
    // Only the extension page can close itself. Never remove a user's tab.
    await chrome.runtime.sendMessage('idle');
  }
}

async function resumable(id) {
  const [item] = await chrome.downloads.search({id});
  return item?.state === 'interrupted' && item.canResume && !item.paused &&
         item.danger === 'safe' && transient.has(item.error);
}

async function changed(id, state) {
  clearTimeout(waiting.get(id));
  waiting.delete(id);
  const key = 'attempt-' + id;
  if (state === 'interrupted' && await resumable(id)) {
    // A worker can be unloaded while the next transfer is running. Preserve
    // only a bounded attempt count in RAM, never the download data.
    const count = (await chrome.storage.session.get(key))[key] || 0;
    if (count < 2) {
      await chrome.storage.session.set({[key]:count + 1});
      const timer = setTimeout(() => schedule(async () => {
        if (waiting.get(id) !== timer) return;
        waiting.delete(id);
        if (await resumable(id)) await chrome.downloads.resume(id);
      }), count ? 8000 : 2000);
      waiting.set(id, timer);
    }
  } else if (state !== 'in_progress') {
    await chrome.storage.session.remove(key);
  }
}

function schedule(action) {
  // Serialize simultaneous start/finish events across tabs. Native downloads
  // still run in parallel. A failed resume must not strand the helper window.
  jobs = jobs.then(async () => {
    try { if (action) await action(); }
    finally { await keepAlive(); }
  }).catch(() => {}); // Never log a browser exception containing a private URL.
}

chrome.downloads.onCreated.addListener(() => schedule());
chrome.downloads.onChanged.addListener(({id, state}) => {
  if (state) schedule(() => changed(id, state.current));
});
chrome.downloads.onErased.addListener(id => schedule(() => changed(id, 'erased')));
chrome.runtime.onStartup.addListener(() => schedule());
chrome.runtime.onMessage.addListener((message, sender) => {
  if (sender.url === page && message === 'ready') {
    opening = 0;
    schedule();
  }
});
