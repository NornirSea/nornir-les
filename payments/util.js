// Small helpers for the payment functions: Supabase (as Nornir, with the service key), Stripe's web API, and replies.
// The keys live in the Cloudflare Pages project's settings (Variables and Secrets), never in this repository:
//   STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, SUPABASE_URL, SUPABASE_SERVICE_KEY, optional GH_DISPATCH_TOKEN, SITE_URL
export const json = (body, status = 200) => new Response(JSON.stringify(body), {status, headers: {'Content-Type': 'application/json', 'Cache-Control': 'no-store'}});
// any unexpected failure comes back as a readable message (and in the Cloudflare log) instead of a bare 500
export const safe = fn => async ctx => { try { return await fn(ctx); } catch (e) { console.error('payments:', e && e.stack || e);
  return json({error: 'Payment service problem: ' + String(e && e.message || e).slice(0, 300)}, 500); } };
export function missing(env, names) { const m = names.filter(n => !env[n]); return m.length ? json({error: 'Payments are not set up yet.'}, 503) : null; }

// the signed-in person, from the access token the app sends (Supabase checks it)
export async function whoIs(env, request) {
  const t = (request.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (!t) return null;
  const r = await fetch(`${env.SUPABASE_URL}/auth/v1/user`, {headers: {apikey: env.SUPABASE_SERVICE_KEY, Authorization: 'Bearer ' + t}});
  if (!r.ok) return null;
  const u = await r.json(); return u && u.id ? {id: u.id, email: u.email} : null;
}
// the database as Nornir (bypasses Row Level Security: only ever used for the row in hand)
export async function db(env, path, {method = 'GET', body, prefer} = {}) {
  // Supabase's newer secret keys (sb_secret_…) go in the apikey header only; the older service_role key is a token (eyJ…)
  // that may also go as Bearer. Sending an sb_secret_ key as Bearer is refused.
  const k = env.SUPABASE_SERVICE_KEY, h = {apikey: k, 'Content-Type': 'application/json'};
  if (/^eyJ/.test(k)) h.Authorization = 'Bearer ' + k;
  if (prefer) h.Prefer = prefer;
  const r = await fetch(`${env.SUPABASE_URL}/rest/v1/${path}`, {method, headers: h, body: body ? JSON.stringify(body) : undefined});
  if (!r.ok) throw new Error(`database ${r.status}: ${await r.text()}`);
  return r.status === 204 ? null : r.json();
}
// Stripe's API takes form fields, with nested names like line_items[0][price_data][currency]
export function form(obj, pre = '', out = new URLSearchParams()) {
  for (const [k, v] of Object.entries(obj)) {
    const key = pre ? `${pre}[${k}]` : k;
    if (v === undefined || v === null) continue;
    if (typeof v === 'object') form(v, key, out); else out.append(key, String(v));
  }
  return out;
}
export async function stripe(env, path, fields) {
  const r = await fetch('https://api.stripe.com/v1/' + path, {method: 'POST', body: form(fields),
    headers: {Authorization: 'Bearer ' + env.STRIPE_SECRET_KEY, 'Content-Type': 'application/x-www-form-urlencoded'}});
  const j = await r.json(); if (!r.ok) throw new Error(j.error?.message || 'Stripe ' + r.status); return j;
}
// Stripe signs each webhook: "t=<time>,v1=<HMAC-SHA256 of '<time>.<body>' with the endpoint secret>"; reject old or wrong ones
export async function verifyStripe(secret, body, header, now = Date.now() / 1000, tolerance = 300) {
  if (!header) return false;
  const parts = Object.fromEntries(header.split(',').map(p => p.split('=')).filter(p => p.length === 2).map(([k, v]) => [k.trim(), v]));
  const sigs = header.split(',').filter(p => p.trim().startsWith('v1=')).map(p => p.trim().slice(3));
  const t = Number(parts.t); if (!t || !sigs.length || Math.abs(now - t) > tolerance) return false;
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret), {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  const mac = new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(`${t}.${body}`)));
  const hex = [...mac].map(b => b.toString(16).padStart(2, '0')).join('');
  return sigs.some(s => s.length === hex.length && [...s].reduce((a, c, i) => a | (c.charCodeAt(0) ^ hex.charCodeAt(i)), 0) === 0);
}
