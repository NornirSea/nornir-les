#!/usr/bin/env python3
"""How the wind changes over open water along the wind: median speed over water (as a share of the inflow wind),
by distance from the inflow edge, at each map level. Usage: fade_table.py RESULTS_DIR [label] [--step km]"""
import os, sys
import numpy as np

d = sys.argv[1]; label = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else d
step = float(sys.argv[sys.argv.index("--step") + 1]) if "--step" in sys.argv else 2.0
m = np.load(os.path.join(d, "maps.npz"))
r, w, dx = m["speed_ratio"], m["water"].astype(bool), float(m["dx"])
nx = w.shape[1]; L = nx * dx / 1000
print(f"{label}: median speed over open water / inflow wind, by distance downwind ({L:.0f} km long; levels {', '.join(f'{h:.0f} m' for h in m['heights'])})")
first = None
for x0 in np.arange(0, L - step / 2, step):
    sl = slice(int(x0 * 1000 / dx), int((x0 + step) * 1000 / dx)); ww = w[:, sl]
    if ww.sum() < 20:
        continue
    v = [np.nanmedian(r[k][:, sl][ww]) for k in range(r.shape[0])]
    first = v if first is None else first
    print(f"  {x0:5.0f}-{x0 + step:3.0f} km  water {100 * ww.mean():3.0f}%  " + "  ".join(f"{x:.2f}" for x in v) +
          f"   ({100 * (v[0] / first[0] - 1):+.0f}% at the lowest level since the first open-water band)")
