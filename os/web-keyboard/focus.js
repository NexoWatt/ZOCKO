// Isolated content script. Never read field contents or labels.
(() => {
  let gesture, checking, pressed, expiry, hideTimer, shown, loginFrame, frameGuard;
  chrome.runtime.onMessage.addListener((message, sender, reply) => {
    if (sender.id !== chrome.runtime.id) return;
    if (message === 'frameTyping' || message === 'frameDone') {
      if (xboxPage && (message === 'frameDone' || (foreground() && focused() instanceof HTMLIFrameElement))) {
        if (message === 'frameTyping') loginFrame = focused();
        window.dispatchEvent(new Event(message === 'frameTyping' ? 'zocko-frame-park' : 'zocko-frame-resume'));
      }
      reply(true);
    } else if (message === 'confirmField') {
      reply(!!checking && gesture === checking && activeField() === checking.field);
    } else if (message === 'confirmGoogleMail') {
      const field = activeField();
      reply(!!checking && gesture === checking && field === checking.field && loginVisible() &&
        location.origin === 'https://accounts.google.com' && field instanceof HTMLInputElement &&
        (field.type === 'email' || (field.type === 'text' && (field.inputMode === 'email' ||
         /(?:^|\s)username(?:\s|$)/i.test(field.autocomplete)))));
    } else if (message === 'confirmLogin') {
      reply(loginVisible());
    } else if (message === 'confirmDialog' || message === 'confirmDismissed') {
      reply(xboxPage && foreground() && hasDialog() === (message === 'confirmDialog'));
    } else if (window === window.top && typeof message?.sameUrl === 'string') {
      // Compare only in this document. Never forward either URL.
      reply(location.href === message.sameUrl);
    }
  });
  window.addEventListener('keydown', event => {
    if (event.key !== 'F10' || !event.isTrusted || event.repeat || event.ctrlKey ||
        event.altKey || event.shiftKey || event.metaKey || !document.hasFocus() ||
        document.visibilityState !== 'visible') return;
    event.preventDefault();
    event.stopImmediatePropagation();
    chrome.runtime.sendMessage('menu').catch(() => {});
  }, true);

  const types = new Set(['text','email','password','number','tel','url','search']);
  // The keyboard overlays the lower part of the screen and never resizes
  // the game. Allow scrolling past the final field until it loses focus.
  const revealed = new WeakSet();
  function reveal(field) {
    const height = window.innerHeight;
    if (revealed.has(field) || field.getBoundingClientRect().bottom <= height * .54) return;
    revealed.add(field);
    field.addEventListener('blur', () => revealed.delete(field), {once:true});
    const align = () => {
      field.scrollIntoView({block:'center', inline:'nearest', behavior:'instant'});
      const delta = field.getBoundingClientRect().top - height * .3;
      if (delta > 0) window.scrollBy({top:delta, behavior:'instant'});
    };
    align();
    if (field.getBoundingClientRect().bottom <= height * .54 || !document.body) return;
    const gap = document.createElement('div');
    gap.setAttribute('aria-hidden', 'true');
    gap.style.cssText = 'position:absolute;left:0;width:1px;height:1px;visibility:hidden;pointer-events:none';
    gap.style.top = (document.documentElement.scrollHeight + height * .72) + 'px';
    document.body.appendChild(gap);
    const before = field.getBoundingClientRect().bottom;
    align();
    // Fixed overlays may not move with the document. Never accumulate
    // invisible space if another click can't bring the field any higher.
    if (field.getBoundingClientRect().bottom >= before) gap.remove();
    else field.addEventListener('blur', () => gap.remove(), {once:true});
  }
  function focused() {
    let node = document.activeElement;
    while (node?.shadowRoot?.activeElement) node = node.shadowRoot.activeElement;
    return node;
  }
  function editor(node) {
    return node instanceof HTMLTextAreaElement || node instanceof HTMLInputElement ||
      (node instanceof HTMLElement && node.isContentEditable && node.hasAttribute('contenteditable'));
  }
  function activeField() {
    if (!document.hasFocus() || document.visibilityState !== 'visible') return;
    const field = focused();
    if (!editor(field) || !field.isConnected || !field.matches(':focus') ||
        field.inputMode === 'none' || field.readOnly || field.matches(':disabled') ||
        field.closest('[inert],[aria-disabled="true"],[aria-readonly="true"],[aria-hidden="true"]') ||
        (field instanceof HTMLInputElement && !types.has(field.type)) ||
        !field.checkVisibility({opacityProperty:true,visibilityProperty:true})) return;
    const rect = field.getBoundingClientRect();
    if (Math.min(innerWidth,rect.right)-Math.max(0,rect.left) >= 8 &&
        Math.min(innerHeight,rect.bottom)-Math.max(0,rect.top) >= 8) return field;
  }

  // Never dismiss a manually opened keyboard. A blur and the next focus can
  // be part of the same gesture, including a framework replacing the input.
  function hide() {
    clearTimeout(hideTimer);
    // A verified Microsoft frame also parks the outer Xbox pad when the
    // native keyboard was opened manually or declined an automatic show.
    if (frameGuard && !shown) chrome.runtime.sendMessage('frameDone').catch(() => {});
    frameGuard = false;
    if (!shown) return;
    shown = undefined;
    window.dispatchEvent(new Event('zocko-pad-resume'));
    chrome.runtime.sendMessage('hide').catch(() => {});
  }
  function leave() {
    if (!shown && !frameGuard) return;
    clearTimeout(hideTimer);
    // Let a tap finish transferring focus, even for an async click handler.
    const switching = pressed || (gesture && !gesture.sent && !gesture.tab) ||
      ((signIn || codeCell(shown)) && document.hasFocus());
    hideTimer = setTimeout(() => {
      if (!activeField()) hide();
    }, switching ? 650 : 100);
  }
  function cancel() {
    gesture = pressed = undefined;
    clearTimeout(expiry);
  }
  function suspend() {
    cancel();
    hide();
  }
  window.addEventListener('focusout', leave, true);
  window.addEventListener('blur', () => { cancel(); leave(); });
  window.addEventListener('pagehide', suspend);
  document.addEventListener('visibilitychange', event => {
    if (document.hidden) suspend();
    else if (event.isTrusted) signInFocus();
  });

  // Sign-in steps can focus an input before its transition makes it visible.
  // Retry visibility only briefly, and a rejected popup handoff at most once.
  // Never move focus or carry work to a different field, tab or frame.
  function retry(request, rejected = false) {
    if (!request.login || request !== gesture || !document.hasFocus() ||
        document.hidden || focused() !== request.login) return;
    const delay = rejected ? (request.retried ? 0 : 200) : [80,160,320,480][request.attempt || 0];
    if (!delay) return;
    if (rejected) request.retried = true;
    else request.attempt = (request.attempt || 0) + 1;
    request.sent = false;
    request.queued = true;
    setTimeout(() => {
      request.queued = false;
      if (focused() === request.login) check(request);
    }, delay);
  }

  function check(request) {
    if (!request || request !== gesture || request.sent || request.queued || checking) return;
    request.queued = true;
    requestAnimationFrame(async () => {
      request.queued = false;
      if (request !== gesture || request.sent || checking) return;
      const field = activeField();
      if (!field || !request.related(field)) return retry(request);
      request.sent = true;
      // Microsoft advances or replaces individual cells while the user
      // types. Keep the existing keyboard and pad lock in this document.
      // An explicit click can still reopen a manually dismissed keyboard.
      if (request.automatic && codeCell(shown) && codeCell(field)) {
        clearTimeout(hideTimer);
        shown = field;
        reveal(field);
        return;
      }
      request.field = field;
      checking = request;
      if (window !== window.top && microsoft.has(location.origin)) frameGuard = true;
      try {
        if (await chrome.runtime.sendMessage('show') === true) {
          shown = field;
          window.dispatchEvent(new Event('zocko-pad-park'));
          if (document.hidden) hide();
          else if (field === activeField()) reveal(field);
          else leave();
        } else retry(request, true);
      } catch { retry(request, true); } finally {
        checking = undefined;
        check(gesture);
      }
    });
  }
  function arm(request) {
    if (!request) return;
    gesture = request;
    clearTimeout(expiry);
    if (signIn || codePage) {
      const field = focused();
      if (loginField(field) && request.related(field)) request.login = field;
    }
    expiry = setTimeout(() => { gesture = undefined; }, request.login ? 1700 : 650);
    check(request);
  }
  // Only on these HTTPS sign-in origins may a preselected account field or
  // the next step after a redirect request the keyboard without a click.
  // Never look at a field's contents or pass page information to the OS.
  const amazonLogin = (location.origin === 'https://www.amazon.de' ||
    location.origin === 'https://www.amazon.com') && /^\/ap\/(?:signin|mfa|cvf)(?:\/|$)/.test(location.pathname);
  const microsoft = new Set(['https://login.live.com',
    'https://account.live.com', 'https://login.microsoftonline.com', 'https://account.xbox.com']);
  const identity = new Set(['https://accounts.google.com', ...microsoft]);
  // Microsoft links from Xbox can replace the page without changing the
  // window. Enable navigation only, never automatic credential handling.
  const info = new Set(['https://account.microsoft.com','https://support.microsoft.com',
    'https://privacy.microsoft.com','https://www.microsoft.com','https://support.xbox.com']);
  const signIn = self.origin === location.origin && (amazonLogin || identity.has(location.origin) || new Set([
    'https://connect.ubisoft.com', 'https://account.ubisoft.com',
    'https://login.ubisoft.com']).has(location.origin));
  // An account chooser may have only buttons. Request browser controls
  // separately from the keyboard, once per visit to the foreground.
  // Only an Xbox or sign-in page may host an embedded account chooser.
  // The isolated script checks every ancestor. No URLs leave the frame.
  const ancestors = Array.from(location.ancestorOrigins || []);
  const xbox = new Set(['https://www.xbox.com','https://play.xbox.com']);
  const loginPage = self.origin === location.origin && (identity.has(location.origin) || info.has(location.origin)) &&
    (window === window.top || (ancestors.length > 0 && ancestors.every(origin =>
      identity.has(origin) || info.has(origin) || xbox.has(origin))));
  function foreground() {
    return document.visibilityState === 'visible' && document.hasFocus();
  }
  function loginVisible() {
    return loginPage && foreground();
  }
  const xboxPage = window === window.top && self.origin === location.origin && xbox.has(location.origin);
  const codePage = xboxPage || (loginPage && microsoft.has(location.origin)) ||
    (signIn && amazonLogin && window === window.top);
  const modal = 'dialog[open],[role="dialog"],[role="alertdialog"],[aria-modal="true"]';
  // Microsoft can mount a non-modal banner without moving keyboard focus.
  // An empty placeholder can remain in the page for the entire game.
  const consent = '#cookie-banner,#cookieBanner,#wcpConsentBanner,#wcpConsentBannerCtrl,' +
    '#msccBanner,#uhf-cookie-banner,#onetrust-banner-sdk,[data-testid="cookie-banner" i],' +
    '[data-testid="cookieBanner" i],[id="cookieConsentBanner" i]';
  const candidates = modal + ',' + consent;
  const choice = 'button:enabled,input[type="button"]:enabled,[role="button"]:not([aria-disabled="true"]),iframe';
  function visible(el) {
    if (el.closest('[hidden],[inert],[aria-hidden="true"]') ||
        !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
    const box = el.getBoundingClientRect();
    return Math.min(innerWidth,box.right)-Math.max(0,box.left) >= 8 &&
      Math.min(innerHeight,box.bottom)-Math.max(0,box.top) >= 8;
  }
  let bannerObserver, bannerParents;
  function hasDialog() {
    bannerObserver.disconnect();
    bannerParents = new WeakSet();
    for (const el of document.querySelectorAll(candidates)) {
      if (el.matches(consent)) {
        // Fixed children can be visible even when the holder has zero height.
        bannerObserver.observe(el, {subtree:true,childList:true,attributes:true,
          attributeFilter:['class','style','disabled','aria-disabled','hidden','inert','aria-hidden']});
        const controls = el instanceof HTMLIFrameElement ? [el] : el.querySelectorAll(choice);
        if (controls.length) {
          // Xbox can show the entire banner by changing only an outer wrapper.
          // Watch those elements individually, never the catalogue subtree.
          for (let parent = el.parentElement; parent && !bannerParents.has(parent); parent = parent.parentElement) {
            if (parent.matches(consent)) continue; // Preserve the holder's subtree observer.
            bannerParents.add(parent);
            bannerObserver.observe(parent, {attributes:true,
              attributeFilter:['class','style','hidden','inert','aria-hidden']});
          }
        }
        for (const control of controls) if (visible(control)) return true;
      }
      // Ignore inactive overlays, chat and game UI that do not own focus.
      if (el.matches(modal) && (el.matches(':modal,[aria-modal="true"]') ||
          el.contains(document.activeElement)) && visible(el)) return true;
    }
    return false;
  }
  if (xboxPage) {
    // Event-driven and coalesced. No timer running during ordinary gameplay.
    let active = false, timer, pending = false;
    async function inspect(retry) {
      timer = undefined;
      if (pending || !foreground()) return;
      const open = hasDialog();
      if (open === active) return;
      pending = true;
      try {
        if (await chrome.runtime.sendMessage(open ? 'dialog' : 'dismissed') === true) {
          active = open;
          window.dispatchEvent(new Event(open ? 'zocko-dialog-park' : 'zocko-dialog-resume'));
        }
      } catch {} finally {
        pending = false;
        if (foreground() && active !== hasDialog() && retry) timer = setTimeout(() => inspect(false), 240);
      }
    }
    function schedule() {
      if (!timer && !pending && !document.hidden) timer = setTimeout(() => inspect(true), 75);
    }
    bannerObserver = new MutationObserver(schedule);
    for (const name of ['focus','focusin','pageshow','visibilitychange','toggle','close'])
      window.addEventListener(name, schedule, true);
    // The launcher discards its old navigation state when a different
    // top-level X11 window takes focus. Announce a still-open modal again.
    window.addEventListener('focus', event => {
      if (event.isTrusted && event.target === window && active && hasDialog()) {
        active = false;
        schedule();
      }
    });
    for (const name of ['transitionend','animationend'])
      window.addEventListener(name, event => {
        if (event.target instanceof Element && (bannerParents?.has(event.target) ||
            event.target.closest(candidates))) schedule();
      }, true);
    // Chromium can leave the foreground document with no focused frame
    // after an embedded sign-in is removed. Never focus a control, switch
    // tabs, or react to an unrelated frame being removed elsewhere.
    async function removedFrame() {
      loginFrame = undefined;
      window.dispatchEvent(new Event('zocko-frame-resume'));
      const empty = () => !loginFrame && !document.hidden && document.body &&
        document.activeElement === document.body && !document.hasFocus();
      if (!empty()) return;
      try {
        if (await chrome.runtime.sendMessage('frameRemoved') === true && empty()) window.focus();
      } catch {}
    }
    const observer = new MutationObserver(changes => {
      if (loginFrame && !loginFrame.isConnected) removedFrame();
      if (timer || pending || document.hidden) return;
      // Xbox builds large batches of catalogue tiles at startup. Coalesce
      // them into one delayed check instead of searching each new subtree.
      if (changes.length > 8) return schedule();
      for (const change of changes) {
        if (change.type === 'attributes') {
          if (active || change.target.matches(candidates)) return schedule();
        } else if ((active && change.removedNodes.length) || change.addedNodes.length > 8) {
          return schedule();
        } else {
          for (const el of change.addedNodes)
            if (el.nodeType === 1 && (el.matches(candidates) ||
                (el.childElementCount && el.querySelector(candidates)))) return schedule();
        }
      }
    });
    observer.observe(document, {subtree:true,childList:true,attributes:true,
      attributeFilter:['role','aria-modal','aria-hidden','open','hidden','inert']});
  }
  if (loginPage) {
    let active = false, retryTimer;
    function resetLogin() {
      active = false;
      clearTimeout(retryTimer);
    }
    function notifyLogin() {
      if (active || !loginVisible()) return;
      active = true;
      chrome.runtime.sendMessage('auth').then(ok => {
        if (!ok && active && loginVisible()) retryTimer = setTimeout(() => {
          if (active && loginVisible()) chrome.runtime.sendMessage('auth').catch(() => {});
        }, 240);
      }).catch(() => {});
    }
    for (const name of ['pageshow','focus','blur','pagehide','visibilitychange','DOMContentLoaded']) {
      const source = name === 'visibilitychange' || name === 'DOMContentLoaded' ? document : window;
      source.addEventListener(name, event => {
        if (!event.isTrusted) return;
        if (name === 'blur' || name === 'pagehide' || document.hidden) resetLogin();
        else notifyLogin();
      });
    }
  }
  function codeCell(field) {
    if (!codePage || !(field instanceof HTMLInputElement) ||
        !['text','number','password','tel'].includes(field.type)) return false;
    if (field.maxLength === 1 && !amazonLogin) return true;
    // Number inputs can ignore maxlength. Some sign-in forms instead use
    // tel or explicit numeric fields in a 4, 6 or 8 digit group. A lone
    // phone number or a cluster of unrelated inputs is not a code.
    const numeric = 'input[inputmode="numeric" i],input[type="number" i],input[type="tel" i]';
    const group = field.closest('[role="group"],fieldset,form') || field.parentElement?.parentElement;
    if (!field.matches(numeric) || !group) return false;
    const cells = group.querySelectorAll(numeric);
    return [4,6,8].includes(cells.length) && Array.from(cells).every(cell =>
      (cell.maxLength === 1 || cell.maxLength < 0) &&
      ['text','number','password','tel'].includes(cell.type));
  }
  function loginField(field) {
    if (codeCell(field)) return true;
    if (!(field instanceof HTMLInputElement)) return false;
    // A single code field may not provide autocomplete on a login page.
    // Do not infer this from account data, field names, labels or values.
    if (codePage && ['text','number','password','tel'].includes(field.type) &&
        (/(?:^|\s)one-time-code(?:\s|$)/i.test(field.autocomplete) ||
         ([4,6,8].includes(field.maxLength) && field.inputMode === 'numeric'))) return true;
    return signIn &&
      (field.type === 'email' || field.type === 'password' ||
      (field.type === 'text' && field.inputMode === 'email') ||
      /(?:^|\s)(?:username|email|one-time-code|current-password)(?:\s|$)/i.test(field.autocomplete));
  }
  function signInFocus() {
    if ((!signIn && !codePage) || pressed || !document.hasFocus() || document.hidden) return;
    const field = focused();
    // A framework may briefly blur and refocus the same control long after
    // the initial gesture. A fresh click or Tab still arms a new request.
    if (!loginField(field) || field === shown || (checking && gesture === checking && field === checking.field) ||
        (gesture && !gesture.sent && gesture.login === field)) return;
    // A Tab or delayed click may have armed a broad gesture before the
    // destination existed. Bind retries to the actual sign-in field now.
    arm({automatic:true, related:next => next === field});
  }
  window.addEventListener('focusin', event => {
    if (!event.isTrusted) return;
    check(gesture);
    signInFocus();
  }, true);
  if (signIn || codePage) {
    // A popup can receive native focus after its form was already rendered.
    window.addEventListener('focus', event => { if (event.isTrusted) signInFocus(); });
    window.addEventListener('pageshow', event => { if (event.isTrusted) signInFocus(); });
  }

  function pointer(event) {
    const path = event.composedPath();
    const direct = path.find(editor) || path.find(el => el instanceof HTMLLabelElement)?.control;
    const parent = direct?.parentNode;
    const target = path[0];
    if (!direct && (target instanceof HTMLCanvasElement || target instanceof HTMLVideoElement)) return;
    // Allow a wrapper or its icon to focus a child. Do not treat the whole
    // page, a sibling form or an unrelated game canvas as an editing gesture.
    const containers = direct ? [] : path.slice(0, 3).filter(el => el instanceof HTMLElement &&
      el !== document.body && el !== document.documentElement &&
      el.childElementCount > 0 && el.childElementCount <= 6);
    if (!direct && !containers.length) return;
    const before = focused();
    return {id:event.pointerId, x:event.clientX, y:event.clientY, before, related(field) {
      if (direct) return direct === field || (!direct.isConnected && parent === field.parentNode);
      return containers.some(el => (el === target || field !== before) &&
        el.contains(field) && el.getBoundingClientRect().height <= 160);
    }};
  }
  window.addEventListener('pointerdown', event => {
    if (!event.isTrusted) return;
    cancel();
    if (event.button === 0 && event.isPrimary) pressed = pointer(event);
  }, true);
  window.addEventListener('pointercancel', event => {
    if (event.isTrusted && event.pointerId === pressed?.id) cancel();
  }, true);
  window.addEventListener('pointerup', event => {
    if (!event.isTrusted || !pressed || event.pointerId !== pressed.id) return;
    const down = pressed;
    pressed = undefined;
    if (event.button === 0 && Math.hypot(event.clientX-down.x,event.clientY-down.y) <= 12) {
      arm(down);
      // Some Next buttons move focus on mousedown, before pointerup.
      if ((signIn || codePage) && down.before !== focused()) signInFocus();
    }
  }, true);
  window.addEventListener('click', event => {
    if (!event.isTrusted || event.button !== 0) return;
    // Pointer events and the click forwarded by a label share one request.
    if (!gesture || gesture.tab) arm(pointer(event));
    else check(gesture);
  }, true);
  function isTab(event) {
    return event.isTrusted && event.key === 'Tab' && !event.ctrlKey && !event.altKey && !event.metaKey;
  }
  window.addEventListener('keydown', event => {
    if (!isTab(event)) return;
    cancel();
    const before = focused();
    arm({tab:true, related:field => field !== before});
  }, true);
  // When Tab traverses an iframe boundary only the old document receives
  // keydown. The new one receives keyup on the actual destination field.
  window.addEventListener('keyup', event => {
    if (!isTab(event) || gesture?.tab) return;
    const target = event.composedPath()[0];
    // The destination may already have armed a sign-in request on focusin.
    if (editor(target) && gesture?.field !== target && !gesture?.related(target))
      arm({tab:true, related:field => field === target});
  }, true);
})();
