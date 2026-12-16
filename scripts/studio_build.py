#!/usr/bin/env python3
"""Windfield Studio: build an untuned PALM case for any area and wind direction, from world-wide open data.

An order is a small JSON file:
  {"id": "o12", "name": "My bay", "bbox": [west, south, east, north], "directions": [315, 0]}

The model grid is rotated so the wind blows along +x. Around the ordered area we add an upwind fetch
and margins; near the model edges the terrain is lowered smoothly to sea level (the inflow, outflow and
cyclic side edges need flat ground), so anything outside the area that is more than a few km away is
NOT in the model. That is why the page tells people to draw a generous area.

Data (all free, world-wide):
  terrain   Copernicus DEM GLO-30 (30 m; a surface model, so it includes some tree and building height)
  surface   ESA WorldCover 2021 (10 m): water and built-up areas
  trees     Meta / WRI global canopy height (1 m, read at about 4 m)
Inflow: neutral air, log profile, 8 m/s at 10 m. Results are ratios, so they scale to any wind speed.

usage:
  studio_build.py plan ORDER.json                    check the order, print the plan as JSON (no downloads)
  studio_build.py build ORDER.json DIRECTION OUTDIR  [--synthetic]   build one direction's PALM inputs
"""
import json, math, os, re, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_static import Base, Frame, ramp, write_static, vertical, eqc_crs, synthetic_layers  # noqa: E402

U10 = 8.0
PROFILE = dict(u10=U10, z0=0.05, cap_height=600.0)
IN_FLAT, IN_RAMP = 1500.0, 2000.0          # inflow edge: flat sea-level strip, then terrain fades in
OUT_FLAT, OUT_RAMP = 1500.0, 1500.0        # outflow edge (PALM damps backflow in the flat strip)
SIDE_RAMP = 1500.0                         # cyclic side edges
SIDE_GAP, DOWN_GAP = 800.0, 1000.0         # full-terrain margin beside / downwind of the area
DXS = (50.0, 100.0, 200.0)                 # grid spacings people can pick; dz = 0.4 dx, at most 40 m
NZ_GUESS = 64                              # levels assumed before the terrain is known
MAX_HOURS = 4.5                            # per direction, estimated; runs so far took at most 87% of the estimate, PALM stops at 4.6 h
MAX_CELLS = 400 * 320                      # horizontal grid cells
K_TIME = 1.8e-9                            # hours per (grid point x simulated second / dz) on flat ground, from the Studio runs
ZT_GUESS = 300.0                           # highest ground assumed before the terrain is known (the run re-checks)
LAI_TREE, CROWN_BASE, URBAN_H, URBAN_LAD, LAD_MAX = 2.5, 0.3, 10.0, 0.2, 1.0
DSM_TREE_SHARE = 0.6                       # share of mean canopy height taken off the surface model (radar sees into crowns)
MIN_SIDE, MAX_SIDE = 1500.0, 60000.0       # ordered area, m
MIN_SIDE_DX = {50.0: 6000.0, 100.0: 6000.0, 200.0: 6000.0}   # smallest side for each grid (fewer cells show little); as the app
# Upwind terrain. Hills well upwind still shape the wind over the area (a hill's wake reaches about 30 times its height
# downwind), so before each run we scan up to FETCH_MAX beyond the area and stretch the model upwind to take in any hill
# that matters: one standing HILL_RISE times its distance above the area's ground (and at least HILL_MIN_M).
FETCH_MIN, FETCH_MAX, FETCH_PAST = 2000.0, 20000.0, 1500.0   # m; FETCH_PAST = extra beyond the hill's top (its upwind slope)
HILL_RISE, HILL_MIN_M = 1 / 30, 60.0


def fetch_cap(along):
    """Furthest the model may reach upwind (as fetchCap in the app): FETCH_MAX for areas up to 20 km long along the wind,
    then less, down to 10 km for areas 40 km long or more (a big area already holds most of the hills shaping its wind)."""
    return max(10000.0, min(FETCH_MAX, 40000.0 - along))
LIMITS = dict(max_directions=8, max_hours=MAX_HOURS, min_side_km=MIN_SIDE / 1000, max_side_km=MAX_SIDE / 1000)


def km_box(bbox):
    w, s, e, n = bbox
    lat0, lon0 = (s + n) / 2, (w + e) / 2
    R = 6371000.0
    return (R * math.radians(e - w) * math.cos(math.radians(lat0)), R * math.radians(n - s), lat0, lon0)


def check_order(order):
    """Validate an order (it may come from an issue). Returns a clean copy or raises ValueError."""
    if not isinstance(order, dict):
        raise ValueError("order is not a JSON object")
    oid = str(order.get("id", "test"))
    if not re.fullmatch(r"[a-z0-9_]{1,24}", oid):
        raise ValueError("bad id")
    name = re.sub(r"[^\w .,'()&-]", "", str(order.get("name", "")))[:60].strip() or oid
    try:
        bbox = [float(v) for v in order["bbox"]]
        dirs = [int(round(float(d))) % 360 for d in order["directions"]]
    except Exception:
        raise ValueError("bbox must be 4 numbers and directions a list of numbers")
    if len(bbox) != 4 or not all(map(math.isfinite, bbox)):
        raise ValueError("bbox must be [west, south, east, north]")
    w, s, e, n = bbox
    if not (-180 <= w < e <= 180 and -60 <= s < n <= 72):
        raise ValueError("bbox out of range (west < east, south < north, latitude 60 S to 72 N)")
    wx, hy, _, _ = km_box(bbox)
    if min(wx, hy) < MIN_SIDE or max(wx, hy) > MAX_SIDE:
        raise ValueError(f"each side of the area must be {MIN_SIDE / 1000:g} to {MAX_SIDE / 1000:g} km "
                         f"(this one is {wx / 1000:.1f} x {hy / 1000:.1f} km)")
    dirs = sorted(set(dirs))
    dx = float(order.get("dx", 100))
    if dx not in DXS:
        raise ValueError("grid must be 50, 100 or 200 m")
    if min(wx, hy) < 0.99 * MIN_SIDE_DX[dx]:
        raise ValueError(f"each side must be at least {MIN_SIDE_DX[dx] / 1000:g} km for a {dx:g} m model "
                         f"(this one is {wx / 1000:.1f} x {hy / 1000:.1f} km)")
    if not 1 <= len(dirs) <= LIMITS["max_directions"]:
        raise ValueError(f"pick 1 to {LIMITS['max_directions']} wind directions")
    out = dict(id=oid, name=name, bbox=bbox, directions=dirs, dx=dx)
    if order.get("upwind") == "standard":                # tests only (see build)
        out["upwind"] = "standard"
    return out


def layout(order, direction, dx, fetch=None):
    """Model domain for one direction at grid spacing dx (no downloads). fetch: real terrain kept upwind of the area, m
    (default: the short standard strip; build() widens it to take in hills found upwind)."""
    wx, hy, lat0, lon0 = km_box(order["bbox"])
    xh = np.array([-math.sin(math.radians(direction)), -math.cos(math.radians(direction))])
    along = abs(wx * xh[0]) + abs(hy * xh[1])          # extent of the area along the wind
    across = abs(wx * xh[1]) + abs(hy * xh[0])
    if fetch is None:
        fetch = min(max(FETCH_MIN, 0.25 * along), 5000.0)     # real terrain upwind of the area
    blk = 32 * dx
    L = math.ceil((IN_FLAT + IN_RAMP + fetch + along + DOWN_GAP + OUT_FLAT + OUT_RAMP) / blk) * blk
    W = math.ceil((2 * (SIDE_RAMP + SIDE_GAP) + across) / blk) * blk
    Xc = IN_FLAT + IN_RAMP + fetch + along / 2
    end, skip = end_time(L)
    nx, ny = int(L / dx), int(W / dx)
    return dict(direction=direction, dx=dx, dz=dz_for(dx), L=L, W=W, Xc=Xc, nx=nx, ny=ny, fetch=fetch,
                along=along, across=across, lat0=lat0, lon0=lon0, end_time=end, skip=skip,
                hours=hours(nx * ny * NZ_GUESS, end, dz_for(dx), ZT_GUESS))


def end_time(L):
    """Spin-up long enough for air to cross the domain once (at ~10 m/s), then 30 min of averaging."""
    skip = max(2400.0, math.ceil(1.2 * L / 10.0 / 300.0) * 300.0)
    return skip + 1800.0, skip


def hours(points, end, dz, zt_max):
    """Run time. Over hills the time step is set by the rising and sinking air in the thin vertical layers (dz), not by
    the cell width, and high ground makes it shorter still. Fitted to the Studio runs of 5 Dec 2026 (Sheffield, Hobart,
    Patagonia, 0.1 to 4.8 h); errs on the long side (the Hobart 100 m run took a third of its estimate), so a run kept
    under MAX_HOURS stays well inside GitHub's 6-hour cap."""
    return K_TIME * points * end / dz * (1.0 + zt_max / 500.0) * (U10 / 8.0) + 0.3    # + building inputs and output


def dz_for(dx):
    return min(0.4 * dx, 40.0)


def fits(lay):
    return lay["nx"] * lay["ny"] <= MAX_CELLS and lay["hours"] <= MAX_HOURS


def plan(order):
    """One layout per direction at the grid the order asked for."""
    out = []
    for d in order["directions"]:
        lay = layout(order, d, order["dx"])
        if not fits(lay):
            coarser = [dx for dx in DXS if dx > order["dx"] and fits(layout(order, d, dx))]
            hint = f"pick the {coarser[0]:g} m grid or draw a smaller area" if coarser else "draw a smaller area"
            raise ValueError(f"the area is too big for a {order['dx']:g} m model with wind from {d} deg - {hint}")
        out.append(lay)
    return out


# ------------------------------------------------------------------ world-wide data
def cop_tiles(lon1, lat1, lon2, lat2):
    for la in range(math.floor(lat1), math.floor(lat2) + 1):
        for lo in range(math.floor(lon1), math.floor(lon2) + 1):
            t = f"Copernicus_DSM_COG_10_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM"
            yield f"https://copernicus-dem-30m.s3.amazonaws.com/{t}/{t}.tif"


def wc_tiles(lon1, lat1, lon2, lat2):
    for la in range(math.floor(lat1 / 3) * 3, math.floor(lat2 / 3) * 3 + 1, 3):
        for lo in range(math.floor(lon1 / 3) * 3, math.floor(lon2 / 3) * 3 + 1, 3):
            t = f"ESA_WorldCover_10m_2021_v200_{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}_Map.tif"
            yield f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/{t}"


def world_layers(base, frame, log=print):
    import requests
    import rasterio
    import rasterio.windows
    from affine import Affine
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform_bounds, Resampling
    from rasterio.windows import from_bounds
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")

    dst_crs = CRS.from_proj4(eqc_crs(frame.lat0, frame.lon0))
    dst_tr = from_origin(base.xmin, base.ymax, base.res, base.res)
    shape = (base.ny, base.nx)
    lon1, lat1, lon2, lat2 = transform_bounds(dst_crs, "EPSG:4326", base.xmin, base.ymin, base.xmax, base.ymax)
    log(f"area read: lon {lon1:.4f}..{lon2:.4f}, lat {lat1:.4f}..{lat2:.4f}, base grid {base.nx}x{base.ny} at {base.res:g} m")

    def warp(src, src_tr, src_crs, how, src_nodata=None):
        out = np.full(shape, np.nan, np.float32)
        reproject(src.astype(np.float32), out, src_transform=src_tr, src_crs=src_crs, src_nodata=src_nodata,
                  dst_transform=dst_tr, dst_crs=dst_crs, dst_nodata=np.nan, resampling=how)
        return out

    def exists(url):
        for attempt in range(3):
            try:
                return requests.head(url, timeout=60).status_code == 200
            except Exception as ex:
                log(f"  {os.path.basename(url)}: {ex}")
        raise RuntimeError(f"cannot reach {url}")

    # 1. terrain. A missing Copernicus tile is open sea.
    dem = np.full(shape, np.nan, np.float32)
    for url in cop_tiles(lon1, lat1, lon2, lat2):
        if not exists(url):
            log(f"  {os.path.basename(url)}: no tile (open sea)")
            continue
        with rasterio.open("/vsicurl/" + url) as ds:
            win = from_bounds(lon1, lat1, lon2, lat2, ds.transform).round_offsets().round_lengths()
            a = ds.read(1, window=win, boundless=True, fill_value=-9999).astype(np.float32)
            a[a < -100] = np.nan
            w = warp(a, ds.window_transform(win), ds.crs, Resampling.bilinear, np.nan)
            dem = np.where(np.isfinite(w), w, dem)
    log(f"  Copernicus terrain covers {np.isfinite(dem).mean() * 100:.0f}% of the area")

    # 2. surface type. Where WorldCover has no tile, low ground counts as water.
    water = np.where(np.isfinite(dem) & (dem > 0.5), 0.0, 1.0).astype(np.float32)
    urban = np.zeros(shape, np.float32)
    for url in wc_tiles(lon1, lat1, lon2, lat2):
        if not exists(url):
            log(f"  {os.path.basename(url)}: no tile (open sea)")
            continue
        with rasterio.open("/vsicurl/" + url) as ds:
            win = from_bounds(lon1, lat1, lon2, lat2, ds.transform).intersection(
                rasterio.windows.Window(0, 0, ds.width, ds.height)).round_offsets().round_lengths()
            lc = ds.read(1, window=win)
            tr = ds.window_transform(win)
            wa = warp(((lc == 80) | (lc == 0)).astype(np.float32), tr, ds.crs, Resampling.average)
            ur = warp((lc == 50).astype(np.float32), tr, ds.crs, Resampling.average)
            ok = np.isfinite(wa)
            water[ok] = wa[ok]; urban[ok] = ur[ok]
    log(f"  WorldCover: water {water.mean() * 100:.0f}%, built-up {urban.mean() * 100:.0f}% of the area")

    # 3. canopy height (optional: the model still runs without it)
    def quadkey(x, y, z=10):
        return "".join(str(((x >> (k - 1)) & 1) + 2 * ((y >> (k - 1)) & 1)) for k in range(z, 0, -1))

    def tile_xy(lat, lon, z=10):
        nn = 2 ** z
        return (int((lon + 180) / 360 * nn), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * nn))
    xa, ya = tile_xy(lat2, lon1); xb, yb = tile_xy(lat1, lon2)
    chm_mean = np.zeros(shape, np.float32); tree_frac = np.zeros(shape, np.float32)
    got = 0
    for tx in range(xa, xb + 1):
        for ty in range(ya, yb + 1):
            qk = quadkey(tx, ty)
            url = f"/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/dinov3_global_chm_v2_ml3/chm/{qk}.tif"
            try:
                with rasterio.open(url) as ds:
                    bb = transform_bounds("EPSG:4326", ds.crs, lon1, lat1, lon2, lat2)
                    win = from_bounds(*bb, ds.transform).intersection(
                        rasterio.windows.Window(0, 0, ds.width, ds.height)).round_offsets().round_lengths()
                    f = 4
                    out_shape = (max(1, int(win.height // f)), max(1, int(win.width // f)))
                    a = ds.read(1, window=win, out_shape=out_shape).astype(np.float32)
                    tr = ds.window_transform(win) * Affine.scale(win.width / out_shape[1], win.height / out_shape[0])
                    m = warp(a, tr, ds.crs, Resampling.average)
                    fr = warp((a >= 3).astype(np.float32), tr, ds.crs, Resampling.average)
                    ok = np.isfinite(m)
                    chm_mean[ok] = m[ok]; tree_frac[ok] = fr[ok]
                    got += 1
            except Exception as ex:
                log(f"  canopy tile {qk}: {type(ex).__name__}: {ex}")
    log(f"  canopy: {got} tile(s), treed {np.mean(tree_frac > 0.3) * 100:.0f}% of the area")
    return dict(dem=dem, water=water, urban=urban, chm_mean=chm_mean, tree_frac=tree_frac, source="world")


def synthetic_world(base, frame):
    s = synthetic_layers(base, frame)
    s["dem"] = s["dem_fallback"]
    s["source"] = "synthetic"
    return s


# ------------------------------------------------------------------ model fields
def build_fields(frame, base, layers, dx, dz):
    nx, ny = int(round(frame.L / dx)), int(round(frame.W / dx))
    X = (np.arange(nx) + 0.5) * dx
    Y = (np.arange(ny) + 0.5) * dx
    XX, YY = np.meshgrid(X, Y)                                  # (ny, nx), row 0 = south side of the frame
    offs = np.linspace(-0.4, 0.4, 5) * dx

    def cell_mean(arr):
        acc = np.zeros(XX.shape); cnt = np.zeros(XX.shape)
        for ox in offs:
            for oy in offs:
                e, n = frame.model_to_en(XX + ox, YY + oy)
                v = base.sample(arr, e, n).astype(float)
                good = np.isfinite(v)
                acc[good] += v[good]; cnt[good] += 1
        with np.errstate(invalid="ignore"):
            return acc / cnt

    dem = cell_mean(layers["dem"])
    dem_share = float(np.isfinite(dem).mean())
    water = np.nan_to_num(cell_mean(layers["water"]), nan=1.0)
    urban = np.nan_to_num(cell_mean(layers["urban"]))
    chm = np.nan_to_num(cell_mean(layers["chm_mean"]))
    tfr = np.nan_to_num(cell_mean(layers["tree_frac"]))
    ground = np.maximum(np.nan_to_num(dem, nan=0.0) - DSM_TREE_SHARE * chm, 0.0)   # trees go in as canopy, not hills
    ground = np.where(water > 0.5, 0.0, ground)

    w = (ramp(XX, IN_FLAT, IN_RAMP) * ramp(frame.L - XX, OUT_FLAT, OUT_RAMP)
         * ramp(YY, 0.0, SIDE_RAMP) * ramp(frame.W - YY, 0.0, SIDE_RAMP))
    zt = ground * w
    zt[:, :3] = 0.0; zt[:, -3:] = 0.0

    land = (water <= 0.5) * w
    with np.errstate(invalid="ignore", divide="ignore"):
        th = np.where(tfr > 0.05, chm / np.maximum(tfr, 1e-6), 0.0)
    th = np.clip(th, 0, 60)
    tree_lai = tfr * LAI_TREE * land
    tree_lai[th < 3] = 0.0
    urb_lai = urban * URBAN_LAD * URBAN_H * land
    top = max(float(th.max()), URBAN_H) if (tree_lai > 0).any() or (urb_lai > 0).any() else 0.0
    K = int(math.ceil(top / dz)) if top > 0 else 0
    lad = np.zeros((K + 1, ny, nx), np.float32)
    for k in range(1, K + 1):
        z1, z2 = (k - 1) * dz, k * dz
        lo, hi = CROWN_BASE * th, th
        ov = np.clip(np.minimum(hi, z2) - np.maximum(lo, z1), 0, None)
        with np.errstate(invalid="ignore", divide="ignore"):
            tree_lad = np.where(hi - lo > 0, tree_lai / np.maximum(hi - lo, 1e-6), 0.0)
        lad[k] += (tree_lad * ov / dz).astype(np.float32)
        ovu = np.clip(min(URBAN_H, z2) - z1, 0, None)
        lad[k] += (urb_lai / URBAN_H * ovu / dz).astype(np.float32)
    lad = np.minimum(lad, LAD_MAX)
    zlad = np.arange(K + 1) * dz
    zlad[1:] -= 0.5 * dz

    # how much real terrain the edges flattened: upwind (inflow ramp) and beside the area
    lost = ground * (1 - w)
    up = XX < IN_FLAT + IN_RAMP
    side = (YY < SIDE_RAMP) | (YY > frame.W - SIDE_RAMP)
    stats = dict(nx=nx, ny=ny, zt_max=float(zt.max()), dem_share=dem_share,
                 water_share=float((water > 0.5).mean()), tree_share=float((tree_lai > 0).mean()),
                 urban_share=float((urban > 0.5).mean()), canopy_levels=K,
                 flattened_upwind_m=float(lost[up].max()) if up.any() else 0.0,
                 flattened_side_m=float(lost[side].max()) if side.any() else 0.0,
                 ground_max=float(ground.max()))
    return dict(zt=zt.astype(np.float32), lad=lad, zlad=zlad.astype(np.float32), water=water.astype(np.float32),
                x=X.astype(np.float32), y=Y.astype(np.float32)), stats


def write_p3d(path, lay, stats, dx, dz):
    start, nz, ztop = vertical(stats["zt_max"], dz)
    u10, z0, cap = PROFILE["u10"], PROFILE["z0"], PROFILE["cap_height"]
    hs = [0.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 400.0, cap, 5000.0]
    us = [0.0] + [u10 * math.log(min(h, cap) / z0) / math.log(10.0 / z0) for h in hs[1:]]
    L, W = lay["L"], lay["W"]
    T = [
        "&initialization_parameters",
        f"    nx = {stats['nx'] - 1}, ny = {stats['ny'] - 1}, nz = {nz},",
        f"    dx = {dx}, dy = {dx}, dz = {dz},",
        f"    dz_stretch_level_start = {start:.1f}, dz_stretch_factor = 1.08, dz_max = {min(2.5 * dx, 200.0):.1f},",
        "    topography = 'read_from_file',",
        "    initializing_actions = 'set_constant_profiles',",
        "    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",",
        "    u_profile  = " + ", ".join(f"{u:.3f}" for u in us) + ",",
        "    v_profile  = " + ", ".join("0.0" for _ in hs) + ",",
        "    neutral = .T., omega = 0.0,",
        "    roughness_length = 0.02,",
        "    bc_lr = 'dirichlet/radiation', bc_ns = 'cyclic', bc_uv_t = 'neumann',",
        "    call_psolver_at_all_substeps = .T.,",
        "    psolver = 'multigrid', cycle_mg = 'w', mg_cycles = 2,",
        f"    inflow_disturbance_begin = 5, inflow_disturbance_end = {min(30, int((IN_FLAT + IN_RAMP) / dx) - 2)},",
        f"    outflow_damping_factor = 0.05, outflow_damping_width = {OUT_FLAT:.1f},",
        f"    rayleigh_damping_height = {start + 300:.1f}, rayleigh_damping_factor = 0.01,",
        "/",
        "&plant_canopy_parameters",
        "    canopy_mode = 'read_from_file', canopy_drag_coeff = 0.3,",
        "/",
        "&runtime_parameters",
        f"    end_time = {lay['end_time']:.1f},",
        "    create_disturbances = .T., dt_disturb = 20.0, disturbance_amplitude = 0.25,",
        f"    disturbance_level_b = {max(60.0, 2.5 * dz + 1):.1f}, disturbance_level_t = {max(400.0, 2.5 * dz + 300):.1f},",   # PALM needs b >= zu(3) = 2.5 dz
        "    dt_run_control = 60.0, dt_dots = 60.0,",
        "    data_output_masks(1,:) = 'u', 'v', 'w',",
        f"    mask_x_loop(1,:) = {dx / 2:.1f}, {L - dx / 2:.1f}, {dx:.1f},",
        f"    mask_y_loop(1,:) = {dx / 2:.1f}, {W - dx / 2:.1f}, {dx:.1f},",
        "    mask_k_over_surface(1,:) = 1, 2, 3, 4, 5, 6,",   # six heights: 0.5 to 5.5 layers above the ground (eg 20 to 220 m)
        f"    dt_domask(1) = 300.0, skip_time_domask(1) = {lay['skip']:.1f},",
        "/",
    ]
    open(path, "w").write("\n".join(T) + "\n")
    return dict(nz=nz, stretch_start=start, top=ztop)


def read_dem(base, frame, log=print):
    """Copernicus GLO-30 terrain on the base grid (NaN = no data; a missing tile is open sea)."""
    import requests
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform_bounds, Resampling
    from rasterio.windows import from_bounds
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
    dst_crs = CRS.from_proj4(eqc_crs(frame.lat0, frame.lon0))
    dst_tr = from_origin(base.xmin, base.ymax, base.res, base.res)
    lon1, lat1, lon2, lat2 = transform_bounds(dst_crs, "EPSG:4326", base.xmin, base.ymin, base.xmax, base.ymax)
    dem = np.full((base.ny, base.nx), np.nan, np.float32)
    for url in cop_tiles(lon1, lat1, lon2, lat2):
        for attempt in range(3):
            try:
                ok = requests.head(url, timeout=60).status_code == 200
                break
            except Exception as ex:
                log(f"  {os.path.basename(url)}: {ex}")
        else:
            raise RuntimeError(f"cannot reach {url}")
        if not ok:
            continue
        with rasterio.open("/vsicurl/" + url) as ds:
            win = from_bounds(lon1, lat1, lon2, lat2, ds.transform).round_offsets().round_lengths()
            # read at about the base grid's spacing (GLO-30 is ~30 m), so a 100 m scan stays quick
            f = max(1, int(base.res // 30))
            shp = (max(1, int(win.height // f)), max(1, int(win.width // f)))
            a = ds.read(1, window=win, out_shape=shp, boundless=True, fill_value=-9999,
                        resampling=Resampling.average).astype(np.float32)
            a[a < -100] = np.nan
            from affine import Affine
            tr = ds.window_transform(win) * Affine.scale(win.width / shp[1], win.height / shp[0])
            w = np.full(dem.shape, np.nan, np.float32)
            reproject(a, w, src_transform=tr, src_crs=ds.crs, src_nodata=np.nan, dst_transform=dst_tr, dst_crs=dst_crs,
                      dst_nodata=np.nan, resampling=Resampling.bilinear)
            dem = np.where(np.isfinite(w), w, dem)
    return dem


def upwind_scan(order, direction, dx, synthetic=False, log=print):
    """How far upwind the model must reach to take in the hills that shape the wind over the area.
    Reads the terrain at 100 m out to fetch_cap() beyond the area's upwind edge (across the area's width plus the side
    margins). A hill counts if it stands HILL_RISE x its distance above the area's typical ground; the fetch is set to
    just past the furthest one that counts. Returns dict(fetch, hill_m, hill_km, hill_ll, capped)."""
    cap = fetch_cap(layout(order, direction, dx)["along"])
    lay = layout(order, direction, dx, fetch=cap)
    frame = Frame(dict(length=lay["L"], width=lay["W"], direction=direction, centre_from_inflow=lay["Xc"]),
                  dict(lat=lay["lat0"], lon=lay["lon0"]))
    res = 100.0
    X0 = IN_FLAT + IN_RAMP                                   # where real terrain starts with the longest fetch
    Xa = X0 + cap                                      # the area's upwind edge
    Xs = np.arange(X0, Xa + lay["along"], res) + res / 2
    Ys = np.arange(SIDE_RAMP, lay["W"] - SIDE_RAMP, res) + res / 2
    XX, YY = np.meshgrid(Xs, Ys)
    e, n = frame.model_to_en(XX, YY)
    base = Base((e.min() - 300, n.min() - 300, e.max() + 300, n.max() + 300), res)
    if synthetic:
        dem_grid = synthetic_layers(base, frame)["dem_fallback"]
    else:
        dem_grid = read_dem(base, frame, log)
    z = np.nan_to_num(base.sample(dem_grid, e, n), nan=0.0).clip(min=0.0)    # no data = sea level
    inside = XX >= Xa
    ground = float(np.median(z[inside])) if inside.any() else 0.0
    dist = Xa - XX                                           # distance upwind of the area, m (> 0 upwind)
    rise = z - ground
    counts = (dist > 0) & (rise >= np.maximum(HILL_MIN_M, HILL_RISE * dist))
    out = dict(fetch=None, ground_m=round(ground), hill_m=0, hill_km=0.0, hill_ll=None, capped=False)
    default = layout(order, direction, dx)["fetch"]
    if not counts.any():
        out["fetch"] = default
        return out
    far = float(dist[counts].max())
    # the highest of the hills that count (the one people will recognise), and where it is
    i = np.unravel_index(np.argmax(np.where(counts, rise, -1)), rise.shape)
    from build_static import en_to_ll
    la, lo = en_to_ll(e[i], n[i], frame.lat0, frame.lon0)
    out.update(hill_m=round(float(z[i])), hill_km=round(float(dist[i]) / 1000, 1), hill_ll=[round(float(la), 4), round(float(lo), 4)])
    need = far + FETCH_PAST
    out["capped"] = need > cap
    out["fetch"] = float(min(max(default, math.ceil(need / 500.0) * 500.0), cap))
    return out


def build(order, direction, outdir, synthetic=False):
    first = plan(dict(order, directions=[direction]))[0]
    # stretch the model upwind to take in the hills that shape the wind over the area
    if order.get("upwind") == "standard":                # tests only: the old short strip, for comparison
        up = dict(fetch=first["fetch"], ground_m=None, hill_m=0, hill_km=0.0, hill_ll=None, capped=False, standard=True)
    else:
        up = upwind_scan(order, direction, first["dx"], synthetic=synthetic)
    fetch = up["fetch"]
    # keep the grid people chose: if the longer model would be too big or too slow, shorten the stretch first
    while fetch > first["fetch"]:
        lay = layout(order, direction, first["dx"], fetch)
        if fits(lay):
            break
        fetch = max(first["fetch"], fetch - 1000.0)
        up["capped"] = True
    up["fetch_used"] = fetch
    if fetch > first["fetch"]:
        print(f"  upwind terrain: model reaches {fetch / 1000:.1f} km upwind of the area (standard {first['fetch'] / 1000:.1f} km); "
              f"highest hill taken in {up['hill_m']} m, {up['hill_km']} km upwind" + (" (cut short)" if up["capped"] else ""))
    else:
        print(f"  upwind terrain: no hills further upwind that matter (standard {first['fetch'] / 1000:.1f} km strip)")
    # if mountains make the chosen grid too slow, fall back to a coarser one
    cands = [d for d in DXS if d >= first["dx"] and
             layout(order, direction, d, fetch)["nx"] * layout(order, direction, d, fetch)["ny"] <= MAX_CELLS]
    lays = {d: layout(order, direction, d, fetch) for d in cands}
    # one download covers every grid we might use (coarser grids are never smaller)
    last = lays[cands[-1]]
    big = Frame(dict(length=last["L"], width=last["W"], direction=direction, centre_from_inflow=last["Xc"]),
                dict(lat=first["lat0"], lon=first["lon0"]))
    res = 10.0 if big.L * big.W < 4e8 else 20.0 if big.L * big.W < 1.6e9 else 40.0
    base = Base(big.en_bbox(margin=300.0), res)
    layers = None
    for dx in cands:
        lay = lays[dx]
        frame = Frame(dict(length=lay["L"], width=lay["W"], direction=direction, centre_from_inflow=lay["Xc"]),
                      dict(lat=lay["lat0"], lon=lay["lon0"]))
        if layers is None:
            layers = synthetic_world(base, frame) if synthetic else world_layers(base, frame)
        fields, stats = build_fields(frame, base, layers, dx, lay["dz"])
        start, nz, _ = vertical(stats["zt_max"], lay["dz"])
        # steep high ground forces short time steps: the Hobart reach (kunanyi, 1133 m) at 50 m was estimated
        # at 3.0 h on points alone and was still running after 4.75 h, so mountains multiply the estimate
        h = hours(stats["nx"] * stats["ny"] * nz, lay["end_time"], lay["dz"], stats["zt_max"])
        print(f"  dx {dx:g} m: grid {stats['nx']} x {stats['ny']} x {nz}, highest ground {stats['zt_max']:.0f} m, "
              f"about {h:.1f} h")
        if h <= MAX_HOURS:
            break
    else:
        sys.exit("This area is too big or too mountainous for one run - draw a smaller area.")
    os.makedirs(outdir, exist_ok=True)
    run = f"studio_{order['id']}_{direction:03d}"
    dz = lay["dz"]
    write_static(os.path.join(outdir, f"{run}_static"), fields, frame, dx)
    vert = write_p3d(os.path.join(outdir, f"{run}_p3d"), lay, stats, dx, dz)
    np.save(os.path.join(outdir, "water.npy"), fields["water"])
    np.save(os.path.join(outdir, "zt.npy"), fields["zt"])
    warnings = []
    if dx != first["dx"]:
        warnings.append(f"Run on a {dx:g} m grid instead of {first['dx']:g} m: the terrain is too high for the finer grid "
                        "to finish in time. Draw a smaller area for a finer model.")
    if up["capped"] and up["hill_m"]:
        warnings.append(f"High ground further upwind (up to {up['hill_m']} m, {up['hill_km']:g} km away) shapes the wind "
                        f"here, but the model could only reach {fetch / 1000:.1f} km upwind. Its effect is only partly included.")
    elif up.get("standard") and stats["flattened_upwind_m"] > 80:      # (with the scan, smoothing beyond it doesn't matter)
        warnings.append(f"Hills up to {stats['flattened_upwind_m']:.0f} m high just upwind of the area were smoothed "
                        "away at the model edge. Draw the area further upwind to include them.")
    if stats["flattened_side_m"] > 120:
        warnings.append(f"Hills up to {stats['flattened_side_m']:.0f} m beside the area were smoothed away at the "
                        "model's side edges. A wider area would include them.")
    if stats["dem_share"] < 0.5 and stats["water_share"] < 0.9:
        warnings.append("Terrain data was missing for part of the area.")
    info = dict(run=run, case=run, order=order["id"], direction=direction, source=layers["source"], dx=dx, dz=dz,
                nested=False, frame=dict(lat0=frame.lat0, lon0=frame.lon0, L=frame.L, W=frame.W, Xc=frame.Xc,
                                         Yc=frame.Yc, xh=frame.xh.tolist(), yh=frame.yh.tolist()),
                zone=dict(X0=IN_FLAT + IN_RAMP, X1=frame.L - OUT_FLAT - OUT_RAMP, Y0=SIDE_RAMP, Y1=frame.W - SIDE_RAMP),
                layout={k: v for k, v in lay.items() if k not in ("lat0", "lon0")}, stats=stats, vertical=vert,
                sensors=[], inflow_profile=PROFILE, upwind=up, warnings=warnings, hours_estimate=h,
                end_time=lay["end_time"])
    json.dump(info, open(os.path.join(outdir, "case.json"), "w"), indent=1)
    print(f"{run}: wind from {direction} deg, domain {frame.L / 1000:.1f} x {frame.W / 1000:.1f} km at {dx:g} m, "
          f"{stats['nx'] * stats['ny'] * vert['nz'] / 1e6:.1f} M points, simulated {lay['end_time'] / 60:.0f} min")
    print(f"  water {stats['water_share'] * 100:.0f}%, treed {stats['tree_share'] * 100:.0f}%, "
          f"built-up {stats['urban_share'] * 100:.0f}%, terrain data {stats['dem_share'] * 100:.0f}%")
    for w_ in warnings:
        print("  note:", w_)
    if not synthetic and stats["water_share"] > 0.995 and stats["ground_max"] < 1:
        print("  note: the whole domain is open water")
    return info


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("plan", "build"):
        sys.exit(__doc__)
    try:
        order = check_order(json.load(open(sys.argv[2])))
        if sys.argv[1] == "plan":
            p = plan(order)
            print(json.dumps(dict(order=order, plan=p, hours=round(max(x["hours"] for x in p), 2))))
            return
    except ValueError as ex:
        sys.exit(f"Order not accepted: {ex}")
    try:
        build(order, int(sys.argv[3]) % 360, sys.argv[4], synthetic="--synthetic" in sys.argv)
    except ValueError as ex:
        sys.exit(f"Order not accepted: {ex}")


if __name__ == "__main__":
    main()
