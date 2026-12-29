// GET /api/stations?list=1            -> {ids: [WMO numbers of the Bureau's Tasmanian weather stations]}
// GET /api/stations?ids=95986,94962    -> {stations: [{wmo, name, lat, lon, obs: [[utc ms, from deg | null, kn, gust kn | null], ...oldest first]}]}
// (30 Dec 2026, Nornir Sea Labs) STAFF ONLY, for testing the weather stations layer before the Bureau's commercial licence is in
// place: nothing is stored or published, the readings are fetched from the Bureau when a staff member's app asks and handed only
// to them. Every other caller gets 403. Only the Bureau's own station pages are ever fetched (fixed addresses, 5-digit ids),
// so this can't be used to fetch anything else. At most 40 stations a call (Cloudflare allows 50 fetches per request).
import {json, whoIs} from '../../payments/util.js';

const STAFF = ['81781d5b-2062-4ba2-80b2-8d64a4113cf6'];          // same as LABS_IDS in sea-app/index.html (Supabase user ids)
const UA = {'User-Agent': 'Mozilla/5.0 (compatible; NornirSea-staff-test/1.0; +https://getnornir.com)', 'Accept': 'application/json,text/html'};
const PTS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
const utc = s => s && s.length >= 12 ? Date.UTC(+s.slice(0, 4), +s.slice(4, 6) - 1, +s.slice(6, 8), +s.slice(8, 10), +s.slice(10, 12)) : null;
const num = v => (v === null || v === undefined || v === '' || v === '-' || isNaN(+v)) ? null : +v;

async function one(wmo) {
  try {
    const r = await fetch(`https://www.bom.gov.au/fwo/IDT60801/IDT60801.${wmo}.json`, {headers: UA, cf: {cacheTtl: 300, cacheEverything: true}});
    if (!r.ok) return {wmo, error: r.status};
    const d = (await r.json())?.observations?.data || [];
    if (!d.length) return {wmo, error: 'empty'};
    const obs = [];
    for (const o of d) {
      const t = utc(o.aifstime_utc); if (t == null) continue;
      const kn = num(o.wind_spd_kt), dir = String(o.wind_dir || '').toUpperCase(), i = PTS.indexOf(dir);
      obs.push([t, dir === 'CALM' ? null : i >= 0 ? i * 22.5 : null, dir === 'CALM' ? 0 : kn, num(o.gust_kt)]);
    }
    obs.sort((a, b) => a[0] - b[0]);
    return {wmo, name: d[0].name, lat: num(d[0].lat), lon: num(d[0].lon), obs};
  } catch (e) { return {wmo, error: String(e && e.message || e).slice(0, 100)}; }
}

export async function onRequestGet({request, env}) {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return json({error: 'not set up'}, 503);
  const me = await whoIs(env, request);
  if (!me || !STAFF.includes(me.id)) return json({error: 'Staff only.'}, 403);
  const q = new URL(request.url).searchParams;
  if (q.get('list')) {
    const r = await fetch('https://www.bom.gov.au/tas/observations/tasall.shtml', {headers: UA, cf: {cacheTtl: 86400, cacheEverything: true}});
    if (!r.ok) return json({error: 'Bureau list ' + r.status}, 502);
    const ids = [...new Set([...(await r.text()).matchAll(/IDT60801\.(\d{5})\.shtml/g)].map(m => m[1]))];
    return json({ids});
  }
  const ids = [...new Set((q.get('ids') || '').split(',').filter(s => /^\d{5}$/.test(s)))].slice(0, 40);
  if (!ids.length) return json({error: 'no ids'}, 400);
  return json({stations: await Promise.all(ids.map(one))});
}
