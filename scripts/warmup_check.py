#!/usr/bin/env python3
"""Look at the end of a two-stage run's warm-up: is cold (low-theta) air pooling over the Derwent, and how
does the wind profile at the Hobart sensors compare with the inflow? usage: warmup_check.py CASE_JSON WARMUP_3D_NC"""
import json, sys
import numpy as np
from netCDF4 import Dataset
c = json.load(open(sys.argv[1])); d = Dataset(sys.argv[2]); v = d.variables
xh, yh = c["frame"]["xh"], c["frame"]["yh"]
it = len(v["time"][:]) - 1
x, xu, y, yv, z = v["x"][:], v["xu"][:], v["y"][:], v["yv"][:], v["zu_3d"][:]
u = np.ma.filled(v["u"][it], np.nan); vv = np.ma.filled(v["v"][it], np.nan); th = np.ma.filled(v["theta"][it], np.nan)
for a in (u, vv, th): a[(np.abs(a) > 1e5) | (a <= -9000)] = np.nan
u[u == 0] = np.nan
print(f"warm-up end t = {v['time'][it]:.0f} s")
ix0 = 10                                    # inflow column a little in from the edge, middle of the domain
jm = len(y) // 2
def prof(i, j):
    out = []
    for k in range(1, len(z)):
        if z[k] > 1300: break
        if not np.isfinite(u[k, j, i]): continue
        e = u[k, j, i] * xh[0] + vv[k, j, i] * yh[0]; n = u[k, j, i] * xh[1] + vv[k, j, i] * yh[1]
        out.append(f"{z[k]:5.0f}m {np.hypot(e, n):4.1f} {(np.degrees(np.arctan2(-e, -n)) + 360) % 360:3.0f}° θ{th[k, j, i]:6.2f}")
    return out
print("\ninflow column (wind speed m/s, direction, theta K):")
for r in prof(ix0, jm)[:14]: print("   ", r)
for s in c["sensors"]:
    i = int(np.argmin(abs(x - s["X"]))); j = int(np.argmin(abs(y - s["Y"])))
    print(f"\n{s['name']}:")
    for r in prof(i, j)[:10]: print("   ", r)
# lowest-air theta minus the inflow theta at the same height, along the reach (by distance downwind), water cells only
print("\nnear-surface theta minus inflow theta at the same height, lowest 3 air levels, by km downwind (mean over cells):")
k0 = np.argmax(np.isfinite(u), axis=0)                  # first air level per column
X = np.broadcast_to(x, (len(y), len(x)))
for lo in range(0, int(x[-1] / 1000), 10):
    m = (X >= lo * 1000) & (X < lo * 1000 + 10000)
    vals = []
    for kk in range(3):
        kidx = np.clip(k0 + kk, 0, len(z) - 1)
        t = np.take_along_axis(th, kidx[None], 0)[0]
        ref = th[kidx, jm, ix0]
        vals.append(np.nanmean((t - ref)[m]))
    print(f"   {lo:3d}-{lo + 10:3d} km: " + "  ".join(f"{q:+5.2f}" for q in vals))

# the 100 m stage's sensor files, if given: wind at each sensor over time (5-minute means), first level above ground
import glob
files = sorted(glob.glob("sensors/*_M00[3-9]*")) + sorted(glob.glob("sensors/*_M01*"))
if files:
    print("\n100 m stage: wind at each sensor, first level above ground, 5-minute means (m/s / direction)")
    cols = []
    for f, s in zip(files, c["sensors"]):
        m = Dataset(f); mv = m.variables; t = mv["time"][:]
        U = np.ma.filled(mv["u"][:], np.nan); V = np.ma.filled(mv["v"][:], np.nan)
        U[np.abs(U) > 1e5] = np.nan; V[np.abs(V) > 1e5] = np.nan
        uu = np.nanmean(U[:, 0], axis=(1, 2)); vv2 = np.nanmean(V[:, 0], axis=(1, 2))
        cols.append((s["name"], t, uu, vv2))
    t = cols[0][1]; edges = np.arange(t[0], t[-1] + 1, 300)
    print("   t (s)  " + "  ".join(f"{n[:14]:>14s}" for n, *_ in cols))
    for a in edges[:-1]:
        row = []
        for n, tt, uu, vv2 in cols:
            sel = (tt >= a) & (tt < a + 300); e = np.nanmean(uu[sel]) * xh[0] + np.nanmean(vv2[sel]) * yh[0]; nn = np.nanmean(uu[sel]) * xh[1] + np.nanmean(vv2[sel]) * yh[1]
            row.append(f"{np.hypot(e, nn):6.2f} / {(np.degrees(np.arctan2(-e, -nn)) + 360) % 360:3.0f}°")
        print(f"   {a:6.0f}  " + "  ".join(f"{r:>14s}" for r in row))
