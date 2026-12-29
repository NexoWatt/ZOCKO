// One loopback process per private state directory, behind a TLS reverse proxy.
import { createPrivateKey, randomUUID, sign } from 'node:crypto';
import { readFileSync, lstatSync, renameSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { AMOUNT, CURRENCY, SKU, binding, Failure, stripeCheckout, validSession } from './stripe.mjs';

function exact(obj, fields) {
  return obj && typeof obj === 'object' && !Array.isArray(obj) &&
    Object.keys(obj).length === fields.length && fields.every(f => Object.hasOwn(obj, f));
}

function validatePack(pack) {
  const valid = exact(pack, ['version', 'themes']) && pack.version === 1 &&
    Array.isArray(pack.themes) && pack.themes.length === 3 && pack.themes.every(theme =>
      exact(theme, ['name', 'accent', 'glow', 'base', 'pattern']) &&
      typeof theme.name === 'string' && /^[A-Za-z0-9 -]{1,28}$/.test(theme.name) && theme.name.trim() &&
      ['orbit', 'grid', 'wave'].includes(theme.pattern) &&
      [theme.accent, theme.glow, theme.base].every(c => typeof c === 'string' && /^#[0-9a-fA-F]{6}$/.test(c)));
  if (!valid) throw new Error('Invalid pack');
  return pack;
}

function readPrivate(path) {
  if (!isAbsolute(path)) throw new Error('Absolute path required');
  const st = lstatSync(path);
  if (!st.isFile() || st.mode & 0o077 || st.size > 16384) throw new Error('Private file required');
  return readFileSync(path, 'utf8').trim();
}

function loadSession(path) {
  try {
    const pending = JSON.parse(readPrivate(path));
    if (!exact(pending, ['session', 'url']) || !validSession(pending.session)) throw new Error('Invalid state');
    return pending;
  } catch (error) {
    if (error.code === 'ENOENT') return null;
    throw error;
  }
}

async function body(req) {
  if (!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(req.headers['content-type'] || '')) {
    throw new Failure(415, 'json_required');
  }
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > 1024) throw new Failure(413, 'too_large');
    chunks.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new Failure(400, 'invalid_json');
  }
}

export function createCheckoutServer(env, request = fetch) {
  const origin = new URL(env.ZOCKO_PUBLIC_ORIGIN);
  if (origin.protocol !== 'https:' || origin.origin !== env.ZOCKO_PUBLIC_ORIGIN) {
    throw new Error('HTTPS origin required');
  }
  const dir = env.ZOCKO_STATE_DIR;
  const st = lstatSync(dir);
  if (!isAbsolute(dir) || !st.isDirectory() || st.mode & 0o077) throw new Error('Private state directory required');
  const stripe = stripeCheckout(readPrivate(env.ZOCKO_STRIPE_KEY_FILE), origin.origin, request);
  const signingKey = createPrivateKey(readPrivate(env.ZOCKO_SIGNING_KEY_FILE));
  if (signingKey.asymmetricKeyType !== 'ed25519') throw new Error('Ed25519 required');
  const pack = validatePack(JSON.parse(readPrivate(env.ZOCKO_PACK_FILE)));
  const creating = new Map();

  async function create(token, path) {
    const previous = loadSession(path);
    const result = await stripe.checkout(token, previous);
    if (result.session !== previous?.session) {
      const temp = path + '.' + randomUUID();
      writeFileSync(temp, JSON.stringify(result), { flag: 'wx', mode: 0o600, flush: true });
      renameSync(temp, path);
    }
    return result;
  }

  async function processRequest(req) {
    const claim = req.url === '/v1/claim';
    if (!claim && req.url !== '/v1/checkout') throw new Failure(404, 'not_found');
    if (req.method !== 'POST') throw new Failure(405, 'post_required');
    const data = await body(req);
    if (!exact(data, claim ? ['device', 'session'] : ['device']) ||
        typeof data.device !== 'string' || !/^[0-9a-f]{64}$/.test(data.device) ||
        (claim && !validSession(data.session))) throw new Failure(400, 'invalid_request');
    const token = binding(data.device);
    const path = join(dir, token);
    if (!claim) {
      if (!creating.has(token)) {
        creating.set(token, create(token, path).finally(() => creating.delete(token)));
      }
      return creating.get(token);
    }
    if (loadSession(path)?.session !== data.session) throw new Failure(403, 'unrecognized');
    const { state } = await stripe.retrieve(token, data.session);
    if (state === 'expired') throw new Failure(410, 'expired');
    if (state === 'pending') return { pending: true };
    if (state !== 'paid') throw new Failure(403, 'unrecognized');
    const bytes = Buffer.from(JSON.stringify({
      sku: SKU, amount: AMOUNT, currency: CURRENCY, device: data.device, mode: 'test', pack,
    }));
    return { payload: bytes.toString('base64url'), signature: sign(null, bytes, signingKey).toString('base64url') };
  }

  let active = 0;
  return createServer({ headersTimeout: 5000, requestTimeout: 15000, maxHeaderSize: 4096 }, async (req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'");
    if (req.method === 'GET' && ['/return', '/cancel'].includes(req.url)) {
      res.setHeader('Content-Type', 'text/plain; charset=utf-8');
      res.end(req.url === '/return'
        ? 'ZOCKO Premium · Testmodus\nZurück zu ZOCKO und den Zahlungsstatus prüfen. Es wurde kein echtes Geld abgebucht.'
        : 'ZOCKO Premium · Testmodus\nTest abgebrochen. Du kannst zu ZOCKO zurückkehren.');
      return;
    }
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    active++;
    try {
      if (active > 16) throw new Failure(429, 'busy');
      const result = await processRequest(req);
      res.end(JSON.stringify(result));
    } catch (err) {
      const failure = err instanceof Failure ? err : new Failure(500, 'internal');
      res.statusCode = failure.status;
      res.setHeader('Connection', 'close');
      res.end(JSON.stringify({ error: failure.message }));
    } finally {
      active--;
    }
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const port = Number(process.env.PORT ?? 8787);
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error();
    const app = createCheckoutServer(process.env);
    app.on('error', () => {
      console.error('ZOCKO Testserver konnte nicht gestartet werden.');
      process.exitCode = 1;
    });
    app.listen(port, '127.0.0.1', () => console.log('ZOCKO Premium · Testmodus · 127.0.0.1:' + port));
  } catch {
    console.error('Konfiguration für den ZOCKO-Testserver prüfen. Details stehen in commerce/README.md.');
    process.exitCode = 1;
  }
}
