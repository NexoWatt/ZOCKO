// Isolated, top-level Play tab. The only possible request is a local review
// of the Linux edition. Leave Google's controls, forms and handlers alone.
(() => {
  'use strict';
  if (window !== window.top || location.origin !== 'https://play.google.com') return;
  function supported() {
    const page = new URL(location.href);
    const ids = page.searchParams.getAll('id');
    return page.origin === 'https://play.google.com' && !page.username && !page.password &&
      page.pathname === '/store/apps/details' && ids.length === 1 && ids[0] === 'org.openttd.sdl';
  }

  let pending = false, dismissed = false;
  const host = document.createElement('aside');
  const root = host.attachShadow({mode:'closed'});
  const css = new CSSStyleSheet();
  css.replaceSync(`
    :host{all:initial;position:fixed;inset:auto 2vw 3vh auto;z-index:2147483646}
    div{display:flex;flex-wrap:wrap;align-items:center;gap:.55em;max-width:92vw;
        padding:.58em .76em;font:600 clamp(15px,1.3vw,48px)/1.3 system-ui,sans-serif;
        background:#111827;color:white;border:1px solid #536585;border-radius:1em;
        box-shadow:0 .25em 1.1em #0005}
    button{min-height:44px;font:inherit;border:0;border-radius:.65em;padding:.7em 1em;
           color:#101522;background:#dfff54;cursor:pointer}
    button:last-child{padding:.7em;min-width:44px;color:white;background:#2c3548}
    button:focus-visible,button:hover{outline:3px solid white;outline-offset:1px}
    span{font-size:.92em}
  `);
  root.adoptedStyleSheets = [css];
  const row = document.createElement('div');
  const open = document.createElement('button');
  open.type = 'button';
  open.textContent = 'ZOCKO · Linux-Version';
  const status = document.createElement('span');
  status.setAttribute('role','status');
  const label = 'OpenTTD auf diesem Gerät prüfen';
  const close = document.createElement('button');
  close.type = 'button';
  close.textContent = '✕';
  close.setAttribute('aria-label','ZOCKO-Hinweis ausblenden');
  row.append(open,status,close);
  root.append(row);

  function sync() {
    if (!supported()) {
      host.remove();
      pending = dismissed = false;
    } else if (!dismissed && document.body && !host.isConnected) {
      status.textContent = label;
      document.body.prepend(host);
    }
  }
  // The storefront can switch from search results to a product without a reload.
  window.navigation?.addEventListener('currententrychange', sync);
  window.navigation?.addEventListener('navigatesuccess', sync);
  window.addEventListener('popstate', sync);
  window.addEventListener('pageshow', sync);
  sync();

  function active() {
    return host.isConnected && supported() && document.hasFocus() && document.visibilityState === 'visible';
  }
  function trusted(e) {
    return e.isTrusted && e.button === 0 && !e.defaultPrevented && !e.altKey &&
      !e.ctrlKey && !e.metaKey && !e.shiftKey && active();
  }
  chrome.runtime.onMessage.addListener((message,sender,reply)=>{
    if (sender.id === chrome.runtime.id && message === 'confirm-play-openttd') reply(pending && active());
  });
  open.addEventListener('click',async e=>{
    if (pending || !trusted(e)) return;
    e.preventDefault();
    e.stopPropagation();
    pending = true;
    status.textContent = 'Öffne ZOCKO …';
    let ok = false;
    try { ok = await chrome.runtime.sendMessage('play-openttd'); } catch {}
    pending = false;
    status.textContent = ok === true ? label : 'ZOCKO ist gerade nicht erreichbar.';
  });
  close.addEventListener('click',e=>{
    if (!trusted(e)) return;
    e.preventDefault();
    e.stopPropagation();
    dismissed = true;
    host.remove();
  });
})();
