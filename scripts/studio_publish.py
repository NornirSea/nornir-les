#!/usr/bin/env python3
"""Windfield Studio: turn finished runs into files for the Studio web page.

usage:
  studio_publish.py export BUILD_DIR RESULT_DIR OUT.json [PALM_JOB_DIR]   one direction -> compact JSON for the viewer
                                                             (with the job dir, read PALM's output directly and repair wall faces)
  studio_publish.py index ORDER.json ORDER_DIR INDEX.json    add / update the order in the list of models
  studio_publish.py fake BUILD_DIR RESULT_DIR                made-up maps.npz for testing (no PALM)

The viewer JSON holds the part of the model where the terrain is real (the edges, where terrain is
smoothed away, are cut off): speed as a share of the inflow wind at 10 m (x100, one byte per cell; 255 = no data)
and direction the wind comes from (x256/360, one byte), at each saved height above the surface (six from Dec 2026, three before), plus water.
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


def from_job(job, info):
    """Speed ratio and direction straight from PALM's mask-1 output, with wall faces repaired.

    PALM stores u and v on staggered grids. Next to a step in the terrain the u (or v) point at the first
    levels above the ground sits against the step's wall and reads exactly 0, so the cell would show only
    the other component: a weak wind running sideways. A wall value is replaced by the mean of its non-wall
    neighbours along the same axis (u along x, v along y)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import post_case as pc
    pc.NEST = ""
    av = [f for f in pc.mask_files(job, av=True) if pc.mask_number(f) == 1]
    snap = [f for f in pc.mask_files(job, av=False) if pc.mask_number(f) == 1]
    nc = pc.open_nc((av or snap)[0])
    un, vn = ("u_av", "v_av") if av else ("u", "v")
    U, V = pc.arr(nc.variables[un]), pc.arr(nc.variables[vn])
    nc.close()
    while U.ndim < 4:
        U, V = U[None], V[None]
    for A in (U, V):
        A[np.abs(A) >= 9000] = np.nan                         # PALM fill values
    wallU, wallV = np.all(U == 0, axis=0), np.all(V == 0, axis=0)
    U, V = np.nanmean(U, axis=0), np.nanmean(V, axis=0)
    print(f"  wall faces at the first level: u {wallU[0].mean() * 100:.1f}%, v {wallV[0].mean() * 100:.1f}% of cells")

    def fill(A, wall, axis):
        A = np.where(wall, np.nan, A)
        lo, hi = np.roll(A, 1, axis=axis), np.roll(A, -1, axis=axis)
        with np.errstate(invalid="ignore"):
            nb = np.nanmean(np.stack([lo, hi]), axis=0)
        return np.where(wall, nb, A)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        U, V = fill(U, wallU, 2), fill(V, wallV, 1)
    spd, dirn, _, _ = pc.geo(U, V, info["frame"])
    return spd / info["inflow_profile"]["u10"], dirn


def export(build, result, out, job=None):
    info = json.load(open(os.path.join(build, "case.json")))
    if job:
        ratio, dirn = from_job(job, info)
    else:
        m = np.load(os.path.join(result, "maps.npz"))
        ratio, dirn = m["speed_ratio"], m["direction"]           # (k, ny, nx), row 0 = Y small (right of the wind)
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
    # for the customer's PDF report (not loaded by the app): ground height on the same cells, and what the run cost
    zt_file = os.path.join(build, "zt.npy")
    if os.path.exists(zt_file):
        zt = np.load(zt_file)[j0:j1, i0:i1][::-1]
        np.savez_compressed(out[:-5] + ".terrain.npz", zt=np.clip(np.round(np.nan_to_num(zt)), 0, 65000).astype(np.uint16))
    meta = dict(order=info["order"], direction=info["direction"], cores=os.cpu_count(),
                hours_estimate=info.get("hours_estimate"), cells=[int(info["stats"].get("nx", 0)), int(info["stats"].get("ny", 0))])
    try:
        meta["palm_seconds"] = int(open(os.path.join(build, "palm_end")).read()) - int(open(os.path.join(build, "palm_start")).read())
    except (OSError, ValueError):
        pass
    try:
        import re as _re
        p3d = open(next(os.path.join(build, f) for f in os.listdir(build) if f.endswith("_p3d"))).read()
        meta["levels"] = int(_re.search(r"\bnz\s*=\s*(\d+)", p3d).group(1))
        m_ = _re.search(r"\bend_time\s*=\s*([\d.]+)", p3d); meta["model_seconds"] = float(m_.group(1)) if m_ else None
    except (StopIteration, OSError, AttributeError):
        pass
    json.dump(meta, open(out[:-5] + ".meta.json", "w"))
    dev = np.abs((d[0] - info["direction"] + 180) % 360 - 180)
    print(f"{out}: {doc['nx']} x {doc['ny']} cells at {dx:g} m, {os.path.getsize(out) / 1e6:.2f} MB; "
          f"lowest level: speed {doc['summary']}, {np.nanmean(dev > 60) * 100:.0f}% of cells turned more than 60 deg")


def index(order_file, order_dir, index_file):
    order = json.load(open(order_file))
    try:
        idx = json.load(open(index_file))
    except (OSError, ValueError):
        idx = dict(v=1, orders=[])
    runs = []
    for f in sorted(os.listdir(order_dir)):
        if f.endswith(".json") and f[:3].isdigit() and ".meta" not in f:
            d = json.load(open(os.path.join(order_dir, f)))
            runs.append(dict(direction=d["direction"], file=f"{order['id']}/{f}", dx=d["dx"],
                             heights=d["heights"], warnings=len(d["warnings"])))
    old = next((o for o in idx["orders"] if o["id"] == order["id"]), None)
    entry = dict(id=order["id"], name=order["name"], bbox=order["bbox"], directions=order["directions"],
                 runs=runs, issue=order.get("issue"),
                 done=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    # the account order(s) behind the model (ids from the Nornir accounts database), so it shows under the
    # orderer's My models; extra directions bought later add their order id
    if os.path.exists(os.path.join(order_dir, "report.pdf")):
        entry["report"] = f"{order['id']}/report.pdf"
    refs = set(old.get("refs", []) if old else []) | ({order["ref"]} if order.get("ref") else set())
    if refs:
        entry["refs"] = sorted(refs)
    if old:      # directions added to a model already made: keep its name, place in the list and the others
        entry.update(name=old["name"], issue=old.get("issue"), directions=sorted(set(old["directions"]) | set(order["directions"])))
        idx["orders"] = [entry if o["id"] == order["id"] else o for o in idx["orders"]]
    else:
        idx["orders"] = idx["orders"] + [entry]
    json.dump(idx, open(index_file, "w"), indent=1)
    print(f"{index_file}: {len(idx['orders'])} orders; {order['id']} has {len(runs)} of {len(entry['directions'])} directions")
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
        export(*sys.argv[2:6])
    elif cmd == "index":
        index(*sys.argv[2:5])
    elif cmd == "fake":
        fake(*sys.argv[2:4])
    else:
        sys.exit(__doc__)
