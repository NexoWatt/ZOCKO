'use strict';

// GitHub Pages changes its project path when the repository moves. Only
// these two exact destinations are accepted. Published package names stay put.
const renamed = location.origin === 'https://nexowatt.github.io' && location.pathname.startsWith('/GALAXIO/');
const project = renamed ? 'GALAXIO' : 'ZOCKO';
const repo = `https://github.com/NexoWatt/${project}/releases`;
const api = `https://api.github.com/repos/NexoWatt/${project}/releases`;
if (renamed) {
  // Update static fallback links too, including the independent AK1 ISO.
  const legacy = 'https://github.com/NexoWatt/ZOCKO/';
  for (const a of document.querySelectorAll('a[href]')) {
    if (a.href === legacy.slice(0, -1) || a.href.startsWith(legacy))
      a.href = a.href.replace(legacy.slice(0, -1), 'https://github.com/NexoWatt/GALAXIO');
  }
}
const byId = id => document.getElementById(id);
const links = [...document.querySelectorAll('a[data-asset]')];
const usbLinks = [...document.querySelectorAll('a[data-usb]')];
const switches = [byId('switch'), byId('usb-switch')];

function filenames(v) {
  return {
    pc: `ZOCKO-OS-${v}-PC-x86_64.img.zst`,
    pi: `ZOCKO-OS-${v}-RPi5-arm64.img.xz`,
    piLarge: `ZOCKO-OS-${v}-RPi5-arm64-ROMs-40GiB.img.xz`,
    pcUpdate: `ZOCKO-OS-${v}-PC-x86_64.ota.zip`,
    piUpdate: `ZOCKO-OS-${v}-RPi5-arm64.ota.zip`,
    apk: `ZOCKO-${v}.apk`,
    deb: `zocko_${v}_all.deb`,
    zip: `ZOCKO-${v}.zip`
  };
}

function compare(a, b) {
  const x = a.split('.').map(Number);
  const y = b.split('.').map(Number);
  return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
}

// A release is shown as one unit. Never mix packages from different tags
// or forward an arbitrary target from the API to a download link.
function validate(r) {
  if (r?.draft !== false || typeof r.prerelease !== 'boolean' || !Array.isArray(r.assets)
      || typeof r.tag_name !== 'string'
      || !/^v(?:0|[1-9]\d{0,7})(?:\.(?:0|[1-9]\d{0,7})){2}$/.test(r.tag_name)) return null;
  const v = r.tag_name.slice(1);
  if (compare(v, '0.11.0') < 0) return null;
  const names = filenames(v);
  const signed = [names.pc, names.pi, names.deb, names.zip,
    names.pcUpdate, names.piUpdate,
    `ZOCKO-SD-${v}.zip`, 'SHA256SUMS'];
  if (compare(v, '0.12.1') >= 0) signed.push(names.piLarge);
  const expected = [...signed, ...signed.map(n => n + '.sig'), names.apk,
    'ZOCKO-Android-Kerne.zip', 'ZOCKO-Android-Quellen.zip', 'ZOCKO-OS-Quellen.zip'];
  const sizes = new Map();
  for (const asset of r.assets) {
    if (!expected.includes(asset?.name)) continue;
    if (sizes.has(asset.name) || asset.state !== 'uploaded'
        || !Number.isSafeInteger(asset.size) || asset.size <= 0
        || (asset.name.endsWith('.sig') && asset.size > 4096)
        || (asset.name.endsWith('.ota.zip') && asset.size > 1153 * 1024 ** 2)
        || asset.browser_download_url !== `${repo}/download/v${v}/${asset.name}`) return null;
    sizes.set(asset.name, asset.size);
  }
  return sizes.size === expected.length ? {v, beta: r.prerelease, names, sizes} : null;
}

function filesize(bytes) {
  if (bytes < 1000) return bytes + ' B';
  const mb = bytes / 1e6;
  if (mb < 1) return Math.ceil(bytes / 1000) + ' kB';
  return mb.toLocaleString('de-DE', { maximumFractionDigits: mb < 10 ? 1 : 0 }) + ' MB';
}

function product(version) {
  return compare(version, '0.12.55') >= 0 ? 'GALAXIO OS' : 'ZOCKO OS';
}

function usbDownloads(release) {
  const ready = release && compare(release.v, '0.11.5') >= 0;
  byId('usb-files').hidden = !ready;
  for (const link of usbLinks) {
    link.removeAttribute('href');
    if (!ready) continue;
    const signature = link.hasAttribute('data-signature');
    const name = release.names[link.dataset.usb] + (signature ? '.sig' : '');
    link.href = `${repo}/download/v${release.v}/${name}`;
    link.querySelector('small').textContent = filesize(release.sizes.get(name));
    link.setAttribute('aria-label', (signature ? 'Signatur ' : 'Updatepaket ') + name + ' herunterladen');
  }
  byId('usb-state').textContent = ready ?
    `${product(release.v)} ${release.v} · ${release.beta ? 'Beta' : 'Stabil'}` +
      (release.v === '0.11.5' ? ' · Für das erste USB-Update brauchst du die nächste Version.' : '') :
    'Aktuell ist kein passendes USB-Paket für diese Auswahl verfügbar.';
}

function largeCard(release) {
  const link = document.querySelector('[data-card]');
  const signature = byId('card-signature');
  const ready = release?.sizes.has(release.names.piLarge);
  link.hidden = signature.hidden = !ready;
  const sig = signature.querySelector('a');
  if (!ready) {
    link.removeAttribute('href');
    sig.removeAttribute('href');
    return;
  }
  const name = release.names.piLarge;
  link.href = `${repo}/download/v${release.v}/${name}`;
  sig.href = link.href + '.sig';
  link.querySelector('small').textContent = filesize(release.sizes.get(name));
}

function show(release, alternative) {
  const {v, beta, names, sizes} = release;
  usbDownloads(release);
  largeCard(release);
  for (const link of links) {
    const name = names[link.dataset.asset];
    link.href = `${repo}/download/v${v}/${name}`;
    link.querySelector('small').textContent = filesize(sizes.get(name));
  }
  byId('channel').textContent = beta ? 'Beta' : 'Stabil';
  byId('channel').classList.toggle('stable', !beta);
  byId('version').textContent = v;
  byId('notes').href = `${repo}/tag/v${v}`;
  byId('notes').setAttribute('aria-label', 'Versionshinweise zu ' + product(v) + ' ' + v + (beta ? ' Beta' : ' Stabil'));
  byId('command').textContent = 'python3 ' + names.zip;
  if (alternative) for (const change of switches) {
    change.hidden = false;
    change.textContent = beta ? 'Zur stabilen Version' : 'Beta testen';
    change.onclick = () => show(alternative, release);
  }
}

async function refresh() {
  // Avoid changing versions between the two clicks while the API is loading.
  const products = document.querySelector('.products');
  products.setAttribute('aria-busy', 'true');
  byId('usb-files').inert = true;
  const fallback = byId('usb-state').textContent;
  byId('usb-state').textContent = 'Versionen werden geprüft …';
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 6500);
  const read = async url => {
    const response = await fetch(url, {
      signal: controller.signal, credentials: 'omit', redirect: 'error',
      referrerPolicy: 'no-referrer', cache: 'no-cache'
    });
    if (!response.ok) throw new Error('GitHub API');
    return response.json();
  };
  try {
    const list = await read(api + '?per_page=20');
    if (!Array.isArray(list)) throw new Error('Release list');
    const choices = list.map(validate).filter(Boolean).sort((a, b) => compare(b.v, a.v));
    let stable = choices.find(r => !r.beta);
    const beta = choices.find(r => r.beta);
    if (!stable && list.length === 20) {
      // The most recent stable release can precede a long sequence of betas.
      const last = await read(api + '/latest').then(validate).catch(() => null);
      if (last && !last.beta) stable = last;
    }
    if (stable) {
      show(stable, beta && compare(beta.v, stable.v) > 0 ? beta : null);
    } else if (beta) {
      show(beta);
    } else {
      usbDownloads(null);
      largeCard(null);
      byId('status').textContent = 'Derzeit ist keine vollständige Version verfügbar. Sieh bitte auf GitHub unter „Alle Versionen“ nach.';
      for (const link of links) link.hidden = true;
      byId('notes').hidden = true;
    }
  } catch {
    // Preserve the explicitly versioned static links under an API rate limit.
    byId('usb-state').textContent = fallback + ' · Versionssuche nicht erreichbar';
    byId('status').textContent = 'Die Versionssuche ist gerade nicht erreichbar. Du kannst die verlinkte Beta ' + byId('version').textContent + ' herunterladen.';
  } finally {
    clearTimeout(timer);
    byId('usb-files').inert = false;
    products.setAttribute('aria-busy', 'false');
  }
}

function openGuide() {
  const box = byId(location.hash.slice(1));
  if (box instanceof HTMLDetailsElement) box.open = true;
}
addEventListener('hashchange', openGuide);
openGuide();
refresh();
