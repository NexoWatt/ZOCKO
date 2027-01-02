// Isolated world, top-level Steam store product pages only. Ask GALAXIO to
// present its own confirmation. No store API, purchases or automatic installs.
(() => {
  'use strict';
  function app() {
    if (location.origin !== 'https://store.steampowered.com' || location.username || location.password) return;
    const id = /^\/app\/([1-9][0-9]{0,9})\//.exec(location.pathname)?.[1];
    if (Number(id) < 4294967295) return id;
  }
  if (window !== window.top || !document.body || !app()) return;

  // Prefer inline placement so the button can never obscure a video, login
  // form or another Steam action. Keep it outside Steam's purchase form.
  const host = document.createElement('div');
  host.style.cssText = 'display:block;position:relative;clear:both;margin:0;padding:0';
  const root = host.attachShadow({mode:'closed'});
  const css = new CSSStyleSheet();
  css.replaceSync(`
    div{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:9px 12px;
        font:600 16px/1.3 system-ui,sans-serif;background:#101522;color:white}
    button{font:inherit;border:0;border-radius:10px;padding:10px 16px;cursor:pointer;
           min-height:44px;background:#efff3e;color:#101522}
    button:last-of-type{background:#2c3548;color:white;min-width:44px;padding:10px}
    button:focus-visible,button:hover{outline:3px solid white;outline-offset:1px}
    span{font-size:15px}
  `);
  root.adoptedStyleSheets = [css];
  const bar = document.createElement('div');
  const open = document.createElement('button');
  open.type = 'button';
  open.textContent = 'In GALAXIO öffnen';
  const close = document.createElement('button');
  close.type = 'button';
  close.textContent = '✕';
  close.setAttribute('aria-label', 'GALAXIO-Schaltfläche ausblenden');
  const status = document.createElement('span');
  status.setAttribute('role','status');
  bar.append(open, close, status);
  root.append(bar);
  const purchase = document.getElementById('game_area_purchase');
  if (purchase && !purchase.closest('form')) purchase.before(host);
  else document.body.prepend(host);
  // A client-side route change may leave the original document mounted.
  const sync = () => { host.style.display = app() ? 'block' : 'none'; };
  window.navigation?.addEventListener('currententrychange', sync);
  window.addEventListener('pageshow', sync);

  let busy = false;
  function trusted(event) {
    return event.isTrusted && event.button === 0 && !event.defaultPrevented &&
      !event.ctrlKey && !event.altKey && !event.metaKey && !event.shiftKey &&
      document.hasFocus() && document.visibilityState === 'visible';
  }
  function request(event) {
    const id = app();
    if (!id || !trusted(event)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (busy) return;
    busy = true;
    status.textContent = 'Öffne GALAXIO …';
    chrome.runtime.sendMessage({steam:id}).catch(() => false).then(ok => {
      busy = false;
      status.textContent = ok === true ? '' : 'GALAXIO ist gerade nicht erreichbar.';
    });
  }
  open.addEventListener('click', request);
  close.addEventListener('click', event => {
    if (trusted(event)) host.remove();
  });
  // Only accept exact protocol destinations for this product. Leave other
  // games, cart actions, license grants, sign-in and unknown handlers alone.
  window.addEventListener('click', event => {
    const id = app();
    if (!id || !trusted(event)) return;
    const node = event.composedPath().find(item => item instanceof HTMLAnchorElement || item instanceof HTMLButtonElement);
    if (!node) return;
    const href = node.getAttribute('href') || '';
    const action = node.getAttribute('onclick') || '';
    const direct = /^steam:\/\/(?:install|run)\/([1-9][0-9]{0,9})\/?$/i.exec(href);
    if (!action && direct?.[1] === id) return request(event);
    if (!node.closest('#game_area_purchase .game_purchase_action') ||
        (action && href && href !== '#') || node.closest('form')) return;
    // Accept only a static protocol target with optional numeric app ID
    // and literal labels. Never execute, translate or forward a handler.
    const handler = action || href;
    if (handler.length > 2048) return;
    const play = /^(?:javascript:\s*)?ShowGotSteamModal\(\s*(?:([1-9][0-9]{0,9})\s*,\s*)?(['"])steam:\/\/(?:install|run)\/([1-9][0-9]{0,9})\2(.*)\)\s*;?\s*$/i.exec(handler.replace(/%20/g, ' '));
    if (!play || (play[1] && play[1] !== id) || play[3] !== id) return;
    if (/^(?:\s*,\s*(?:'[^'\\]*'|"[^"\\]*")){0,2}\s*$/.test(play[4])) request(event);
  }, true);
})();
