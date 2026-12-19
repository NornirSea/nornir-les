"""Worldwide wind tiles for Nornir Sea from other forecast models, in the same layout as the ECMWF ones (world_wind.py),
so the map's wind shading and flow lines follow the forecast model picked in the app.

usage: python world_wind_model.py MODEL OUT_DIR [--run YYYYMMDDHH] [--last-step 144] [--fake]

  gfs  NOAA GFS 0.25 degree (AWS open data, public domain), runs every 6 h: 10 m wind (UGRD, VGRD) and surface gust (GUST),
       fetched by byte range from the .idx files
  gem  Environment Canada GDPS (GEM global) 0.15 degree (MSC Datamart, open data), runs 00 and 12 UTC: 10 m wind
       (WindU, WindV) and gust (WindGust)

Tiles (see world_wind.py for the byte layout: speed, direction it blows from, gust; rows as differences):
  OUT_DIR/latest.json
  OUT_DIR/<run>/L1/<day>/<tx>_<ty>.bin     the world at 0.5 degree, 30 degree tiles (61 x 61)
  OUT_DIR/<run>/L2/<day>/<tx>_<ty>.bin     the model's own grid (0.25 / 0.15 degree), 10 / 6 degree tiles (41 x 41),
                                           around Australia/NZ and the Northwest Passage
"""
import os, json, gzip, time, argparse, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from world_wind import get, decode, to_grid, q, qd, pack, REGIONS, CHUNK

MODELS = {
    "gfs": dict(res=0.25, tile=10, every=6, name="GFS (NOAA)", src="NOAA GFS 0.25 degree",
                credit="Wind: NOAA Global Forecast System (GFS), NOAA open data"),
    "gem": dict(res=0.15, tile=6, every=12, name="GEM (Canada)", src="Environment and Climate Change Canada GDPS (GEM global) 0.15 degree",
                credit="Wind: Environment and Climate Change Canada, GDPS (GEM global), MSC open data (Open Government Licence - Canada)"),
}
L1 = dict(res=0.5, tile=30, n=61)
GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
GEM = "https://dd.weather.gc.ca"


def gfs_stem(run, step):
    d, h = run[:8], run[8:]
    return f"{GFS}/gfs.{d}/{h}/atmos/gfs.t{h}z.pgrb2.0p25.f{step:03d}"


def gem_url(run, step, var):
    d, h = run[:8], run[8:]
    return f"{GEM}/{d}/WXO-DD/model_gdps/15km/{h}/{step:03d}/{d}T{h}Z_MSC_GDPS_{var}_AGL-10m_LatLon0.15_PT{step:03d}H.grib2"


def find_run(model, last_step):
    now = dt.datetime.now(dt.timezone.utc); ev = MODELS[model]["every"]
    for h in range(0, 72, ev):
        t = now - dt.timedelta(hours=h); run = t.strftime("%Y%m%d") + f"{t.hour // ev * ev:02d}"
        try:
            get(gfs_stem(run, last_step) + ".idx" if model == "gfs" else gem_url(run, last_step, "WindGust"), (0, 99))
            return run
        except Exception:
            continue
    raise SystemExit(f"no complete {model} run found in the last 3 days")


def fetch_step(model, run, step):
    """-> {'u', 'v', 'g'}: GRIB messages (g may be missing)."""
    if model == "gfs":
        lines = get(gfs_stem(run, step) + ".idx").decode().splitlines()
        offs = [int(l.split(":")[1]) for l in lines]
        want = {"u": ":UGRD:10 m above ground:", "v": ":VGRD:10 m above ground:", "g": ":GUST:surface:"}
        out = {}
        for k, pat in want.items():
            for i, l in enumerate(lines):
                if pat in l:
                    end = offs[i + 1] - 1 if i + 1 < len(offs) else None
                    out[k] = get(gfs_stem(run, step), (offs[i], end)) if end else None
                    break
        return {k: v for k, v in out.items() if v}
    out = {}
    for k, var in (("u", "WindU"), ("v", "WindV"), ("g", "WindGust")):
        try:
            out[k] = get(gem_url(run, step, var))
        except Exception:
            if k != "g":
                raise
    return out


def sample(field, res, lat, lon, smooth=1):
    """Bilinear values of a (-180..180 + wrap column, 90..-90) grid at the given points; smooth > 1 first averages over
    smooth x smooth points (for the coarser world level)."""
    from scipy.ndimage import map_coordinates, uniform_filter
    f = field
    if smooth > 1:
        f = uniform_filter(np.nan_to_num(f), size=smooth, mode="nearest")
    r = (90 - lat) / res; c = (lon + 180) / res
    return map_coordinates(f, [r, c], order=1, mode="nearest")


def tiles_for(level):
    T = level["tile"]
    for ty, north in enumerate(range(90, -90, -T)):
        for tx, west in enumerate(range(-180, 180, T)):
            if level["name"] == "L2" and not any(west < r[2] and west + T > r[0] and north - T < r[3] and north > r[1] for r in REGIONS.values()):
                continue
            yield tx, ty, west, north


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=sorted(MODELS)); ap.add_argument("out"); ap.add_argument("--run")
    ap.add_argument("--last-step", type=int, default=144); ap.add_argument("--fake", action="store_true")
    a = ap.parse_args(); M = MODELS[a.model]; res = M["res"]
    L2 = dict(res=res, tile=M["tile"], n=round(M["tile"] / res) + 1)
    steps = list(range(0, a.last_step + 1, 3))
    run = a.run or ("2026121812" if a.fake else find_run(a.model, a.last_step))
    print(f"{a.model}: run {run}, {len(steps)} forecast hours to +{steps[-1]}h", flush=True)
    NJ, NI = round(180 / res) + 1, round(360 / res) + 1
    if a.fake:
        la = np.linspace(90, -90, NJ)[:, None]; lo = np.linspace(-180, 180, NI)[None, :]
        get_fields = lambda s: {"u": 10 * np.cos(np.radians(la)) * np.sin(np.radians(lo + s)) + 0 * lo, "v": 5 * np.sin(np.radians(2 * la)) + 0 * lo,
                                "g": 14 + 0 * la * lo}
    else:
        pool = ThreadPoolExecutor(6)
        futs = {s: pool.submit(fetch_step, a.model, run, s) for s in steps}
        def get_fields(s):
            out = {}
            for k, m in futs.pop(s).result().items():
                v, la0, lo0, dlo = decode(m)
                assert abs(la0 - 90) < 1e-6 and abs(dlo - res) < 1e-6, (k, la0, dlo)
                out[k] = to_grid(v, lo0, dlo)
                assert out[k].shape == (NJ, NI), (k, out[k].shape)
            return out
    levels = {"L1": dict(L1, name="L1"), "L2": dict(L2, name="L2")}
    plan = {}
    for lv, L in levels.items():
        tl = list(tiles_for(L)); n, r = L["n"], L["res"]
        lat = np.concatenate([np.repeat(north - np.arange(n) * r, n) for _, _, west, north in tl])
        lon = np.concatenate([np.tile(west + np.arange(n) * r, n) for _, _, west, north in tl])
        plan[lv] = (tl, n, lat, lon, max(1, round(r / res)))
    os.makedirs(a.out, exist_ok=True); rd = os.path.join(a.out, run)
    buf = {}; sizes = {"L1": 0, "L2": 0}; files = 0; t0 = time.time()

    def flush(day):
        nonlocal files
        for (lv, tx, ty), parts in buf.items():
            d = os.path.join(rd, lv, str(day)); os.makedirs(d, exist_ok=True)
            z = gzip.compress(b"".join(parts), 9)
            open(os.path.join(d, f"{tx}_{ty}.bin"), "wb").write(z); sizes[lv] += len(z); files += 1
        buf.clear()

    for i, s in enumerate(steps):
        f = get_fields(s)
        u, v = f["u"], f["v"]; spd0 = np.hypot(u, v)
        g = f.get("g")
        if g is None or s == 0:
            g = spd0
        for lv, (tl, n, lat, lon, sm) in plan.items():
            us, vs, gs = (sample(x, res, lat, lon, sm) for x in (u, v, g))
            sp = np.hypot(us, vs); fr = (np.degrees(np.arctan2(-us, -vs)) + 360) % 360; gs = np.maximum(gs, sp)
            sq, dq, gq = q(sp, 0.25), qd(fr), q(gs, 0.25)
            for t, (tx, ty, _, _) in enumerate(tl):
                sl = slice(t * n * n, (t + 1) * n * n)
                buf.setdefault((lv, tx, ty), []).append(pack([sq[sl].reshape(n, n), dq[sl].reshape(n, n), gq[sl].reshape(n, n)]))
        if (i + 1) % CHUNK == 0 or i == len(steps) - 1:
            flush(i // CHUNK)
        print(f"  +{s:3d}h done ({time.time() - t0:.0f} s), max wind {float(spd0.max()):.0f} m/s", flush=True)

    base = dt.datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=dt.timezone.utc)
    meta = dict(run=run, base_ms=int(base.timestamp() * 1000), steps=steps, chunk=CHUNK, model=a.model, name=M["name"],
                made=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                fields=dict(order=["speed", "from", "gust"], speed_step=0.25, dir_step=360 / 256, gust_step=0.25, unit="m/s"),
                levels=dict(L1=dict(L1, tiles="all", nx=360 // L1["tile"], ny=180 // L1["tile"]),
                            L2=dict(L2, tiles=[f"{tx}_{ty}" for tx, ty, _, _ in plan["L2"][0]], regions=REGIONS)),
                source=M["src"], credit=M["credit"])
    json.dump(meta, open(os.path.join(a.out, "latest.json"), "w"), separators=(",", ":"))
    print(f"{files} files; world (0.5 deg) {sizes['L1'] / 1e6:.1f} MB, detail ({res} deg) {sizes['L2'] / 1e6:.1f} MB; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
