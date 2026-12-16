// POST /api/stripe/webhook  (Stripe calls this; signed with STRIPE_WEBHOOK_SECRET)
// checkout.session.completed and paid: mark the Windfield order paid, then start its model run (when GH_DISPATCH_TOKEN is set;
// without it the order waits as "paid" for Nornir to start). Safe to receive twice: only an unpaid order moves on.
import {json, safe, missing, db, verifyStripe} from '../../../payments/util.js';

const REPO = 'NornirSea/nornir-les';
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
  if (env.GH_DISPATCH_TOKEN) {                       // start the run, as the Studio page does for staff runs
    const order = {v: 1, name: o.name, bbox: o.bbox, directions: o.directions, dx: o.dx, ref: o.id, ...(o.add_to ? {add_to: o.add_to} : {})};
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/studio.yml/dispatches`, {method: 'POST',
      headers: {Authorization: 'Bearer ' + env.GH_DISPATCH_TOKEN, Accept: 'application/vnd.github+json', 'User-Agent': 'nornir-payments'},
      body: JSON.stringify({ref: 'main', inputs: {order: JSON.stringify(order), tag: `${o.name} · ${o.id.slice(0, 4)}`, build_only: 'false'}})});
    if (r.status === 204) await db(env, `windfield_orders?id=eq.${id}`, {method: 'PATCH', body: {status: 'running'}});
  }
  return json({ok: true});
});
