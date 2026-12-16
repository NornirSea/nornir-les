// POST /api/windfield/checkout {order_id}  (signed in: Authorization: Bearer <access token>)
// Starts Stripe Checkout for one of the person's own unpaid Windfield orders, at the price worked out here from the order
// itself (not the price the browser showed). Replies {url} to send the person to Stripe's payment page.
import {json, safe, missing, whoIs, db, stripe} from '../../../payments/util.js';
import {orderPrice} from '../../../payments/plan.js';

export const onRequestPost = safe(async function ({request, env}) {
  const no = missing(env, ['STRIPE_SECRET_KEY', 'SUPABASE_URL', 'SUPABASE_SERVICE_KEY']); if (no) return no;
  const me = await whoIs(env, request); if (!me) return json({error: 'Please sign in first.'}, 401);
  let id; try { ({order_id: id} = await request.json()); } catch (e) { return json({error: 'Bad request.'}, 400); }
  if (!/^[0-9a-f-]{36}$/i.test(id || '')) return json({error: 'Bad request.'}, 400);
  const [o] = await db(env, `windfield_orders?id=eq.${id}&select=id,user_id,name,bbox,directions,dx,add_to,status`);
  if (!o || o.user_id !== me.id) return json({error: 'Order not found.'}, 404);
  if (o.status !== 'unpaid') return json({error: 'This order is already paid for.'}, 409);
  // extra directions for a model they already own are 60% off: only if that model is theirs and covers the same area
  let added = false;
  if (o.add_to && /^[od][0-9]{1,20}$/.test(o.add_to)) {
    const [p] = await db(env, `windfield_orders?user_id=eq.${me.id}&model_id=eq.${o.add_to}&select=bbox&limit=1`) || [];
    added = !!p && Array.isArray(p.bbox) && p.bbox.length === 4 && p.bbox.every((v, i) => Math.abs(v - o.bbox[i]) < 1e-6);
  }
  const price = orderPrice(o, added); if (!price) return json({error: 'This order can\'t be priced (area or grid out of range).'}, 422);
  const site = env.SITE_URL || new URL(request.url).origin, back = `${site}/studio/app/`;
  const dirs = o.directions.length;
  const s = await stripe(env, 'checkout/sessions', {
    mode: 'payment', customer_email: me.email, client_reference_id: me.id,
    success_url: `${back}?paid=${o.id}`, cancel_url: `${back}?unpaid=${o.id}`,
    line_items: {0: {quantity: 1, price_data: {currency: 'aud', unit_amount: price * 100,
      product_data: {name: `Windfield model: ${o.name}`.slice(0, 250), description: `${dirs} wind direction${dirs > 1 ? 's' : ''} · ${o.dx} m grid${added ? ' · added to a model you own (60% off)' : ''}`}}}},
    metadata: {order_id: o.id, user_id: me.id, price_aud: price}, payment_intent_data: {metadata: {order_id: o.id}},
  });
  await db(env, `windfield_orders?id=eq.${o.id}`, {method: 'PATCH', body: {stripe_session: s.id, price_aud: price}});
  return json({url: s.url});
});
