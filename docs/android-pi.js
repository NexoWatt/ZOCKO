'use strict';
// No writes to removable storage. Only offer a local copy with two comment marks moved.
const pick = document.querySelector('#select'), file = document.querySelector('#source');
const save = document.querySelector('#save'), statusLine = document.querySelector('#status');
const next = document.querySelector('#next');
let link = '', generation = 0;
function reset() {
  generation++;
  if (link) URL.revokeObjectURL(link);
  link = '';
  save.hidden = next.hidden = true;
  save.removeAttribute('href');
  pick.classList.remove('secondary');
  statusLine.textContent = '';
  statusLine.className = '';
}
function convert(data) {
  const active = data.split(/\r?\n/).map(line => line.split('#')[0].trim()).filter(Boolean);
  const kernels = active.filter(line => /^kernel\s*=/.test(line));
  if (data.includes('\0') || kernels.length !== 1 || kernels[0] !== 'kernel=Image' ||
      !active.some(line => /^initramfs\s+ramdisk\.img(\s+followkernel)?$/.test(line)) ||
      active.some(line => /^(?:os_prefix|erase_eeprom|boot_partition|set_reboot_order|set_reboot_arg1)\s*=/.test(line))) {
    throw Error('Kein passendes Android-Startprofil. Prüfe, ob die Datei vom Android-Laufwerk stammt.');
  }
  const boot = active.filter(line => /^dtoverlay\s*=\s*android-(?:usb|sdcard|nvme)\b/.test(line));
  if (boot.length === 1 && boot[0] === 'dtoverlay=android-usb') return null;
  const sd = /^([ \t]*)dtoverlay=android-sdcard(?=[ \t]*\r?$)/gm;
  const usb = /^([ \t]*)#dtoverlay=android-usb(?=[ \t]*\r?$)/gm;
  if (boot.length !== 1 || boot[0] !== 'dtoverlay=android-sdcard' ||
      data.match(sd)?.length !== 1 || data.match(usb)?.length !== 1) {
    throw Error('Die Startoptionen sind nicht eindeutig. Öffne die Anleitung für dein Android-Abbild.');
  }
  return data.replace(sd, '$1#dtoverlay=android-sdcard').replace(usb, '$1dtoverlay=android-usb');
}
pick.hidden = false;
pick.onclick = () => { file.value = ''; file.click(); };
file.onchange = async () => {
  reset();
  const version = generation;
  const source = file.files[0];
  if (!source) return;
  try {
    if (source.name.toLowerCase() !== 'config.txt' || source.size < 1 || source.size > 65536) {
      throw Error('Wähle die originale config.txt vom Android-Laufwerk aus.');
    }
    const bytes = await source.arrayBuffer();
    if (version !== generation) return;
    const original = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(bytes);
    const result = convert(original);
    statusLine.className = 'ok';
    if (result === null) {
      statusLine.textContent = 'USB ist bereits aktiviert. Prüfe vor dem ersten Start das Laufwerk und entferne die microSD.';
      return;
    }
    link = URL.createObjectURL(new Blob([result], {type:'text/plain;charset=utf-8'}));
    save.href = link;
    save.hidden = next.hidden = false;
    pick.classList.add('secondary');
    statusLine.textContent = 'Die Datei startet Android von SD. Die neue Kopie schaltet die Startoption auf USB um.';
  } catch (error) {
    if (version !== generation) return;
    statusLine.textContent = error.constructor === Error ? error.message : 'Die Datei konnte nicht gelesen werden.';
    statusLine.className = 'bad';
  }
};
window.addEventListener('pagehide', reset);
