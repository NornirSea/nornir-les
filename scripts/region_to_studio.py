#!/usr/bin/env python3
"""Put a regional LES result (results/<region>/<DIR>/) into Windfield as a model, in the same file format as
Studio orders (studio/orders/<id>/NNN.json), so it opens under My models.

    region_to_studio.py RESULT_DIR ORDER_ID "Model name" [--ref ACCOUNT_ORDER_ID] [--step N]

The cut is the whole modelled area except a 2.5 km strip at the outflow edge, which the boundary disturbs.
--step 2 keeps every 2nd cell (200 m) for a smaller file. Adds or updates the model in studio/orders/index.json.
"""
import argparse, datetime, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from studio_publish import b64, model_ll, index   # same encoding and coordinates as the Studio models

ap = argparse.ArgumentParser()
ap.add_argument("result"); ap.add_argument("order_id"); ap.add_argument("name")
ap.add_argument("--ref", action="append", default=[]); ap.add_argument("--step", type=int, default=1)
ap.add_argument("--orders", default="studio/orders")
ap.add_argument("--trim-out", type=float, default=2500, help="metres dropped at the outflow edge")
a = ap.parse_args()
if not (a.order_id[0] in "od" and a.order_id[1:].isdigit() and len(a.order_id) <= 21):
    sys.exit("order id must look like d123456 (the app only opens ids like that)")

info = json.load(open(os.path.join(a.result, "case.json")))
m = np.load(os.path.join(a.result, "maps.npz"))
ratio, dirn, water = m["speed_ratio"], m["direction"], m["water"]
heights = [float(h) for h in m["heights"]]
dx = float(m["dx"]); fr = info["frame"]
nyf, nxf = ratio.shape[1:]
X = (np.arange(nxf) + 0.5) * dx; Y = (np.arange(nyf) + 0.5) * dx
# the whole modelled area, less a strip at the outflow edge (the last cells there are disturbed by the boundary)
i0, i1, j0, j1 = 0, nxf - max(0, int(round(a.trim_out / dx))), 0, nyf
s = a.step
i1 = i0 + (i1 - i0) // s * s; j1 = j0 + (j1 - j0) // s * s
X0, X1, Y0, Y1 = i0 * dx, i1 * dx, j0 * dx, j1 * dx

def cut(A):
    A = A[..., j0:j1, i0:i1]
    return A[..., ::s, ::s] if s > 1 else A

r = cut(ratio)[:, ::-1]; d = cut(dirn)[:, ::-1]; wt = cut(water.astype(float))[::-1]   # top row = left of the wind
rq = np.where(np.isfinite(r), np.clip(np.round(r * 100), 0, 250), 255)
dq = np.where(np.isfinite(d), np.round(d / 360 * 256) % 256, 0)
lon, lat = model_ll(info, [X0, X1, X1, X0], [Y1, Y1, Y0, Y0])
fin = r[0][np.isfinite(r[0])]
st = dict(info.get("stats_root") or {}); st.update(nx=int(info["root"]["nx"]), ny=int(info["root"]["ny"]))
doc = dict(v=1, order=a.order_id, direction=info["direction"], dx=dx * s, dz=info["dz"], heights=heights,
           u10=info["inflow_profile"]["u10"], nx=int(r.shape[2]), ny=int(r.shape[1]),
           corners=[[round(float(p), 6), round(float(q), 6)] for p, q in zip(lon, lat)],
           frame=dict(fr, X0=X0, Y1=Y1),
           ratio=[b64(x) for x in rq], dir=[b64(x) for x in dq], water=b64(np.clip(np.round(wt * 100), 0, 100)),
           warnings=[], stats=st, source=info.get("source", {}),
           summary=dict(median=float(np.median(fin)), p10=float(np.percentile(fin, 10)), p90=float(np.percentile(fin, 90))),
           made=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
odir = os.path.join(a.orders, a.order_id); os.makedirs(odir, exist_ok=True)
out = os.path.join(odir, f"{int(round(info['direction'])) % 360:03d}.json")
json.dump(doc, open(out, "w"), separators=(",", ":"))
print(f"{out}: {doc['nx']} x {doc['ny']} cells at {dx * s:g} m, {os.path.getsize(out) / 1e6:.1f} MB")

# the model's entry in the published list; directions = the ones present in the folder
dirs = sorted(int(f[:3]) for f in os.listdir(odir) if f[:3].isdigit() and f.endswith(".json") and ".meta" not in f)
order = dict(id=a.order_id, name=a.name, directions=dirs,
             bbox=[round(float(min(lon)), 5), round(float(min(lat)), 5), round(float(max(lon)), 5), round(float(max(lat)), 5)])
of = os.path.join(odir, "order.json"); json.dump(order, open(of, "w"), indent=1)
e = index(of, odir, os.path.join(a.orders, "index.json"))
if a.ref:     # show it under this account's My models (ids from the accounts database)
    idx = json.load(open(os.path.join(a.orders, "index.json")))
    for o in idx["orders"]:
        if o["id"] == a.order_id:
            o["refs"] = sorted(set(o.get("refs", [])) | set(a.ref))
    json.dump(idx, open(os.path.join(a.orders, "index.json"), "w"), indent=1)
