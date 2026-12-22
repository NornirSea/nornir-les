#!/usr/bin/env python3
"""Put a nested Hobart run's 50 m grid (results/nested/<CASE>/) into Windfield as a model, in the Studio order format
(studio/orders/<id>/NNN.json), so it opens in the app like any other model.

    nested_to_studio.py RESULT_DIR ORDER_ID "Model name" [--trim 1500] [--orders studio/orders]

The map is the 50 m (child) grid, less --trim metres on every side (its edges are where the outer grid feeds it).
Speeds are shares of the run's incoming wind at 10 m, as in every model. Adds or updates the model in
studio/orders/index.json.
"""
import argparse, datetime, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from studio_publish import b64, model_ll, index   # same encoding and coordinates as the Studio models

ap = argparse.ArgumentParser()
ap.add_argument("result"); ap.add_argument("order_id"); ap.add_argument("name")
ap.add_argument("--trim", type=float, default=1500.0)
ap.add_argument("--orders", default="studio/orders")
ap.add_argument("--circle", help="LAT,LON,R_KM: show only this circle (cells outside are empty)")
ap.add_argument("--scale", type=float, default=1.0, help="multiply every speed (e.g. 0.85: light-air runs assume a fully sunny afternoon; real light afternoons include cloudy ones)")
ap.add_argument("--edge", default="", help="M,KM: also smooth ALONG the wind over M metres at the 50 m grid's upwind edge, fading to none KM in - takes out the standing ripples where the 50 m grid takes over from the 100 m one (e.g. 1000,7)")
ap.add_argument("--smooth", type=float, default=0.0, help="average the wind over this many metres (box), water and land apart, to take out the turbulent streaks a short average leaves")
a = ap.parse_args()
if not (a.order_id[0] in "od" and a.order_id[1:].isdigit() and len(a.order_id) <= 21):
    sys.exit("order id must look like d123456 (the app only opens ids like that)")

info = json.load(open(os.path.join(a.result, "case.json")))
if not info.get("nested"):
    sys.exit("not a nested run (use region_to_studio.py for the circle runs)")
m = np.load(os.path.join(a.result, "maps.npz"))
ratio, dirn, water = m["speed_ratio"], m["direction"], m["water"]      # (k, ny, nx), row 0 = Y small (right of the wind)
heights = [float(h) for h in m["heights"]]
ch = info["child"]; dx = float(ch["dx"])
ny, nx = ratio.shape[1:]
assert (ny, nx) == (ch["ny"], ch["nx"]), f"maps {ratio.shape} do not match the 50 m grid {ch['nx']} x {ch['ny']}"
t = int(round(a.trim / dx))
i0, i1, j0, j1 = t, nx - t, t, ny - t
if a.smooth > 0:      # smooth the wind as a vector, water cells from water cells and land from land, so shores stay sharp
    from scipy.ndimage import uniform_filter
    n = max(3, int(round(a.smooth / dx)) | 1)
    wm = water >= 0.5
    for k in range(ratio.shape[0]):
        ok = np.isfinite(ratio[k]) & np.isfinite(dirn[k])
        th = np.radians(np.nan_to_num(dirn[k])); rr = np.nan_to_num(ratio[k])
        U, V = rr * np.sin(th), rr * np.cos(th)
        Us, Vs, Rs = np.zeros_like(U), np.zeros_like(V), np.zeros_like(rr)
        for cls in (wm, ~wm):
            w = (ok & cls).astype(float); den = uniform_filter(w, n, mode="nearest")
            with np.errstate(invalid="ignore", divide="ignore"):
                su = uniform_filter(U * w, n, mode="nearest") / den; sv = uniform_filter(V * w, n, mode="nearest") / den
                sr = uniform_filter(rr * w, n, mode="nearest") / den      # mean speed (a vector mean would weaken turning flow)
            Us[cls], Vs[cls], Rs[cls] = su[cls], sv[cls], sr[cls]
        ratio[k] = np.where(ok, Rs, np.nan); dirn[k] = np.where(ok, np.degrees(np.arctan2(Us, Vs)) % 360, np.nan)
    print(f"smoothed over {n} x {n} cells ({n * dx:g} m), water and land apart")
if a.edge:            # the 50 m grid's first few km downwind of its inflow edge: smooth along the wind (x), fading out
    from scipy.ndimage import uniform_filter1d
    em, ekm = (float(x) for x in a.edge.split(","))
    n = max(3, int(round(em / dx)) | 1)
    wgt = np.clip(1.0 - (np.arange(nx) + 0.5) * dx / (ekm * 1000.0), 0.0, 1.0)[None, :]   # 1 at the inflow edge -> 0 at KM
    wm = water >= 0.5
    for k in range(ratio.shape[0]):
        ok = np.isfinite(ratio[k]) & np.isfinite(dirn[k])
        th = np.radians(np.nan_to_num(dirn[k])); rr = np.nan_to_num(ratio[k])
        U, V = rr * np.sin(th), rr * np.cos(th)
        Us, Vs, Rs = U.copy(), V.copy(), rr.copy()
        for cls in (wm, ~wm):
            w = (ok & cls).astype(float); den = uniform_filter1d(w, n, axis=1, mode="nearest")
            with np.errstate(invalid="ignore", divide="ignore"):
                su = uniform_filter1d(U * w, n, axis=1, mode="nearest") / den; sv = uniform_filter1d(V * w, n, axis=1, mode="nearest") / den
                sr = uniform_filter1d(rr * w, n, axis=1, mode="nearest") / den
            Us[cls], Vs[cls], Rs[cls] = su[cls], sv[cls], sr[cls]
        W = np.broadcast_to(wgt, rr.shape)
        Rb = W * Rs + (1 - W) * rr; Ub = W * Us + (1 - W) * U; Vb = W * Vs + (1 - W) * V
        ratio[k] = np.where(ok, Rb, np.nan); dirn[k] = np.where(ok, np.degrees(np.arctan2(Ub, Vb)) % 360, np.nan)
    print(f"smoothed along the wind over {n * dx:g} m at the upwind edge, fading out {ekm:g} km in")
if a.circle:          # keep only the circle: cells outside are empty (255), and the file is cut to the circle's square
    import math
    clat, clon, rkm = (float(x) for x in a.circle.split(","))
    Xc = ch["x0"] + (np.arange(nx) + 0.5) * dx; Yc = ch["y0"] + (np.arange(ny) + 0.5) * dx
    LO, LA = model_ll(info, *np.meshgrid(Xc, Yc))
    dist = np.hypot((LA - clat) * 111320.0, (LO - clon) * 111320.0 * math.cos(math.radians(clat)))
    out = dist > rkm * 1000
    ratio[:, out] = np.nan; dirn[:, out] = np.nan
    jj, ii = np.where(~out)
    i0, i1, j0, j1 = max(i0, ii.min()), min(i1, ii.max() + 1), max(j0, jj.min()), min(j1, jj.max() + 1)
    print(f"cut to the circle {clat},{clon} r {rkm} km: {int((~out).sum())} cells inside")
X0, X1 = ch["x0"] + i0 * dx, ch["x0"] + i1 * dx                       # cell edges in the outer grid's frame
Y0, Y1 = ch["y0"] + j0 * dx, ch["y0"] + j1 * dx
r = ratio[:, j0:j1, i0:i1][:, ::-1]                                    # top row = left of the wind
d = dirn[:, j0:j1, i0:i1][:, ::-1]
wt = water[j0:j1, i0:i1][::-1]
rq = np.where(np.isfinite(r), np.clip(np.round(r * a.scale * 100), 0, 250), 255)
dq = np.where(np.isfinite(d), np.round(d / 360 * 256) % 256, 0)
lon, lat = model_ll(info, [X0, X1, X1, X0], [Y1, Y1, Y0, Y0])           # top-left, top-right, bottom-right, bottom-left
fin = r[0][np.isfinite(r[0])]
direction = float(info["direction"])
th = info.get("thermal") or {}
doc = dict(v=1, order=a.order_id, direction=direction, dx=dx, dz=float(ch["dz"]), heights=heights,
           u10=float(info["inflow_profile"]["u10"]), nx=int(i1 - i0), ny=int(j1 - j0),
           corners=[[round(float(p), 6), round(float(q), 6)] for p, q in zip(lon, lat)],
           frame=dict(info["frame"], X0=X0, Y1=Y1),
           ratio=[b64(x) for x in rq], dir=[b64(x) for x in dq],
           water=b64(np.clip(np.round(wt * 100), 0, 100)), warnings=[], stats=info.get("stats_child", {}),
           source=info.get("source", ""), thermal=th.get("note"),
           summary=dict(median=float(np.median(fin)) if fin.size else None,
                        p10=float(np.percentile(fin, 10)) if fin.size else None,
                        p90=float(np.percentile(fin, 90)) if fin.size else None),
           scale=a.scale, made=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
od = os.path.join(a.orders, a.order_id); os.makedirs(od, exist_ok=True)
fn = os.path.join(od, f"{int(round(direction)) % 360:03d}.json")
json.dump(doc, open(fn, "w"), separators=(",", ":"))
if a.circle:
    _la = np.degrees(rkm * 1000 / 6371000.0); _lo = _la / math.cos(math.radians(clat))
    bbox = [round(clon - _lo, 5), round(clat - _la, 5), round(clon + _lo, 5), round(clat + _la, 5)]
else:
    bbox = [round(float(min(lon)), 5), round(float(min(lat)), 5), round(float(max(lon)), 5), round(float(max(lat)), 5)]
order = dict(id=a.order_id, name=a.name, bbox=bbox, directions=[int(round(direction)) % 360])
tmp = os.path.join(od, "order.tmp.json"); json.dump(order, open(tmp, "w"))
index(tmp, od, os.path.join(a.orders, "index.json")); os.remove(tmp)
print(f"{fn}: {doc['nx']} x {doc['ny']} cells at {dx:g} m, {os.path.getsize(fn) / 1e6:.2f} MB; lowest level median {doc['summary']['median']:.2f}")
