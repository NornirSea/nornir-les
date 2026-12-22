// node test/payments.test.mjs : the payment functions with stand-in Supabase, Stripe and GitHub, and the price check
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {orderPrice} from '../payments/plan.js';
import {verifyStripe, form} from '../payments/util.js';
import {onRequestPost as checkout} from '../functions/api/windfield/checkout.js';
import {onRequestPost as webhook} from '../functions/api/stripe/webhook.js';
import {createHmac} from 'node:crypto';

// 1. the server's price equals the app's for many random orders
const html = readFileSync('studio/app/index.html', 'utf8');
const grab = re => { const m = html.match(re); assert.ok(m, 'missing ' + re); return m[0]; };
const appCode = [grab(/const S = \{[\s\S]*?\};/), 'const R = 6371000, RAD = Math.PI / 180;',
  grab(/function kmBox[\s\S]*?\n\}/), grab(/const dzFor[^\n]*/), grab(/function endTime[^\n]*/), grab(/function hours[^\n]*/),
  grab(/const PRICE = \{[\s\S]*?\};/), grab(/const fetchCap[^\n]*/), grab(/function runCost[\s\S]*?\n\}/),
  grab(/function firstPrice[\s\S]*?\n\}/), grab(/const extraPrice = [\s\S]*?\)\);/),
  grab(/function boxFits[^\n]*/), grab(/function priceOf[^\n]*/),
  // as the app: refused if a side is out of range for the grid (orderErrors and planOne), else priceOf
  'return (o, added) => (o.bbox[1] < -60 || o.bbox[3] > 72 || !boxFits(o.bbox, o.dx)) ? null : priceOf(o.bbox, o.dx, o.directions.length, added);'].join('\n');
const appPrice = new Function(appCode)();
let rnd = 7; const r = () => (rnd = (rnd * 16807) % 2147483647) / 2147483647;
let compared = 0, priced = 0;
for (let i = 0; i < 3000; i++) {
  const lon = 100 + r() * 70, lat = -50 + r() * 40, w = .02 + r() * .5, h = .02 + r() * .4;
  const o = {bbox: [lon, lat, lon + w, lat + h], dx: [50, 100, 200][i % 3], directions: [...new Set(Array.from({length: 1 + (i % 4)}, () => Math.round(r() * 15) * 22.5 | 0))]};
  const added = i % 5 === 0, a = appPrice(o, added), b = orderPrice(o, added);
  if (a !== null && b !== null) { assert.equal(b, a, JSON.stringify(o)); priced++; }
  else if (b !== null) assert.fail('server priced an order the app would refuse: ' + JSON.stringify(o));
  compared++;
}
console.log(`price check: ${priced} priced orders identical (${compared} compared)`);
// the agreed prices (16 Dec 2026): first direction, extra direction, and the limits per grid
const sq = (km, lat = -42.9, lon = 147.35) => { const d = km * 1000 / 6371000 * 180 / Math.PI, e = d / Math.cos(lat * Math.PI / 180); return [lon - e / 2, lat - d / 2, lon + e / 2, lat + d / 2]; };
const one = (km, dx, n = 1, added = false) => orderPrice({bbox: sq(km), dx, directions: Array.from({length: n}, (_, i) => i * 45)}, added);
// starting prices for 6 x 6 km (16 Dec 2026): A$8 / 12 / 18, extra A$3 / 5 / 8; larger areas taper, with a running-cost floor
assert.equal(one(6, 200), 8); assert.equal(one(6, 200, 8), 29); assert.equal(one(6, 100), 12); assert.equal(one(6, 100, 8), 47);
assert.equal(one(6, 50), 18); assert.equal(one(6, 50, 8), 74); assert.equal(one(6, 100, 2, true), 10);
assert.equal(one(20, 100), 29); assert.equal(one(20, 100, 8), 113); assert.equal(one(14.99, 50, 8), 192);
assert.equal(one(99.99, 200, 8), 278); assert.equal(one(59.99, 100, 8), 297);
assert.equal(one(5.9, 200), null); assert.equal(one(5.9, 100), null); assert.equal(one(5.9, 50), null);
assert.equal(one(16, 50), null); assert.equal(one(61, 100), null); assert.equal(one(101, 200), null);
console.log('agreed prices and size limits check');

// 2. Stripe signature
const sec = 'whsec_test', body = '{"a":1}', t = Math.floor(Date.now() / 1000);
const sig = createHmac('sha256', sec).update(`${t}.${body}`).digest('hex');
assert.equal(await verifyStripe(sec, body, `t=${t},v1=${sig}`), true);
assert.equal(await verifyStripe(sec, body + ' ', `t=${t},v1=${sig}`), false);
assert.equal(await verifyStripe(sec, body, `t=${t - 1000},v1=${createHmac('sha256', sec).update(`${t - 1000}.${body}`).digest('hex')}`), false);
assert.equal(form({a: {0: {b: 1}}, c: 'x'}).toString(), 'a%5B0%5D%5Bb%5D=1&c=x');
console.log('signature and form checks pass');

// 3. checkout and webhook against stand-ins
const env = {STRIPE_SECRET_KEY: 'sk_test_x', STRIPE_WEBHOOK_SECRET: sec, SUPABASE_URL: 'https://sb.test', SUPABASE_SERVICE_KEY: 'svc', GH_DISPATCH_TOKEN: 'gh', SITE_URL: 'https://getnornir.com'};
const ORD = {id: '11111111-2222-3333-4444-555555555555', user_id: 'u1', name: 'Test bay', bbox: [147.3, -42.95, 147.42, -42.85], directions: [270, 315], dx: 100, add_to: null, status: 'unpaid', price_aud: 99};
let calls = [], row, OWNED_BBOX;
globalThis.fetch = async (url, opt = {}) => {
  calls.push([opt.method || 'GET', url, opt.body ? String(opt.body) : '']);
  const ok = (j, s = 200) => new Response(j === null ? null : JSON.stringify(j), {status: s});
  if (url.endsWith('/auth/v1/user')) return (opt.headers.Authorization === 'Bearer good') ? ok({id: 'u1', email: 'a@b.c'}) : ok({}, 401);
  if (url.includes('/rest/v1/windfield_orders')) {
    if ((opt.method || 'GET') === 'GET') return ok(url.includes('model_id=eq.') ? (url.includes('user_id=eq.u1') && url.includes('model_id=eq.d777') ? [{bbox: OWNED_BBOX}] : []) : [{...row}]);
    const p = JSON.parse(opt.body); if (url.includes('status=eq.unpaid') && row.status !== 'unpaid') return ok(null, 204); Object.assign(row, p); return ok(null, 204); }
  if (url === 'https://api.stripe.com/v1/checkout/sessions') return ok({id: 'cs_test_1', url: 'https://checkout.stripe.com/c/pay/cs_test_1'});
  if (url.includes('api.github.com')) return new Response(null, {status: 204});
  if (url.includes('/auth/v1/admin/users/u1')) return ok({id: 'u1', email: 'sailor@example.com'});
  if (url === 'https://api.resend.com/emails') return ok({id: 'em_1'});
  return ok({}, 500);
};
const req = (b, auth = 'good') => new Request('https://getnornir.com/api/windfield/checkout', {method: 'POST', headers: {Authorization: 'Bearer ' + auth}, body: JSON.stringify(b)});
row = {...ORD};
let res = await checkout({request: req({order_id: ORD.id}, 'bad'), env}); assert.equal(res.status, 401);
res = await checkout({request: req({order_id: ORD.id}), env}); const j = await res.json(); assert.equal(res.status, 200); assert.ok(j.url.startsWith('https://checkout.stripe.com'));
const sent = new URLSearchParams(calls.find(c => c[1].includes('checkout/sessions'))[2]);
const price = orderPrice(ORD); assert.equal(sent.get('line_items[0][price_data][unit_amount]'), String(price * 100)); assert.equal(sent.get('metadata[order_id]'), ORD.id);
assert.equal(row.stripe_session, 'cs_test_1'); assert.equal(row.price_aud, price);
console.log(`checkout: A$${price} for 2 directions, session saved`);
// adding a direction to a model they own (same area): every direction at the extra price; a model that isn't theirs: full price
const sessPrice = () => Number(new URLSearchParams(calls.filter(c => c[1].includes('checkout/sessions')).pop()[2]).get('line_items[0][price_data][unit_amount]')) / 100;
OWNED_BBOX = ORD.bbox; row = {...ORD, directions: [90], add_to: 'd777'}; await checkout({request: req({order_id: ORD.id}), env});
assert.equal(sessPrice(), orderPrice({...row}, true)); assert.ok(sessPrice() < orderPrice({...row}));
row = {...ORD, directions: [90], add_to: 'd888'}; await checkout({request: req({order_id: ORD.id}), env}); assert.equal(sessPrice(), orderPrice({...row}));
OWNED_BBOX = [ORD.bbox[0] - 0.1, ...ORD.bbox.slice(1)]; row = {...ORD, directions: [90], add_to: 'd777'}; await checkout({request: req({order_id: ORD.id}), env}); assert.equal(sessPrice(), orderPrice({...row}));
console.log(`checkout: added direction on an owned model A$${orderPrice({...ORD, directions: [90]}, true)}; not owned or another area A$${orderPrice({...ORD, directions: [90]})}`);
row = {...ORD, stripe_session: 'cs_test_1', price_aud: price};
row = {...row, user_id: 'someone-else'}; res = await checkout({request: req({order_id: ORD.id}), env}); assert.equal(res.status, 404); row.user_id = 'u1';
// webhook: paid -> order paid and Nornir emailed; never started automatically (paid runs go on AWS); a repeat does nothing more
const evt = amount => JSON.stringify({type: 'checkout.session.completed', data: {object: {payment_status: 'paid', amount_total: amount, currency: 'aud', metadata: {order_id: ORD.id}}}});
const hook = async b => { const tt = Math.floor(Date.now() / 1000); return webhook({request: new Request('https://getnornir.com/api/stripe/webhook', {method: 'POST', body: b,
  headers: {'Stripe-Signature': `t=${tt},v1=${createHmac('sha256', sec).update(`${tt}.${b}`).digest('hex')}`}}), env}); };
env.GH_DISPATCH_TOKEN = 'ghp_test'; env.RESEND_API_KEY = 're_test';        // even with a run token set, nothing starts on GitHub
calls = []; res = await hook(evt(price * 100)); assert.equal(res.status, 200); assert.equal(row.status, 'paid'); assert.ok(row.paid_at);
assert.ok(!calls.some(c => c[1].includes('api.github.com')));
const mails = calls.filter(c => c[1].includes('api.resend.com')).map(c => JSON.parse(c[2])); assert.equal(mails.length, 2);
const toCust = mails.find(m => m.to.includes('sailor@example.com')), toUs = mails.find(m => m.to.includes('hello@getnornir.com'));
assert.ok(toCust && /got your order/.test(toCust.subject) && toCust.html.includes('NW') && toCust.text.includes('A$'));
// the customer's email is a valid tax invoice: labelled, seller and ABN, date, description, GST (1/11), buyer, "includes GST"
for (const need of ['Tax invoice', 'Forward Slash Tasmania Pty Ltd', '51 685 341 459', 'Windfield wind model', 'total price includes GST', 'sailor@example.com', `A$${(Math.round(price * 100 / 11) / 100).toFixed(2)}`])
  assert.ok(toCust.html.includes(need) && toCust.text.toLowerCase().includes(need.toLowerCase()), 'tax invoice needs: ' + need);
assert.ok(/Tax invoice WF-/.test(toCust.subject));
assert.ok(toUs && toUs.text.includes(ORD.id) && toUs.html.includes('sailor@example.com') && toUs.reply_to === 'hello@getnornir.com');
calls = []; res = await hook(evt(price * 100)); assert.equal((await res.json()).already, 'paid'); assert.ok(!calls.some(c => c[1].includes('api.resend.com')));
row = {...ORD, price_aud: price}; calls = []; await hook(evt(1)); assert.equal(row.status, 'paid'); assert.ok(/differs/.test(row.note)); assert.ok(!calls.some(c => c[1].includes('api.github.com')));
res = await webhook({request: new Request('https://x/api/stripe/webhook', {method: 'POST', body: evt(100), headers: {'Stripe-Signature': 't=1,v1=00'}}), env}); assert.equal(res.status, 400);
res = await checkout({request: req({order_id: ORD.id}), env: {}}); assert.equal(res.status, 503);
console.log('webhook: marks paid, emails the customer (order received) and Nornir once, never starts a run itself; wrong amount held for checking; bad signature refused; not set up -> 503');
console.log('ALL PASS');
