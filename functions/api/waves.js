// /api/waves  (1 Jan 2027, Nornir Sea: wave buoys, region pack; in Labs until released)
//
// POST  from the 'Wave buoys relay' GitHub workflow only (.github/workflows/waves.yml in NornirSea/nornir-les), proved by a GitHub
//       OIDC token (this repository, this workflow, audience 'nornir-waves'): the latest readings from Australia's wave buoys
//       (IMOS AODN national near-real-time feed, Creative Commons Attribution 4.0), as one compact file. Stored as it comes.
// GET   anyone: hands the file back (open data; the app shows it to region pack accounts). When the file is over 45 minutes old
//       (GitHub runs scheduled jobs late at busy times) the relay is started now.
import {json} from '../../payments/util.js';

const BUCKET = 'staff-test', OBJ = 'waves/aus.json';
const REPO = 'NornirSea/nornir-les', WF = '.github/workflows/waves.yml', AUD = 'nornir-waves', ISS = 'https://token.actions.githubusercontent.com';

function keyHeaders(env, extra = {}) {
  const k = env.SUPABASE_SERVICE_KEY, h = {apikey: k, ...extra};
  if (/^eyJ/.test(k)) h.Authorization = 'Bearer ' + k;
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

export async function onRequestPost({request, env}) {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return json({error: 'not set up'}, 503);
  const t = (request.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (!await githubOk(t)) return json({error: 'Not allowed.'}, 403);
  const body = await request.text();
  if (body.length > 4e6) return json({error: 'too big'}, 413);
  if (!/^\{"at":\d+,"src":"[^"]*","buoys":\[/.test(body)) return json({error: 'bad data'}, 400);
  const put = () => fetch(`${env.SUPABASE_URL}/storage/v1/object/${BUCKET}/${OBJ}`, {method: 'POST', headers: keyHeaders(env, {'Content-Type': 'application/json', 'x-upsert': 'true'}), body});
  let r = await put();
  if (r.status === 404 || r.status === 400) {
    await fetch(`${env.SUPABASE_URL}/storage/v1/bucket`, {method: 'POST', headers: keyHeaders(env, {'Content-Type': 'application/json'}), body: JSON.stringify({id: BUCKET, name: BUCKET, public: false})});
    r = await put();
  }
  return r.ok ? json({ok: true}) : json({error: `storage ${r.status}: ${(await r.text()).slice(0, 200)}`}, 502);
}

export async function onRequestGet({env}) {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return json({error: 'not set up'}, 503);
  const r = await fetch(`${env.SUPABASE_URL}/storage/v1/object/${BUCKET}/${OBJ}`, {headers: keyHeaders(env)});
  if (!r.ok) return json({error: r.status === 404 || r.status === 400 ? 'No wave buoy readings yet (the relay runs every 30 minutes).' : `storage ${r.status}`}, 502);
  const body = await r.text(); let relay = 'fresh';
  try { const at = +(body.slice(0, 30).match(/"at":(\d+)/) || [])[1] || 0;
    if (Date.now() - at > 45 * 60e3) relay = await kick(env); } catch (e) { relay = 'error'; }
  return new Response(body, {headers: {'Content-Type': 'application/json', 'Cache-Control': 'no-store', 'X-Relay': relay}});
}
async function kick(env) {
  if (!env.GH_DISPATCH_TOKEN) return 'no-token';
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/waves.yml/dispatches`, {method: 'POST',
    headers: {Authorization: 'Bearer ' + env.GH_DISPATCH_TOKEN, Accept: 'application/vnd.github+json', 'User-Agent': 'nornir-waves', 'Content-Type': 'application/json'},
    body: JSON.stringify({ref: 'main'})});
  return r.status === 204 ? 'started' : 'refused-' + r.status;
}
