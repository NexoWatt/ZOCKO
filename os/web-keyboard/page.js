// Page world only. Keep Chromium's native navigation, referrer policy,
// download manager and pop-up protections. No extension APIs in this world.
(() => {
  'use strict';
  // The kiosk reads evdev for its own keyboard. Chromium can simultaneously
  // deliver those same presses to the Xbox page, even behind a sign-in popup.
  // Keep the pad slots connected while another surface owns the controls.
  const microsoft = typeof location !== 'undefined' && ['https://login.live.com',
    'https://account.live.com','https://login.microsoftonline.com','https://account.xbox.com'].includes(location.origin);
  const amazonLogin = typeof location !== 'undefined' && window === window.top &&
    ['https://www.amazon.de','https://www.amazon.com'].includes(location.origin) &&
    /^\/ap\/(?:signin|mfa|cvf)(?:\/|$)/.test(location.pathname);
  if (typeof navigator.getGamepads === 'function' &&
      (microsoft || amazonLogin || ['https://www.xbox.com','https://play.xbox.com'].includes(location.origin))) {
    const read = navigator.getGamepads;
    let field = false, dialog = false, frame = null, entry = null, parked = false, until = 0;
    let held = null;
    const quiet = new WeakMap();
    const button = Object.freeze({pressed:false, touched:false, value:0});
    function neutral(pad) {
      if (!pad) return pad;
      const old = quiet.get(pad);
      if (old && old.connected === pad.connected) return old;
      const value = Object.freeze({
        id:pad.id, index:pad.index, connected:pad.connected, mapping:pad.mapping,
        timestamp:performance.now(), vibrationActuator:pad.vibrationActuator,
        axes:Object.freeze(Array(pad.axes.length).fill(0)),
        buttons:Object.freeze(Array(pad.buttons.length).fill(button))
      });
      quiet.set(pad, value);
      return value;
    }
    // Hints only affect this page. No web event can trigger an OS action.
    // Cover the very first frame before the native keyboard acknowledges
    // focus. No interception of keyboard events, field text or form actions.
    window.addEventListener('focusin', event => {
      const el = event.composedPath?.()[0] || event.target;
      if (!event.isTrusted || !el) return;
      if (((microsoft || amazonLogin) && (el.isContentEditable || el.tagName === 'TEXTAREA' ||
          (el.tagName === 'INPUT' && ['text','password','number','tel','email','search','url'].includes(el.type)))) ||
          (el.tagName === 'INPUT' && (el.maxLength === 1 || el.inputMode === 'numeric' ||
           el.type === 'number' || /(?:^|\s)one-time-code(?:\s|$)/i.test(el.autocomplete)))) {
        entry = el;
        parked = true;
      }
    }, true);
    window.addEventListener('zocko-pad-park', () => { field = parked = true; }, true);
    window.addEventListener('zocko-pad-resume', () => { field = false; }, true);
    window.addEventListener('zocko-frame-park', () => {
      if (document.activeElement?.tagName === 'IFRAME') {
        frame = document.activeElement;
        parked = true;
      }
    }, true);
    window.addEventListener('zocko-frame-resume', () => { frame = null; }, true);
    window.addEventListener('zocko-dialog-park', () => { dialog = parked = true; }, true);
    window.addEventListener('zocko-dialog-resume', () => { dialog = false; }, true);
    window.addEventListener('blur', event => { if (event.target === window) parked = true; }, true);
    window.addEventListener('pagehide', () => { field = dialog = false; frame = entry = null; parked = true; }, true);
    function getGamepads() {
      const pads = Reflect.apply(read, this, arguments);
      if (frame && frame !== document.activeElement) frame = null;
      if (entry) {
        let current = document.activeElement;
        while (current?.shadowRoot?.activeElement) current = current.shadowRoot.activeElement;
        if (entry !== current) entry = null;
      }
      if (field || entry || frame || dialog || document.hidden || !document.hasFocus()) {
        parked = true;
        return pads.map(neutral);
      }
      // Remember only buttons still pressed on handoff. Holding A beyond
      // the stick drift timeout must not confirm a second dialog. Never
      // mask a new press, a different player or a replacement controller.
      if (parked) {
        parked = false;
        until = performance.now() + 450;
        held = pads.map(p => p && {id:p.id, buttons:p.buttons.map(b => b.pressed),
          drift:p.axes.some(n => Math.abs(n) > .5)});
      }
      if (!held) return pads;
      let waiting = false;
      const result = pads.map((p, index) => {
        const old = held[index];
        if (!p || !p.connected || !old || old.id !== p.id) {
          held[index] = null;
          return p;
        }
        let masked = false;
        const buttons = p.buttons.map((b, i) => {
          if (!b.pressed) old.buttons[i] = false;
          if (!old.buttons[i]) return b;
          masked = true;
          return button;
        });
        old.drift = old.drift && performance.now() < until && p.axes.some(n => Math.abs(n) > .5);
        if (!masked && !old.drift) {
          held[index] = null;
          return p;
        }
        waiting = true;
        return Object.freeze({...neutral(p), timestamp:p.timestamp,
          axes:old.drift ? neutral(p).axes : p.axes, buttons:Object.freeze(buttons)});
      });
      if (!waiting) held = null;
      return waiting ? result : pads;
    }
    try { Object.defineProperty(navigator, 'getGamepads', {value:getGamepads, configurable:true, writable:true}); }
    catch {} // Leave Chromium's native API in place if read-only.
  }
  // The Microsoft-only frame injection is solely for the pad guard.
  // Leave navigation, links and form submission inside frames untouched.
  if (window.top && window !== window.top) return;
  function web(value) {
    try {
      const url = new URL(value, document.baseURI);
      if ((url.protocol === 'https:' || url.protocol === 'http:') &&
          !url.username && !url.password) return url;
    } catch {}
  }
  function external(target) {
    if (!target || /^_(?:self|parent|top|unfencedtop)$/i.test(target)) return false;
    if (/^_blank$/i.test(target)) return true;
    return !Array.from(document.querySelectorAll('iframe[name],frame[name]')).some(frame => frame.name === target);
  }
  // An OAuth handshake may need to return a result to window.opener before
  // closing. A normal sign-in link has no such dependency.
  // Ubisoft Connect can put the complete login route in the fragment.
  // A named window also works as a POST target without rel="opener".
  const identity = new Set(['https://connect.ubisoft.com', 'https://account.ubisoft.com',
    'https://ubisoftconnect.com', 'https://account.xbox.com','https://account.live.com',
    'https://login.live.com', 'https://login.microsoftonline.com']);
  const auth = u => identity.has(u.origin) || /^(?:accounts|id|login|auth|oauth|signin)[.]/i.test(u.hostname) ||
    /\/(?:oauth2?|authorize|openid|sso|signin|sign-in|authenticate)(?:[./_-]|$)/i.test(u.pathname);
  function samePage(event) {
    if (event.defaultPrevented) return;
    const form = event.type === 'submit';
    const node = form ? event.target :
      event.composedPath().find(n => n instanceof HTMLAnchorElement || n instanceof HTMLAreaElement);
    if (form ? !(node instanceof HTMLFormElement) :
        (!node || !node.hasAttribute('href') || node.hasAttribute('download'))) return;
    const override = form && event.submitter;
    const element = override && override.hasAttribute('formtarget') ? override : node;
    const attr = element === node ? 'target' : 'formtarget';
    const old = element.getAttribute(attr);
    const target = old ?? document.querySelector('base[target]')?.target;
    if (!external(target)) return;
    const action = override && override.hasAttribute('formaction') ? override.formAction : form ? node.action : node.href;
    const url = web(action);
    if (!url || (auth(url) && (node.relList?.contains('opener') ||
        (!/^_blank$/i.test(target) && !node.relList?.contains('noopener') &&
         !node.relList?.contains('noreferrer'))))) return;
    // Leave the native click/submit intact, including POST bodies and SPA
    // cancellation. A microtask can run before Chromium's default action.
    element.setAttribute(attr, '_self');
    setTimeout(() => {
      if (element.getAttribute(attr) !== '_self') return;
      if (old === null) element.removeAttribute(attr);
      else element.setAttribute(attr, old);
    }, 0);
  }
  window.addEventListener('click', samePage, true);
  window.addEventListener('submit', samePage, true);

  // A direct form.submit() does not emit a submit event. Keep the native
  // form submission so hidden fields and method are handled by Chromium.
  const submit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    if (this instanceof HTMLFormElement) samePage({type:'submit',target:this});
    return Reflect.apply(submit, this, arguments);
  };

  const open = window.open;
  window.open = function (address, target, features) {
    if ((this === window || this == null) && typeof address === 'string' && address &&
        navigator.userActivation.isActive && external(target || '_blank')) {
      const url = web(address);
      const detached = /(?:^|,)\s*(?:noopener|noreferrer)(?:=(?:1|yes|true))?\s*(?:,|$)/i.test(features || '');
      const popup = /(?:^|,)\s*(?:popup|width|height)(?:=|,|$)/i.test(features || '');
      if (url && (detached || !(auth(url) ||
          (popup && /\/(?:login|account|auth)(?:[./_-]|$)/i.test(url.pathname))))) {
        Reflect.apply(open, window, [address, '_self', features]);
        return null; // Never hand the caller a reference to close our main window.
      }
    }
    return Reflect.apply(open, this, arguments);
  };
})();
