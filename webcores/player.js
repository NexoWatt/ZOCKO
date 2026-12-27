// One player per iframe. Only ZOCKO can pass a local File, never a remote URL.
(() => {
  'use strict';
  const notice = document.getElementById('status');
  if (parent === window || !/^https?:$/.test(location.protocol)) {
    notice.innerHTML = 'Starte ein Spiel über <a href="../">ZOCKO</a>. · <a href="licenses.html">Lizenzen</a>';
    return;
  }
  const send = (type, message) => parent.postMessage({type, message}, location.origin);
  let loaded = false, failed = false;
  function fail(message) {
    if (failed) return;
    failed = true;
    notice.textContent = message;
    notice.hidden = false;
    send('zocko-error', message);
  }
  window.addEventListener('keydown', e => {
    if (e.key !== 'F10') return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!e.repeat) send('zocko-close');
  }, true);
  const error = 'Das Spiel konnte nicht starten. Prüfe Spieldatei, BIOS und WebGL im Browser.';
  window.addEventListener('unhandledrejection', event => {
    // Background tabs and power saver can reject the optional screen wake lock.
    if (event.reason?.name === 'NotAllowedError' && /wake lock/i.test(event.reason.message)) {
      event.preventDefault();
      return;
    }
    fail(error);
  });
  window.addEventListener('error', () => fail(error));
  if (typeof EmulatorJS !== 'function' || typeof WebAssembly !== 'object') {
    fail('EmulatorJS konnte nicht geladen werden. Prüfe Netzwerk und WebAssembly-Unterstützung.');
    return;
  }

  class LocalPlayer extends EmulatorJS {
    // All versions are pinned at build time. Do not fetch updates or CDN fallbacks.
    checkForUpdates() {}
    downloadFile(path, progress, external, opts) {
      if (external || typeof path !== 'string') return Promise.resolve(-1);
      return super.downloadFile(path, progress, false, opts);
    }
    // Read exactly once. No HEAD requests, remote ROM URLs or automatic ROM caching.
    async downloadRom() {
      const file = this.config.gameUrl;
      this.fileName = file.name;
      this.config.gameUrl = this.fileName;
      this.gameManager.FS.writeFile('/' + file.name, new Uint8Array(await file.arrayBuffer()));
    }
    async downloadBios() {
      const file = this.config.biosUrl;
      if (file) this.gameManager.FS.writeFile('/' + file.name, new Uint8Array(await file.arrayBuffer()));
    }
    startGameError() { fail(error); }
  }

  // The generic four-button layout labels PS1's cross as A, and maps its
  // left stick instead of the digital pad required by early games.
  function psPad() {
    const buttons = [
      ['cross', '×', 0, 'right', 40, 80], ['square', '□', 1, 'right', 0, 40],
      ['circle', '○', 8, 'right', 80, 40], ['triangle', '△', 9, 'right', 40, 0],
      ['select', 'Select', 2, 'center', -5, 0], ['start', 'Start', 3, 'center', 60, 0],
      ['l1', 'L1', 10, 'left', 2, -60], ['l2', 'L2', 12, 'left', 64, -60],
      ['r1', 'R1', 11, 'right', 78, -60], ['r2', 'R2', 13, 'right', 16, -60]
    ].map(([id, text, input_value, location, left, top], index) => ({
      type: 'button', id, text, input_value, location, left, top, block: index >= 4,
      fontSize: index >= 4 ? 15 : 30
    }));
    return [...buttons, {type: 'dpad', id: 'dpad', location: 'left', inputValues: [4, 5, 6, 7]}];
  }

  function safeFile(file) {
    return file instanceof File && file.size > 0 && file.name.length <= 180 &&
      /^[\p{L}\p{M}\p{N} ()+_.,'!\[\]-]+$/u.test(file.name) && !file.name.startsWith('.');
  }
  async function launch({system, file, bios}) {
    const systems = await fetch('systems.json').then(r => r.json());
    const entry = typeof system === 'string' && Object.prototype.hasOwnProperty.call(systems, system) && systems[system];
    if (!entry || !safeFile(file) || !file.name.includes('.') ||
        !entry[1].split(' ').includes(file.name.split('.').pop().toLowerCase())) {
      return fail('Unpassende Spieldatei. Prüfe System, Dateinamen und Endung.');
    }
    if (bios != null && (!safeFile(bios) || bios.size > 16 * 1024 * 1024 || bios.name === file.name)) {
      return fail('Wähle die einzelne BIOS-Datei mit ihrem ursprünglichen Namen.');
    }
    if (system === 'ngpc' && /\.ngpc$/i.test(file.name)) {
      file = new File([file], file.name.replace(/\.ngpc$/i, '.ngc'));
    }
    const lang = await fetch('data/localization/de-GER.json').then(r => r.json());
    notice.hidden = true;
    const player = new LocalPlayer('#game', {
      system: entry[0], gameUrl: file, biosUrl: bios, gameName: system + '-' + file.name,
      dataPath: 'data/', language: 'de-GER', langJson: lang, shaders: window.EJS_SHADERS,
      startOnLoad: true, threads: false, disableDatabases: true, cacheLimit: 0,
      controlScheme: {megadrive: 'segaMD', segacd: 'segaCD', '32x': 'sega32x'}[system],
      VirtualGamepadSettings: system === 'psx' ? psPad() : undefined,
      defaultOptions: navigator.maxTouchPoints > 0 ? {'virtual-gamepad': 'enabled'} : {},
      color: '#b5c832', backgroundColor: '#0b0c12',
      buttonOpts: {fullscreen: false, exitEmulation: false, netplay: false, cacheManager: false},
      hideSettings: ['retroarch_core', 'ejs_threads']
    });
    player.touch = player.hasTouchScreen;
    player.on('start', () => { if (!failed) send('zocko-running'); });
  }
  window.addEventListener('message', e => {
    if (loaded || e.source !== parent || e.origin !== location.origin || e.data?.type !== 'zocko-load') return;
    loaded = true;
    launch(e.data).catch(() => fail(error));
  });
  send('zocko-ready');
})();
