const byId = id => document.getElementById(id);
const canvas = byId('outputCanvas');
const local = file => new URL(file, import.meta.url).href;
const games = new Map([
  ['#funkfeuer', ['Funkfeuer', 'funkfeuer.elf', 'Mit ← → die Spur wechseln und blaue Signale fangen.']],
  ['#blitzlicht', ['Blitzlicht', 'blitzlicht.elf', 'Mit den Pfeilen zielen und mit × fotografieren.']]
]);
const touch = navigator.maxTouchPoints > 0 || matchMedia('(pointer: coarse)').matches;
let failed = false;

function fail(message) {
  if (failed) return;
  failed = true;
  byId('choose').hidden = byId('controls').hidden = canvas.hidden = true;
  byId('panel').hidden = byId('retry').hidden = false;
  byId('status').textContent = message;
  byId('fps').textContent = 'Experimentell';
}

function leave() {
  location.replace(byId('back').href);
}

window.addEventListener('keydown', event => {
  if (event.code === 'Escape' || event.code === 'F10') {
    event.preventDefault();
    leave();
  }
});
window.addEventListener('hashchange', () => location.reload());

// Play! uses shared WebAssembly memory. GitHub Pages cannot set isolation
// headers. Add them only in this subdirectory, with at most one reload.
async function isolate() {
  if (window !== window.top) return false;
  if (window.crossOriginIsolated) return typeof SharedArrayBuffer !== 'undefined';
  const scope = new URL('./', location.href);
  if (!scope.pathname.endsWith('/spielen/ps2/') || !navigator.serviceWorker ||
      sessionStorage.getItem('zocko-ps2-reload')) return false;
  const registration = await navigator.serviceWorker.register('./headers.js', {scope: './'});
  const ready = await Promise.race([
    navigator.serviceWorker.ready,
    new Promise((_, reject) => setTimeout(reject, 12000))
  ]);
  if (ready.scope !== registration.scope) return false;
  sessionStorage.setItem('zocko-ps2-reload', '1');
  location.reload();
}

// Read only sectors that Play! asks for, even on multi-gigabyte disc images.
// The file and its original name never become part of a URL.
function discDevice(vm, file) {
  let done = true;
  return {
    getFileSize: () => file.size,
    isDone: () => done,
    async read(pointer, start, length) {
      done = false;
      try {
        const bytes = await file.slice(start, start + length).arrayBuffer();
        vm.HEAPU8.set(new Uint8Array(bytes), pointer);
      } catch {
        fail('Die Disc-Datei konnte nicht gelesen werden.');
      } finally {
        done = true;
      }
    }
  };
}

// The pinned Play! build binds keyboard events to #outputCanvas, including
// the unusual Key1/Key8 names for the shoulder buttons.
function controls() {
  const keys = ['KeyZ', 'KeyX', 'KeyA', 'KeyS', 'Key1', 'Key8', 'Key2', 'Key9',
    'Backspace', 'Enter', 'Key3', 'Key0', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'];
  const sticks = [['KeyF', 'KeyH'], ['KeyT', 'KeyG'], ['KeyJ', 'KeyL'], ['KeyI', 'KeyK']];
  const pointers = new Map();
  let active = new Set();
  const send = (code, down) => canvas.dispatchEvent(new KeyboardEvent(
    down ? 'keydown' : 'keyup', {code, cancelable: true}
  ));
  function update(next) {
    for (const code of active) if (!next.has(code)) send(code, false);
    for (const code of next) if (!active.has(code)) send(code, true);
    active = next;
  }
  canvas.addEventListener('pointerdown', () => canvas.focus());
  for (const type of ['keydown', 'keyup']) {
    canvas.addEventListener(type, event => {
      if (event.code === 'KeyY') send('KeyZ', type === 'keydown');
      if (/^Digit[123890]$/.test(event.code)) send('Key' + event.code.slice(-1), type === 'keydown');
    });
  }
  const buttons = byId('controls').querySelectorAll('button');
  for (const button of buttons) {
    button.addEventListener('pointerdown', event => {
      event.preventDefault();
      canvas.focus();
      button.setPointerCapture(event.pointerId);
      const code = button.dataset.key;
      pointers.set(event.pointerId, {code, until: performance.now() + 95});
      update(new Set([...active, code]));
    });
    // A quick tap can start and end between two frames. Keep it visible to
    // the emulated controller for a few frames, without delaying long presses.
    button.addEventListener('lostpointercapture', event => {
      const press = pointers.get(event.pointerId);
      if (!press) return;
      setTimeout(() => {
        if (pointers.get(event.pointerId) === press) pointers.delete(event.pointerId);
      }, Math.max(0, press.until - performance.now()));
    });
  }
  window.addEventListener('blur', () => {
    pointers.clear();
    update(new Set());
    for (const code of [...keys, ...sticks.flat()]) send(code, false);
  });
  function poll() {
    if (failed) return;
    const next = new Set([...pointers.values()].map(press => press.code));
    const pad = document.hasFocus() && Array.from(navigator.getGamepads?.() || [])
      .find(device => device?.mapping === 'standard');
    if (pad) {
      if ([4, 5, 9].every(index => pad.buttons[index]?.pressed)) return leave();
      keys.forEach((code, index) => {
        if (pad.buttons[index]?.pressed) next.add(code);
      });
      sticks.forEach(([low, high], index) => {
        if (pad.axes[index] < -.45) next.add(low);
        if (pad.axes[index] > .45) next.add(high);
      });
    }
    update(next);
    for (const button of buttons) button.classList.toggle('pressed', next.has(button.dataset.key));
    requestAnimationFrame(poll);
  }
  poll();
}

async function start(file, name, tip) {
  byId('choose').hidden = true;
  byId('title').textContent = name;
  byId('status').textContent = 'Play! startet …';
  const extension = file.name.match(/\.(elf|iso|cso|chd|isz|bin)$/i)?.[1].toLowerCase();
  if (!extension || !file.size) return fail('Wähle eine PS2-Programmdatei oder ein unterstütztes Disc-Abbild.');
  if (extension === 'elf') {
    const header = new Uint8Array(await file.slice(0, 52).arrayBuffer());
    if (header.length !== 52 || ![127, 69, 76, 70, 1, 1].every((v, i) => header[i] === v) ||
        header[18] !== 8 || header[19] !== 0 || file.size > 64 * 1024 * 1024) {
      return fail('Erwartet wird eine MIPS-ELF-Datei für PS2 mit höchstens 64 MiB.');
    }
  }
  const {default: Play} = await import('./Play.js');
  const vm = await Play({
    locateFile: local,
    mainScriptUrlOrBlob: local('Play.js'),
    onAbort: () => fail('Play! wurde beendet. Versuche ein anderes Spiel.'),
    print: line => {
      if (line.startsWith('Failed to start')) fail('Play! konnte dieses Spiel nicht starten.');
    }
  });
  vm.FS.mkdir('/work');
  vm.discImageDevice = discDevice(vm, file);
  vm.ccall('initVm', '', [], []);
  const path = 'game.' + extension;
  if (extension === 'elf') {
    vm.FS.writeFile(path, new Uint8Array(await file.arrayBuffer()));
    vm.bootElf(path);
  } else {
    vm.bootDiscImage(path);
  }
  if (failed) return;
  byId('panel').hidden = true;
  byId('controls').hidden = !touch;
  byId('tip').textContent = tip + (touch ? ' Start · ×' : ' Enter = Start · Y/Z = × · Esc oder L1 + R1 + Start = zurück');
  canvas.hidden = false;
  canvas.focus();
  controls();
  let last = performance.now();
  byId('fps').textContent = 'Spiel startet …';
  const timer = setInterval(() => {
    if (failed) return clearInterval(timer);
    const now = performance.now();
    const fps = Math.round(vm.getFrames() * 1000 / (now - last));
    vm.clearStats();
    if (fps > 0) byId('fps').textContent = fps + ' FPS';
    last = now;
  }, 1000);
}

async function main() {
  try {
    const isolated = await isolate();
    if (isolated === undefined) return; // Reloading into the isolated page.
    if (!isolated) throw new Error();
    sessionStorage.removeItem('zocko-ps2-reload');
  } catch {
    return fail('Für Play! benötigst du HTTPS, WebAssembly-Threads und einen aktuellen Browser mit aktiven Service Workern. Öffne den Player direkt in Chrome oder Firefox.');
  }
  if (!document.createElement('canvas').getContext('webgl2')) {
    return fail('WebGL 2 ist nicht verfügbar. Aktiviere die Grafikbeschleunigung im Browser.');
  }
  const game = games.get(location.hash);
  if (game) {
    const [title, filename, tip] = game;
    const response = await fetch(filename, {redirect: 'error'});
    if (!response.ok) return fail('Das ZOCKO-Spiel konnte nicht geladen werden.');
    return start(new File([await response.blob()], filename), title, tip);
  }
  byId('status').textContent = 'Starte ein ZOCKO-Spiel oder wähle deine eigene PS2-Datei.';
  byId('choose').hidden = false;
  byId('open').onclick = () => byId('file').click();
  byId('file').onchange = () => {
    const file = byId('file').files[0];
    if (file) start(file, file.name, 'Eigene PS2-Datei.').catch(startError);
  };
}

function startError() {
  fail('Play! konnte nicht starten. Prüfe deine Verbindung und die Kompatibilität der Datei.');
}

main().catch(startError);
