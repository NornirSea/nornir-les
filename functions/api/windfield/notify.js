// POST /api/windfield/notify   (called by the model run when it finishes; Authorization: Bearer <NOTIFY_TOKEN>)
// Body: {refs: [order uuid...], model_id, name, done, total, report_b64?, report_name?}
// Marks the account order(s) done (or failed) with the model they made, then emails the person who ordered, with the
// PDF report attached. Each order is emailed once: a repeat call for an order already emailed only updates its status.
// Settings (Cloudflare Pages → Variables and Secrets): NOTIFY_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_KEY, RESEND_API_KEY,
// optional MAIL_FROM (default "Nornir Windfield <models@getnornir.com>"), SITE_URL.
import {json, db} from '../../../payments/util.js';

const same = (a, b) => a.length === b.length && [...a].reduce((x, c, i) => x | (c.charCodeAt(0) ^ b.charCodeAt(i)), 0) === 0;
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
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
    const u = await fetch(`${env.SUPABASE_URL}/auth/v1/admin/users/${o.user_id}`, {headers: {apikey: env.SUPABASE_SERVICE_KEY, ...(/^eyJ/.test(env.SUPABASE_SERVICE_KEY) ? {Authorization: 'Bearer ' + env.SUPABASE_SERVICE_KEY} : {})}});
    const to = u.ok ? (await u.json()).email : null;
    if (!to) { out.push({id: o.id, email: 'no address'}); continue; }
    const name = b.name || o.name, part = done < total ? ` (${done} of ${total} wind directions finished)` : '';
    const subject = ok ? `Your wind model is ready: ${name}` : `Your wind model didn't finish: ${name}`;
    const attach = ok && b.report_b64 && b.report_b64.length * 0.75 < MAX_ATTACH;
    const text = ok
      ? `Your Windfield model "${name}" has finished${part}.\n\n` + (attach ? 'The full report is attached as a PDF. ' : '') +
        `You can open the model and download the report any time under My models:\n${link}\n\n` +
        `It can take up to 10 minutes after this email for the model to appear.\n\nNornir Windfield`
      : `Sorry, your Windfield model "${name}" didn't finish. We're looking into it and will be in touch about a re-run or a refund.\n\nNornir Windfield`;
    const html = ok
      ? `<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;font-size:15px;line-height:1.5;color:#16202a;max-width:520px">` +
        `<p style="font-size:12px;letter-spacing:.08em;color:#0f6cbd;margin:0 0 6px">NORNIR WINDFIELD</p>` +
        `<h1 style="font-size:22px;margin:0 0 12px">Your wind model is ready</h1>` +
        `<p><b>${esc(name)}</b> has finished${esc(part)}.</p>` +
        (attach ? `<p>The full report is attached as a PDF: maps of the wind for each direction, a summary of what it does, how the model was made, and its limits.</p>` : '') +
        `<p><a href="${esc(link)}" style="display:inline-block;background:#0f6cbd;color:#fff;text-decoration:none;padding:10px 18px;border-radius:8px;font-weight:600">Open in Windfield</a></p>` +
        `<p style="color:#5b6670;font-size:13px">You can download the report again any time under <b>My models</b>. It can take up to 10 minutes after this email for the model to appear there.</p></div>`
      : `<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;font-size:15px;line-height:1.5;color:#16202a;max-width:520px">` +
        `<h1 style="font-size:20px">Your wind model didn't finish</h1><p>Sorry, <b>${esc(name)}</b> didn't finish. We're looking into it and will be in touch about a re-run or a refund.</p></div>`;
    const msg = {from: env.MAIL_FROM || 'Nornir Windfield <models@getnornir.com>', to: [to], subject, text, html};
    if (attach) msg.attachments = [{filename: (b.report_name || 'Windfield report.pdf').slice(0, 120), content: b.report_b64}];
    const r = await fetch('https://api.resend.com/emails', {method: 'POST', body: JSON.stringify(msg),
      headers: {Authorization: 'Bearer ' + env.RESEND_API_KEY, 'Content-Type': 'application/json'}});
    if (r.ok) {
      await db(env, `windfield_orders?id=eq.${o.id}`, {method: 'PATCH', body: {emailed_at: new Date().toISOString()}});
      out.push({id: o.id, email: 'sent'});
    } else out.push({id: o.id, email: `failed ${r.status}`});
  }
  return json({ok: true, orders: out});
}
