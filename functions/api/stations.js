// /api/stations  (30 Dec 2026, Nornir Sea Labs: the weather stations layer, staff only until the Bureau's commercial licence is in place)
//
// POST  from the 'Stations relay' GitHub workflow only (.github/workflows/stations.yml in NornirSea/nornir-les): the latest
//       Tasmanian station readings (Bureau anonymous FTP IDT60910, last 72 h), as compact JSON. The workflow proves who it is with a
//       GitHub OIDC token (signed by GitHub, checked here against GitHub's public keys: this repository, this workflow, audience
//       'nornir-stations'), so no shared secret is needed. Kept in a PRIVATE Supabase Storage bucket (staff-test), never on the site.
// GET   for staff accounts only (Supabase user id in STAFF): hands back that file. Everyone else gets 403.
import {json, whoIs} from '../../payments/util.js';

const STAFF = ['81781d5b-2062-4ba2-80b2-8d64a4113cf6', 'effef1ee-293f-43ee-8652-4f8e4da6f98b',
  'f323a3d8-9c7d-4064-80ee-171753a65b6f'];   // + TESTER_IDS (Joe Harris, 1.196.4)          // same as LABS_IDS in sea-app/index.html (Supabase user ids)
const BUCKET = 'staff-test', STATES = ['tas', 'vic', 'nsw', 'qld', 'sa', 'wa', 'nt'];
// (1.196.0) one file per state: ?st=tas (the default, as before), vic, nsw, qld, sa, wa, nt. The relay merges each state's new
// readings into that state's file itself (it reads the file with its GitHub token first), so this side only checks and stores.
const objOf = request => { const st = new URL(request.url).searchParams.get('st') || 'tas'; return STATES.includes(st) ? `stations/${st}.json` : null; };
const REPO = 'NornirSea/nornir-les', WF = '.github/workflows/stations.yml', AUD = 'nornir-stations', ISS = 'https://token.actions.githubusercontent.com';

function keyHeaders(env, extra = {}) {
  const k = env.SUPABASE_SERVICE_KEY, h = {apikey: k, ...extra};
  if (/^eyJ/.test(k)) h.Authorization = 'Bearer ' + k;     // older service_role key; newer sb_secret_ keys go in apikey only
  return h;
}
const b64u = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4)), c => c.charCodeAt(0));
async function githubOk(token) {
  try {
    const [h, p, sig] = token.split('.'); if (!sig) return false;
    const head = JSON.parse(new TextDecoder().decode(b64u(h))), claims = JSON.parse(new TextDecoder().decode(b64u(p)));
    if (head.alg !== 'RS256' || claims.iss !== ISS || claims.aud !== AUD || claims.repository !== REPO) return false;
    if (!String(claims.workflow_ref || '').startsWith(`${REPO}/${WF}@`)) return false;
    const now = Date.now() / 1000; if (!(claims.exp > now && claims.nbf <= now + 60)) return false;
    const keys = (await (await fetch(`${ISS}/.well-known/jwks`, {cf: {cacheTtl: 3600, cacheEverything: true}})).json()).keys || [];
    const jwk = keys.find(k => k.kid === head.kid); if (!jwk) return false;
    const key = await crypto.subtle.importKey('jwk', jwk, {name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256'}, false, ['verify']);
    return await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64u(sig), new TextEncoder().encode(`${h}.${p}`));
  } catch (e) { return false; }
}
async function upload(env, body, OBJ) {
  const put = () => fetch(`${env.SUPABASE_URL}/storage/v1/object/${BUCKET}/${OBJ}`, {method: 'POST', headers: keyHeaders(env, {'Content-Type': 'application/json', 'x-upsert': 'true'}), body});
  let r = await put();
  if (r.status === 404 || r.status === 400) {           // first time: make the private bucket, then try again
    await fetch(`${env.SUPABASE_URL}/storage/v1/bucket`, {method: 'POST', headers: keyHeaders(env, {'Content-Type': 'application/json'}), body: JSON.stringify({id: BUCKET, name: BUCKET, public: false})});
    r = await put();
  }
  return r;
}

export async function onRequestPost({request, env}) {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return json({error: 'not set up'}, 503);
  const t = (request.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (!await githubOk(t)) return json({error: 'Not allowed.'}, 403);
  const OBJ = objOf(request); if (!OBJ) return json({error: 'unknown state'}, 400);
  const body = await request.text();
  if (body.length > 8e6) return json({error: 'too big'}, 413);
  if (!/^\{"at":\d+,"st":"[a-z]+","stations":\[/.test(body)) {     // (1.196.0) the relay's merged file: stored as it comes (no parsing here)
    let j; try { j = JSON.parse(body); if (!Array.isArray(j.stations)) throw 0; } catch (e) { return json({error: 'bad data'}, 400); }
    return await legacy(env, j, OBJ); }
  const r = await upload(env, body, OBJ);
  return r.ok ? json({ok: true}) : json({error: `storage ${r.status}: ${(await r.text()).slice(0, 200)}`}, 502);
}
async function legacy(env, j, OBJ) {    // an older relay (Tasmania only, unmerged): merged here as before
  // (1.179.0) keep the history: the 10-minute readings (IDT60920) only ever hold the latest reading, so each run is merged into
  // what is already stored (same station and time: the new one wins), keeping the last 80 hours
  try { const old = await fetch(`${env.SUPABASE_URL}/storage/v1/object/${BUCKET}/${OBJ}`, {headers: keyHeaders(env)});
    if (old.ok) { const o = await old.json(), cut = Date.now() - 80 * 3.6e6, by = new Map();
      for (const st of o.stations || []) by.set(st.wmo, st);
      for (const st of j.stations) { const prev = by.get(st.wmo); if (!prev) { by.set(st.wmo, st); continue; }
        const m = new Map(); for (const x of prev.obs || []) m.set(x[0], x); for (const x of st.obs || []) m.set(x[0], x);
        by.set(st.wmo, {...prev, ...st, obs: [...m.values()].sort((a, b) => a[0] - b[0])}); }
      for (const st of by.values()) st.obs = (st.obs || []).filter(x => x[0] >= cut);
      j.stations = [...by.values()]; } } catch (e) {}
  const r = await upload(env, JSON.stringify(j), OBJ);
  return r.ok ? json({ok: true}) : json({error: `storage ${r.status}: ${(await r.text()).slice(0, 200)}`}, 502);
}

export async function onRequestGet({request, env}) {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return json({error: 'not set up'}, 503);
  const OBJ = objOf(request); if (!OBJ) return json({error: 'unknown state'}, 400);
  const t = (request.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (t.length > 400 && await githubOk(t)) {          // (1.196.0) the relay reading a state's file before merging into it
    const r = await fetch(`${env.SUPABASE_URL}/storage/v1/object/${BUCKET}/${OBJ}`, {headers: keyHeaders(env)});
    return new Response(r.ok ? r.body : '{}', {status: r.ok ? 200 : 404, headers: {'Content-Type': 'application/json', 'Cache-Control': 'no-store'}}); }
  const me = await whoIs(env, request);
  if (!me || !STAFF.includes(me.id)) return json({error: 'Staff only.'}, 403);
  const r = await fetch(`${env.SUPABASE_URL}/storage/v1/object/${BUCKET}/${OBJ}`, {headers: keyHeaders(env)});
  if (!r.ok) return json({error: r.status === 404 || r.status === 400 ? 'No station readings yet (the relay runs every 10 minutes).' : `storage ${r.status}`}, 502);
  // (1.177.3) GitHub runs scheduled jobs late (hours late at busy times), so when the file is over 10 minutes old the relay is
  // started now (needs GH_DISPATCH_TOKEN: a GitHub token allowed to run Actions on nornir-les, set in the Pages project's settings)
  const body = await r.text(); let relay = 'fresh';
  try { const at = +(body.slice(0, 40).match(/"at":(\d+)/) || [])[1] || 0;   // (1.196.0) read from the start only: the files are big
    if (Date.now() - at > 10 * 60e3) relay = OBJ === 'stations/tas.json' ? await kick(env) : 'stale'; } catch (e) { relay = 'error'; }   // one state asks (the app always loads Tasmania), so runs don't cancel each other
  return new Response(body, {headers: {'Content-Type': 'application/json', 'Cache-Control': 'no-store', 'X-Relay': relay}});
}
async function kick(env) {
  if (!env.GH_DISPATCH_TOKEN) return 'no-token';
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/stations.yml/dispatches`, {method: 'POST',
    headers: {Authorization: 'Bearer ' + env.GH_DISPATCH_TOKEN, Accept: 'application/vnd.github+json', 'User-Agent': 'nornir-stations', 'Content-Type': 'application/json'},
    body: JSON.stringify({ref: 'main'})});
  return r.status === 204 ? 'started' : 'refused-' + r.status;
}
