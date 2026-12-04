#!/usr/bin/env python3
"""Windfield Studio: turn finished runs into files for the Studio web page.

usage:
  studio_publish.py export BUILD_DIR RESULT_DIR OUT.json     one direction -> compact JSON for the viewer
  studio_publish.py index ORDER.json ORDER_DIR INDEX.json    add / update the order in the list of models
  studio_publish.py fake BUILD_DIR RESULT_DIR                made-up maps.npz for testing (no PALM)

The viewer JSON holds the part of the model where the terrain is real (the edges, where terrain is
smoothed away, are cut off): speed as a share of the inflow wind at 10 m (x100, one byte per cell; 255 = no data)
and direction the wind comes from (x256/360, one byte), at three heights above the surface, plus water.
Rows run from the left side of the wind (top) to the right side; columns from upwind to downwind.
"""
import base64, datetime, json, math, os, sys
import numpy as np

R = 6371000.0


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a, dtype=np.uint8).tobytes()).decode()


def model_ll(info, X, Y):
    fr = info["frame"]
    dX, dY = np.asarray(X, float) - fr["Xc"], np.asarray(Y, float) - fr["Yc"]
    e = dX * fr["xh"][0] + dY * fr["yh"][0]
    n = dX * fr["xh"][1] + dY * fr["yh"][1]
    lat = fr["lat0"] + np.degrees(n / R)
    lon = fr["lon0"] + np.degrees(e / (R * math.cos(math.radians(fr["lat0"]))))
    return lon, lat


def export(build, result, out):
    info = json.load(open(os.path.join(build, "case.json")))
    m = np.load(os.path.join(result, "maps.npz"))
    ratio, dirn = m["speed_ratio"], m["direction"]               # (k, ny, nx), row 0 = Y small (right of the wind)
    water = np.load(os.path.join(build, "water.npy"))
    dx, z = info["dx"], info["zone"]
    nyf, nxf = ratio.shape[1:]
    X = (np.arange(nxf) + 0.5) * dx
    Y = (np.arange(nyf) + 0.5) * dx
    ci = np.where((X >= z["X0"]) & (X <= z["X1"]))[0]
    rj = np.where((Y >= z["Y0"]) & (Y <= z["Y1"]))[0]
    i0, i1, j0, j1 = ci[0], ci[-1] + 1, rj[0], rj[-1] + 1
    X0, X1, Y0, Y1 = i0 * dx, i1 * dx, j0 * dx, j1 * dx           # cell edges of the cut
    r = ratio[:, j0:j1, i0:i1][:, ::-1]                            # top row = left of the wind
    d = dirn[:, j0:j1, i0:i1][:, ::-1]
    wt = water[j0:j1, i0:i1][::-1]
    rq = np.where(np.isfinite(r), np.clip(np.round(r * 100), 0, 250), 255)
    dq = np.where(np.isfinite(d), np.round(d / 360 * 256) % 256, 0)
    lon, lat = model_ll(info, [X0, X1, X1, X0], [Y1, Y1, Y0, Y0])   # top-left, top-right, bottom-right, bottom-left
    dz = info["dz"]
    fin = r[0][np.isfinite(r[0])]
    doc = dict(v=1, order=info["order"], direction=info["direction"], dx=dx, dz=dz,
               heights=[round((k + 0.5) * dz, 1) for k in range(r.shape[0])],
               u10=info["inflow_profile"]["u10"], nx=int(i1 - i0), ny=int(j1 - j0),
               corners=[[round(float(a), 6), round(float(b), 6)] for a, b in zip(lon, lat)],
               frame=dict(info["frame"], X0=X0, Y1=Y1),
               ratio=[b64(a) for a in rq], dir=[b64(a) for a in dq],
               water=b64(np.clip(np.round(wt * 100), 0, 100)),
               warnings=info.get("warnings", []), stats=info["stats"], source=info["source"],
               summary=dict(median=float(np.median(fin)) if fin.size else None,
                            p10=float(np.percentile(fin, 10)) if fin.size else None,
                            p90=float(np.percentile(fin, 90)) if fin.size else None),
               made=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(doc, open(out, "w"), separators=(",", ":"))
    print(f"{out}: {doc['nx']} x {doc['ny']} cells at {dx:g} m, {os.path.getsize(out) / 1e6:.2f} MB; "
          f"10 m speed {doc['summary']}")


def index(order_file, order_dir, index_file):
    order = json.load(open(order_file))
    try:
        idx = json.load(open(index_file))
    except (OSError, ValueError):
        idx = dict(v=1, orders=[])
    runs = []
    for f in sorted(os.listdir(order_dir)):
        if f.endswith(".json") and f[:3].isdigit():
            d = json.load(open(os.path.join(order_dir, f)))
            runs.append(dict(direction=d["direction"], file=f"{order['id']}/{f}", dx=d["dx"],
                             heights=d["heights"], warnings=len(d["warnings"])))
    entry = dict(id=order["id"], name=order["name"], bbox=order["bbox"], directions=order["directions"],
                 runs=runs, issue=order.get("issue"),
                 done=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    idx["orders"] = [o for o in idx["orders"] if o["id"] != order["id"]] + [entry]
    json.dump(idx, open(index_file, "w"), indent=1)
    print(f"{index_file}: {len(idx['orders'])} orders; {order['id']} has {len(runs)} of {len(order['directions'])} directions")
    return entry


def fake(build, result):
    """A plausible-looking maps.npz: slower in the lee of high ground and over land, faster over water."""
    info = json.load(open(os.path.join(build, "case.json")))
    zt = np.load(os.path.join(build, "zt.npy"))
    water = np.load(os.path.join(build, "water.npy"))
    from scipy.ndimage import uniform_filter, shift
    lee = shift(uniform_filter(zt, 15), (0, 8), order=1)
    base = 0.75 + 0.35 * water - 0.25 * np.tanh(lee / 300) + 0.15 * np.tanh(zt / 400)
    rng = np.random.default_rng(1)
    base = uniform_filter(base + 0.05 * rng.standard_normal(base.shape), 3)
    ratio = np.stack([base, base * 1.12, base * 1.2]).astype(np.float32)
    fr = info["frame"]
    turn = 12 * np.tanh(np.gradient(uniform_filter(zt, 9), axis=0) / 20)
    dirn = np.stack([(info["direction"] + turn * f) % 360 for f in (1, 0.8, 0.6)]).astype(np.float32)
    os.makedirs(result, exist_ok=True)
    np.savez_compressed(os.path.join(result, "maps.npz"), speed_ratio=ratio, direction=dirn, water=water,
                        dx=info["dx"], frame=json.dumps(fr))
    print("fake maps written", ratio.shape)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "export":
        export(*sys.argv[2:5])
    elif cmd == "index":
        index(*sys.argv[2:5])
    elif cmd == "fake":
        fake(*sys.argv[2:4])
    else:
        sys.exit(__doc__)
