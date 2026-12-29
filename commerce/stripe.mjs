// Stripe Checkout sandbox only. Never forward a client URL, amount or method.
import { createHash } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';

export const SKU = 'zocko-premium-v1';
export const AMOUNT = 1999;
export const CURRENCY = 'eur';
const NAME = 'ZOCKO Premium – Test';
const ENDPOINT = 'https://api.stripe.com/v1/checkout/sessions';
export const validSession = id => typeof id === 'string' && /^cs_test_[a-zA-Z0-9]{12,192}$/.test(id);
export const binding = device => createHash('sha256').update(SKU + ':test:' + device).digest('hex');

export class Failure extends Error {
  constructor(status, code) {
    super(code);
    this.status = status;
  }
}

function checked(condition) {
  if (!condition) throw new Failure(502, 'stripe_invalid');
}

function validate(session, token, id) {
  checked(session?.object === 'checkout.session' && validSession(session.id) &&
    (!id || id === session.id) && session.livemode === false && session.mode === 'payment');
  if (session.metadata?.binding !== token || session.metadata?.sku !== SKU) {
    throw new Failure(403, 'unrecognized');
  }
  const methods = session.payment_method_types;
  const items = session.line_items;
  const item = items?.data?.[0];
  const price = item?.price;
  const product = price?.product;
  checked(session.currency === CURRENCY && session.amount_total === AMOUNT &&
    session.amount_subtotal === AMOUNT && session.total_details?.amount_discount === 0 &&
    session.total_details.amount_shipping === 0 && session.adaptive_pricing?.enabled !== true &&
    Array.isArray(methods) && methods.length === 2 && methods.includes('card') && methods.includes('paypal') &&
    Array.isArray(items?.data) && items.has_more === false && items.data.length === 1 &&
    item?.quantity === 1 && item.currency === CURRENCY && item.amount_total === AMOUNT &&
    price?.type === 'one_time' && price.unit_amount === AMOUNT && price.currency === CURRENCY &&
    price.livemode === false && price.tax_behavior === 'inclusive' &&
    product?.object === 'product' && product.livemode === false && product.name === NAME &&
    product.metadata?.sku === SKU);
  if (session.status === 'expired' && session.payment_status === 'unpaid') return 'expired';
  checked(session.status === 'open' || session.status === 'complete');
  if (session.payment_status === 'unpaid') return 'pending';
  checked(session.status === 'complete' && session.payment_status === 'paid');
  // Also reject previously refunded or disputed payments on subsequent requests.
  const intent = session.payment_intent;
  const charge = intent?.latest_charge;
  checked(intent?.object === 'payment_intent' && intent.livemode === false &&
    intent.status === 'succeeded' && intent.currency === CURRENCY && intent.amount_received === AMOUNT &&
    charge?.object === 'charge' && charge.livemode === false && charge.paid === true &&
    charge.captured === true && charge.amount_captured === AMOUNT && charge.currency === CURRENCY &&
    methods.includes(charge.payment_method_details?.type));
  if (charge.amount_refunded !== 0 || charge.refunded !== false || charge.disputed !== false) {
    throw new Failure(403, 'payment_unavailable');
  }
  return 'paid';
}

function checkoutLink(session) {
  const { id, url } = session;
  // Do not reconstruct the opaque Stripe fragment or send it to a QR service.
  const expected = 'https://checkout.stripe.com/c/pay/' + id;
  checked(validSession(id) && typeof url === 'string' && url.length <= 2048 &&
    url.startsWith(expected) && !url.includes('\\') && /^(?:[?#][!-~]+)?$/.test(url.slice(expected.length)));
  return { url, session: id };
}

export function stripeCheckout(key, origin, request = fetch) {
  if (typeof key !== 'string' || !/^(sk|rk)_test_[A-Za-z0-9]{12,240}$/.test(key)) {
    throw new Error('Stripe sandbox key required');
  }
  const expand = new URLSearchParams();
  expand.append('expand[]', 'line_items.data.price.product');
  expand.append('expand[]', 'payment_intent.latest_charge');

  async function stripe(url, form, idempotency) {
    const headers = { Authorization: 'Bearer ' + key, 'Stripe-Version': '2025-08-27.basil' };
    if (form) headers['Idempotency-Key'] = idempotency;
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const response = await request(url, {
          method: form ? 'POST' : 'GET', headers, body: form, redirect: 'error',
          signal: AbortSignal.timeout(3000),
        });
        if (response.ok) return await response.json();
        await response.body?.cancel();
        if (response.status < 500 && ![409, 429].includes(response.status)) break;
      } catch {
        // Never echo raw network errors, credentials, buyer data or Stripe responses.
      }
      if (!attempt) await sleep(250);
    }
    throw new Failure(502, 'stripe_unavailable');
  }

  async function retrieve(token, id) {
    if (!validSession(id)) throw new Failure(400, 'invalid_session');
    const session = await stripe(ENDPOINT + '/' + id + '?' + expand);
    return { session, state: validate(session, token, id) };
  }

  async function checkout(token, previous) {
    if (previous) {
      const current = await retrieve(token, previous.session);
      // A paid attempt may have been dismissed locally before the buyer claimed
      // the receipt. Replay its original link so the console can resume polling.
      if (current.state !== 'expired') return checkoutLink({ id: current.session.id, url: previous.url });
    }
    // Rotate only after Stripe confirms expiry. Same body/key after response loss.
    const idempotency = binding(token + ':' + (previous?.session || 'first'));
    const form = new URLSearchParams(expand);
    form.set('mode', 'payment');
    form.set('locale', 'de');
    form.set('success_url', origin + '/return');
    form.set('cancel_url', origin + '/cancel');
    form.set('metadata[sku]', SKU);
    form.set('metadata[binding]', token);
    form.set('adaptive_pricing[enabled]', 'false');
    form.set('automatic_tax[enabled]', 'false');
    form.set('allow_promotion_codes', 'false');
    form.append('payment_method_types[]', 'card');
    form.append('payment_method_types[]', 'paypal');
    const price = 'line_items[0][price_data]';
    form.set('line_items[0][quantity]', '1');
    form.set(price + '[currency]', CURRENCY);
    form.set(price + '[unit_amount]', String(AMOUNT));
    form.set(price + '[tax_behavior]', 'inclusive');
    form.set(price + '[product_data][name]', NAME);
    form.set(price + '[product_data][metadata][sku]', SKU);
    const session = await stripe(ENDPOINT, form, idempotency);
    checked(validate(session, token) === 'pending' && session.status === 'open');
    return checkoutLink(session);
  }

  return { checkout, retrieve };
}
