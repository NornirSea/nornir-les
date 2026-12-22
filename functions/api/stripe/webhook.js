// POST /api/stripe/webhook  (Stripe calls this; signed with STRIPE_WEBHOOK_SECRET)
// checkout.session.completed and paid: mark the Windfield order paid and email Nornir. The run is started by Nornir on AWS
// (never automatically on GitHub). Safe to receive twice: only an unpaid order moves on.
import {json, safe, missing, db, verifyStripe} from '../../../payments/util.js';
import {send, emailOf, orderReceived, newOrderForNornir} from '../../../payments/email.js';

export const onRequestPost = safe(async function ({request, env}) {
  const no = missing(env, ['STRIPE_WEBHOOK_SECRET', 'SUPABASE_URL', 'SUPABASE_SERVICE_KEY']); if (no) return no;
  const body = await request.text();
  if (!await verifyStripe(env.STRIPE_WEBHOOK_SECRET, body, request.headers.get('Stripe-Signature'))) return json({error: 'bad signature'}, 400);
  const ev = JSON.parse(body);
  if (ev.type !== 'checkout.session.completed' && ev.type !== 'checkout.session.async_payment_succeeded') return json({ok: true, ignored: ev.type});
  const s = ev.data.object, id = s.metadata?.order_id;
  if (s.payment_status !== 'paid' || !id) return json({ok: true, waiting: true});
  const [o] = await db(env, `windfield_orders?id=eq.${id}&select=id,user_id,name,bbox,directions,dx,add_to,status,price_aud`);
  if (!o) return json({error: 'order not found'}, 404);
  if (o.status !== 'unpaid') return json({ok: true, already: o.status});
  if (s.amount_total !== Math.round(Number(o.price_aud) * 100) || s.currency !== 'aud') {
    await db(env, `windfield_orders?id=eq.${id}`, {method: 'PATCH', body: {status: 'paid', paid_at: new Date().toISOString(), amount_paid: s.amount_total / 100, note: 'amount differs from the order price: check before running'}});
    return json({ok: true, check: true});
  }
  await db(env, `windfield_orders?id=eq.${id}&status=eq.unpaid`, {method: 'PATCH', body: {status: 'paid', paid_at: new Date().toISOString(), amount_paid: s.amount_total / 100}});
  // (23 Dec 2026) paid orders are never started automatically: GitHub's free runners can't be used for a paid service, so
  // every paid order waits as "paid" and Nornir starts it on AWS. The customer gets an "order received" email and Nornir a
  // new-order email (payments/email.js); a failed email never fails the webhook.
  if (env.RESEND_API_KEY) {
    const site = env.SITE_URL || 'https://getnornir.com', paid = s.amount_total / 100;
    let customer = s.customer_details?.email || s.customer_email || null;
    try { customer = customer || await emailOf(env, o.user_id); } catch (e) {}
    if (customer) await send(env, {to: customer, ...orderReceived(o, paid, site, {name: s.customer_details?.name, email: customer, date: s.created ? s.created * 1000 : Date.now()})});
    await send(env, {to: env.ORDERS_TO || 'hello@getnornir.com', ...newOrderForNornir(o, paid, customer, site)});
  }
  return json({ok: true});
});
