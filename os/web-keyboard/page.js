// Page world only. Keep Chromium's native navigation, referrer policy,
// download manager and pop-up protections. No extension APIs in this world.
(() => {
  'use strict';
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
