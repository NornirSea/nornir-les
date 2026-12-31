"""Worldwide wave forecast tiles for Nornir Sea, from ECMWF open data (IFS wave model, 0.25 degree, CC BY 4.0).

usage: python world_waves.py OUT_DIR [--run YYYYMMDDHH] [--last-step 144] [--fake]

Downloads only the significant wave height (swh), mean wave direction (mwd) and mean wave period (mwp) of the newest
00 or 12 UTC run (the ones that go out to 6 days), using the byte ranges in ECMWF's .index files, and writes tiles in
the same layout as the wind tiles (world_wind.py):

  OUT_DIR/latest.json                         what is there: run, forecast hours, levels, tiles, credit
  OUT_DIR/<run>/L1/<day>/<tx>_<ty>.bin        whole world at 0.5 degree, 30 x 30 degree tiles (61 x 61 points)
  OUT_DIR/<run>/L2/<day>/<tx>_<ty>.bin        0.25 degree detail, 10 x 10 degree tiles (41 x 41 points), chosen regions

Each .bin file is gzip of: for every forecast hour of that day (up to 8, 3-hourly), three byte fields
(wave height in 0.1 m steps with 255 = no data (land, ice), direction the waves come from in 360/256 degree steps,
mean period in 0.25 s steps), rows north to south, each row stored as differences from the point to its west (mod 256).
"""
import os, json, gzip, time, argparse, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from world_wind import get, to_grid, q, qd, pack, REGIONS, CHUNK

BASE = "https://data.ecmwf.int/forecasts"
PARAMS = ("swh", "mwd", "mwp")
RES = 0.25
L1 = dict(res=0.5, tile=30, n=61)
L2 = dict(res=0.25, tile=10, n=41)
NONE = 255
SET = "b"           # tile-set version: a new letter puts remade tiles at a new address, so devices don't keep an old copy (b: sea-mask fill, 20 Dec 2026)
FILL = 3            # model cells (0.25 deg, about 20-28 km) the sea values are carried in towards the coast (20 Dec 2026)


def run_dir(run):
    return f"{BASE}/{run[:8]}/{run[8:10]}z/ifs/0p25/wave"


def find_run(last_step):
    now = dt.datetime.now(dt.timezone.utc)
    for h in range(0, 96, 12):
        t = now - dt.timedelta(hours=h)
        run = t.strftime("%Y%m%d") + f"{t.hour // 12 * 12:02d}"
        try:
            get(f"{run_dir(run)}/{run}0000-{last_step}h-wave-fc.index")
            return run
        except Exception:
            continue
    raise SystemExit("no complete wave run found in the last 4 days")


def fetch_step(run, step):
    stem = f"{run_dir(run)}/{run}0000-{step}h-wave-fc"
    idx = [json.loads(l) for l in get(stem + ".index").decode().splitlines() if l.strip()]
    out = {}
    for e in idx:
        if e.get("param") in PARAMS:
            o, n = int(e["_offset"]), int(e["_length"])
            out[e["param"]] = get(stem + ".grib2", (o, o + n - 1))
    missing = set(PARAMS) - set(out)
    if missing:
        raise RuntimeError(f"+{step}h: no {sorted(missing)} in the index")
    return out


def ice_dir(run):
    return f"{BASE}/{run[:8]}/{run[8:10]}z/ifs/0p25/oper"


def fetch_ice(run, step):
    """(1 Jan 2027) ECMWF's sea ice thickness (sithick) from the same run's atmosphere data: where the model has ice, its
    wave model has no real waves. GRIB message, or None if this step doesn't have it (then the nearest earlier step's ice is used)."""
    for name in (f"{run}0000-{step}h-oper-fc", f"{run}0000-{step}h-oper-fc-sfc"):
        stem = f"{ice_dir(run)}/{name}"
        try:
            idx = [json.loads(l) for l in get(stem + ".index").decode().splitlines() if l.strip()]
        except Exception:
            continue
        for e in idx:
            if e.get("param") == "sithick":
                o, n = int(e["_offset"]), int(e["_length"])
                return get(stem + ".grib2", (o, o + n - 1))
    return None


def decode(msg):
    """GRIB2 message -> (values with NaN for no data [lat north->south], first lon, step degrees)."""
    import eccodes
    h = eccodes.codes_new_from_message(msg)
    try:
        ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
        la0 = eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees")
        lo0 = eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")
        dlo = eccodes.codes_get(h, "iDirectionIncrementInDegrees")
        miss = eccodes.codes_get(h, "missingValue")
        v = eccodes.codes_get_values(h).reshape(nj, ni).astype(np.float64)
        bm = eccodes.codes_get(h, "bitmapPresent")
    finally:
        eccodes.codes_release(h)
    if bm:
        v[v == miss] = np.nan
    if la0 < 0:
        v = v[::-1]; la0 = -la0
    assert abs(la0 - 90) < 1e-6 and abs(dlo - RES) < 1e-6, (la0, dlo)
    return v, lo0, dlo


def fields(h, d, p, ice=None):
    """-> uint8 height (255 = none), direction (in a none cell: 1 = sea ice by ECMWF, 0 = land or no data), period."""
    none = ~np.isfinite(h)
    hq = q(np.nan_to_num(h, nan=0), 0.1, NONE - 1); hq[none] = NONE
    dq = qd(np.nan_to_num(d, nan=0)); dq[none] = 0
    if ice is not None: dq[none & ice] = 1
    pq = q(np.nan_to_num(p, nan=0), 0.25); pq[none] = 0
    return [hq, dq, pq]


def tiles_for(level):
    T = level["tile"]
    for ty, north in enumerate(range(90, -90, -T)):
        for tx, west in enumerate(range(-180, 180, T)):
            if level is L2 and not any(west < r[2] and west + T > r[0] and north - T < r[3] and north > r[1] for r in REGIONS.values()):
                continue
            yield tx, ty, west, north


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--run"); ap.add_argument("--last-step", type=int, default=144)
    ap.add_argument("--fake", action="store_true", help="made-up fields, no download (for testing the tiling)")
    a = ap.parse_args()
    steps = list(range(0, a.last_step + 1, 3))
    run = a.run or ("2026121812" if a.fake else find_run(a.last_step))
    print(f"waves: run {run}, {len(steps)} forecast hours to +{steps[-1]}h", flush=True)
    NJ, NI = 721, 1441
    if a.fake:
        la = np.linspace(90, -90, NJ)[:, None]; lo = np.linspace(-180, 180, NI)[None, :]
        land = (np.abs(la + 25) < 12) & (lo > 115) & (lo < 152)             # a made-up Australia
        def get_fields(s):
            h = 1.5 + 1.2 * np.sin(np.radians(lo * 3 + s)) * np.cos(np.radians(la)) + 0 * la
            h[land] = np.nan
            ice = np.broadcast_to(la < -65, h.shape)
            h[ice] = 0.06                                                          # made-up sea ice: tiny, very long waves
            return {"swh": h, "ice": np.where(ice, 1.0, 0.0) if s < 6 else None, "mwd": 200 + 40 * np.sin(np.radians(lo * 4 + la * 3)) + 0 * h, "mwp": np.where(la < -65, 22.0, 9.0) + 0 * h}
    else:
        pool = ThreadPoolExecutor(8)
        futs = {s: pool.submit(fetch_step, run, s) for s in steps}
        ifut = {s: pool.submit(fetch_ice, run, s) for s in steps}
        def get_fields(s):
            out = {}
            for k, m in futs.pop(s).result().items():
                v, lo0, dlo = decode(m)
                out[k] = to_grid(v, lo0, dlo)
            m = ifut.pop(s).result()
            out["ice"] = to_grid(*decode(m)) if m is not None else None
            return out
    os.makedirs(a.out, exist_ok=True)
    rd = os.path.join(a.out, run + SET)
    L1_tiles = list(tiles_for(L1)); L2_tiles = list(tiles_for(L2))
    buf = {}; sizes = {"L1": 0, "L2": 0}; files = 0; t0 = time.time()

    def flush(day):
        nonlocal files
        for (lv, tx, ty), parts in buf.items():
            d = os.path.join(rd, lv, str(day)); os.makedirs(d, exist_ok=True)
            z = gzip.compress(b"".join(parts), 9)
            open(os.path.join(d, f"{tx}_{ty}.bin"), "wb").write(z); sizes[lv] += len(z); files += 1
        buf.clear()

    from sea_mask import sea_cells
    SEA = sea_cells()
    if SEA is not None and SEA.shape != (NJ, NI): SEA = None
    last_ice = None
    for i, s in enumerate(steps):
        f = get_fields(s)
        h, dg, p = f["swh"], f["mwd"], f["mwp"]
        if f.get("ice") is not None: last_ice = f["ice"]
        elif i == 0 or last_ice is None: print(f"  +{s}h: no ECMWF sea ice field" + (", using the last one" if last_ice is not None else ", waves not masked for ice"), flush=True)
        assert h.shape == (NJ, NI), h.shape
        # (20 Dec 2026) the wave model's cells are about 20-28 km, so it has no values within about a cell of the coast:
        # inner Storm Bay, the Derwent, the Channel and the like were blank. The nearest sea value (height, direction and
        # period, unchanged - the user chose not to reduce them towards sheltered water) is carried up to FILL cells in;
        # the app cuts the result to the map's own water. Worked out each step (sea ice can move the edge)
        from scipy.ndimage import distance_transform_edt, binary_dilation
        # (1 Jan 2027) under sea ice the wave model keeps a tiny leftover value (Ross Sea on 1 Jan: 0.06 m, 22 s), which the
        # app showed as a calm sea. Where ECMWF's own sea ice (same run, sithick > 0) says there is ice, there are no waves:
        # no data, and the open sea's values aren't carried in over the ice either. No ice field: nothing is masked (no guessing)
        if last_ice is not None and last_ice.shape == h.shape:
            with np.errstate(invalid="ignore"): ice = np.nan_to_num(last_ice, nan=0) > 0
        else:
            ice = np.zeros(h.shape, bool)
        h = h.copy(); h[ice] = np.nan
        land = ~np.isfinite(h)
        dist, (iy, ix) = distance_transform_edt(land, return_indices=True)
        m = land & (dist <= FILL) & ~binary_dilation(ice, iterations=FILL + 1)
        if SEA is not None: m &= SEA                     # only into cells that touch the real sea, not lakes (sea_mask.py)
        fy, fx = iy[m], ix[m]; del dist, iy, ix
        dg = dg.copy(); p = p.copy(); h[m] = h[fy, fx]; dg[m] = dg[fy, fx]; p[m] = p[fy, fx]
        if i == 0: print(f"  filling {int(m.sum())} coastal cells from the nearest sea (up to {FILL} cells); {int(ice.sum())} sea-ice cells (ECMWF sithick) left blank", flush=True)
        full = fields(h, dg, p, ice)
        half = [x[::2, ::2] for x in full]          # 0.5 degree: every second point (waves are smooth at this scale)
        for lv, tl, grid in (("L1", L1_tiles, half), ("L2", L2_tiles, full)):
            L = L1 if lv == "L1" else L2; n, res = L["n"], L["res"]
            for tx, ty, west, north in tl:
                r0 = round((90 - north) / res); c0 = round((west + 180) / res)
                sl = (slice(r0, r0 + n), slice(c0, c0 + n))
                part = [g[sl] for g in grid]
                assert part[0].shape == (n, n), (lv, tx, ty, part[0].shape)
                buf.setdefault((lv, tx, ty), []).append(pack(part))
        if (i + 1) % CHUNK == 0 or i == len(steps) - 1:
            flush(i // CHUNK)
        print(f"  +{s:3d}h done ({time.time() - t0:.0f} s)", flush=True)

    base = dt.datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=dt.timezone.utc)
    meta = dict(run=run, dir=run + SET, base_ms=int(base.timestamp() * 1000), steps=steps, chunk=CHUNK,
                made=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                fields=dict(order=["height", "from", "period"], height_step=0.1, none=NONE, dir_step=360 / 256, period_step=0.25,
                            unit="m, degrees, s"),
                levels=dict(L1=dict(L1, tiles="all", nx=360 // L1["tile"], ny=180 // L1["tile"]),
                            L2=dict(L2, tiles=[f"{tx}_{ty}" for tx, ty, _, _ in L2_tiles], regions=REGIONS)),
                source="ECMWF IFS wave model (WAM), 0.25 degree open data: significant wave height, mean direction, mean period",
                credit="Waves adapted from ECMWF IFS open data by ECMWF, licensed under CC BY 4.0, https://data.ecmwf.int/forecasts/")
    json.dump(meta, open(os.path.join(a.out, "latest.json"), "w"), separators=(",", ":"))
    print(f"{files} files; world (0.5 deg) {sizes['L1'] / 1e6:.1f} MB, detail (0.25 deg) {sizes['L2'] / 1e6:.1f} MB; "
          f"{len(L1_tiles)} world tiles, {len(L2_tiles)} detail tiles; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
