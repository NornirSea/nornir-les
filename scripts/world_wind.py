"""Worldwide wind forecast tiles for Nornir Sea, from ECMWF open data (IFS, 0.1 degree, CC BY 4.0).

usage: python world_wind.py OUT_DIR [--run YYYYMMDDHH] [--last-step 144] [--fake]

Downloads only the 10 m wind (10u, 10v) and 10 m gust (10fg) fields of the newest complete 0.1 degree run, using the
byte ranges in ECMWF's .index files (about 10 MB per forecast hour instead of 92 MB), and writes:

  OUT_DIR/latest.json                         what is there: run, forecast hours, levels, tiles, credit
  OUT_DIR/<run>/L1/<day>/<tx>_<ty>.bin        whole world at 0.5 degree, 30 x 30 degree tiles (61 x 61 points)
  OUT_DIR/<run>/L2/<day>/<tx>_<ty>.bin        0.1 degree detail, 5 x 5 degree tiles (51 x 51 points), chosen regions

Each .bin file is gzip of: for every forecast hour of that day (up to 8, 3-hourly), three byte fields
(speed, direction it blows from, gust), rows north to south, each row stored as differences from the point to its
west (mod 256). Speed and gust in 0.25 m/s steps (0-63.75 m/s), direction in 360/256 degree steps.
"""
import sys, os, json, gzip, math, time, argparse, datetime as dt, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np

BASE = "https://data.ecmwf.int/forecasts"
PARAMS = ("10u", "10v", "10fg")
CHUNK = 8                                    # forecast hours per file (3-hourly: one day)
L1 = dict(res=0.5, tile=30, n=61)
L2 = dict(res=0.1, tile=5, n=51)
# 0.1 degree detail regions [west, south, east, north], degrees (tiles that touch them are made)
REGIONS = {"Australia & New Zealand": [105, -50, 180, -5], "Northwest Passage": [-140, 62, -55, 82]}


def get(url, rng=None, tries=5):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={rng[0]}-{rng[1]}"} if rng else {})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(3 * (k + 1))


def run_dir(run):
    return f"{BASE}/{run[:8]}/{run[8:10]}z/ifs/0p1/oper"


def find_run(last_step):
    now = dt.datetime.now(dt.timezone.utc)
    for h in range(0, 72, 6):
        t = now - dt.timedelta(hours=h)
        run = t.strftime("%Y%m%d") + f"{t.hour // 6 * 6:02d}"
        try:
            get(f"{run_dir(run)}/{run}0000-{last_step}h-oper-fc-sfc.index")
            return run
        except Exception:
            continue
    raise SystemExit("no complete 0.1 degree run found in the last 3 days")


def fetch_step(run, step):
    """-> dict param -> GRIB message bytes for one forecast hour."""
    stem = f"{run_dir(run)}/{run}0000-{step}h-oper-fc-sfc"
    idx = [json.loads(l) for l in get(stem + ".index").decode().splitlines() if l.strip()]
    out = {}
    for e in idx:
        if e.get("param") in PARAMS and e.get("levtype") == "sfc":
            o, n = int(e["_offset"]), int(e["_length"])
            out[e["param"]] = get(stem + ".grib2", (o, o + n - 1))
    return out


def decode(msg):
    """GRIB2 message -> (values[lat north->south, lon -180..180), first lat, first lon, step degrees)."""
    import eccodes
    h = eccodes.codes_new_from_message(msg)
    try:
        ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
        la0 = eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees")
        lo0 = eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")
        dlo = eccodes.codes_get(h, "iDirectionIncrementInDegrees")
        v = eccodes.codes_get_values(h).reshape(nj, ni)
    finally:
        eccodes.codes_release(h)
    if la0 < 0:                               # make rows run north to south
        v = v[::-1]; la0 = -la0
    return v, la0, lo0, dlo


def to_grid(v, lo0, dlo):
    """Roll columns so the grid starts at -180 and add the wrap column at +180 (3601 columns for 0.1 degree)."""
    n = v.shape[1]
    lon = (lo0 + np.arange(n) * dlo + 180) % 360 - 180
    v = v[:, np.argsort(lon, kind="stable")]
    return np.concatenate([v, v[:, :1]], axis=1)


def coarsen(a, k):
    """Mean over k x k blocks centred on every k-th point (edges use what is there); 0.1 -> 0.5 degree with k=5."""
    from scipy.ndimage import uniform_filter
    return uniform_filter(a, size=k, mode="nearest")[::k, ::k]


def q(a, step, hi=255):
    return np.clip(np.rint(a / step), 0, hi).astype(np.uint8)


def qd(deg):                                  # direction: 256 steps round the compass, 360 = 0
    return (np.rint((deg % 360) / (360 / 256)).astype(np.int32) % 256).astype(np.uint8)


def pack(fields):
    """fields: list of uint8 2-D arrays -> differences along each row (mod 256), concatenated."""
    out = []
    for f in fields:
        d = np.diff(f.astype(np.int16), axis=1, prepend=0) & 0xFF
        out.append(d.astype(np.uint8).ravel())
    return np.concatenate(out).tobytes()


def tiles_for(level, lat0, lon0):
    """All tile origins (west, north) for a level; L2 only where it touches a detail region."""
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
    run = a.run or ("2026120400" if a.fake else find_run(a.last_step))
    print(f"run {run}, {len(steps)} forecast hours to +{steps[-1]}h", flush=True)

    # 1. download and decode, one forecast hour at a time (kept as speed / direction / gust at 0.1 degree)
    NJ, NI = 1801, 3601
    if a.fake:
        la = np.linspace(90, -90, NJ)[:, None]; lo = np.linspace(-180, 180, NI)[None, :]
        get_fields = lambda s: {"10u": 10 * np.cos(np.radians(la)) * np.sin(np.radians(lo + s)), "10v": 5 * np.sin(np.radians(2 * la)) + 0 * lo,
                                "10fg": 14 + 0 * la * lo}
    else:
        pool = ThreadPoolExecutor(8)
        futs = {s: pool.submit(fetch_step, run, s) for s in steps}
        def get_fields(s):
            msgs = futs.pop(s).result(); out = {}
            for p, m in msgs.items():
                v, la0, lo0, dlo = decode(m)
                assert abs(la0 - 90) < 1e-6 and abs(dlo - 0.1) < 1e-6, (p, la0, dlo)
                out[p] = to_grid(v, lo0, dlo)
            return out
    os.makedirs(a.out, exist_ok=True)
    rd = os.path.join(a.out, run)
    L1_tiles = list(tiles_for(L1, 90, -180)); L2_tiles = list(tiles_for(L2, 90, -180))
    buf = {}                                  # (level, tx, ty) -> list of per-hour packed bytes for the current day
    sizes = {"L1": 0, "L2": 0}; files = 0; t0 = time.time()

    def flush(day):
        nonlocal files
        for (lv, tx, ty), parts in buf.items():
            d = os.path.join(rd, lv, str(day)); os.makedirs(d, exist_ok=True)
            z = gzip.compress(b"".join(parts), 9)
            open(os.path.join(d, f"{tx}_{ty}.bin"), "wb").write(z); sizes[lv] += len(z); files += 1
        buf.clear()

    for i, s in enumerate(steps):
        f = get_fields(s)
        u, v = f["10u"], f["10v"]; g = f.get("10fg")
        spd = np.hypot(u, v); frm = (np.degrees(np.arctan2(-u, -v)) + 360) % 360
        if g is None or s == 0:               # no gust at the first hour: use the mean wind
            g = spd
        g = np.maximum(g, spd)
        # 0.5 degree world: average the wind components over 5 x 5 points, then speed and direction
        u1, v1, g1 = coarsen(u, 5), coarsen(v, 5), coarsen(g, 5)
        s1 = np.hypot(u1, v1); d1 = (np.degrees(np.arctan2(-u1, -v1)) + 360) % 360
        for lv, tl, grid in (("L1", L1_tiles, (s1, d1, g1, 0.5)), ("L2", L2_tiles, (spd, frm, g, 0.1))):
            S_, Dg, G_, res = grid; n = (L1 if lv == "L1" else L2)["n"]
            for tx, ty, west, north in tl:
                r0 = round((90 - north) / res); c0 = round((west + 180) / res)
                sl = (slice(r0, r0 + n), slice(c0, c0 + n))
                part = pack([q(S_[sl], 0.25), qd(Dg[sl]), q(G_[sl], 0.25)])
                buf.setdefault((lv, tx, ty), []).append(part)
        if (i + 1) % CHUNK == 0 or i == len(steps) - 1:
            flush(i // CHUNK)
        print(f"  +{s:3d}h done ({time.time() - t0:.0f} s)", flush=True)

    base = dt.datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=dt.timezone.utc)
    meta = dict(run=run, base_ms=int(base.timestamp() * 1000), steps=steps, chunk=CHUNK,
                made=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                fields=dict(order=["speed", "from", "gust"], speed_step=0.25, dir_step=360 / 256, gust_step=0.25, unit="m/s"),
                levels=dict(L1=dict(L1, tiles="all", nx=360 // L1["tile"], ny=180 // L1["tile"]),
                            L2=dict(L2, tiles=[f"{tx}_{ty}" for tx, ty, _, _ in L2_tiles], regions=REGIONS)),
                source="ECMWF IFS high-resolution forecast, 0.1 degree open data",
                credit="Adapted from ECMWF IFS open data by ECMWF, licensed under CC BY 4.0, https://data.ecmwf.int/forecasts/")
    json.dump(meta, open(os.path.join(a.out, "latest.json"), "w"), separators=(",", ":"))
    print(f"{files} files; world (0.5 deg) {sizes['L1'] / 1e6:.1f} MB, detail (0.1 deg) {sizes['L2'] / 1e6:.1f} MB; "
          f"{len(L1_tiles)} world tiles, {len(L2_tiles)} detail tiles; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
