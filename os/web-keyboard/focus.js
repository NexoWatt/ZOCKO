// Isolated content script. Never read field contents, labels, URLs or keystrokes.
// A trusted click also covers touch and the X11 pointer driven by a controller.
(() => {
  const types = new Set(['text','email','password','number','tel','url','search']);
  window.addEventListener('click', event => {
    if (!event.isTrusted || event.button !== 0 || !document.hasFocus() ||
        document.visibilityState !== 'visible') return;
    const field = event.composedPath().find(node => node instanceof HTMLElement && (
      node instanceof HTMLTextAreaElement || node instanceof HTMLInputElement ||
      (node.isContentEditable && node.hasAttribute('contenteditable'))));
    if (!field || field.inputMode === 'none' || field.readOnly || field.matches(':disabled') ||
        (field instanceof HTMLInputElement && !types.has(field.type))) return;
    // Let label activation and the site's own listeners finish. Never focus
    // or click on the user's behalf. Ignore redirects and synthetic events.
    requestAnimationFrame(() => {
      if (!field.isConnected || !field.matches(':focus') || !document.hasFocus() ||
          document.visibilityState !== 'visible') return;
      const before = window.innerHeight;
      chrome.runtime.sendMessage('show').then(accepted => {
        if (!accepted) return;
        // The dock shortens the browser window. Keep a low field visible
        // during that resize only, without refocusing or changing the caret.
        const reveal = () => {
          if (window.innerHeight < before && field.isConnected &&
              field.matches(':focus') && document.hasFocus()) {
            field.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
          }
        };
        if (window.innerHeight < before) reveal();
        else {
          window.addEventListener('resize', reveal, {once:true});
          setTimeout(() => window.removeEventListener('resize', reveal), 1500);
        }
      }).catch(() => {});
    });
  }, true);
})();
