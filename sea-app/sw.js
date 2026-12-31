// Nornir Sea offline support (service worker).
// Keeps the app, its packs, the last live forecast and the map tiles you have looked at, so the app still works
// when the signal drops. Esri satellite imagery is never stored (its terms don't allow offline copies).
// Mapbox maps (getnornir.com) are kept on this device only, for at most 30 days, as Mapbox's terms allow.
const VERSION = '1.192.0';                    // keep in step with APP_VERSION in index.html
const APP = 'wf-app-' + VERSION;            // the app itself: replaced with each version
const DATA = 'wf-data';                     // packs and forecasts: kept across versions (pack URLs carry ?v=)
const MAP = 'wf-map';                       // basemap, sea marks and terrain tiles you have viewed
const MAP_MAX = 4000;                       // tiles kept; the oldest go first
const WIND = 'wf-wind';                     // worldwide wind forecast tiles you have viewed (newest first; a run's tiles never change)
const WIND_MAX = 600;
const CHART = 'wf-chart';                   // NZ chart bundles you have viewed
const CHART_MAX = 400;
const CHART_SAVED = 'wf-chart-saved';         // (1.175.0) chart areas saved under Saved › Charts: kept until removed there
const TIDES = 'wf-tides';                   // (1.154.0) tide tiles (Australia-wide and worldwide) for every area you have looked at
const TIDES_MAX = 900;

const SHELL = ['./', 'index.html', 'maplibre-gl.css', 'manifest.webmanifest', 'icon-180.png', 'icon-512.png', 'favicon.svg', 'splash.jpg', 'icons/map-light.jpg', 'icons/map-dark.jpg', 'icons/map-satellite.jpg', 'nornir-auth.js', 'mapbox.js',
  'fonts/barlow-condensed-latin-500-normal.woff2', 'fonts/barlow-condensed-latin-600-normal.woff2', 'fonts/barlow-condensed-latin-700-normal.woff2', 'fonts/barlow-condensed-latin-ext-500-normal.woff2', 'fonts/barlow-condensed-latin-ext-600-normal.woff2', 'fonts/barlow-condensed-latin-ext-700-normal.woff2', 'fonts/barlow-latin-400-normal.woff2', 'fonts/barlow-latin-500-normal.woff2', 'fonts/barlow-latin-600-normal.woff2', 'fonts/barlow-latin-ext-400-normal.woff2', 'fonts/barlow-latin-ext-500-normal.woff2', 'fonts/barlow-latin-ext-600-normal.woff2',   // (1.183.0) the fonts, so the app looks the same offline
  'https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/maplibre-gl.js'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(APP).then(c => Promise.all(SHELL.map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('wf-app-') && k !== APP).map(k => caches.delete(k))))
    .then(() => caches.open(DATA)).then(c => c.keys().then(ks => Promise.all(ks           // packs from older versions
      .filter(r => { const u = new URL(r.url); return u.searchParams.has('v') && u.searchParams.get('v') !== VERSION && !/\/windfield\/orders\//.test(u.pathname); }).map(r => c.delete(r)))))   // Windfield files carry their own version
    .then(() => self.clients.claim()));
});

const isMapTile = u => /tiles\.openfreemap\.org|openseamap\.org|elevation-tiles-prod|api\.mapbox\.com/.test(u.host);
const isMapbox = u => /api\.mapbox\.com/.test(u.host);
const MB_DAYS = 30;                         // Mapbox: offline copies on the user's device for up to 30 days
const fresh = hit => !hit || !hit.headers.get('x-wf-saved') || Date.now() - Date.parse(hit.headers.get('x-wf-saved')) < MB_DAYS * 864e5;
const isNever = u => /arcgisonline\.com/.test(u.host);
const isForecast = u => /api\.open-meteo\.com/.test(u.host);

// network first, saved copy when offline; the copy is marked so the app can say it is saved, and when
async function netFirst(req, cacheName, mark) {
  const c = await caches.open(cacheName);
  try {
    const res = await fetch(req, mark ? { cache: 'no-store' } : undefined);   // forecasts: really ask the network, not the browser's own cache
    if (res.ok) c.put(req, stamp(res.clone(), mark ? new Date().toISOString() : null)).catch(() => {});
    return res;
  } catch (err) {
    const hit = await c.match(req, { ignoreSearch: false });
    if (hit) return hit;
    throw err;
  }
}
async function stamp(res, when) {
  if (!when) return res;
  const h = new Headers(res.headers); h.set('x-wf-saved', when);
  return new Response(await res.blob(), { status: res.status, statusText: res.statusText, headers: h });
}
// saved copy first (map tiles and versioned packs don't change), fetched and kept when missing
async function cacheFirst(req, cacheName, max) {
  const c = await caches.open(cacheName), hit = await c.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok || res.type === 'opaque') {
    await c.put(req, res.clone()).catch(() => {});
    if (max) trim(c, max);
  }
  return res;
}
// Mapbox: the saved copy if it's under 30 days old, otherwise fetched again (and the old one dropped);
// styles, sprites and fonts are asked for fresh whenever there is a connection
async function mapboxFirst(req, net) {
  const c = await caches.open(MAP), hit = await c.match(req);
  if (hit && fresh(hit) && !net) return hit;
  try {
    const res = await fetch(req);
    if (res.ok) { await c.put(req, await stamp(res.clone(), new Date().toISOString())).catch(() => {}); trim(c, MAP_MAX); }
    return res;
  } catch (err) {
    if (hit && fresh(hit)) return hit;
    if (hit) await c.delete(req);
    throw err;
  }
}
let trimming = false;
async function trim(c, max) {
  if (trimming) return; trimming = true;
  try { const ks = await c.keys(); for (let i = 0; i < ks.length - max; i++) await c.delete(ks[i]); } finally { trimming = false; }
}

// the app lists the files it loaded before this worker was running (first visit), so they are kept too
self.addEventListener('message', e => {
  const urls = e.data && e.data.keep; if (!Array.isArray(urls)) return;
  e.waitUntil(caches.open(DATA).then(c => Promise.all(urls.map(u => c.match(u).then(async h => {
    if (h && !isForecast(new URL(u))) return;
    const res = await fetch(u); if (res.ok) await c.put(u, await stamp(res, isForecast(new URL(u)) ? new Date().toISOString() : null));
  }).catch(() => {})))));
});
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (isNever(u)) return;                                               // satellite: straight to the network
  if (isForecast(u)) { e.respondWith(netFirst(req, DATA, true)); return; }
  if (isMapbox(u)) { e.respondWith(mapboxFirst(req, /\/styles\/|sprite|\/fonts\//.test(u.pathname))); return; }
  if (isMapTile(u)) {
    // styles, sprites and fonts change rarely but do change: network first; tiles: saved copy first
    if (/\/styles\/|sprite|\/fonts\//.test(u.pathname)) e.respondWith(netFirst(req, MAP, false));
    else e.respondWith(cacheFirst(req, MAP, MAP_MAX));
    return;
  }
  if (/\/charts\/z\d+\/\d+-\d+\.bin$/.test(u.pathname)) { e.respondWith(caches.open(CHART_SAVED).then(c => c.match(req)).then(h => h || cacheFirst(req, CHART, CHART_MAX))); return; }   // chart bundles you have looked at (?v= changes with new data)
  if (u.origin === self.location.origin) {
    // Windfield model files (one per wind direction), versioned by publish time: kept once downloaded
    if (/\/windfield\/orders\/[^/]+\/\d+\.json$/.test(u.pathname) && u.searchParams.has('v')) { e.respondWith(cacheFirst(req, DATA)); return; }
    if (/\/packs\/.+\.json$/.test(u.pathname) && !/catalog\.json$/.test(u.pathname) && u.searchParams.has('v')) { e.respondWith(cacheFirst(req, DATA)); return; }
    if (/\/(wind|wind-gfs|wind-gem|waves|currents)\/\d{10}[a-z]*\/.+\.bin$/.test(u.pathname)) { e.respondWith(cacheFirst(req, WIND, WIND_MAX)); return; }   // world wind, wave and current tiles: one run never changes
    if (/\/tides(-au)?\/[^/]+\.bin$/.test(u.pathname) && u.searchParams.has('v')) { e.respondWith(cacheFirst(req, TIDES, TIDES_MAX)); return; }   // kept for offline use (?v= changes with new data)
    if (u.pathname.endsWith('/flags.json')) return;      // (1.159.0) the site's switches: always from the network, never cached
    if (/\.json$/.test(u.pathname)) { e.respondWith(netFirst(req, DATA, false)); return; }   // catalogue, logins, saved forecast
    e.respondWith(netFirst(req, APP, false).catch(async err => {         // the page itself: newest when online
      if (req.mode !== 'navigate') throw err;                            // offline: the saved page, whatever follows the ?
      const hit = await caches.match(new URL('index.html', self.registration.scope).href); if (hit) return hit; throw err; }));
    return;
  }
  if (/cdn\.jsdelivr\.net/.test(u.host)) e.respondWith(cacheFirst(req, APP));
});
