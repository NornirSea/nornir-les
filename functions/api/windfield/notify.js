// POST /api/windfield/notify   (called by the model run when it finishes; Authorization: Bearer <NOTIFY_TOKEN>)
// Body: {refs: [order uuid...], model_id, name, done, total, report_b64?, report_name?}
// Marks the account order(s) done (or failed) with the model they made, then emails the person who ordered, with the
// PDF report attached. Each order is emailed once: a repeat call for an order already emailed only updates its status.
// Settings (Cloudflare Pages → Variables and Secrets): NOTIFY_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_KEY, RESEND_API_KEY,
// optional MAIL_FROM (default "Nornir Windfield <models@getnornir.com>"), SITE_URL.
import {json, db} from '../../../payments/util.js';
import {send, emailOf, modelReady, modelFailed} from '../../../payments/email.js';

const same = (a, b) => a.length === b.length && [...a].reduce((x, c, i) => x | (c.charCodeAt(0) ^ b.charCodeAt(i)), 0) === 0;
const MAX_ATTACH = 30 * 1024 * 1024;     // email services take ~40 MB with encoding; above this, link only

export async function onRequestPost({request, env}) {
  if (!env.NOTIFY_TOKEN || !env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return json({error: 'not set up'}, 503);
  const tok = (request.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (!tok || !same(tok, env.NOTIFY_TOKEN)) return json({error: 'not allowed'}, 401);
  let b; try { b = await request.json(); } catch (e) { return json({error: 'bad request'}, 400); }
  const refs = (b.refs || []).filter(r => /^[0-9a-f-]{36}$/i.test(r));
  if (!refs.length || !/^[od][0-9]{1,20}$/.test(b.model_id || '')) return json({error: 'bad request'}, 400);
  const done = Math.max(0, b.done | 0), total = Math.max(done, b.total | 0), ok = done > 0;
  const orders = await db(env, `windfield_orders?id=in.(${refs.join(',')})&select=id,user_id,name,status,emailed_at`);
  const site = env.SITE_URL || new URL(request.url).origin, link = `${site}/studio/app/?model=${b.model_id}`;
  const out = [];
  for (const o of orders) {
    await db(env, `windfield_orders?id=eq.${o.id}`, {method: 'PATCH', body: {status: ok ? 'done' : 'failed', model_id: b.model_id}});
    if (o.emailed_at) { out.push({id: o.id, email: 'already sent'}); continue; }
    if (!env.RESEND_API_KEY) { out.push({id: o.id, email: 'email not set up'}); continue; }
    const to = await emailOf(env, o.user_id);
    if (!to) { out.push({id: o.id, email: 'no address'}); continue; }
    const name = b.name || o.name;
    const attach = ok && b.report_b64 && b.report_b64.length * 0.75 < MAX_ATTACH;
    const mail = ok ? modelReady({name, done, total, link, attached: attach, site}) : modelFailed({name, site});
    const r = await send(env, {to, ...mail, ...(attach ? {attachments: [{filename: (b.report_name || 'Windfield report.pdf').slice(0, 120), content: b.report_b64}]} : {})});
    if (r.ok) {
      await db(env, `windfield_orders?id=eq.${o.id}`, {method: 'PATCH', body: {emailed_at: new Date().toISOString()}});
      out.push({id: o.id, email: 'sent'});
    } else out.push({id: o.id, email: r.why});
  }
  return json({ok: true, orders: out});
}
