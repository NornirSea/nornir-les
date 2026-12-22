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
X0, X1 = ch["x0"] + i0 * dx, ch["x0"] + i1 * dx                       # cell edges in the outer grid's frame
Y0, Y1 = ch["y0"] + j0 * dx, ch["y0"] + j1 * dx
r = ratio[:, j0:j1, i0:i1][:, ::-1]                                    # top row = left of the wind
d = dirn[:, j0:j1, i0:i1][:, ::-1]
wt = water[j0:j1, i0:i1][::-1]
rq = np.where(np.isfinite(r), np.clip(np.round(r * 100), 0, 250), 255)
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
           made=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
od = os.path.join(a.orders, a.order_id); os.makedirs(od, exist_ok=True)
fn = os.path.join(od, f"{int(round(direction)) % 360:03d}.json")
json.dump(doc, open(fn, "w"), separators=(",", ":"))
bbox = [round(float(min(lon)), 5), round(float(min(lat)), 5), round(float(max(lon)), 5), round(float(max(lat)), 5)]
order = dict(id=a.order_id, name=a.name, bbox=bbox, directions=[int(round(direction)) % 360])
tmp = os.path.join(od, "order.tmp.json"); json.dump(order, open(tmp, "w"))
index(tmp, od, os.path.join(a.orders, "index.json")); os.remove(tmp)
print(f"{fn}: {doc['nx']} x {doc['ny']} cells at {dx:g} m, {os.path.getsize(fn) / 1e6:.2f} MB; lowest level median {doc['summary']['median']:.2f}")
