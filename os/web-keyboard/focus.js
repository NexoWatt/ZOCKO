// Isolated content script. Never read field contents or labels.
(() => {
  if (window === window.top) {
    // Compare locally, without exposing either address to the other page
    // world or the native host. Avoid reloading an existing session.
    chrome.runtime.onMessage.addListener((message, sender, reply) => {
      if (sender.id === chrome.runtime.id && typeof message?.sameUrl === 'string') {
        reply(location.href === message.sameUrl);
      }
    });
  }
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
  function reveal(field) {
    const height = window.innerHeight;
    if (field.getBoundingClientRect().bottom <= height * .54) return;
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
  // Trusted clicks include touch and the X11 pointer driven by a controller.
  window.addEventListener('click', event => {
    if (!event.isTrusted || event.button !== 0 || !document.hasFocus() ||
        document.visibilityState !== 'visible') return;
    const field = event.composedPath().find(node => node instanceof HTMLElement && (
      node instanceof HTMLTextAreaElement || node instanceof HTMLInputElement ||
      (node.isContentEditable && node.hasAttribute('contenteditable'))));
    if (!field || field.inputMode === 'none' || field.readOnly || field.matches(':disabled') ||
        (field instanceof HTMLInputElement && !types.has(field.type))) return;
    requestAnimationFrame(() => {
      const active = () => field.isConnected && field.matches(':focus') &&
        document.hasFocus() && document.visibilityState === 'visible';
      if (!active()) return;
      chrome.runtime.sendMessage('show').then(accepted => {
        if (accepted && active()) reveal(field);
      }).catch(() => {});
    });
  }, true);
})();
