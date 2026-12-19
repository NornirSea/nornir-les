"""Worldwide ocean current tiles for Nornir Sea, from NOAA's Global RTOFS (HYCOM, 1/12 degree; NOAA open data).

usage: python world_currents.py OUT_DIR [--day YYYYMMDD] [--last-step 144] [--every 6] [--fake]

RTOFS runs once a day (00 UTC) and its files are on AWS (s3://noaa-nws-rtofs-pds, no account needed). For each forecast
hour this downloads the surface archive (rtofs_glo.t00z.fNN.archs.a.tgz, about 440 MB), reads only the barotropic and
top-layer velocities (the surface current is their sum: no tide, RTOFS has none), turns them east/north on the model's
curved grid (it bends north of 47 N) and samples them onto the same tiles as the wind (world_wind.py):

  OUT_DIR/latest.json                         what is there: run, forecast hours, levels, tiles, credit
  OUT_DIR/<run>/L1/<day>/<tx>_<ty>.bin        whole world at 0.5 degree, 30 x 30 degree tiles (61 x 61 points)
  OUT_DIR/<run>/L2/<day>/<tx>_<ty>.bin        0.1 degree detail, 5 x 5 degree tiles (51 x 51 points), chosen regions

Each .bin file is gzip of: for every forecast hour of that day (4, 6-hourly), two byte fields (speed in 0.02 m/s steps
with 255 = no data (land), the direction it flows TOWARD in 360/256 degree steps), rows north to south, each row stored as
differences from the point to its west (mod 256).
"""
import os, io, re, json, warnings, gzip, time, tarfile, argparse, datetime as dt, urllib.request
import numpy as np
from world_wind import get, q, qd, pack, REGIONS, L1, L2

S3 = "https://noaa-nws-rtofs-pds.s3.amazonaws.com"
NONE = 255
STEP = 0.02                                   # m/s per byte step: up to 5.08 m/s
FILL = 5                                      # model cells the sea values are carried in over the model's land
SET = "b"                                     # tile-set version: a new letter puts remade tiles at a new address, so no old copy is kept
WANT = ("u_btrop", "v_btrop", "u-vel.", "v-vel.")


def find_day(last_step):
    now = dt.datetime.now(dt.timezone.utc)
    for d in range(0, 4):
        day = (now - dt.timedelta(days=d)).strftime("%Y%m%d")
        try:
            get(f"{S3}/rtofs.{day}/rtofs_glo.t00z.f{last_step:02d}.archs.b" if last_step < 100 else
                f"{S3}/rtofs.{day}/rtofs_glo.t00z.f{last_step}.archs.b")
            return day
        except Exception:
            continue
    raise SystemExit("no complete RTOFS run in the last 4 days")


def name(step):
    return "n00" if step == 0 else (f"f{step:02d}" if step < 100 else f"f{step}")


def fields_in_b(btxt):
    """.b text -> (idm, jdm, list of field names in file order)."""
    idm = int(re.search(r"^\s*(\d+)\s+'idm", btxt, re.M).group(1))
    jdm = int(re.search(r"^\s*(\d+)\s+'jdm", btxt, re.M).group(1))
    lines = btxt.splitlines(); k = next(i for i, l in enumerate(lines) if l.startswith("field"))
    names = [l[:8].strip() for l in lines[k + 1:] if "=" in l]
    return idm, jdm, names


def read_a(stream, idm, jdm, names, want=WANT):
    """Read the wanted fields from a HYCOM .a stream (big-endian float32 records padded to 4096 words) -> dict of
    (jdm, idm) float32 arrays with NaN for land."""
    n = idm * jdm; rec = (n + (-n) % 4096) * 4; out = {}
    for nm in names:
        if all(w in out for w in want):
            break
        buf = bytearray(rec); mv = memoryview(buf); got = 0
        while got < rec:
            k = stream.readinto(mv[got:])
            if not k:
                raise EOFError(f"short .a file at {nm}")
            got += k
        if nm in want:
            a = np.frombuffer(bytes(mv[:n * 4]), ">f4").astype(np.float32).reshape(jdm, idm)
            a[np.abs(a) > 1e20] = np.nan
            out[nm] = a
    missing = [w for w in want if w not in out]
    if missing:
        raise RuntimeError(f"no {missing} in the archive")
    return out


def fetch_step(day, step):
    """-> surface current east and north (m/s) on the native grid for one forecast hour."""
    stem = f"{S3}/rtofs.{day}/rtofs_glo.t00z.{name(step)}.archs"
    try:
        btxt = get(stem + ".b").decode()
    except Exception:
        if step != 0:
            raise
        stem = f"{S3}/rtofs.{day}/rtofs_glo.t00z.f01.archs"           # no analysis file: the first forecast hour
        btxt = get(stem + ".b").decode()
    idm, jdm, names = fields_in_b(btxt)
    with urllib.request.urlopen(stem + ".a.tgz", timeout=600) as r:
        with tarfile.open(fileobj=r, mode="r|gz") as tf:
            for m in tf:
                if m.name.endswith(".a"):
                    f = read_a(tf.extractfile(m), idm, jdm, names)
                    break
            else:
                raise RuntimeError("no .a file in " + stem + ".a.tgz")
    return f["u_btrop"] + f["u-vel."], f["v_btrop"] + f["v-vel."]


def native_grid(day):
    """Latitude, Longitude (-180..180) and the angle of the grid's x direction from east (radians), from one of the run's
    2-D NetCDF files (they carry the grid)."""
    import netCDF4
    p = "/tmp/rtofs_grid.nc"
    if not os.path.exists(p):
        urllib.request.urlretrieve(f"{S3}/rtofs.{day}/rtofs_glo_2ds_f024_diag.nc", p)
    d = netCDF4.Dataset(p)
    la = np.asarray(d["Latitude"][:], np.float64); lo = np.asarray(d["Longitude"][:], np.float64); d.close()
    lo = (lo + 180) % 360 - 180
    dlo = np.diff(lo, axis=1, append=lo[:, -1:] + (lo[:, -1:] - lo[:, -2:-1]))
    dlo = (dlo + 180) % 360 - 180
    dla = np.diff(la, axis=1, append=la[:, -1:] + (la[:, -1:] - la[:, -2:-1]))
    ang = np.arctan2(dla, dlo * np.cos(np.radians(la)))
    return la, lo, ang


def xyz(la, lo):
    la, lo = np.radians(la), np.radians(lo)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)


def tiles_for(level):
    T = level["tile"]
    for ty, north in enumerate(range(90, -90, -T)):
        for tx, west in enumerate(range(-180, 180, T)):
            if level is L2 and not any(west < r[2] and west + T > r[0] and north - T < r[3] and north > r[1] for r in REGIONS.values()):
                continue
            yield tx, ty, west, north


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--day"); ap.add_argument("--last-step", type=int, default=144)
    ap.add_argument("--every", type=int, default=6)
    ap.add_argument("--debug", help="lon,lat: print how the L2 value there is made")
    ap.add_argument("--fake", action="store_true", help="a made-up curved grid and currents, no download (for testing)")
    a = ap.parse_args()
    warnings.filterwarnings('ignore', category=RuntimeWarning)
    from scipy.spatial import cKDTree
    steps = list(range(0, a.last_step + 1, a.every)); chunk = 24 // a.every
    day = a.day or ("20261218" if a.fake else find_day(a.last_step))
    run = day + "00"
    print(f"currents: RTOFS {run}, {len(steps)} forecast hours to +{steps[-1]}h", flush=True)
    t0 = time.time()
    if a.fake:
        jj, ii = np.mgrid[0:600, 0:1440]
        la = -78 + jj * (168 / 599); lo = ((ii * 0.25 + 74 + 3 * np.sin(jj / 90)) + 180) % 360 - 180
        ang = np.where(la > 47, np.radians(30), 0.0)
        land = (np.abs(la + 25) < 12) & (lo > 115) & (lo < 152)
        def fetch(s):
            ux = 0.6 * np.cos(np.radians(la * 4 + s)) + 0 * lo; vy = 0.3 + 0 * ux
            ux[land] = np.nan; vy[land] = np.nan
            return ux, vy
    else:
        la, lo, ang = native_grid(day)
        fetch = lambda s: fetch_step(day, s)
    print(f"  grid {la.shape} ({time.time() - t0:.0f} s)", flush=True)
    ca, sa = np.cos(ang).ravel().astype(np.float32), np.sin(ang).ravel().astype(np.float32)
    tree = cKDTree(xyz(la.ravel(), lo.ravel()).astype(np.float32))
    print(f"  search tree ({time.time() - t0:.0f} s)", flush=True)
    # the points of every tile, and which model points feed them: L1 the mean of the 9 nearest (0.5 degree is coarser than
    # the model), L2 the nearest. Points further from the nearest model point than 1.5 cells are left empty.
    plan = {}
    for lv, L in (("L1", L1), ("L2", L2)):
        tl = list(tiles_for(L)); n, res = L["n"], L["res"]
        lat = np.concatenate([np.repeat(north - np.arange(n) * res, n) for _, _, west, north in tl])
        lon = np.concatenate([np.tile(west + np.arange(n) * res, n) for _, _, west, north in tl])
        lon = (lon + 180) % 360 - 180
        k = 9 if lv == "L1" else 1
        dist, idx = tree.query(xyz(lat, lon).astype(np.float32), k=k, workers=-1)
        if k == 1: dist, idx = dist[:, None], idx[:, None]
        far = dist[:, 0] > np.radians(0.12)     # no model point within about 13 km: outside the ocean model
        plan[lv] = (tl, n, idx, far)
        print(f"  {lv}: {len(tl)} tiles, {len(lat)} points ({time.time() - t0:.0f} s)", flush=True)
    del tree
    rd = os.path.join(a.out, run + SET); os.makedirs(a.out, exist_ok=True)
    buf = {}; sizes = {"L1": 0, "L2": 0}; files = 0; peak = 0.0

    def flush(d):
        nonlocal files
        for (lv, tx, ty), parts in buf.items():
            dd = os.path.join(rd, lv, str(d)); os.makedirs(dd, exist_ok=True)
            z = gzip.compress(b"".join(parts), 9)
            open(os.path.join(dd, f"{tx}_{ty}.bin"), "wb").write(z); sizes[lv] += len(z); files += 1
        buf.clear()

    fill = None
    for i, s in enumerate(steps):
        ux, vy = fetch(s)
        # the ocean model's coastline is coarse (about 7 km cells): cells along the shore, narrow channels and shallow
        # bays count as land there, which left blank blocks around islands (Banks Strait, the Furneaux Group). Carry the
        # nearest sea value up to FILL cells (about 30 km) into them; the app cuts the result to the real coastline.
        if fill is None:
            from scipy.ndimage import distance_transform_edt
            land = ~(np.isfinite(ux) & np.isfinite(vy))      # u and v sit on different points of the model grid: their land differs
            dist, (iy, ix) = distance_transform_edt(land, return_indices=True)
            m = land & (dist <= FILL)
            from sea_mask import sea_at
            m &= sea_at(la, lo).reshape(m.shape)          # (20 Dec 2026) only into cells that touch the real sea, not lakes
            fill = (m, iy[m], ix[m]); del dist, iy, ix
            print(f"  filling {int(m.sum())} coastal model-land cells from the nearest sea", flush=True)
        m, fy, fx = fill
        ux = ux.copy(); vy = vy.copy(); ux[m] = ux[fy, fx]; vy[m] = vy[fy, fx]
        ux, vy = ux.ravel(), vy.ravel()
        ue = ux * ca - vy * sa; vn = ux * sa + vy * ca           # grid x/y -> east/north
        for lv, (tl, n, idx, far) in plan.items():
            e = np.nanmean(ue[idx], axis=1) if idx.shape[1] > 1 else ue[idx[:, 0]]
            nn = np.nanmean(vn[idx], axis=1) if idx.shape[1] > 1 else vn[idx[:, 0]]
            sp = np.hypot(e, nn); none = ~np.isfinite(sp) | far
            if a.debug and lv == "L2":
                dlo, dla = map(float, a.debug.split(","))
                for t, (tx, ty, west, north) in enumerate(tl):
                    if west <= dlo < west + L2["tile"] and north - L2["tile"] < dla <= north:
                        q_ = t * n * n + round((north - dla) / L2["res"]) * n + round((dlo - west) / L2["res"])
                        k_ = idx[q_, 0]
                        print(f"  debug {a.debug}: tile {tx}_{ty} point {q_} model point {k_} ({la.ravel()[k_]:.3f}, {lo.ravel()[k_]:.3f}) "
                              f"far {bool(far[q_])} u {ux[k_]} v {vy[k_]} e {e[q_]} n {nn[q_]} none {bool(none[q_])} filled-here {bool(m.ravel()[k_])}", flush=True)
            peak = max(peak, float(np.nanmax(np.where(none, 0, sp))))
            to = (np.degrees(np.arctan2(e, nn)) + 360) % 360
            sq = q(np.nan_to_num(sp), STEP, NONE - 1); sq[none] = NONE
            dq = qd(np.nan_to_num(to)); dq[none] = 0
            for t, (tx, ty, _, _) in enumerate(tl):
                sl = slice(t * n * n, (t + 1) * n * n)
                buf.setdefault((lv, tx, ty), []).append(pack([sq[sl].reshape(n, n), dq[sl].reshape(n, n)]))
        if (i + 1) % chunk == 0 or i == len(steps) - 1:
            flush(i // chunk)
        print(f"  +{s:3d}h done ({time.time() - t0:.0f} s), fastest so far {peak:.2f} m/s", flush=True)

    base = dt.datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=dt.timezone.utc)
    meta = dict(run=run, dir=run + SET, base_ms=int(base.timestamp() * 1000), steps=steps, chunk=chunk,
                made=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                fields=dict(order=["speed", "toward"], speed_step=STEP, none=NONE, dir_step=360 / 256, unit="m/s, degrees"),
                levels=dict(L1=dict(L1, tiles="all", nx=360 // L1["tile"], ny=180 // L1["tile"]),
                            L2=dict(L2, tiles=[f"{tx}_{ty}" for tx, ty, _, _ in plan["L2"][0]], regions=REGIONS)),
                source="NOAA Global RTOFS (HYCOM 1/12 degree), surface current (barotropic + top layer), no tide",
                credit="Ocean currents: NOAA Global Real-Time Ocean Forecast System (RTOFS), NOAA open data")
    json.dump(meta, open(os.path.join(a.out, "latest.json"), "w"), separators=(",", ":"))
    print(f"{files} files; world (0.5 deg) {sizes['L1'] / 1e6:.1f} MB, detail (0.1 deg) {sizes['L2'] / 1e6:.1f} MB; "
          f"fastest current {peak:.2f} m/s; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
