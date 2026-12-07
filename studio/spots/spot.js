// Windfield sample spot page: shows the Studio models for one spot on a map.
// The page carries its spot as JSON in <script id="spot">; the models are found in ../../orders/index.json when the page
// loads (orders listed in the spot's "models", plus any order named "Sample spot (<slug>)"), so a finished run shows
// up here without the page being rebuilt. Colours, arrows and the frame maths are the same as the Studio app's.
'use strict';
(() => {
const SPOT = JSON.parse(document.getElementById('spot').textContent);
const ORDERS = '../../orders/';
const $ = id => document.getElementById(id);
const R = 6371000, RAD = Math.PI / 180;
const POINTS = ['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
const dirName = d => { const k = Math.round(d / 22.5); return Math.abs(d - k * 22.5) < 0.6 ? POINTS[k % 16] : d + '°'; };
const near = (a, b) => Math.abs(((a - b + 540) % 360) - 180) <= 1.5;
const STOPS = [[0,[143,39,194]],[5,[49,61,245]],[7.5,[70,123,143]],[10,[107,194,82]],[12.5,[151,205,67]],[15,[221,219,88]],[17.5,[228,175,60]],
  [20,[239,142,73]],[22.5,[236,80,40]],[25,[234,51,36]],[30,[184,38,25]],[35,[138,25,16]],[40,[92,13,7]],[45,[46,4,2]],[50,[100,100,100]]];
const KMAX = 50, CALM = 15;
const col = kn => { kn = Math.max(0, Math.min(KMAX, kn)); for (let i = 1; i < STOPS.length; i++) if (kn <= STOPS[i][0]) { const [a, ca] = STOPS[i-1], [b, cb] = STOPS[i], t = (kn - a) / (b - a); return ca.map((v, j) => Math.round(v + (cb[j] - v) * t)); } return STOPS[STOPS.length-1][1]; };
$('ramp').style.background = 'linear-gradient(90deg,' + STOPS.map(s => `rgb(${s[1]}) ${s[0] / KMAX * 100}%`).join(',') + ')';
$('ticks').innerHTML = [0, 10, 20, 30, 40, 50].map(v => `<span>${v}</span>`).join('');

function toLL(f, X, Y) {
  const dX = X - f.Xc, dY = Y - f.Yc, e = dX * f.xh[0] + dY * f.yh[0], n = dX * f.xh[1] + dY * f.yh[1];
  return [f.lon0 + e / (R * Math.cos(f.lat0 * RAD)) / RAD, f.lat0 + n / R / RAD];
}
function toModel(f, lon, lat) {
  const e = (lon - f.lon0) * RAD * R * Math.cos(f.lat0 * RAD), n = (lat - f.lat0) * RAD * R;
  return [f.Xc + e * f.xh[0] + n * f.xh[1], f.Yc + e * f.yh[0] + n * f.yh[1]];
}
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

const S = {runs: [], run: null, d: null, lvl: 1, kn: 15, pop: null, probe: null, ready: false, cache: {},
  // moving flow lines by default; arrows for people who ask their device for less motion
  show: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'arrows' : 'flow'};
const PHONE = matchMedia('(max-width: 760px)');

// ------------------------------------------------------------ map
const bb = SPOT.bbox;
const map = new maplibregl.Map({container: 'map', style: MB.blank('dark'), validateStyle: false, transformRequest: MB.transformRequest,
  bounds: [[bb[0], bb[1]], [bb[2], bb[3]]], fitBoundsOptions: {padding: 30},
  maxPitch: 0, dragRotate: false, pitchWithRotate: false, touchPitch: false, cooperativeGestures: true, attributionControl: {compact: true}});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({showCompass: false}), 'top-right');
window.__m = () => map;
const blank = () => { const c = document.createElement('canvas'); c.width = c.height = 1; return c.toDataURL(); };
// base map: the Mapbox dark style (../mapbox.js); the map starts blank and the style loads straight after
if (MB.on) map.once('style.load', () => MB.set(map, 'dark'));
MB.logo(map.getContainer().parentElement);
map.on('style.load', () => {
  if (MB.on && !map.getStyle().sources.composite) return;          // the blank first style; wait for Mapbox's
  const L = map.getStyle().layers;
  // (Mapbox Streets layer names: structure, road, building, aeroway)
  const above = (L.find(l => ['structure', 'road', 'building', 'aeroway'].includes(l['source-layer'])) || L.find(l => l.type === 'symbol'))?.id;
  map.addSource('dem', {type: 'raster-dem', encoding: 'terrarium', tileSize: 256, maxzoom: 14,
    tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'], attribution: 'Terrain: Mapzen, AWS'});
  map.addSource('field', {type: 'image', url: blank(), coordinates: [[0, 1], [1, 1], [1, 0], [0, 0]]});
  map.addLayer({id: 'field', type: 'raster', source: 'field', paint: {'raster-opacity': .82, 'raster-fade-duration': 0, 'raster-resampling': 'linear'}}, above);
  map.addLayer({id: 'shade', type: 'hillshade', source: 'dem',
    paint: {'hillshade-exaggeration': .55, 'hillshade-shadow-color': '#000', 'hillshade-highlight-color': '#fff', 'hillshade-illumination-direction': 315}}, above);
  const wsrc = L.find(l => l['source-layer'] === 'water')?.source;
  if (wsrc) map.addLayer({id: 'coast', type: 'line', source: wsrc, 'source-layer': 'water',
    paint: {'line-color': '#000', 'line-opacity': .8, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, .6, 12, 1, 15, 1.6]}}, above);
  S.ready = true; paint();
});

// ------------------------------------------------------------ models
async function loadModels() {
  let idx;
  try { idx = await (await fetch(ORDERS + 'index.json', {cache: 'no-cache'})).json(); } catch (e) { idx = {orders: []}; }
  const mine = (idx.orders || []).filter(o => SPOT.models.includes(o.id) || o.name === `Sample spot (${SPOT.slug})`);
  // newest model first, so a re-run of a direction replaces the older one
  mine.sort((a, b) => String(b.done || '').localeCompare(String(a.done || '')));
  // only the spot's own directions (an order may hold older runs at other bearings)
  for (const o of mine) for (const r of o.runs || []) if (SPOT.winds.some(w => near(w.dir, r.direction)) && !S.runs.some(x => near(x.direction, r.direction))) S.runs.push({...r, order: o});
  S.runs.sort((a, b) => a.direction - b.direction);
  buttons();
  for (const w of document.querySelectorAll('[data-wind]')) {
    const r = S.runs.find(x => near(x.direction, +w.dataset.wind));
    const b = w.querySelector('.show');
    if (r) { b.hidden = false; b.onclick = () => { open(r); $('mapsec').scrollIntoView({behavior: 'smooth'}); }; w.querySelector('.soon').hidden = true; }
  }
  if (!S.runs.length) { $('status2').innerHTML = SPOT.soon; $('mapwrap').classList.add('empty'); return; }
  // the spot's featured direction first (picked to show the terrain at work), else the first modelled one
  const first = [SPOT.featured, ...SPOT.winds.map(w => w.dir)].map(t => S.runs.find(x => near(x.direction, t))).find(Boolean) || S.runs[0];
  open(first);
}
function buttons() {
  $('dirs').innerHTML = S.runs.map((r, i) => `<button data-i="${i}" aria-pressed="false">${dirName(r.direction)}<small>${r.direction}°</small></button>`).join('');
  for (const b of $('dirs').children) b.onclick = () => open(S.runs[+b.dataset.i]);
  $('ctl').hidden = !S.runs.length;
}
async function getRun(r) {
  if (!S.cache[r.file]) {
    const d = await (await fetch(ORDERS + r.file)).json();
    d.R = d.ratio.map(b64); d.D = d.dir.map(b64); d.Wt = b64(d.water);
    d.E = d.R.map((Rk, k) => Float32Array.from(Rk, (q, i) => q === 255 ? NaN : q / 100 * Math.sin((d.D[k][i] * 360 / 256 + 180) * RAD)));
    d.N = d.R.map((Rk, k) => Float32Array.from(Rk, (q, i) => q === 255 ? NaN : q / 100 * Math.cos((d.D[k][i] * 360 / 256 + 180) * RAD)));
    S.cache[r.file] = d;
  }
  return S.cache[r.file];
}
async function open(r) {
  S.run = r;
  for (const b of $('dirs').children) b.setAttribute('aria-pressed', S.runs[+b.dataset.i] === r);
  $('status').textContent = 'Loading the model…';
  let d;
  try { d = await getRun(r); } catch (e) { $('status').textContent = 'The model could not be loaded. Try again later.'; return; }
  if (S.run !== r) return;
  S.d = d;
  S.lvl = Math.min(d.dz >= 40 && d.heights.length > 1 ? 1 : 0, d.heights.length - 1);
  $('lvl').innerHTML = d.heights.map((h, k) => `<button data-k="${k}" aria-pressed="${k === S.lvl}">${h} m</button>`).join('');
  for (const b of $('lvl').children) b.onclick = () => { S.lvl = +b.dataset.k; for (const x of $('lvl').children) x.setAttribute('aria-pressed', x === b); paint(); };
  const w = SPOT.winds.find(x => near(x.dir, d.direction));
  $('status').innerHTML = `<b>Wind from ${dirName(d.direction)} (${d.direction}°)</b>${w ? ' · ' + w.name : ''}. ${d.dx} m grid. Tap the map to read the wind at a point.`;
  paint();
}

// ------------------------------------------------------------ drawing
function paint() {
  const d = S.d; if (!d || !S.ready) return;
  const k = S.lvl, kn = S.kn;
  $('knv').innerHTML = `${kn}<small>kn</small>`;
  const c = document.createElement('canvas'); c.width = d.nx; c.height = d.ny;
  const ctx = c.getContext('2d'), im = ctx.createImageData(d.nx, d.ny), Rk = d.R[k];
  for (let i = 0; i < d.nx * d.ny; i++) {
    const q = Rk[i]; if (q === 255) continue;
    const cl = col(q / 100 * kn);
    im.data[i * 4] = cl[0]; im.data[i * 4 + 1] = cl[1]; im.data[i * 4 + 2] = cl[2]; im.data[i * 4 + 3] = 255;
  }
  ctx.putImageData(im, 0, 0);
  map.getSource('field').updateImage({url: c.toDataURL(), coordinates: d.corners.slice(0, 4)});
  arrows(); readout(); flowStart(true);
}
const ov = $('ov');
map.getCanvasContainer().appendChild(ov); ov.style.zIndex = 'auto';
const fl = $('fl'); map.getCanvasContainer().insertBefore(fl, ov); fl.style.zIndex = 'auto';    // inside the map, so a tapped point's popup draws over the arrows
function arrows() {
  const W = ov.clientWidth, H = ov.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
  if (ov.width !== Math.round(W * dpr) || ov.height !== Math.round(H * dpr)) { ov.width = Math.round(W * dpr); ov.height = Math.round(H * dpr); }
  const ctx = ov.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const d = S.d; if (!d || S.show !== 'arrows') return;
  // arrows fixed to the model grid (every 1st, 2nd, 4th... cell, about 40 px apart), each the mean of 3 x 3 cells
  const k = S.lvl, E = d.E[k], Nn = d.N[k], f = d.frame;
  const mpp = 40075016.686 * Math.cos(map.getCenter().lat * RAD) / (512 * 2 ** map.getZoom());
  const st = 2 ** Math.max(0, Math.ceil(Math.log2(40 / (d.dx / mpp))));
  let i0 = Infinity, i1 = -Infinity, j0 = Infinity, j1 = -Infinity;
  for (const [x, y] of [[0, 0], [W, 0], [W, H], [0, H]]) {
    const ll = map.unproject([x, y]), [X, Y] = toModel(f, ll.lng, ll.lat), ci = (X - f.X0) / d.dx, cj = (f.Y1 - Y) / d.dx;
    i0 = Math.min(i0, ci); i1 = Math.max(i1, ci); j0 = Math.min(j0, cj); j1 = Math.max(j1, cj);
  }
  i0 = Math.max(0, Math.floor(i0 / st) * st); j0 = Math.max(0, Math.floor(j0 / st) * st);
  i1 = Math.min(d.nx - 1, Math.ceil(i1)); j1 = Math.min(d.ny - 1, Math.ceil(j1));
  ctx.lineCap = 'round';
  for (let bj = j0; bj <= j1; bj += st) for (let bi = i0; bi <= i1; bi += st) {
    let e = 0, n = 0, m = 0;
    for (let j = Math.max(0, bj - 1); j <= Math.min(bj + 1, d.ny - 1); j++) for (let i = Math.max(0, bi - 1); i <= Math.min(bi + 1, d.nx - 1); i++) {
      const q = j * d.nx + i; if (Number.isNaN(E[q])) continue; e += E[q]; n += Nn[q]; m++;
    }
    if (!m) continue;
    e /= m; n /= m;
    const r = Math.hypot(e, n); if (r < CALM / 100) continue;
    const p = map.project(toLL(f, f.X0 + (bi + .5) * d.dx, f.Y1 - (bj + .5) * d.dx));
    if (p.x < -20 || p.y < -20 || p.x > W + 20 || p.y > H + 20) continue;
    const len = 8 + 10 * Math.min(r, 1.6), dx = e / r, dy = -n / r, x0 = p.x - dx * len / 2, y0 = p.y - dy * len / 2, x1 = p.x + dx * len / 2, y1 = p.y + dy * len / 2;
    for (const [lw, cl] of [[3.4, 'rgba(11,15,19,.7)'], [1.5, 'rgba(238,243,246,.95)']]) {
      ctx.strokeStyle = cl; ctx.lineWidth = lw; ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1);
      ctx.moveTo(x1, y1); ctx.lineTo(x1 - 5 * dx + 3.3 * dy, y1 - 5 * dy - 3.3 * dx);
      ctx.moveTo(x1, y1); ctx.lineTo(x1 - 5 * dx - 3.3 * dy, y1 - 5 * dy + 3.3 * dx); ctx.stroke();
    }
  }
}
map.on('move', arrows); map.on('resize', arrows);

// ------------------------------------------------------------ flow lines (as in the Studio app): particles drift with the
// modelled wind and leave fading white trails; paused while the map moves, when the tab is hidden or the map is off screen
const FL = {P: [], raf: 0, W: 0, H: 0, moving: false, seen: true};
function flowSize() {
  const W = fl.clientWidth, H = fl.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
  if (fl.width !== Math.round(W * dpr) || fl.height !== Math.round(H * dpr)) { fl.width = Math.round(W * dpr); fl.height = Math.round(H * dpr); }
  FL.W = W; FL.H = H; fl.getContext('2d').setTransform(dpr, 0, 0, dpr, 0, 0);
}
// wind at a screen point, blended between the four nearest model cells; null outside the model
function flowCell(x, y) {
  const d = S.d, ll = map.unproject([x, y]);
  const [X, Y] = toModel(d.frame, ll.lng, ll.lat);
  const fi = (X - d.frame.X0) / d.dx - 0.5, fj = (d.frame.Y1 - Y) / d.dx - 0.5;
  if (fi < -0.5 || fj < -0.5 || fi > d.nx - 0.5 || fj > d.ny - 0.5) return null;
  const i0 = Math.floor(fi), j0 = Math.floor(fj), ti = fi - i0, tj = fj - j0, E = d.E[S.lvl], Nn = d.N[S.lvl];
  let e = 0, n = 0, w = 0;
  for (const [i, j, wt] of [[i0, j0, (1 - ti) * (1 - tj)], [i0 + 1, j0, ti * (1 - tj)], [i0, j0 + 1, (1 - ti) * tj], [i0 + 1, j0 + 1, ti * tj]]) {
    if (i < 0 || j < 0 || i >= d.nx || j >= d.ny || wt <= 0) continue;
    const q = j * d.nx + i; if (Number.isNaN(E[q])) continue;
    e += E[q] * wt; n += Nn[q] * wt; w += wt;
  }
  return w > 0.25 ? [e / w, n / w] : null;
}
function spawn(p) {
  for (let k = 0; k < 12; k++) { p.x = Math.random() * FL.W; p.y = Math.random() * FL.H; if (flowCell(p.x, p.y) !== null) break; }
  p.age = 0; p.life = 90 + Math.random() * 110;
}
function flowReset() {
  flowSize(); fl.getContext('2d').clearRect(0, 0, FL.W, FL.H);
  const n = Math.round(Math.min(2600, FL.W * FL.H / 340));
  FL.P = Array.from({length: n}, () => { const p = {}; spawn(p); p.age = Math.random() * p.life; return p; });
}
const flowOn = () => !!(S.d && S.ready && S.show === 'flow' && FL.seen && !document.hidden);
function flowStep(ts) {
  FL.raf = 0;
  if (!flowOn()) { fl.getContext('2d').clearRect(0, 0, fl.width, fl.height); return; }
  if (PHONE.matches && ts && ts - (FL.last || 0) < 30) { FL.raf = requestAnimationFrame(flowStep); return; }   // phones: 30 fps saves battery
  FL.last = ts;
  const ctx = fl.getContext('2d');
  ctx.globalCompositeOperation = 'destination-out'; ctx.fillStyle = 'rgba(0,0,0,0.045)'; ctx.fillRect(0, 0, FL.W, FL.H);
  ctx.globalCompositeOperation = 'source-over';
  if (!FL.moving) {
    const sg = [];
    for (const p of FL.P) {
      const c = p.age++ > p.life ? null : flowCell(p.x, p.y);
      if (c === null) { spawn(p); continue; }
      const r = Math.hypot(c[0], c[1]), kn = r * S.kn;
      if (r < 0.02) { p.age = p.life + 1; continue; }
      const sp = (0.035 * kn + 0.08) * (PHONE.matches ? 2 : 1);            // about 35 px a second in 15 kn
      const nx = p.x + c[0] / r * sp, ny = p.y - c[1] / r * sp;
      sg.push(p.x, p.y, nx, ny); p.x = nx; p.y = ny;
    }
    ctx.lineCap = 'round'; ctx.lineWidth = 1.3; ctx.strokeStyle = 'rgba(255,255,255,0.88)';
    ctx.beginPath();
    for (let i = 0; i < sg.length; i += 4) { ctx.moveTo(sg[i], sg[i + 1]); ctx.lineTo(sg[i + 2], sg[i + 3]); }
    ctx.stroke();
  }
  FL.raf = requestAnimationFrame(flowStep);
}
function flowStart(reset) {
  if (!flowOn()) return;
  if (reset || !FL.P.length) flowReset();
  if (!FL.raf) FL.raf = requestAnimationFrame(flowStep);
}
map.on('movestart', () => { FL.moving = true; fl.getContext('2d').clearRect(0, 0, fl.width, fl.height); });
map.on('moveend', () => { FL.moving = false; flowStart(true); });
map.on('resize', () => flowStart(true));
document.addEventListener('visibilitychange', () => flowStart(false));
new IntersectionObserver(es => { FL.seen = es[0].isIntersecting; flowStart(false); }).observe($('mapwrap'));
for (const b of $('show').children) {
  b.setAttribute('aria-pressed', b.dataset.k === S.show);
  b.onclick = () => { S.show = b.dataset.k; for (const x of $('show').children) x.setAttribute('aria-pressed', x === b); arrows(); flowStart(true); };
}

function cellAt(lon, lat) {
  const d = S.d; if (!d) return null;
  const [X, Y] = toModel(d.frame, lon, lat), i = Math.floor((X - d.frame.X0) / d.dx), j = Math.floor((d.frame.Y1 - Y) / d.dx);
  return (i < 0 || j < 0 || i >= d.nx || j >= d.ny) ? null : j * d.nx + i;
}
function readout() {
  const d = S.d, at = S.probe; if (!d || !at) { if (S.pop) { S.pop.remove(); S.pop = null; } return; }
  const c = cellAt(at.lng, at.lat), k = S.lvl, ok = c !== null && d.R[k][c] !== 255;
  let html;
  if (!ok) html = '<div class="wd">Outside the model</div>';
  else {
    const r = d.R[k][c] / 100, dir = Math.round(d.D[k][c] * 360 / 256) % 360;
    html = `<div class="wk">${(r * S.kn).toFixed(1)}<small>kn</small></div>` +
      `<div class="wd">${r * 100 < CALM ? 'Nearly calm · direction varies' : `from ${String(dir).padStart(3, '0')}° ${POINTS[Math.round(dir / 22.5) % 16]}`}</div>` +
      `<div class="wr">OF FORECAST<span>${Math.round(r * 100)}%</span></div><div class="wr">HEIGHT<span>${d.heights[k]} m</span></div>`;
  }
  if (!S.pop) {
    S.pop = new maplibregl.Popup({className: 'wpop', maxWidth: '220px', focusAfterOpen: false, offset: 8});
    S.pop.on('close', () => { S.pop = null; S.probe = null; });
    S.pop.setLngLat(at).setHTML(html).addTo(map);
  } else S.pop.setLngLat(at).setHTML(html);
}
map.on('click', e => { S.probe = e.lngLat; readout(); });
$('kn').addEventListener('input', () => { S.kn = +$('kn').value; paint(); });

loadModels();
})();
