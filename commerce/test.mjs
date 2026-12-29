import test from 'node:test';
import assert from 'node:assert/strict';
import { generateKeyPairSync, verify } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createCheckoutServer } from './server.mjs';

const DEVICE = '54'.repeat(32);
const ID = 'cs_test_' + 'T'.repeat(58);
const KEY = 'sk_test_' + 'X'.repeat(32);
const ORIGIN = 'https://sandbox.example.org';
const demo = readFileSync(new URL('./demo-pack.json', import.meta.url), 'utf8');

async function listen(t, server) {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => server.close());
  return 'http://127.0.0.1:' + server.address().port;
}

// Both sides use real, loopback-only HTTP. The production Stripe host is never contacted.
async function setup(t) {
  const dir = mkdtempSync(fileURLToPath(new URL('./.sandbox-', import.meta.url)));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const { publicKey, privateKey } = generateKeyPairSync('ed25519');
  function file(name, contents) {
    const path = join(dir, name);
    writeFileSync(path, contents, { mode: 0o600 });
    return path;
  }
  const env = {
    ZOCKO_PUBLIC_ORIGIN: ORIGIN, ZOCKO_STATE_DIR: dir,
    ZOCKO_STRIPE_KEY_FILE: file('api', KEY),
    ZOCKO_SIGNING_KEY_FILE: file('private', privateKey.export({ type: 'pkcs8', format: 'pem' })),
    ZOCKO_PACK_FILE: file('pack', demo),
  };
  const ctx = { env, publicKey, calls: [], id: ID, http: 200, failures: 0, modify: () => {} };
  const mock = await listen(t, createServer(async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    const url = new URL(req.url, 'http://localhost');
    const form = req.method === 'POST' ? new URLSearchParams(body) : url.searchParams;
    ctx.calls.push({ method: req.method, headers: req.headers, path: url.pathname, form });
    if (req.method === 'POST') ctx.binding = form.get('metadata[binding]');
    if (ctx.failures > 0) {
      ctx.failures--;
      res.writeHead(503).end('upstream failure');
      return;
    }
    const session = {
      object: 'checkout.session', id: ctx.id, mode: 'payment', livemode: false,
      url: 'https://checkout.stripe.com/c/pay/' + ctx.id + '#opaque',
      metadata: { sku: 'zocko-premium-v1', binding: ctx.binding },
      currency: 'eur', amount_total: 1999, amount_subtotal: 1999,
      total_details: { amount_discount: 0, amount_shipping: 0 },
      adaptive_pricing: { enabled: false },
      payment_status: 'unpaid', status: 'open', payment_method_types: ['paypal', 'card'],
      customer_details: { email: 'private@example.org' },
      line_items: { has_more: false, data: [{
        amount_total: 1999, currency: 'eur', quantity: 1,
        price: { type: 'one_time', livemode: false, unit_amount: 1999, currency: 'eur',
          tax_behavior: 'inclusive', product: {
            object: 'product', name: 'ZOCKO Premium – Test', livemode: false,
            metadata: { sku: 'zocko-premium-v1' },
          } },
      }] },
    };
    if (ctx.expired && req.method === 'GET') session.status = 'expired';
    if (ctx.method) {
      session.status = 'complete';
      session.payment_status = 'paid';
      session.url = null;
      session.payment_intent = {
        object: 'payment_intent', status: 'succeeded', livemode: false,
        amount_received: 1999, currency: 'eur', latest_charge: {
          object: 'charge', captured: true, paid: true, livemode: false,
          amount_captured: 1999, amount_refunded: 0, refunded: false, disputed: false,
          currency: 'eur', payment_method_details: { type: ctx.method },
        },
      };
    }
    ctx.modify(session);
    res.writeHead(ctx.http, { 'Content-Type': 'application/json' }).end(JSON.stringify(session));
  }));
  function stripeRequest(url, options) {
    const u = new URL(url);
    if (u.origin !== 'https://api.stripe.com' || options.redirect !== 'error') throw new Error();
    return fetch(mock + u.pathname + u.search, options);
  }
  ctx.restart = async () => { ctx.api = await listen(t, createCheckoutServer(env, stripeRequest)); };
  await ctx.restart();
  ctx.post = async (endpoint, data, status = 200) => {
    const res = await fetch(ctx.api + '/v1/' + endpoint, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
    });
    const result = await res.json();
    assert.equal(res.status, status, JSON.stringify(result));
    assert.equal(res.headers.get('cache-control'), 'no-store');
    assert.ok(!JSON.stringify(result).includes('private@example.org'));
    assert.ok(!JSON.stringify(result).includes(KEY));
    if (status !== 200) assert.deepEqual(Object.keys(result), ['error']);
    return result;
  };
  ctx.checkout = (status = 200) => ctx.post('checkout', { device: DEVICE }, status);
  ctx.claim = (status = 200) => ctx.post('claim', { device: DEVICE, session: ID }, status);
  return ctx;
}

for (const method of ['card', 'paypal']) {
  test(method + ' · pending, paid, repeatable signed claim after restart', async t => {
    const c = await setup(t);
    const start = await c.checkout();
    assert.deepEqual(start, { session: ID, url: 'https://checkout.stripe.com/c/pay/' + ID + '#opaque' });
    const { headers, form, path } = c.calls[0];
    assert.equal(headers.authorization, 'Bearer ' + KEY);
    assert.equal(path, '/v1/checkout/sessions');
    assert.equal(headers['stripe-version'], '2025-08-27.basil');
    assert.equal(form.get('mode'), 'payment');
    assert.equal(form.get('success_url'), ORIGIN + '/return');
    assert.equal(form.get('cancel_url'), ORIGIN + '/cancel');
    assert.deepEqual(form.getAll('payment_method_types[]'), ['card', 'paypal']);
    assert.equal(form.get('adaptive_pricing[enabled]'), 'false');
    assert.equal(form.get('automatic_tax[enabled]'), 'false');
    assert.equal(form.get('allow_promotion_codes'), 'false');
    assert.equal(form.get('line_items[0][price_data][currency]'), 'eur');
    assert.equal(form.get('line_items[0][price_data][unit_amount]'), '1999');
    assert.equal(form.get('line_items[0][price_data][tax_behavior]'), 'inclusive');
    assert.equal(form.get('line_items[0][price_data][product_data][metadata][sku]'), 'zocko-premium-v1');
    assert.equal(form.get('line_items[0][quantity]'), '1');
    assert.match(form.get('metadata[binding]'), /^[0-9a-f]{64}$/);
    assert.ok(!form.toString().includes(DEVICE));
    assert.ok(!/optional_items|adjustable_quantity|line_items%5B1/.test(form.toString()));
    assert.deepEqual(await c.claim(), { pending: true });
    assert.equal(c.calls[1].path, '/v1/checkout/sessions/' + ID);
    assert.deepEqual(c.calls[1].form.getAll('expand[]'), ['line_items.data.price.product', 'payment_intent.latest_charge']);
    const page = await fetch(c.api + '/return');
    assert.match(await page.text(), /Testmodus/);
    assert.deepEqual(await c.claim(), { pending: true });
    c.method = method;
    const receipt = await c.claim();
    assert.deepEqual(Object.keys(receipt), ['payload', 'signature']);
    assert.match(receipt.signature, /^[A-Za-z0-9_-]{86}$/);
    assert.match(receipt.payload, /^[A-Za-z0-9_-]+$/);
    const raw = Buffer.from(receipt.payload, 'base64url');
    assert.ok(raw.length < 4096);
    assert.ok(verify(null, raw, c.publicKey, Buffer.from(receipt.signature, 'base64url')));
    assert.deepEqual(JSON.parse(raw), {
      sku: 'zocko-premium-v1', amount: 1999, currency: 'eur', device: DEVICE,
      mode: 'test', pack: JSON.parse(demo),
    });
    await c.restart();
    assert.deepEqual(await c.claim(), receipt);
    assert.deepEqual(await c.checkout(), start);
    assert.equal(c.calls.filter(r => r.method === 'POST').length, 1);
  });
}

test('retries reuse the key, duplicate checkout coalesces, expiry permits a new purchase', async t => {
  const c = await setup(t);
  c.failures = 1;
  const [a, b] = await Promise.all([c.checkout(), c.checkout()]);
  assert.deepEqual(a, b);
  assert.equal(c.calls.length, 2);
  const key = c.calls[0].headers['idempotency-key'];
  assert.match(key, /^[0-9a-f]{64}$/);
  assert.equal(c.calls[1].headers['idempotency-key'], key);
  assert.equal(c.calls[0].form.toString(), c.calls[1].form.toString());
  await c.restart();
  assert.deepEqual(await c.checkout(), a);
  assert.equal(c.calls.at(-1).method, 'GET');
  c.expired = true;
  assert.equal((await c.claim(410)).error, 'expired');
  assert.equal(c.calls.at(-1).method, 'GET');
  await c.checkout();
  assert.equal(c.calls.at(-1).method, 'POST');
  assert.notEqual(c.calls.at(-1).headers['idempotency-key'], key);
});

test('ZOCKO OS · Python and OpenSSL verify the Node server response', {
  skip: process.env.ZOCKO_TEST_OS !== '1',
}, async t => {
  const c = await setup(t);
  const checkout = await c.checkout();
  c.method = 'paypal';
  const receipt = await c.claim();
  const result = spawnSync('python3', ['-B', '-c', `
import json, sys
import premium_service as os_client
checkout, receipt, public_key, expected = json.load(sys.stdin)
assert os_client._checkout_url(checkout) == checkout["url"]
device, pack = os_client._receipt(receipt, public_key.encode("ascii"), expected)
assert device == expected and len(pack["themes"]) == 3
`], {
    cwd: new URL('../os/menu/', import.meta.url),
    input: JSON.stringify([checkout, receipt, c.publicKey.export({ type: 'spki', format: 'pem' }), DEVICE]),
    encoding: 'utf8', timeout: 10000,
  });
  assert.equal(result.status, 0, result.stderr);
});

test('both server state and authenticated Stripe data bind the payment', async t => {
  const c = await setup(t);
  await c.checkout();
  c.method = 'paypal';
  await c.post('claim', { device: 'f'.repeat(64), session: ID }, 403);
  await c.post('claim', { device: DEVICE, session: ID + 'Z' }, 403);
  assert.equal(c.calls.length, 1);
  for (const change of [
    s => { s.metadata.sku = 'other'; }, s => { s.metadata.binding = 'bad'; },
    s => { s.payment_intent.latest_charge.disputed = true; },
    s => { s.payment_intent.latest_charge.amount_refunded = 1; },
  ]) {
    c.modify = change;
    await c.claim(403);
  }
  for (const change of [
    s => { s.livemode = true; }, s => { s.id += 'X'; }, s => { s.mode = 'subscription'; },
    s => { s.amount_total = 1; }, s => { s.currency = 'usd'; }, s => { s.status = 'open'; },
    s => { s.payment_status = 'no_payment_required'; }, s => { s.line_items.has_more = true; },
    s => { s.line_items.data[0].price.product.metadata.sku = 'other'; },
    s => { s.line_items.data[0].quantity = 2; }, s => { s.payment_intent.status = 'processing'; },
    s => { s.payment_intent.latest_charge.payment_method_details.type = 'unlisted'; },
    s => { s.payment_intent.latest_charge.livemode = true; }, s => { s.payment_intent = null; },
  ]) {
    c.modify = change;
    await c.claim(502);
  }
  c.http = 403;
  assert.equal((await c.claim(502)).error, 'stripe_unavailable');
  assert.equal(c.calls.filter(r => r.method === 'POST').length, 1);
});

test('reject hostile client inputs before network and invalid checkout links before delivery', async t => {
  const c = await setup(t);
  for (const data of [{}, { device: 'x' }, { device: DEVICE, price: 42 }, { device: DEVICE, pack: {} }]) {
    await c.post('checkout', data, 400);
  }
  await c.post('claim', { device: DEVICE, session: 'cs_live_' + 'a'.repeat(64) }, 400);
  await c.post('claim', { device: DEVICE, session: ID, paid: true }, 400);
  await c.post('claim', { device: DEVICE, session: '../' }, 400);
  await c.post('checkout', { device: 'A'.repeat(1025) }, 413);
  assert.equal(c.calls.length, 0);
  for (const change of [
    s => { s.url = 'https://checkout.stripe.com.evil.invalid/' + ID; },
    s => { s.url = 'https://checkout.stripe.com/c/pay/' + ID + 'Z'; },
    s => { s.url = 'http://checkout.stripe.com/c/pay/' + ID; },
    s => { s.adaptive_pricing.enabled = true; }, s => { s.payment_method_types = ['card']; },
  ]) {
    c.modify = change;
    await c.checkout(502);
  }
});

test('reject live credentials, insecure permissions, non-HTTPS and invalid pack', async t => {
  const c = await setup(t);
  const check = () => createCheckoutServer(c.env);
  for (const prefix of ['sk_live_', 'rk_live_', 'pk_test_']) {
    writeFileSync(c.env.ZOCKO_STRIPE_KEY_FILE, prefix + 'A'.repeat(32));
    assert.throws(check, /sandbox/);
  }
  writeFileSync(c.env.ZOCKO_STRIPE_KEY_FILE, KEY);
  assert.throws(() => createCheckoutServer({ ...c.env, ZOCKO_PUBLIC_ORIGIN: 'http://example.org' }));
  chmodSync(c.env.ZOCKO_PACK_FILE, 0o644);
  assert.throws(check, /Private file/);
  chmodSync(c.env.ZOCKO_PACK_FILE, 0o600);
  for (const change of [
    p => { p.themes[0].name = '<script>'; }, p => { p.themes[1].accent = 'colour'; },
    p => { p.themes[0].url = 'https://example.org/'; }, p => { p.themes.pop(); },
    p => { p.version = 2; }, p => { p.themes[0].pattern = 'invalid'; },
  ]) {
    const pack = JSON.parse(demo);
    change(pack);
    writeFileSync(c.env.ZOCKO_PACK_FILE, JSON.stringify(pack));
    assert.throws(check, /Invalid pack/);
  }
});
