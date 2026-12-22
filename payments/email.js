// Windfield emails, in the Nornir look (dark header with the logo, Nornir orange, plain-English wording), sent with Resend.
// Used by the Stripe webhook (order received, and Nornir's own new-order email) and by /api/windfield/notify (model ready or
// didn't finish). Every email has a plain-text version too. Replies go to hello@getnornir.com.
// Settings (Cloudflare Pages): RESEND_API_KEY; optional MAIL_FROM (default "Nornir Windfield <models@getnornir.com>"),
// ORDERS_TO (Nornir's address for new orders, default hello@getnornir.com), SITE_URL.

const OR = '#ff6a1a', INK = '#16202a', MUTE = '#5b6670', BG = '#0b0f13';
const FONT = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif";
export const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
const POINTS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
export const dirName = d => { const k = ((Number(d) % 360) + 360) % 360, i = Math.round(k / 22.5) % 16;
  return Math.abs(k - i * 22.5) < 0.6 || Math.abs(k - 360 - i * 22.5) < 0.6 ? POINTS[i] : `${Math.round(k)}°`; };
export function areaKm(b) {                     // [w, s, e, n] -> "6.2 × 5.8 km"
  if (!Array.isArray(b) || b.length !== 4) return '';
  const R = 6371, rad = Math.PI / 180, lat = (b[1] + b[3]) / 2;
  const w = (b[2] - b[0]) * rad * R * Math.cos(lat * rad), h = (b[3] - b[1]) * rad * R;
  return `${w.toFixed(1)} × ${h.toFixed(1)} km`;
}

// the whole email: grey page, white card, dark header with the Nornir mark and "Windfield", orange heading line
export function page({title, intro = '', rows = [], body = '', button, after = '', site = 'https://getnornir.com'}) {
  const logo = `${site}/windfield/assets/email-logo.png`;
  const table = rows.length ? `<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="border-collapse:collapse;margin:18px 0 6px">` +
    rows.map(([k, v]) => `<tr><td style="padding:8px 0;border-top:1px solid #e6eaee;color:${MUTE};font-size:13px;width:38%;vertical-align:top">${esc(k)}</td>` +
      `<td style="padding:8px 0;border-top:1px solid #e6eaee;color:${INK};font-size:14px;font-weight:600">${esc(v)}</td></tr>`).join('') + `</table>` : '';
  const btn = button ? `<table role="presentation" cellpadding="0" cellspacing="0" style="margin:22px 0 6px"><tr><td style="background:${OR};border-radius:8px">` +
    `<a href="${esc(button.href)}" style="display:inline-block;padding:12px 22px;color:#ffffff;text-decoration:none;font-weight:700;font-size:15px;font-family:${FONT}">${esc(button.label)}</a></td></tr></table>` : '';
  return `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>${esc(title)}</title></head>` +
    `<body style="margin:0;padding:0;background:#eef1f4">` +
    `<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="background:#eef1f4"><tr><td align="center" style="padding:24px 12px">` +
    `<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="max-width:560px;background:#ffffff;border-radius:12px;overflow:hidden;font-family:${FONT}">` +
    `<tr><td style="background:${BG};padding:18px 24px">` +
      `<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="vertical-align:middle"><img src="${esc(logo)}" width="36" height="36" alt="Nornir" style="display:block;border:0;border-radius:8px"></td>` +
      `<td style="vertical-align:middle;padding-left:12px"><div style="color:#8b9aa7;font-size:11px;letter-spacing:.12em;font-weight:700">NORNIR</div>` +
      `<div style="color:#eef3f6;font-size:19px;font-weight:700;line-height:1.1">Wind<span style="color:${OR}">field</span></div></td></tr></table></td></tr>` +
    `<tr><td style="height:3px;background:${OR};line-height:3px;font-size:0">&nbsp;</td></tr>` +
    `<tr><td style="padding:26px 24px 8px;color:${INK};font-size:15px;line-height:1.55">` +
      `<h1 style="margin:0 0 10px;font-size:22px;line-height:1.25;color:${INK}">${esc(title)}</h1>${intro}${table}${body}${btn}${after}</td></tr>` +
    `<tr><td style="padding:18px 24px 24px;color:${MUTE};font-size:12px;line-height:1.5;border-top:1px solid #e6eaee">` +
      `Nornir Windfield · <a href="${esc(site)}/windfield/" style="color:${MUTE}">getnornir.com/windfield</a><br>` +
      `Questions? Just reply to this email, or write to <a href="mailto:hello@getnornir.com" style="color:${MUTE}">hello@getnornir.com</a>.</td></tr>` +
    `</table></td></tr></table></body></html>`;
}
export const p = (t, style = '') => `<p style="margin:0 0 12px;${style}">${t}</p>`;

export async function send(env, {to, subject, text, html, attachments}) {
  if (!env.RESEND_API_KEY) return {ok: false, why: 'email not set up'};
  const msg = {from: env.MAIL_FROM || 'Nornir Windfield <models@getnornir.com>', reply_to: 'hello@getnornir.com', to: [].concat(to), subject, text, html};
  if (attachments) msg.attachments = attachments;
  try {
    const r = await fetch('https://api.resend.com/emails', {method: 'POST', body: JSON.stringify(msg),
      headers: {Authorization: 'Bearer ' + env.RESEND_API_KEY, 'Content-Type': 'application/json'}});
    return {ok: r.ok, why: r.ok ? '' : `failed ${r.status}`};
  } catch (e) { return {ok: false, why: String(e && e.message || e)}; }
}
// the person's email address, from Supabase accounts (as Nornir)
export async function emailOf(env, userId) {
  const k = env.SUPABASE_SERVICE_KEY;
  const u = await fetch(`${env.SUPABASE_URL}/auth/v1/admin/users/${userId}`, {headers: {apikey: k, ...(/^eyJ/.test(k) ? {Authorization: 'Bearer ' + k} : {})}});
  return u.ok ? (await u.json()).email || null : null;
}

// ---- the emails ----
const orderRows = (o, paid) => [['Model', o.name], ['Wind directions', (o.directions || []).map(dirName).join(', ')],
  ['Detail', `${o.dx} m grid`], ['Area', areaKm(o.bbox)], ...(o.add_to ? [['Added to', 'a model you already own']] : []),
  ...(paid != null ? [['Paid', `A$${Number(paid).toFixed(2)} incl. GST`]] : [])];

// The seller on every tax invoice (ATO: say it's a tax invoice, seller's identity and ABN, date, what was sold, the GST,
// and for A$1,000 or more the buyer's identity). Forward Slash Tasmania Pty Ltd is GST registered from 1 Apr 2025.
export const SELLER = {legal: 'Forward Slash Tasmania Pty Ltd', trading: 'Nornir', abn: '51 685 341 459'};
const hobartDate = d => new Date(d || Date.now()).toLocaleDateString('en-AU', {timeZone: 'Australia/Hobart', day: 'numeric', month: 'long', year: 'numeric'});
export const gstOf = total => Math.round(Number(total) * 100 / 11) / 100;          // GST in a GST-inclusive price (1/11)
const invNo = o => 'WF-' + String(o.id || '').replace(/-/g, '').slice(0, 8).toUpperCase();

// to the customer when they've paid: thanks, what happens next, and their tax invoice
export function orderReceived(o, paid, site, buyer = {}) {
  const n = (o.directions || []).length, total = Number(paid), gst = gstOf(total), date = hobartDate(buyer.date);
  const what = `Windfield wind model: ${o.name} (${n} wind direction${n === 1 ? '' : 's'}, ${o.dx} m grid${o.add_to ? ', added to a model you own' : ''})`;
  const who = [buyer.name, buyer.email].filter(Boolean).join(', ');
  const inv = [['Invoice number', invNo(o)], ['Date', date],
    ['From', `${SELLER.legal}, trading as ${SELLER.trading}`], ['ABN', SELLER.abn], ...(who ? [['Billed to', who]] : []),
    ['Description', what], ['GST', `A$${gst.toFixed(2)}`], ['Total paid', `A$${total.toFixed(2)} (total price includes GST)`]];
  const subject = `Tax invoice ${invNo(o)}: we've got your order for ${o.name}`;
  const text = `Thanks for your order.\n\n${orderRows(o, null).map(([k, v]) => `${k}: ${v}`).join('\n')}\n\n` +
    `We'll start your model shortly and email you as soon as it's ready, with a PDF report of the wind for ${n === 1 ? 'that direction' : `all ${n} directions`}.\n\n` +
    `TAX INVOICE\n${inv.map(([k, v]) => `${k}: ${v}`).join('\n')}\n\nKeep this email as your tax invoice. Stripe also sends a payment receipt.\n\n` +
    `Windfield: ${site}/windfield/app/\n\nQuestions? Just reply to this email.\n\nNornir Windfield`;
  const invTable = `<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="border-collapse:collapse;margin:8px 0 4px">` +
    inv.map(([k, v], i) => `<tr><td style="padding:7px 0;border-top:1px solid #e6eaee;color:${MUTE};font-size:13px;width:38%;vertical-align:top">${esc(k)}</td>` +
      `<td style="padding:7px 0;border-top:1px solid #e6eaee;color:${INK};font-size:14px;${i === inv.length - 1 ? 'font-weight:700' : 'font-weight:600'}">${esc(v)}</td></tr>`).join('') + `</table>`;
  const html = page({site, title: 'Thanks, we\u2019ve got your order', intro: p('Your payment went through and your wind model is in the queue.'),
    rows: orderRows(o, null),
    body: p(`We\u2019ll start your model shortly and email you as soon as it\u2019s ready, with a PDF report of the wind for ${n === 1 ? 'that direction' : `all ${n} directions`}.`, 'margin-top:16px'),
    button: {href: `${site}/windfield/app/`, label: 'Open Windfield'},
    after: `<div style="margin-top:26px;padding:16px 18px;border:1px solid #dfe4e8;border-radius:10px;background:#fafbfc">` +
      `<div style="font-size:18px;font-weight:700;color:${INK};letter-spacing:.02em">Tax invoice</div>${invTable}` +
      p('Keep this email as your tax invoice. Stripe also sends a payment receipt.', `color:${MUTE};font-size:12px;margin:10px 0 0`) + `</div>`});
  return {subject, text, html};
}

export function modelReady({name, done, total, link, attached, site}) {
  const part = done < total ? ` (${done} of ${total} wind directions finished)` : '';
  const subject = `Your wind model is ready: ${name}`;
  const text = `Your Windfield model "${name}" has finished${part}.\n\n` + (attached ? 'The full report is attached as a PDF. ' : '') +
    `You can open the model and download the report any time under My models:\n${link}\n\n` +
    (done < total ? `We'll be in touch about the directions that didn't finish.\n\n` : '') +
    `It can take up to 10 minutes after this email for the model to appear.\n\nNornir Windfield`;
  const html = page({site, title: 'Your wind model is ready',
    intro: p(`<b>${esc(name)}</b> has finished${esc(part)}.`),
    body: (attached ? p('The full report is attached as a PDF: maps of the wind for each direction, a summary of what the land does to it, how the model was made, and its limits.') : '') +
      (done < total ? p('We\u2019ll be in touch about the directions that didn\u2019t finish.') : ''),
    button: {href: link, label: 'Open in Windfield'},
    after: p('You can download the report again any time under <b>My models</b>. It can take up to 10 minutes after this email for the model to appear there.', `color:${MUTE};font-size:13px;margin-top:14px`)});
  return {subject, text, html};
}

export function modelFailed({name, site}) {
  const subject = `Your wind model didn't finish: ${name}`;
  const text = `Sorry, your Windfield model "${name}" didn't finish. We're looking into it and will be in touch shortly about a re-run or a full refund.\n\n` +
    `You don't need to do anything. If you have questions, just reply to this email.\n\nNornir Windfield`;
  const html = page({site, title: 'Your wind model didn\u2019t finish',
    intro: p(`Sorry, <b>${esc(name)}</b> didn\u2019t finish.`),
    body: p('We\u2019re looking into it and will be in touch shortly about a re-run or a full refund. You don\u2019t need to do anything.') +
      p('If you have questions, just reply to this email.', `color:${MUTE};font-size:13px`)});
  return {subject, text, html};
}

export function newOrderForNornir(o, paid, customer, site) {
  const subject = `New Windfield order: ${o.name} (A$${Number(paid).toFixed(2)})`;
  const order = JSON.stringify({name: o.name, bbox: o.bbox, directions: o.directions, dx: o.dx, ref: o.id, ...(o.add_to ? {add_to: o.add_to} : {})});
  const text = `New paid Windfield order\n\n${orderRows(o, paid).map(([k, v]) => `${k}: ${v}`).join('\n')}\nCustomer: ${customer || '(unknown)'}\n` +
    `Order id: ${o.id}\nArea (W, S, E, N): ${(o.bbox || []).join(', ')}\n\nOrder JSON for the "Windfield order on AWS" workflow (action run):\n${order}\n\n` +
    `It waits as "paid" until it's started on AWS.`;
  const html = page({site, title: 'New paid Windfield order', intro: p('It waits as <b>paid</b> until it\u2019s started on AWS.'),
    rows: [...orderRows(o, paid), ['Customer', customer || '(unknown)'], ['Order id', o.id]],
    body: p('Order JSON for the <b>Windfield order on AWS</b> workflow (action <b>run</b>):', 'margin-top:14px') +
      `<pre style="white-space:pre-wrap;word-break:break-all;background:#f4f6f8;border-radius:8px;padding:10px;font-size:12px;color:${INK}">${esc(order)}</pre>`,
    button: {href: 'https://github.com/NornirSea/nornir-les/actions/workflows/studio_aws.yml', label: 'Open the AWS workflow'}});
  return {subject, text, html};
}
