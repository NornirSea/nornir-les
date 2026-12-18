#!/usr/bin/env python3
"""Does wind arriving over open sea stay steady over open sea?

    openwater_check.py RESULTS_DIR [NAMED_DIRECTION]

Uses maps.npz from post_case.py (model frame: the wind blows along +x). For air that has not crossed any land since the
inflow edge, prints the median 10 m speed (share of the inflow wind) and direction (compass) at steps downwind, and how
far the direction is turned from the run's named direction. A balanced set-up keeps both flat; a drift means the wind fed in
at the edge is not what the model's own forcing settles to.
"""
import json, os, sys
import numpy as np

d = sys.argv[1]
z = np.load(os.path.join(d, "maps.npz"))
s, dr, w = z["speed_ratio"], z["direction"], z["water"]
s = s[0] if s.ndim == 3 else s
dr = dr[0] if dr.ndim == 3 else dr
dx = float(z["dx"]) / 1000.0
named = float(sys.argv[2]) if len(sys.argv) > 2 else None
if named is None:
    try:
        named = float(json.load(open(os.path.join(d, "results.json")))["direction"])
    except Exception:
        named = None
ny, nx = s.shape
clean = np.cumsum(w == 0, axis=1) == 0           # every cell upwind in its row is water
print(f"open-water check ({d}): {nx * dx:.0f} km along the wind, {ny * dx:.0f} km across; named direction {named}")
print(f"{'km downwind':>12s}{'cells':>7s}{'speed':>8s}{'from':>7s}{'turned':>8s}")
rows = []
for km in np.arange(2.5, nx * dx, 2.5):
    i = int(km / dx)
    if i >= nx:
        break
    m = clean[:, i] & np.isfinite(s[:, i]) & (w[:, i] > 0)
    if m.sum() < 20:
        continue
    a = np.radians(dr[m, i])
    md = (np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) + 360) % 360
    sp = float(np.median(s[m, i]))
    t = ((md - named + 540) % 360) - 180 if named is not None else float("nan")
    rows.append((km, sp, md, t))
    print(f"{km:12.1f}{int(m.sum()):7d}{sp:8.2f}{md:7.0f}{t:+8.0f}")
if len(rows) >= 3:
    k = np.array([r[0] for r in rows]); sp = np.array([r[1] for r in rows]); tt = np.array([r[3] for r in rows])
    use = k >= 5.0                                   # past the first few km where the inflow disturbances act
    if use.sum() >= 2:
        g = np.polyfit(k[use], sp[use], 1)[0] * 10.0
        gt = np.polyfit(k[use], tt[use], 1)[0] * 10.0
        print(f"SUMMARY speed {sp[use].min():.2f}-{sp[use].max():.2f}, change {g:+.3f} per 10 km; "
              f"direction turned {tt[use].min():+.0f}..{tt[use].max():+.0f} deg, change {gt:+.1f} deg per 10 km")
else:
    print("SUMMARY not enough open water with no land upwind")
