#!/usr/bin/env python3
"""Checks on a finished regional run: does the wind settle (first vs second half of the averaging period),
and what does it look like at named places. usage: region_check.py case.json M001.nc"""
import json, sys, os, math
import numpy as np
from netCDF4 import Dataset
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs
info = json.load(open(sys.argv[1])); f = info["frame"]
fr = bs.Frame(dict(direction=info["direction"], length=f["L"], width=f["W"], centre_from_inflow=f["Xc"]), dict(lat=f["lat0"], lon=f["lon0"])); fr.Yc = f["Yc"]
nc = Dataset(sys.argv[2]); t = nc.variables["time"][:]
u = nc.variables["u"]; v = nc.variables["v"]
k = 0                                              # first level above the surface (20 m)
U = np.array(u[:, k]); V = np.array(v[:, k])
ny = min(U.shape[1], V.shape[1]); nx = min(U.shape[2], V.shape[2])
S = np.hypot(np.ma.filled(U[:, :ny, :nx], np.nan), np.ma.filled(V[:, :ny, :nx], np.nan)); S[np.abs(S) > 200] = np.nan
n = len(t); h = n // 2
a, b = np.nanmean(S[:h], 0), np.nanmean(S[h:], 0)
u10 = info["inflow_profile"]["u10"]
dx = info["dx"]
print(f"times {t[0]:.0f}-{t[-1]:.0f} s ({n}); halves {t[0]:.0f}-{t[h-1]:.0f} s vs {t[h]:.0f}-{t[-1]:.0f} s")
d = np.abs(b - a) / np.maximum((a + b) / 2, 0.5)
print(f"whole grid: change between halves median {np.nanmedian(d)*100:.1f}%, 90% of cells under {np.nanpercentile(d,90)*100:.1f}%")
# by distance downwind from the inflow edge
X = (np.arange(nx) + 0.5) * dx
for x0 in range(0, int(f["L"]), 20000):
    sel = (X >= x0) & (X < x0 + 20000)
    print(f"  {x0/1000:5.0f}-{(x0+20000)/1000:3.0f} km downwind: median change {np.nanmedian(d[:, sel])*100:5.1f}%")
places = {"Hobart reach (Sandy Bay)": (-42.905, 147.345), "Tasman Island": (-43.24, 148.00), "past Tasman Island (5 km E)": (-43.24, 148.06),
          "Cape Raoul": (-43.23, 147.80), "Storm Bay middle": (-43.15, 147.55), "Cape Bruny (S Bruny)": (-43.49, 147.14),
          "Channel (Kettering)": (-43.13, 147.25), "Frederick Henry Bay": (-42.95, 147.62), "Iron Pot": (-43.06, 147.42)}
print(f"{'place':30s} {'km downwind':>11s} {'speed/inflow':>12s} {'1st half':>8s} {'2nd half':>8s} {'change':>7s}")
for name, (la, lo) in places.items():
    e, nn = bs.ll_to_en(la, lo, fr.lat0, fr.lon0); x, y = fr.en_to_model(e, nn)
    i, j = int(x // dx), int(y // dx)
    if not (0 <= i < nx and 0 <= j < ny):
        print(f"{name:30s} outside the grid"); continue
    sa, sb = np.nanmean(a[j-1:j+2, i-1:i+2]), np.nanmean(b[j-1:j+2, i-1:i+2])
    print(f"{name:30s} {x/1000:11.1f} {(sa+sb)/2/u10:12.2f} {sa/u10:8.2f} {sb/u10:8.2f} {(sb-sa)/((sa+sb)/2)*100:6.1f}%")

# time series: is the wind still changing? mean speed per 20 km band (over water) and at the places, per snapshot
print("\nmean speed / inflow per snapshot, water cells, by distance downwind:")
wat = None
try:
    import numpy as _np
    wpath = os.path.join(os.path.dirname(sys.argv[1]), "maps.npz")
    if os.path.exists(wpath):
        wat = _np.load(wpath)["water"][:ny, :nx] > 0.5
except Exception:
    wat = None
hdr = "  t (s) " + "".join(f"{x0//1000:>4d}-{(x0+20000)//1000:<3d}" for x0 in range(0, int(f["L"]), 20000))
print(hdr)
for ti in range(n):
    row = f"  {t[ti]:5.0f} "
    for x0 in range(0, int(f["L"]), 20000):
        sel = (X >= x0) & (X < x0 + 20000)
        blk = S[ti][:, sel] if wat is None else np.where(wat[:, sel], S[ti][:, sel], np.nan)
        row += f"{np.nanmean(blk)/u10:8.2f}"
    print(row)
