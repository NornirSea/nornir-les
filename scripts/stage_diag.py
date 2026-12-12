#!/usr/bin/env python3
"""Check a two-stage run: the flow at the sensors in the warm-up, in the starting file and through the 100 m run.
usage: stage_diag.py PRE_BUILD PRE_3D_NC MAIN_BUILD MAIN_JOB_DIR"""
import glob, json, os, sys
import numpy as np
from netCDF4 import Dataset

pre = json.load(open(os.path.join(sys.argv[1], "case.json"))); nc3 = Dataset(sys.argv[2])
mb = sys.argv[3]; main = json.load(open(os.path.join(mb, "case.json"))); job = sys.argv[4]
xh, yh = main["frame"]["xh"], main["frame"]["yh"]


def compass(u, v):
    e = u * xh[0] + v * yh[0]; n = u * xh[1] + v * yh[1]
    return np.hypot(e, n), (np.degrees(np.arctan2(-e, -n)) + 360) % 360


def a(var, it=None):
    x = var[:] if it is None else var[it]
    return np.ma.filled(np.ma.asarray(x).astype(float), np.nan)


def at(field, xs, ys, X, Y):
    return field[..., int(np.argmin(abs(ys - Y))), int(np.argmin(abs(xs - X)))]


def report(title, u, v, xu, xc, yc, yv, zs):
    print(f"\n== {title}")
    um = np.nanmean(np.where(np.abs(u) > 1e5, np.nan, u), axis=(1, 2)); vm = np.nanmean(np.where(np.abs(v) > 1e5, np.nan, v), axis=(1, 2))
    for k in range(0, len(zs), max(1, len(zs) // 8)):
        print(f"   z {zs[k]:6.0f} m: domain mean u {um[k]:6.2f}  v {vm[k]:6.2f}")
    for s in main["sensors"]:
        uu = at(u, xu, yc, s["X"], s["Y"]); vv = at(v, xc, yv, s["X"], s["Y"])
        row = []
        for k in range(len(zs)):
            if np.isfinite(uu[k]) and abs(uu[k]) < 1e5 and (uu[k] != 0 or vv[k] != 0):
                sp, d = compass(uu[k], vv[k]); row.append(f"{zs[k]:.0f}m {sp:4.1f}/{d:3.0f}")
            if len(row) == 4:
                break
        print(f"   {s['name']:22s} " + "  ".join(row))


v = nc3.variables
it = len(v["time"][:]) - 1
report(f"warm-up at t={v['time'][it]:.0f} s", a(v["u"], it), a(v["v"], it), v["xu"][:], v["x"][:], v["y"][:], v["yv"][:], v["zu_3d"][:])
run = main["run"]; d = Dataset(os.path.join(mb, f"{run}_dynamic")); dv = d.variables
report("starting file", a(dv["init_atmosphere_u"]), a(dv["init_atmosphere_v"]), dv["xu"][:], dv["x"][:], dv["y"][:], dv["yv"][:], dv["z"][:])
print("   starting-file theta: column at domain centre", np.round(a(dv["init_atmosphere_pt"])[::8, dv["y"].shape[0] // 2, dv["x"].shape[0] // 2], 2) if "init_atmosphere_pt" in dv else "-")
print("   warm-up theta: same place", np.round(a(v["theta"], it)[::8, v["y"].shape[0] // 2, v["x"].shape[0] // 2], 2) if "theta" in v else "-")

f1 = sorted(glob.glob(os.path.join(job, "OUTPUT", "*masked_M001*")))
if f1:
    m = Dataset(f1[0]); mv = m.variables; t = mv["time"][:]
    print(f"\n== 100 m run, map mask (first level above ground) over time: {len(t)} frames")
    for i in range(len(t)):
        u = a(mv["u"], i)[0]; vv = a(mv["v"], i)[0]
        u = np.where(np.abs(u) > 1e5, np.nan, u); vv = np.where(np.abs(vv) > 1e5, np.nan, vv)
        cols = np.nanmean(u, axis=0); n = len(cols)
        line = " ".join(f"{np.nanmean(cols[j:j + n // 8]):5.1f}" for j in range(0, n, max(1, n // 8)))
        sens = []
        for s in main["sensors"]:
            uu = at(u, mv["xu"][:], mv["y"][:], s["X"], s["Y"]); w = at(vv, mv["x"][:], mv["yv"][:], s["X"], s["Y"])
            sp, dd = compass(uu, w); sens.append(f"{sp:4.1f}/{dd:3.0f}")
        print(f"   t {t[i]:6.0f}: mean u along x (inflow->outflow) {line} | sensors " + " ".join(sens))
