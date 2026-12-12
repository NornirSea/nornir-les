#!/usr/bin/env python3
"""Build the PALM inputs for one wind direction over the Hobart reach.

The model grid is rotated so the wind always blows along +x (it enters on the left
edge and leaves on the right). Real terrain and canopy fill the middle; near the
edges the terrain is smoothly lowered to sea level so the inflow, outflow and the
cyclic north/south edges stay clean.

usage:
  build_static.py CASE OUTDIR             real data (needs rasterio + network; runs on GitHub)
  build_static.py CASE OUTDIR --synthetic made-up terrain, for testing anywhere

writes OUTDIR/<run>_static (netCDF), OUTDIR/<run>_p3d (PALM settings), OUTDIR/case.json
"""
import json, math, os, sys
import numpy as np
from scipy.io import netcdf_file

R = 6371000.0                  # sphere radius used for the local metric plane (same as the eqc CRS)
BASE_RES = 10.0                # resolution of the intermediate east/north grid, m
LAI_TREE = 2.5                 # leaf area index of a fully treed cell (open eucalypt forest)
CROWN_BASE = 0.3               # crown starts at this fraction of tree height
URBAN_H, URBAN_LAD = 10.0, 0.2 # built-up areas as a porous drag layer: height (m), leaf-area-density equivalent
LAD_MAX = 1.0
OUTFLOW_FLAT = 1500.0         # flat sea-level strip before the outflow edge, where PALM damps backflow jets
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ geometry
def ll_to_en(lat, lon, lat0, lon0):
    """lat/lon -> east/north metres on the local plane (equirectangular about lat0/lon0)."""
    e = R * np.radians(np.asarray(lon, float) - lon0) * math.cos(math.radians(lat0))
    n = R * np.radians(np.asarray(lat, float) - lat0)
    return e, n


def en_to_ll(e, n, lat0, lon0):
    lat = lat0 + np.degrees(np.asarray(n, float) / R)
    lon = lon0 + np.degrees(np.asarray(e, float) / (R * math.cos(math.radians(lat0))))
    return lat, lon


def eqc_crs(lat0, lon0):
    return f"+proj=eqc +lat_ts={lat0} +lat_0={lat0} +lon_0={lon0} +x_0=0 +y_0=0 +R={R} +units=m +no_defs"


def axes(direction_from):
    """Unit vectors (east, north) of model +x (downwind) and +y (90 deg to the left of downwind)."""
    t = math.radians(direction_from)
    xh = np.array([-math.sin(t), -math.cos(t)])
    yh = np.array([math.cos(t), -math.sin(t)])
    return xh, yh


class Frame:
    """Maps model coordinates (X along wind from the inflow edge, Y across) to local east/north."""
    def __init__(self, case, centre):
        self.lat0, self.lon0 = centre["lat"], centre["lon"]
        self.L, self.W = case["length"], case["width"]
        self.Xc, self.Yc = case["centre_from_inflow"], case["width"] / 2
        self.xh, self.yh = axes(case["direction"])

    def model_to_en(self, X, Y):
        dX, dY = np.asarray(X) - self.Xc, np.asarray(Y) - self.Yc
        return dX * self.xh[0] + dY * self.yh[0], dX * self.xh[1] + dY * self.yh[1]

    def en_to_model(self, e, n):
        e, n = np.asarray(e), np.asarray(n)
        return self.Xc + e * self.xh[0] + n * self.xh[1], self.Yc + e * self.yh[0] + n * self.yh[1]

    def en_bbox(self, margin=300.0):
        X = np.array([0, self.L, self.L, 0]); Y = np.array([0, 0, self.W, self.W])
        e, n = self.model_to_en(X, Y)
        return e.min() - margin, n.min() - margin, e.max() + margin, n.max() + margin


# ------------------------------------------------------------------ base layers
class Base:
    """North-up east/north grid. Arrays are row 0 = north edge."""
    def __init__(self, bbox, res=BASE_RES):
        self.res = res
        self.xmin, self.ymin = math.floor(bbox[0] / res) * res, math.floor(bbox[1] / res) * res
        self.xmax, self.ymax = math.ceil(bbox[2] / res) * res, math.ceil(bbox[3] / res) * res
        self.nx = int(round((self.xmax - self.xmin) / res))
        self.ny = int(round((self.ymax - self.ymin) / res))

    def sample(self, arr, e, n):
        c = np.clip(((e - self.xmin) / self.res).astype(int), 0, self.nx - 1)
        r = np.clip(((self.ymax - n) / self.res).astype(int), 0, self.ny - 1)
        return arr[r, c]


def synthetic_layers(base, frame):
    """Made-up terrain for testing: a river valley along the domain centre line, two hills, trees, a town."""
    e = base.xmin + (np.arange(base.nx) + 0.5) * base.res
    n = base.ymax - (np.arange(base.ny) + 0.5) * base.res
    E, N = np.meshgrid(e, n)
    river = np.abs(E - 0.2 * N) < 900
    dem = 150 + 0.004 * np.hypot(E, N) ** 1.0
    dem += 900 * np.exp(-((E + 8000) ** 2 + (N + 2000) ** 2) / (2 * 2500 ** 2))   # 'kunanyi'
    dem += 250 * np.exp(-((E - 4000) ** 2 + (N - 3000) ** 2) / (2 * 1200 ** 2))
    dem = np.where(river, -0.3, dem)
    dem[:40, :40] = np.nan                                                          # a gap in the 'LiDAR'
    trees = (np.sin(E / 700) * np.cos(N / 900) > 0.2) & ~river
    chm_mean = np.where(trees, 18.0 * 0.7, 0.0)
    tree_frac = np.where(trees, 0.7, 0.0)
    urban = ((np.abs(E - 1500) < 1500) & (np.abs(N) < 2500) & ~river).astype(float)
    return dict(dem=dem, water=river.astype(float), urban=urban, chm_mean=chm_mean, tree_frac=tree_frac,
                dem_fallback=np.where(np.isnan(dem), 200.0, dem), source="synthetic")


def worldcover_tiles(lon1, lat1, lon2, lat2, res=10.0):
    """ESA WorldCover 2021 (3-deg tiles named by their south-west corner) over a lon/lat box:
    yields (url, classes, transform, crs). Regional runs (res > 10 m) read it every 2nd pixel."""
    import rasterio
    from affine import Affine
    from rasterio.windows import from_bounds, Window
    f = 1 if res <= 10 else 2
    for la in range(int(math.floor(lat1 / 3) * 3), int(math.floor(lat2 / 3) * 3) + 1, 3):
        for lo in range(int(math.floor(lon1 / 3) * 3), int(math.floor(lon2 / 3) * 3) + 1, 3):
            name = f"{'S' if la < 0 else 'N'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"
            url = f"/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{name}_Map.tif"
            with rasterio.open(url) as ds:
                win = from_bounds(lon1, lat1, lon2, lat2, ds.transform).intersection(
                    Window(0, 0, ds.width, ds.height)).round_offsets().round_lengths()
                if win.width < 1 or win.height < 1:
                    continue
                shp = (max(1, int(win.height // f)), max(1, int(win.width // f)))
                lc = ds.read(1, window=win, out_shape=shp)
                tr = ds.window_transform(win) * Affine.scale(win.width / shp[1], win.height / shp[0])
                yield url, lc, tr, ds.crs


def real_layers(base, frame, log=print):
    """Download and resample the real layers onto the base grid (GitHub runner)."""
    import requests
    import rasterio
    import rasterio.windows
    from affine import Affine
    from rasterio.crs import CRS
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform_bounds, Resampling
    from rasterio.windows import from_bounds

    dst_crs = CRS.from_proj4(eqc_crs(frame.lat0, frame.lon0))
    dst_tr = from_origin(base.xmin, base.ymax, base.res, base.res)
    shape = (base.ny, base.nx)
    lon1, lat1, lon2, lat2 = transform_bounds(dst_crs, "EPSG:4326", base.xmin, base.ymin, base.xmax, base.ymax)
    log(f"area: lon {lon1:.4f}..{lon2:.4f}, lat {lat1:.4f}..{lat2:.4f}, base grid {base.nx}x{base.ny} at {base.res} m")

    def warp(src, src_tr, src_crs, how, src_nodata=None):
        out = np.full(shape, np.nan, np.float32)
        reproject(src.astype(np.float32), out, src_transform=src_tr, src_crs=src_crs, src_nodata=src_nodata,
                  dst_transform=dst_tr, dst_crs=dst_crs, dst_nodata=np.nan, resampling=how)
        return out

    # 1. GA 5 m LiDAR (bare earth), tiles of 0.05 deg from the WCS in native GDA94. Regional runs (base grid
    #    coarser than 10 m) fetch the same tiles in parallel and average each one down to about the base grid.
    WCS = "https://services.ga.gov.au/gis/services/DEM_LiDAR_5m_2025/MapServer/WCSServer"
    step, px = 0.05, 1000
    agg = 1 if base.res <= 10 else max(1, int(round(base.res / 5.0)))
    while px % agg:
        agg -= 1
    opx = px // agg
    res_deg = step / opx
    t_lon0, t_lat0 = math.floor(lon1 / step) * step, math.floor(lat1 / step) * step
    nlon, nlat = int(math.ceil((lon2 - t_lon0) / step)), int(math.ceil((lat2 - t_lat0) / step))
    mosaic = np.full((nlat * opx, nlon * opx), np.nan, np.float32)

    def lidar_tile(ij):
        i, j = ij
        b = (t_lon0 + i * step, t_lat0 + j * step, t_lon0 + (i + 1) * step, t_lat0 + (j + 1) * step)
        params = dict(service="WCS", request="GetCoverage", version="1.0.0", coverage="1", crs="EPSG:4283",
                      response_crs="EPSG:4283", bbox=",".join(f"{v:.6f}" for v in b),
                      width=px, height=px, format="GeoTIFF")
        body = b""
        for attempt in range(4):
            try:
                r = requests.get(WCS, params=params, timeout=180)
                body = r.content
                if body[:4] in (b"II*\x00", b"MM\x00*"):
                    break
            except Exception as ex:
                log(f"  LiDAR tile {i},{j} attempt {attempt + 1}: {ex}")
        if body[:4] not in (b"II*\x00", b"MM\x00*"):
            return i, j, None
        with MemoryFile(body) as mf, mf.open() as ds:
            a = ds.read(1).astype(np.float32)
            if ds.nodata is not None:
                a[a == ds.nodata] = np.nan
        a[(a < -50) | (a > 2000)] = np.nan
        a[a == 0] = np.nan              # outside its LiDAR coverage the service returns 0, not no-data
        a = a[:px, :px]
        if a.shape != (px, px):
            a = np.pad(a, ((0, px - a.shape[0]), (0, px - a.shape[1])), constant_values=np.nan)
        if agg > 1:                     # block mean of the LiDAR pixels present (blocks with under 1/4 data -> no data)
            blk = a.reshape(opx, agg, opx, agg)
            n = np.isfinite(blk).sum((1, 3))
            with np.errstate(invalid="ignore"):
                a = np.where(n >= agg * agg / 4, np.nansum(blk, (1, 3)) / np.maximum(n, 1), np.nan).astype(np.float32)
        return i, j, a

    from concurrent.futures import ThreadPoolExecutor
    got, empty = 0, 0
    with ThreadPoolExecutor(max_workers=1 if agg == 1 else 8) as pool:
        for i, j, a in pool.map(lidar_tile, [(i, j) for j in range(nlat) for i in range(nlon)]):
            if a is None:
                empty += 1
                if agg == 1:
                    log(f"  LiDAR tile {i},{j}: no data returned")
                continue
            r0 = (nlat - 1 - j) * opx            # mosaic row 0 = north
            mosaic[r0:r0 + opx, i * opx:(i + 1) * opx] = a
            got += 1
    log(f"  LiDAR: {got} of {nlat * nlon} tiles ({empty} empty), {np.isfinite(mosaic).mean() * 100:.0f}% of the mosaic has data"
        + (f", averaged {agg}x{agg}" if agg > 1 else ""))
    mos_tr = from_origin(t_lon0, t_lat0 + nlat * step, res_deg, res_deg)
    dem = warp(mosaic, mos_tr, "EPSG:4283", Resampling.average, np.nan)

    # 2. Copernicus 30 m as the fallback where there is no LiDAR
    fb = np.full(shape, np.nan, np.float32)
    cop = [(f"S{-la:02d}", f"E{lo:03d}") for la in range(math.floor(lat1), math.floor(lat2) + 1)
           for lo in range(math.floor(lon1), math.floor(lon2) + 1)]          # 1-deg tiles named by their south-west corner
    for tile, etile in cop:
        url = (f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{tile}_00_{etile}_00_DEM/"
               f"Copernicus_DSM_COG_10_{tile}_00_{etile}_00_DEM.tif")
        try:
            with rasterio.open(url) as ds:
                win = from_bounds(lon1, lat1, lon2, lat2, ds.transform).round_offsets().round_lengths()
                a = ds.read(1, window=win, boundless=True, fill_value=-9999).astype(np.float32)
                a[a < -100] = np.nan
                w = warp(a, ds.window_transform(win), ds.crs, Resampling.bilinear, np.nan)
                fb = np.where(np.isfinite(w), w, fb)
        except Exception as ex:
            log(f"  Copernicus {tile}{etile}: {ex}")
    log(f"  Copernicus fallback covers {np.isfinite(fb).mean() * 100:.0f}%")

    # 3. ESA WorldCover: water (80) and built-up (50) fractions
    #    WorldCover has no data (class 0) over open ocean away from the coast: those cells are left unknown here
    #    and decided below from the terrain (sea level = sea), not counted as land
    water = np.full(shape, np.nan, np.float32); urban = np.full(shape, np.nan, np.float32)
    for url, lc, tr, crs in worldcover_tiles(lon1, lat1, lon2, lat2, base.res):
        valid = (lc != 0).astype(np.float32)
        v_ = warp(valid, tr, crs, Resampling.average)
        w_ = warp((lc == 80).astype(np.float32), tr, crs, Resampling.average)
        u_ = warp((lc == 50).astype(np.float32), tr, crs, Resampling.average)
        with np.errstate(invalid="ignore", divide="ignore"):
            ok = np.isfinite(v_) & (v_ >= 0.5)
            water[ok] = (w_[ok] / v_[ok]); urban[ok] = (u_[ok] / v_[ok])
    log(f"  WorldCover: water {np.nanmean(water) * 100:.0f}%, built-up {np.nanmean(urban) * 100:.0f}% of the area")

    # 4. Meta/WRI 1 m canopy height, read at ~4 m from each z10 tile that touches the area
    def quadkey(x, y, z=10):
        return "".join(str(((x >> (k - 1)) & 1) + 2 * ((y >> (k - 1)) & 1)) for k in range(z, 0, -1))

    def tile_xy(lat, lon, z=10):
        nn = 2 ** z
        return (int((lon + 180) / 360 * nn),
                int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * nn))
    xa, ya = tile_xy(lat2, lon1); xb, yb = tile_xy(lat1, lon2)
    chm_mean = np.zeros(shape, np.float32); tree_frac = np.zeros(shape, np.float32)
    for tx in range(xa, xb + 1):
        for ty in range(ya, yb + 1):
            qk = quadkey(tx, ty)
            url = f"/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/dinov3_global_chm_v2_ml3/chm/{qk}.tif"
            try:
                with rasterio.open(url) as ds:
                    bb = transform_bounds("EPSG:4326", ds.crs, lon1, lat1, lon2, lat2)
                    win = from_bounds(*bb, ds.transform).intersection(
                        rasterio.windows.Window(0, 0, ds.width, ds.height)).round_offsets().round_lengths()
                    f = 4 if base.res <= 10 else max(4, int(base.res / 2.5))     # read at ~base resolution / 2.5
                    out_shape = (max(1, int(win.height // f)), max(1, int(win.width // f)))
                    a = ds.read(1, window=win, out_shape=out_shape).astype(np.float32)
                    tr = ds.window_transform(win) * Affine.scale(win.width / out_shape[1], win.height / out_shape[0])
                    m = warp(a, tr, ds.crs, Resampling.average)
                    fr = warp((a >= 3).astype(np.float32), tr, ds.crs, Resampling.average)
                    ok = np.isfinite(m)
                    chm_mean[ok] = m[ok]; tree_frac[ok] = fr[ok]
                    log(f"  canopy tile {qk}: read {out_shape[1]}x{out_shape[0]} px, median height of treed px "
                        f"{np.median(a[a >= 3]) if (a >= 3).any() else 0:.0f} m")
            except Exception as ex:
                log(f"  canopy tile {qk}: {type(ex).__name__}: {ex}")
    # cells with no land-cover data: sea where both terrain sources are missing or at sea level, otherwise land
    unk = ~np.isfinite(water)
    if unk.any():
        z = np.where(np.isfinite(dem), dem, fb)
        sea = unk & (~np.isfinite(z) | (z <= 1.0))
        water[sea] = 1.0
        log(f"  land cover: {unk.mean() * 100:.1f}% of the area had no data; {sea.mean() * 100:.1f}% of the area set to sea (terrain at sea level)")
    return dict(dem=dem, dem_fallback=fb, water=np.nan_to_num(water), urban=np.nan_to_num(urban),
                chm_mean=chm_mean, tree_frac=tree_frac, source="real")


# ------------------------------------------------------------------ model fields
def ramp(d, flat, width):
    """0 for d < flat, smooth rise to 1 over `width`, 1 beyond."""
    s = np.clip((np.asarray(d, float) - flat) / width, 0, 1)
    return s * s * (3 - 2 * s)


def build_fields(frame, base, layers, dx, dz):
    nx, ny = int(round(frame.L / dx)), int(round(frame.W / dx))
    X = (np.arange(nx) + 0.5) * dx
    Y = (np.arange(ny) + 0.5) * dx
    XX, YY = np.meshgrid(X, Y)                                  # (ny, nx), row 0 = south (PALM order)
    offs = np.array([-20.0, -10.0, 0.0, 10.0, 20.0])

    def cell_mean(arr, nan_ok=False):
        acc = np.zeros(XX.shape); cnt = np.zeros(XX.shape)
        for ox in offs:
            for oy in offs:
                e, n = frame.model_to_en(XX + ox, YY + oy)
                v = base.sample(arr, e, n).astype(float)
                good = np.isfinite(v)
                acc[good] += v[good]; cnt[good] += 1
        with np.errstate(invalid="ignore"):
            out = acc / cnt
        return out if nan_ok else np.nan_to_num(out)

    dem = cell_mean(layers["dem"], nan_ok=True)
    fb = cell_mean(layers["dem_fallback"], nan_ok=True)
    lidar_share = float(np.isfinite(dem).mean())
    dem = np.where(np.isfinite(dem), dem, fb)
    dem = np.nan_to_num(dem, nan=0.0)
    water = cell_mean(layers["water"])
    urban = cell_mean(layers["urban"])
    chm = cell_mean(layers["chm_mean"])
    tfr = cell_mean(layers["tree_frac"])

    # edges: flat sea-level strip at the inflow, smooth ramps elsewhere
    w = (ramp(XX, 1500.0, 2000.0) * ramp(frame.L - XX, OUTFLOW_FLAT, 1500.0)
         * ramp(YY, 0.0, 1500.0) * ramp(frame.W - YY, 0.0, 1500.0))
    zt = np.maximum(dem, 0.0) * w
    zt = np.where(water > 0.5, 0.0, zt)
    zt[:, :3] = 0.0; zt[:, -3:] = 0.0                    # exactly flat at the inflow and outflow edges

    # canopy: trees + built-up as porous drag, faded out with the edge weight and kept off water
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
    stats = dict(nx=nx, ny=ny, zt_max=float(zt.max()), lidar_share=lidar_share,
                 water_share=float((water > 0.5).mean()), tree_share=float((tree_lai > 0).mean()),
                 urban_share=float((urban > 0.5).mean()), canopy_levels=K,
                 lai_mean=float(lad.sum(0).mean() * dz))
    return dict(zt=zt.astype(np.float32), lad=lad, zlad=zlad.astype(np.float32), water=water.astype(np.float32),
                x=X.astype(np.float32), y=Y.astype(np.float32)), stats


def write_static(path, f, frame, dx):
    nc = netcdf_file(path, "w", version=2)
    nc.Conventions = "CF-1.7"
    nc.title = "Hobart reach LES pilot static driver"
    nc.origin_lat = float(frame.lat0); nc.origin_lon = float(frame.lon0)
    nc.origin_x = 0.0; nc.origin_y = 0.0; nc.origin_z = 0.0
    nc.rotation_angle = 0.0
    nc.createDimension("x", len(f["x"])); nc.createDimension("y", len(f["y"]))
    nc.createDimension("zlad", len(f["zlad"]))
    for name, dim, unit in (("x", ("x",), "m"), ("y", ("y",), "m"), ("zlad", ("zlad",), "m")):
        v = nc.createVariable(name, "f4", dim); v[:] = f[name]; v.units = unit
    v = nc.createVariable("zt", "f4", ("y", "x")); v._FillValue = np.float32(-9999.0)
    v.units = "m"; v.long_name = "terrain_height"; v[:] = f["zt"]
    if len(f["zlad"]) > 1:
        v = nc.createVariable("lad", "f4", ("zlad", "y", "x")); v._FillValue = np.float32(-9999.0)
        v.units = "m2 m-3"; v.long_name = "leaf_area_density"; v[:] = f["lad"]
    nc.close()


def vertical(zt_max, dz):
    """Uniform dz to well above the highest terrain, then stretched by 1.08 per level (max 100 m) to >= 2.5 km."""
    start = math.ceil((zt_max + 400.0) / dz) * dz
    top = max(start + 1000.0, 2500.0)
    n, z, d = int(start / dz), start, dz
    while z < top:
        d = min(d * 1.08, 100.0); z += d; n += 1
    n = int(math.ceil((n + 2) / 16.0)) * 16          # multigrid: nz divisible by 16
    return start, n, z


def sensor_masks(cfg, frame, dx, dz):
    out = []
    for s in cfg["sensors"]:
        e, n = ll_to_en(s["lat"], s["lon"], frame.lat0, frame.lon0)
        X, Y = frame.en_to_model(e, n)
        kmax = max(3, int(math.ceil((s["height_range"][1] + dz) / dz)))
        out.append(dict(s, X=float(X), Y=float(Y), ks=list(range(1, kmax + 1)),
                        inside=bool(0 < X < frame.L and 0 < Y < frame.W)))
    return out


def write_p3d(path, run, frame, stats, prof, sensors, dx, dz):
    start, nz, ztop = vertical(stats["zt_max"], dz)
    u10, z0, cap = prof["u10"], prof["z0"], prof["cap_height"]
    hs = [0.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 400.0, cap, 5000.0]
    us = [0.0] + [u10 * math.log(min(h, cap) / z0) / math.log(10.0 / z0) for h in hs[1:]]
    L = []
    L.append("&initialization_parameters")
    L.append(f"    nx = {stats['nx'] - 1}, ny = {stats['ny'] - 1}, nz = {nz},")
    L.append(f"    dx = {dx}, dy = {dx}, dz = {dz},")
    L.append(f"    dz_stretch_level_start = {start:.1f}, dz_stretch_factor = 1.08, dz_max = 100.0,")
    L.append("    topography = 'read_from_file',")
    L.append("    initializing_actions = 'set_constant_profiles',")
    L.append("    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",")
    L.append("    u_profile  = " + ", ".join(f"{u:.3f}" for u in us) + ",")
    L.append("    v_profile  = " + ", ".join("0.0" for _ in hs) + ",")
    L.append("    neutral = .T., omega = 0.0,")
    L.append("    roughness_length = 0.02,")
    L.append("    bc_lr = 'dirichlet/radiation', bc_ns = 'cyclic', bc_uv_t = 'neumann',")
    L.append("    call_psolver_at_all_substeps = .T.,")
    L.append("    psolver = 'multigrid', cycle_mg = 'w', mg_cycles = 2,")
    L.append("    inflow_disturbance_begin = 5, inflow_disturbance_end = 30,")
    L.append(f"    outflow_damping_factor = 0.05, outflow_damping_width = {OUTFLOW_FLAT:.1f},")
    L.append(f"    rayleigh_damping_height = {start + 300:.1f}, rayleigh_damping_factor = 0.01,")
    L.append("/")
    L.append("&plant_canopy_parameters")
    L.append("    canopy_mode = 'read_from_file', canopy_drag_coeff = 0.3,")
    L.append("/")
    L.append("&runtime_parameters")
    L.append("    end_time = 5460.0,")
    L.append("    create_disturbances = .T., dt_disturb = 20.0, disturbance_amplitude = 0.25,")
    L.append("    disturbance_level_b = 60.0, disturbance_level_t = 400.0,")
    L.append("    dt_run_control = 60.0, dt_dots = 60.0,")
    L.append("    averaging_interval = 1800.0, dt_averaging_input = 0.0,")
    # mask 1: whole-domain maps 10, 30, 50 m above ground/water, snapshots every 5 min over the last 30 min (averaged afterwards)
    L.append("    data_output_masks(1,:) = 'u', 'v', 'w',")
    L.append(f"    mask_x_loop(1,:) = {dx / 2:.1f}, {frame.L - dx / 2:.1f}, {dx:.1f},")
    L.append(f"    mask_y_loop(1,:) = {dx / 2:.1f}, {frame.W - dx / 2:.1f}, {dx:.1f},")
    L.append("    mask_k_over_surface(1,:) = 1, 2, 3,")
    L.append("    dt_domask(1) = 300.0, skip_time_domask(1) = 3600.0,")
    m = 1
    for s in sensors:
        if not s["inside"]:
            continue
        m += 1
        xs = ", ".join(f"{s['X'] + o:.1f}" for o in (-dx, 0.0, dx))
        ys = ", ".join(f"{s['Y'] + o:.1f}" for o in (-dx, 0.0, dx))
        L.append(f"    ! mask {m}: {s['name']}")
        L.append(f"    data_output_masks({m},:) = 'u', 'v', 'w',")
        L.append(f"    mask_x({m},:) = {xs},")
        L.append(f"    mask_y({m},:) = {ys},")
        L.append(f"    mask_k_over_surface({m},:) = " + ", ".join(str(k) for k in s["ks"]) + ",")
        L.append(f"    dt_domask({m}) = 2.0, skip_time_domask({m}) = 3600.0,")
        s["mask"] = m
    L.append("/")
    open(path, "w").write("\n".join(L) + "\n")
    return dict(nz=nz, stretch_start=start, top=ztop)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    synthetic = "--synthetic" in sys.argv
    case_name, outdir = args[0], args[1]
    cfg = json.load(open(os.path.join(ROOT, "cases", "cases.json")))
    case = cfg["cases"][case_name]
    dx, dz = cfg["grid"]["dx"], cfg["grid"]["dz"]
    run = f"hobart_{case_name.lower()}"
    os.makedirs(outdir, exist_ok=True)
    for k in ("length", "width"):
        if round(case[k] / dx) % 32:
            sys.exit(f"{k} {case[k]} m is not a multiple of 32 cells - the multigrid solver needs that")
    frame = Frame(case, cfg["centre"])
    base = Base(frame.en_bbox())
    print(f"{run}: wind from {case['direction']} deg, domain {frame.L / 1000:.1f} x {frame.W / 1000:.1f} km at {dx} m")
    layers = synthetic_layers(base, frame) if synthetic else real_layers(base, frame)
    fields, stats = build_fields(frame, base, layers, dx, dz)
    write_static(os.path.join(outdir, f"{run}_static"), fields, frame, dx)
    sensors = sensor_masks(cfg, frame, dx, dz)
    vert = write_p3d(os.path.join(outdir, f"{run}_p3d"), run, frame, stats, cfg["inflow_profile"], sensors, dx, dz)
    np.save(os.path.join(outdir, "water.npy"), fields["water"])
    info = dict(run=run, case=case_name, direction=case["direction"], source=layers["source"], dx=dx, dz=dz,
                frame=dict(lat0=frame.lat0, lon0=frame.lon0, L=frame.L, W=frame.W, Xc=frame.Xc, Yc=frame.Yc,
                           xh=frame.xh.tolist(), yh=frame.yh.tolist()),
                stats=stats, vertical=vert, sensors=sensors, inflow_profile=cfg["inflow_profile"])
    json.dump(info, open(os.path.join(outdir, "case.json"), "w"), indent=1)
    print(f"  grid {stats['nx']} x {stats['ny']} x {vert['nz']} = {stats['nx'] * stats['ny'] * vert['nz'] / 1e6:.1f} M points; "
          f"top {vert['top']:.0f} m, uniform dz to {vert['stretch_start']:.0f} m")
    print(f"  terrain max {stats['zt_max']:.0f} m; LiDAR covers {stats['lidar_share'] * 100:.0f}% of cells; "
          f"water {stats['water_share'] * 100:.0f}%, treed {stats['tree_share'] * 100:.0f}%, built-up {stats['urban_share'] * 100:.0f}%; "
          f"canopy levels {stats['canopy_levels']}, mean LAI {stats['lai_mean']:.2f}")
    for s in sensors:
        print(f"  sensor {s['name']:20s} model x {s['X'] / 1000:6.2f} km, y {s['Y'] / 1000:6.2f} km, "
              f"levels {s['ks']}" + ("" if s["inside"] else "  OUTSIDE DOMAIN"))
    if not synthetic:          # stop here, before hours of PALM, if the real data clearly didn't arrive
        problems = []
        if stats["zt_max"] < 150:
            problems.append(f"highest terrain only {stats['zt_max']:.0f} m")
        if not 0.05 < stats["water_share"] < 0.7:
            problems.append(f"water share {stats['water_share'] * 100:.0f}%")
        if stats["tree_share"] < 0.02:
            problems.append(f"treed share {stats['tree_share'] * 100:.1f}%")
        if any(s["inside"] and s["X"] > frame.L - OUTFLOW_FLAT for s in sensors):
            problems.append("a sensor is inside the outflow damping zone")
        if any(not s["inside"] for s in sensors):
            problems.append("a sensor is outside the domain")
        if stats["lidar_share"] < 0.3:
            print(f"  warning: LiDAR covers only {stats['lidar_share'] * 100:.0f}% (rest from Copernicus)")
        if problems:
            sys.exit("Inputs look wrong: " + "; ".join(problems))


if __name__ == "__main__":
    main()
