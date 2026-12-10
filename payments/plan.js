// Windfield order pricing, worked out again on the server so a price can't be changed in the browser.
// A copy of the planner in studio/app/index.html (S, kmBox, layout, fits, planOne, PRICE): keep the two in step.
// test/plan_match.mjs checks that both give the same price for many random orders.
export const S = {U10: 8, IN_FLAT: 1500, IN_RAMP: 2000, OUT_FLAT: 1500, OUT_RAMP: 1500, SIDE_RAMP: 1500, SIDE_GAP: 800, DOWN_GAP: 1000,
  DXS: [50, 100, 200], NZ_GUESS: 64, MAX_HOURS: 4.5, MAX_CELLS: 400 * 320, K_TIME: 1.8e-9, ZT_GUESS: 300, MIN_SIDE: 1500, MAX_SIDE: 60000, MAX_DIRS: 8};
export const PRICE = {base: 9, perHour: 6};          // A$ incl. GST (placeholder prices, to be set before ordering opens)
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
const fits = l => l.nx * l.ny <= S.MAX_CELLS && l.hours <= S.MAX_HOURS;
// -> total price in whole A$, or null if the order isn't one the planner allows (too big, bad box, bad grid)
export function orderPrice(o) {
  const b = o.bbox, dirs = o.directions;
  if (!Array.isArray(b) || b.length !== 4 || !b.every(Number.isFinite) || b[2] <= b[0] || b[3] <= b[1]) return null;
  if (!Array.isArray(dirs) || !dirs.length || dirs.length > S.MAX_DIRS || !S.DXS.includes(o.dx)) return null;
  const [wx, hy] = kmBox(b);
  if (Math.min(wx, hy) < S.MIN_SIDE || Math.max(wx, hy) > S.MAX_SIDE) return null;
  let total = 0;
  for (const d of dirs) { if (!Number.isFinite(d)) return null; const l = layout(b, d, o.dx); if (!fits(l)) return null;
    total += Math.round(PRICE.base + PRICE.perHour * l.hours); }
  return total;
}
