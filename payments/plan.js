// Windfield order pricing, worked out again on the server so a price can't be changed in the browser.
// A copy of the planner in studio/app/index.html (S, kmBox, PRICE, firstPrice, extraPrice, boxFits, priceOf): keep the two in step.
// test/plan_match.mjs checks that both give the same price for many random orders.
export const S = {U10: 8, IN_FLAT: 1500, IN_RAMP: 2000, OUT_FLAT: 1500, OUT_RAMP: 1500, SIDE_RAMP: 1500, SIDE_GAP: 800, DOWN_GAP: 1000,
  DXS: [50, 100, 200], NZ_GUESS: 64, MAX_HOURS: 4.5, MAX_CELLS: 400 * 320, K_TIME: 1.8e-9, ZT_GUESS: 300, MIN_SIDE: 1500, MAX_SIDE: 100000, MAX_DIRS: 8};
const R = 6371000, RAD = Math.PI / 180;
function kmBox(b) { const lat0 = (b[1] + b[3]) / 2, lon0 = (b[0] + b[2]) / 2;
  return [R * (b[2] - b[0]) * RAD * Math.cos(lat0 * RAD), R * (b[3] - b[1]) * RAD, lat0, lon0]; }
const dzFor = dx => Math.min(0.4 * dx, 40);
function endTime(L) { const skip = Math.max(2400, Math.ceil(1.2 * L / 10 / 300) * 300); return [skip + 1800, skip]; }
function hours(points, end, dz, zt) { return S.K_TIME * points * end / dz * (1 + zt / 500) * (S.U10 / 8) + 0.3; }
export function layout(b, d, dx) {
  const [wx, hy] = kmBox(b);
  const xh = [-Math.sin(d * RAD), -Math.cos(d * RAD)];
  const along = Math.abs(wx * xh[0]) + Math.abs(hy * xh[1]), across = Math.abs(wx * xh[1]) + Math.abs(hy * xh[0]);
  const fetch = Math.min(Math.max(2000, 0.25 * along), 5000), blk = 32 * dx;
  const L = Math.ceil((S.IN_FLAT + S.IN_RAMP + fetch + along + S.DOWN_GAP + S.OUT_FLAT + S.OUT_RAMP) / blk) * blk;
  const W = Math.ceil((2 * (S.SIDE_RAMP + S.SIDE_GAP) + across) / blk) * blk;
  const [end] = endTime(L), nx = L / dx, ny = W / dx;
  return {nx, ny, hours: hours(nx * ny * S.NZ_GUESS, end, dzFor(dx), S.ZT_GUESS)};
}
// Prices (A$ incl. GST), set 16 Dec 2026 (starting prices A$8/12/18 for 6 x 6 km): by the area drawn, in bands that get cheaper per km2 as the area grows, scaled by
// the grid (a finer grid costs more to run), with a minimum and a running-cost floor; each direction after the first is 60% off. Every run is on AWS.
export const PRICE = {bands: [[10, 1.00], [50, 0.30], [200, 0.10], [1000, 0.03], [3600, 0.01], [10000, 0.005]],
               grid: {200: 0.45, 100: 0.675, 50: 1.01}, min: {200: 8, 100: 12, 50: 18}, extra: 0.4, extraMin: {200: 3, 100: 5, 50: 8},
               maxSide: {200: 100000, 100: 60000, 50: 15000}, minSide: {200: 6000, 100: 6000, 50: 6000},
               // cost floor: no direction sold for less than floor x its estimated AWS running cost (16-core machine A$1.10/h,
               // about 5x a GitHub runner, + 15 min to start up), with the longest upwind stretch the model may add
               aws: {perHour: 1.1, speed: 5, startH: 0.25}, floorFirst: 3, floorExtra: 2.5};
// how far the model may reach upwind of the area (as studio_build.fetch_cap): 20 km for areas up to 20 km long, then less,
// down to 10 km for areas 40 km long or more (a big area already holds most of the hills that shape its wind)
const fetchCap = along => Math.max(10000, Math.min(20000, 40000 - along));
// estimated AWS cost of one direction, A$, for the costliest wind direction (along the diagonal)
function runCost(wx, hy, dx) {
  const along = Math.hypot(wx, hy), blk = 32 * dx;          // the longest way across (wind along the diagonal)
  const L = Math.ceil((S.IN_FLAT + S.IN_RAMP + fetchCap(along) + along + S.DOWN_GAP + S.OUT_FLAT + S.OUT_RAMP) / blk) * blk;
  const W = Math.ceil((2 * (S.SIDE_RAMP + S.SIDE_GAP) + along) / blk) * blk;
  const h = hours(L / dx * (W / dx) * S.NZ_GUESS, endTime(L)[0], dzFor(dx), S.ZT_GUESS);
  return PRICE.aws.perHour * (h / PRICE.aws.speed + PRICE.aws.startH);
}
export function firstPrice(wx, hy, dx) {
  let p = 0, lo = 0; const km2 = wx * hy / 1e6;
  for (const [hi, r] of PRICE.bands) { if (km2 > lo) p += (Math.min(km2, hi) - lo) * r; lo = hi; }
  return Math.max(PRICE.min[dx], Math.round(p * PRICE.grid[dx]), Math.round(PRICE.floorFirst * runCost(wx, hy, dx)));
}
const extraPrice = (wx, hy, dx) => Math.max(PRICE.extraMin[dx], Math.round(PRICE.extra * firstPrice(wx, hy, dx)),
                                            Math.round(PRICE.floorExtra * runCost(wx, hy, dx)));
function boxFits(b, dx) { const [wx, hy] = kmBox(b); return Math.min(wx, hy) >= 0.99 * PRICE.minSide[dx] && Math.max(wx, hy) <= PRICE.maxSide[dx]; }
// n directions on box b at grid dx; added: all n go onto a model the person already owns (every one at the extra price)
export function priceOf(b, dx, n, added) { const [wx, hy] = kmBox(b); return (added ? 0 : firstPrice(wx, hy, dx)) + (added ? n : n - 1) * extraPrice(wx, hy, dx); }
// -> total price in whole A$, or null if the order isn't one the planner allows (too big, bad box, bad grid).
// added: the directions go onto a model the person already owns (checkout.js checks that before passing true)
export function orderPrice(o, added = false) {
  const b = o.bbox, dirs = o.directions;
  if (!Array.isArray(b) || b.length !== 4 || !b.every(Number.isFinite) || b[2] <= b[0] || b[3] <= b[1]) return null;
  if (!Array.isArray(dirs) || !dirs.length || dirs.length > S.MAX_DIRS || !S.DXS.includes(o.dx) || !dirs.every(Number.isFinite)) return null;
  if (b[1] < -60 || b[3] > 72 || !boxFits(b, o.dx)) return null;
  return priceOf(b, o.dx, dirs.length, added);
}
