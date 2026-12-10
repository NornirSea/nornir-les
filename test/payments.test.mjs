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
const appCode = [grab(/const S = \{[\s\S]*?\};/), grab(/const PRICE = \{[^}]*\};/), 'const R = 6371000, RAD = Math.PI / 180;',
  grab(/function kmBox[\s\S]*?\n\}/), grab(/const dzFor = [^\n]*/), grab(/function endTime[^\n]*/), grab(/function hours[^\n]*/),
  grab(/function layout[\s\S]*?\n\}/), grab(/const fits = [^\n]*/), grab(/function planOne[^\n]*/),
  'return (o) => { let t = 0; for (const d of o.directions) { const l = planOne(o.bbox, d, o.dx); if (!l) return null; t += Math.round(PRICE.base + PRICE.perHour * l.hours); } return t; };'].join('\n');
const appPrice = new Function(appCode)();
let rnd = 7; const r = () => (rnd = (rnd * 16807) % 2147483647) / 2147483647;
let compared = 0, priced = 0;
for (let i = 0; i < 3000; i++) {
  const lon = 100 + r() * 70, lat = -50 + r() * 40, w = .02 + r() * .5, h = .02 + r() * .4;
  const o = {bbox: [lon, lat, lon + w, lat + h], dx: [50, 100, 200][i % 3], directions: [...new Set(Array.from({length: 1 + (i % 4)}, () => Math.round(r() * 15) * 22.5 | 0))]};
  const a = appPrice(o), b = orderPrice(o);
  if (a !== null && b !== null) { assert.equal(b, a, JSON.stringify(o)); priced++; }
  else if (b !== null) assert.fail('server priced an order the app would refuse: ' + JSON.stringify(o));
  compared++;
}
console.log(`price check: ${priced} priced orders identical (${compared} compared)`);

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
let calls = [], row;
globalThis.fetch = async (url, opt = {}) => {
  calls.push([opt.method || 'GET', url, opt.body ? String(opt.body) : '']);
  const ok = (j, s = 200) => new Response(j === null ? null : JSON.stringify(j), {status: s});
  if (url.endsWith('/auth/v1/user')) return (opt.headers.Authorization === 'Bearer good') ? ok({id: 'u1', email: 'a@b.c'}) : ok({}, 401);
  if (url.includes('/rest/v1/windfield_orders')) {
    if ((opt.method || 'GET') === 'GET') return ok([{...row}]);
    const p = JSON.parse(opt.body); if (url.includes('status=eq.unpaid') && row.status !== 'unpaid') return ok(null, 204); Object.assign(row, p); return ok(null, 204); }
  if (url === 'https://api.stripe.com/v1/checkout/sessions') return ok({id: 'cs_test_1', url: 'https://checkout.stripe.com/c/pay/cs_test_1'});
  if (url.includes('api.github.com')) return new Response(null, {status: 204});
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
row = {...row, user_id: 'someone-else'}; res = await checkout({request: req({order_id: ORD.id}), env}); assert.equal(res.status, 404); row.user_id = 'u1';
// webhook: paid -> order paid and run started; a repeat does nothing more
const evt = amount => JSON.stringify({type: 'checkout.session.completed', data: {object: {payment_status: 'paid', amount_total: amount, currency: 'aud', metadata: {order_id: ORD.id}}}});
const hook = async b => { const tt = Math.floor(Date.now() / 1000); return webhook({request: new Request('https://getnornir.com/api/stripe/webhook', {method: 'POST', body: b,
  headers: {'Stripe-Signature': `t=${tt},v1=${createHmac('sha256', sec).update(`${tt}.${b}`).digest('hex')}`}}), env}); };
calls = []; res = await hook(evt(price * 100)); assert.equal(res.status, 200); assert.equal(row.status, 'running'); assert.ok(row.paid_at);
const dispatch = calls.find(c => c[1].includes('api.github.com')); assert.ok(dispatch); const inp = JSON.parse(JSON.parse(dispatch[2]).inputs.order); assert.equal(inp.ref, ORD.id); assert.deepEqual(inp.directions, [270, 315]);
calls = []; res = await hook(evt(price * 100)); assert.equal((await res.json()).already, 'running'); assert.ok(!calls.some(c => c[1].includes('api.github.com')));
row = {...ORD, price_aud: price}; calls = []; await hook(evt(1)); assert.equal(row.status, 'paid'); assert.ok(/differs/.test(row.note)); assert.ok(!calls.some(c => c[1].includes('api.github.com')));
res = await webhook({request: new Request('https://x/api/stripe/webhook', {method: 'POST', body: evt(100), headers: {'Stripe-Signature': 't=1,v1=00'}}), env}); assert.equal(res.status, 400);
res = await checkout({request: req({order_id: ORD.id}), env: {}}); assert.equal(res.status, 503);
console.log('webhook: marks paid and starts the run once; wrong amount held for checking; bad signature refused; not set up -> 503');
console.log('ALL PASS');
