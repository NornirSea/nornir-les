#!/usr/bin/env python3
"""Build PALM inputs for a nested case: a coarse root grid over the ranges and a finer child grid over the reach.

New inputs compared with build_static.py:
  - buildings: LIST building polygons, heights from the LIST 2 m LiDAR height model (data/list_chm_hobart.tif);
               represented as drag from their real frontal area (they are smaller than the 50 m cells)
  - trees:     LIST LiDAR heights outside buildings (Meta/WRI canopy heights where LIST has no data)
  - Tasman Bridge: deck and piers as drag from their frontal area, from its surveyed centreline
  - ground roughness by land type (ESA WorldCover) as a z0 field
  - nesting: the root grid reaches far enough upwind to include the ranges

usage:
  build_nested.py CASE OUTDIR                real data (GitHub runner)
  build_nested.py CASE OUTDIR --synthetic    made-up data, for testing anywhere
writes OUTDIR/<run>_static, <run>_static_N02, <run>_p3d, <run>_p3d_N02, case.json, water.npy, water_N02.npy
"""
import json, math, os, sys
import numpy as np
from scipy.io import netcdf_file
from matplotlib.path import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs
import ekman

ROOT = bs.ROOT
LIST_CHM = os.path.join(ROOT, "data", "list_chm_hobart.tif")
# roughness length by ESA WorldCover class (m); trees and buildings also get explicit drag
Z0 = {10: 0.10, 20: 0.20, 30: 0.04, 40: 0.05, 50: 0.30, 60: 0.01, 70: 0.001, 80: 0.0002, 90: 0.05, 95: 0.30, 100: 0.03}
Z0_EDGE = 0.01
CD_CANOPY = 0.3          # canopy_drag_coeff given to PALM
CD_BUILDING = 0.8        # effective drag of buildings (sheltered by neighbours)
CD_BRIDGE = 1.5          # bluff deck and piers
SMALL_BUILDING = 400.0   # m2: smaller buildings are placed at their centre, larger ones spread over their footprint
LAI_TREE, CROWN_BASE, LAD_MAX = 2.5, 0.3, 2.0


# ------------------------------------------------------------------ geometry
class Dom:
    """One PALM domain inside the root frame: cells at x0 + (i+0.5)dx along wind, y0 + (j+0.5)dx across."""
    def __init__(self, frame, x0, y0, length, width, dx, dz):
        self.f, self.x0, self.y0, self.L, self.W, self.dx, self.dz = frame, x0, y0, length, width, dx, dz
        self.nx, self.ny = int(round(length / dx)), int(round(width / dx))

    def centres(self):
        X = self.x0 + (np.arange(self.nx) + 0.5) * self.dx
        Y = self.y0 + (np.arange(self.ny) + 0.5) * self.dx
        return np.meshgrid(X, Y)                  # (ny, nx), row 0 = south

    def cell_of(self, X, Y):
        i = np.floor((np.asarray(X) - self.x0) / self.dx).astype(int)
        j = np.floor((np.asarray(Y) - self.y0) / self.dx).astype(int)
        ok = (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny)
        return i, j, ok


def root_frame(c, centre):
    p = c["parent"]
    fr = bs.Frame(dict(direction=c["direction"], length=p["length"], width=p["width"],
                       centre_from_inflow=p["centre_from_inflow"]), centre)
    fr.Yc = p.get("centre_from_side", p["width"] / 2)
    return fr


# ------------------------------------------------------------------ extra inputs
def z0_layer(base, frame, synthetic, layers):
    if synthetic:
        cls = np.where(layers["water"] > 0.5, 80, np.where(layers["urban"] > 0.5, 50,
                       np.where(layers["tree_frac"] > 0.3, 10, 30)))
        lnz = np.log(np.vectorize(Z0.get)(cls).astype(float))
        return lnz
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform_bounds, Resampling
    from rasterio.windows import from_bounds
    dst_crs = CRS.from_proj4(bs.eqc_crs(frame.lat0, frame.lon0))
    lon1, lat1, lon2, lat2 = transform_bounds(dst_crs, "EPSG:4326", base.xmin, base.ymin, base.xmax, base.ymax)
    lut = np.full(256, Z0[30], np.float32)
    for k, v in Z0.items():
        lut[k] = v
    out = np.full((base.ny, base.nx), np.nan, np.float32)
    for url, lc, tr, crs in bs.worldcover_tiles(lon1, lat1, lon2, lat2, base.res):
        o = np.full((base.ny, base.nx), np.nan, np.float32)
        reproject(np.log(lut[lc]), o, src_transform=tr, src_crs=crs, src_nodata=np.nan,
                  dst_transform=from_origin(base.xmin, base.ymax, base.res, base.res), dst_crs=dst_crs,
                  dst_nodata=np.nan, resampling=Resampling.average)
        ok = np.isfinite(o); out[ok] = o[ok]
    return np.where(np.isfinite(out), out, math.log(Z0[30]))


def fetch_buildings(frame, bbox_ll, log=print):
    """LIST Building Polygons 2D (ArcGIS REST), paged by OBJECTID. Returns list of (ring lon/lat arrays, MEAN_HGT).
    Asks the LIST open-data service first; if that is down, the same building layer in the LIST topographic service."""
    import requests, hashlib, pickle, tempfile, time
    sources = [("LIST open data", "https://services.thelist.tas.gov.au/arcgis/rest/services/Public/OpenDataWFS/MapServer/13/query", 4),
               ("LIST topography", "https://services.thelist.tas.gov.au/arcgis/rest/services/Public/TopographyAndRelief/MapServer/35/query", 8)]
    env = ",".join(f"{v:.5f}" for v in bbox_ll)
    # the same area is asked for again by the next stage of a run: keep the answer on disk and reuse it
    cache = os.path.join(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir(),
                         "list_buildings_" + hashlib.sha1(env.encode()).hexdigest()[:16] + ".pkl")
    if os.path.exists(cache):
        try:
            out = pickle.load(open(cache, "rb"))
            log(f"  LIST buildings: {len(out)} polygons (saved copy from an earlier stage)")
            return out
        except Exception:
            pass
    for name, url, tries in sources:
        out, last, ok = [], -1, True
        while True:
            prm = dict(where=f"OBJECTID>{last}", geometry=env, geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326,
                       spatialRel="esriSpatialRelIntersects", outFields="OBJECTID,MEAN_HGT", orderByFields="OBJECTID ASC",
                       resultRecordCount=2000, f="geojson")
            js = None
            for attempt in range(tries):       # a service can answer with an error page for a while: wait and retry
                try:
                    js = requests.get(url, params=prm, timeout=120).json()
                    if "error" in js and "features" not in js:
                        raise ValueError(str(js["error"])[:200])
                    break
                except Exception as ex:
                    js = None
                    wait = min(120, 5 * 2 ** attempt)
                    log(f"  buildings ({name}) page after {last}: {ex}; trying again in {wait} s")
                    time.sleep(wait)
            if js is None:
                ok = False
                break
            feats = js.get("features", [])
            if not feats:                       # pages until an empty answer, whatever page size the service allows
                break
            for ft in feats:
                g = ft.get("geometry") or {}
                polys = g.get("coordinates", [])
                if g.get("type") == "Polygon":
                    polys = [polys]
                for poly in polys:
                    if poly:
                        out.append((np.asarray(poly[0], float), ft["properties"].get("MEAN_HGT")))
                last = max(last, ft["properties"]["OBJECTID"])
        if ok:
            log(f"  LIST buildings: {len(out)} polygons (from {name})")
            try:
                pickle.dump(out, open(cache, "wb"))
            except OSError:
                pass
            return out
        log(f"  buildings: {name} did not answer properly; trying the next source")
    raise RuntimeError("no LIST buildings service answered properly (both tried, about 10 minutes)")


def poly_metrics(ring_ll, frame):
    e, n = bs.ll_to_en(ring_ll[:, 1], ring_ll[:, 0], frame.lat0, frame.lon0)
    a = 0.5 * abs(np.dot(e[:-1], n[1:]) - np.dot(e[1:], n[:-1]))
    return e, n, a, e.mean(), n.mean()


def building_heights(polys, frame, synthetic, log=print):
    """Height of each building: mean LiDAR height of its footprint pixels (>= 2 m); LIST MEAN_HGT or 5 m if none."""
    if synthetic:
        return np.array([h if h else 7.0 for _, h in polys], float), None
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_geom
    with rasterio.open(LIST_CHM) as ds:
        a = ds.read(1)
        tr, crs = ds.transform, ds.crs
    if not polys:                          # eg a test circle over open sea: no buildings, an empty building mask
        log("  building heights: no buildings")
        return np.zeros(0, float), (a, tr, crs, np.zeros(a.shape, np.uint8))
    shapes = []
    for k, (ring, _) in enumerate(polys):
        g = transform_geom("EPSG:4326", crs, {"type": "Polygon", "coordinates": [ring.tolist()]})
        shapes.append((g, k + 1))
    ids = rasterize(shapes, out_shape=a.shape, transform=tr, fill=0, dtype="int32", all_touched=False)
    valid = (a != 255) & (ids > 0)
    h = a.astype(np.float32) / 2.0
    use = valid & (h >= 2.0)
    s = np.bincount(ids[use], weights=h[use], minlength=len(polys) + 1)
    c = np.bincount(ids[use], minlength=len(polys) + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        lid = np.where(c > 0, s / c, np.nan)[1:]
    meta = np.array([hh if hh else np.nan for _, hh in polys], float)
    H = np.where(np.isfinite(lid), lid, np.where(np.isfinite(meta), meta, 5.0))
    H = np.clip(H, 2.5, 120.0)
    log(f"  building heights: from LiDAR {np.isfinite(lid).mean() * 100:.0f}%, median {np.median(H):.1f} m, "
        f"tallest {H.max():.0f} m")
    # building mask (slightly dilated) for separating trees from buildings
    bmask = rasterize([(g, 1) for g, _ in shapes], out_shape=a.shape, transform=tr, fill=0, dtype="uint8", all_touched=True)
    return H, (a, tr, crs, bmask)


def list_trees(base, frame, chm_pack, layers, log=print):
    """Replace the Meta/WRI canopy with LIST LiDAR trees (outside buildings) wherever LIST has data."""
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling
    a, tr, crs, bmask = chm_pack
    h = a.astype(np.float32) / 2.0
    valid = (a != 255).astype(np.float32)
    tree = ((a != 255) & (h >= 3.0) & (bmask == 0)).astype(np.float32)
    dst_crs = CRS.from_proj4(bs.eqc_crs(frame.lat0, frame.lon0))
    dtr = from_origin(base.xmin, base.ymax, base.res, base.res)
    out = {}
    for name, src in (("valid", valid), ("frac", tree), ("hsum", tree * h)):
        o = np.full((base.ny, base.nx), np.nan, np.float32)
        reproject(src, o, src_transform=tr, src_crs=crs, dst_transform=dtr, dst_crs=dst_crs, dst_nodata=np.nan,
                  resampling=Resampling.average)
        out[name] = np.nan_to_num(o)
    use = out["valid"] > 0.5
    layers["tree_frac"] = np.where(use, out["frac"], layers["tree_frac"])
    layers["chm_mean"] = np.where(use, out["hsum"], layers["chm_mean"])
    log(f"  LIST LiDAR trees cover {use.mean() * 100:.0f}% of the area (Meta/WRI canopy used elsewhere)")


def synthetic_buildings(frame):
    rng = np.random.default_rng(3)
    polys = []
    for _ in range(3000):
        e, n = rng.uniform(-3000, 3000), rng.uniform(-4000, 4000)
        s = rng.choice([8, 12, 30])
        ring = np.array([[e, n], [e + s, n], [e + s, n + s], [e, n + s], [e, n]])
        lat, lon = bs.en_to_ll(ring[:, 0], ring[:, 1], frame.lat0, frame.lon0)
        polys.append((np.column_stack([lon, lat]), None))
    return polys


# ------------------------------------------------------------------ bridge
def bridge_drag(dom, frame, levels_top, chm_pack, log=print):
    """Frontal area (m2) per cell and level of the Tasman Bridge deck and piers, for this wind direction."""
    b = json.load(open(os.path.join(ROOT, "cases", "tasman_bridge.json")))
    ll = np.asarray(b["line"], float)
    e, n = bs.ll_to_en(ll[:, 1], ll[:, 0], frame.lat0, frame.lon0)
    seg = np.hypot(np.diff(e), np.diff(n)); s_nodes = np.concatenate([[0], np.cumsum(seg)]); Ltot = s_nodes[-1]
    ds = 5.0
    s = np.arange(ds / 2, Ltot, ds)
    pe, pn = np.interp(s, s_nodes, e), np.interp(s, s_nodes, n)
    k = np.clip(np.searchsorted(s_nodes, s) - 1, 0, len(seg) - 1)
    te, tn = np.diff(e)[k] / seg[k], np.diff(n)[k] / seg[k]                 # deck direction
    wind = -np.array([math.sin(math.radians(frame_dir(frame))), math.cos(math.radians(frame_dir(frame)))])
    across = np.abs(te * wind[1] - tn * wind[0])                             # |sin(angle deck vs wind)|
    # deck top profile: LiDAR along the line if it looks like a bridge, otherwise the published profile
    apex = 0.62 * Ltot
    prof_top = np.where(s < apex, b["end_height"] + (b["deck_top_max"] - b["end_height"]) * s / apex,
                        b["end_height"] + (b["deck_top_max"] - b["end_height"]) * (Ltot - s) / (Ltot - apex))
    top = prof_top
    if chm_pack is not None:
        from rasterio.warp import transform as wtransform
        a, tr, crs, _ = chm_pack
        lat, lon = bs.en_to_ll(pe, pn, frame.lat0, frame.lon0)
        xs, ys = wtransform("EPSG:4326", crs, lon.tolist(), lat.tolist())
        inv = ~tr
        cols = np.array([int((inv * (x, y))[0]) for x, y in zip(xs, ys)]); rows = np.array([int((inv * (x, y))[1]) for x, y in zip(xs, ys)])
        ok = (rows >= 0) & (rows < a.shape[0]) & (cols >= 0) & (cols < a.shape[1])
        v = np.full(len(s), np.nan)
        v[ok] = a[rows[ok], cols[ok]].astype(float) / 2.0
        v[v >= 127] = np.nan
        good = np.isfinite(v) & (v > 5)
        if good.mean() > 0.6 and np.nanmax(v) > 30 and np.nanmax(v) < 80:
            top = np.where(good, v, prof_top)
            log(f"  bridge deck from LiDAR: highest {np.nanmax(v):.0f} m over {good.mean() * 100:.0f}% of its length")
        else:
            log(f"  bridge deck: LiDAR heights not usable ({good.mean() * 100:.0f}% valid) - published profile used")
    under = np.maximum(top - b["deck_depth"], 0.0)
    X, Y = frame.en_to_model(pe, pn)
    i, j, ok = dom.cell_of(X, Y)
    nlev = len(levels_top)
    fa = np.zeros((nlev, dom.ny, dom.nx))
    z_lo = np.concatenate([[0.0], levels_top[:-1]])
    for kk in range(nlev):
        ov = np.clip(np.minimum(top, levels_top[kk]) - np.maximum(under, z_lo[kk]), 0, None)     # deck
        np.add.at(fa[kk], (j[ok], i[ok]), (ov * ds * np.maximum(across, 0.15))[ok])
    # piers: every pier_spacing outside the navigation span
    nav0, nav1 = apex - b["nav_span_length"] / 2, apex + b["nav_span_length"] / 2
    sp = np.arange(b["pier_spacing"], Ltot - 1, b["pier_spacing"])
    sp = sp[(sp < nav0) | (sp > nav1)]
    pe2, pn2 = np.interp(sp, s, pe), np.interp(sp, s, pn)
    u2 = np.interp(sp, s, under)
    X2, Y2 = frame.en_to_model(pe2, pn2)
    i2, j2, ok2 = dom.cell_of(X2, Y2)
    for kk in range(nlev):
        ov = np.clip(np.minimum(u2, levels_top[kk]) - z_lo[kk], 0, None)
        np.add.at(fa[kk], (j2[ok2], i2[ok2]), (ov * b["pier_width"])[ok2])
    return fa, dict(length=float(Ltot), piers=int(len(sp)), top_max=float(np.nanmax(top)), cells=int((fa.sum(0) > 0).sum()))


def frame_dir(frame):
    return (math.degrees(math.atan2(-frame.xh[0], -frame.xh[1])) + 360) % 360


# ------------------------------------------------------------------ domain fields
def build_domain(dom, base, layers, lnz0, bld, taper, chm_pack, log=print):
    f, dx, dz = dom.f, dom.dx, dom.dz
    XX, YY = dom.centres()
    n_off = max(3, int(round(dx / 10)))
    offs = (np.arange(n_off) + 0.5) * dx / n_off - dx / 2

    def cell_mean(arr, nan_ok=False):
        acc = np.zeros(XX.shape); cnt = np.zeros(XX.shape)
        for ox in offs:
            for oy in offs:
                e, n = f.model_to_en(XX + ox, YY + oy)
                v = base.sample(arr, e, n).astype(float)
                g = np.isfinite(v); acc[g] += v[g]; cnt[g] += 1
        with np.errstate(invalid="ignore"):
            out = acc / cnt
        return out if nan_ok else np.nan_to_num(out)

    dem = cell_mean(layers["dem"], True); fb = cell_mean(layers["dem_fallback"], True)
    lidar_share = float(np.isfinite(dem).mean())
    dem = np.nan_to_num(np.where(np.isfinite(dem), dem, fb))
    water = cell_mean(layers["water"]); chm = cell_mean(layers["chm_mean"]); tfr = cell_mean(layers["tree_frac"])
    lnz = cell_mean(lnz0)
    if taper:
        w = (bs.ramp(XX, 1500.0, 2000.0) * bs.ramp(f.L - XX, bs.OUTFLOW_FLAT, 1500.0)
             * bs.ramp(YY, 0.0, 1500.0) * bs.ramp(f.W - YY, 0.0, 1500.0))
    else:
        w = np.ones_like(XX)
    zt = np.maximum(dem, 0.0) * w
    lake = (water > 0.5) & (dem > 5.0)              # inland water above sea level (mountain lakes, dams): keeps its surface height
    zt = np.where((water > 0.5) & ~lake, 0.0, zt)
    if taper:
        zt[:, :3] = 0.0; zt[:, -3:] = 0.0
    z0 = np.exp(w * lnz + (1 - w) * math.log(Z0_EDGE))
    z0 = np.where(water > 0.5, Z0[80], z0)
    z0 = np.minimum(z0, 0.4 * dz / 2)
    land = (water <= 0.5) * w

    # vertical levels for canopy-type drag
    H_top = 0.0
    th = np.clip(np.where(tfr > 0.05, chm / np.maximum(tfr, 1e-6), 0.0), 0, 60)
    tree_lai = tfr * LAI_TREE * land; tree_lai[th < 3] = 0.0
    if (tree_lai > 0).any():
        H_top = max(H_top, float(th[tree_lai > 0].max()))
    bH = bld["H"]; H_top = max(H_top, float(bH.max()) if len(bH) else 0.0, 56.0)
    K = int(math.ceil(H_top / dz))
    levels_top = (np.arange(K) + 1) * dz
    z_lo = levels_top - dz
    fa = np.zeros((K, dom.ny, dom.nx))                    # frontal area (m2) of buildings per cell and level
    # small buildings: whole frontal area in the cell of their centre
    small = bld["A"] < SMALL_BUILDING
    Xb, Yb = f.en_to_model(bld["E"], bld["N"])
    ib, jb, okb = dom.cell_of(Xb, Yb)
    sel = small & okb
    for k in range(K):
        ov = np.clip(np.minimum(bH[sel], levels_top[k]) - z_lo[k], 0, None)
        np.add.at(fa[k], (jb[sel], ib[sel]), np.sqrt(bld["A"][sel]) * ov)
    # large buildings: spread over sample points across their footprint
    for e_pts, n_pts, A, H in bld["large"]:
        Xp, Yp = f.en_to_model(e_pts, n_pts)
        ip, jp, okp = dom.cell_of(Xp, Yp)
        if not okp.any():
            continue
        share = math.sqrt(A) / len(e_pts)
        for k in range(K):
            ov = max(0.0, min(H, levels_top[k]) - z_lo[k])
            if ov > 0:
                np.add.at(fa[k], (jp[okp], ip[okp]), share * ov)
    fa *= w[None]                                        # fade out at the root's edges
    fb_, binfo = bridge_drag(dom, f, levels_top, chm_pack, log)
    lad = np.zeros((K + 1, dom.ny, dom.nx), np.float32)
    vol = dx * dx * dz
    lad[1:] += (fa * CD_BUILDING / CD_CANOPY / vol).astype(np.float32)
    lad[1:] += (fb_ * CD_BRIDGE / CD_CANOPY / vol).astype(np.float32)
    for k in range(K):
        lo, hi = CROWN_BASE * th, th
        ov = np.clip(np.minimum(hi, levels_top[k]) - np.maximum(lo, z_lo[k]), 0, None)
        with np.errstate(invalid="ignore", divide="ignore"):
            tl = np.where(hi - lo > 0, tree_lai / np.maximum(hi - lo, 1e-6), 0.0)
        lad[k + 1] += (tl * ov / dz).astype(np.float32)
    lad = np.minimum(lad, LAD_MAX)
    # drop empty top levels
    while lad.shape[0] > 2 and not lad[-1].any():
        lad = lad[:-1]
    zlad = np.arange(lad.shape[0]) * dz; zlad[1:] -= 0.5 * dz
    # (23 Dec) the ground along each edge of the grid: the nesting set-up has crashed when a 50 m grid's edge crossed high ground
    e3 = 3
    edges = dict(upwind=float(zt[:, :e3].max()), downwind=float(zt[:, -e3:].max()), side0=float(zt[:e3, :].max()), side1=float(zt[-e3:, :].max()))
    stats = dict(nx=dom.nx, ny=dom.ny, zt_max=float(zt.max()), edges=edges, lidar_share=lidar_share,
                 water_share=float((water > 0.5).mean()), lake_cells=int(lake.sum()), lake_max_height=float(dem[lake].max()) if lake.any() else 0.0, tree_share=float((tree_lai > 0).mean()),
                 building_cells=int((fa.sum(0) > 0).sum()), building_frontal_m2=float(fa.sum()),
                 bridge=binfo, canopy_levels=int(lad.shape[0] - 1),
                 z0_land_median=float(np.median(z0[water <= 0.5])) if (water <= 0.5).any() else None)
    X1 = (np.arange(dom.nx) + 0.5) * dx; Y1 = (np.arange(dom.ny) + 0.5) * dx
    # surface class for the land-surface model (thermal cases): 0 water, 1 grass/open land (trees are the canopy above it),
    # 2 paved (town, and under buildings)
    urban = cell_mean(layers["urban"]) if "urban" in layers else np.zeros_like(water)
    surf = np.where(water > 0.5, 0, np.where((urban > 0.5) | (fa.sum(0) > 0), 2, 1)).astype(np.int8)
    stats["paved_share"] = float((surf == 2).mean())
    return dict(zt=zt.astype(np.float32), z0=z0.astype(np.float32), lad=lad, zlad=zlad.astype(np.float32),
                water=water.astype(np.float32), surf=surf, x=X1.astype(np.float32), y=Y1.astype(np.float32)), stats


def write_static(path, fl, frame, thermal=None):
    nc = netcdf_file(path, "w", version=2)
    nc.Conventions = "CF-1.7"; nc.title = "Hobart LES nested-case static driver"
    nc.origin_lat = float(frame.lat0); nc.origin_lon = float(frame.lon0)
    nc.origin_x = 0.0; nc.origin_y = 0.0; nc.origin_z = 0.0; nc.rotation_angle = 0.0
    nc.createDimension("x", len(fl["x"])); nc.createDimension("y", len(fl["y"])); nc.createDimension("zlad", len(fl["zlad"]))
    for name in ("x", "y", "zlad"):
        v = nc.createVariable(name, "f4", (name,)); v[:] = fl[name]; v.units = "m"
    for name, unit, ln in (("zt", "m", "terrain_height"), ("z0", "m", "roughness_length")):
        v = nc.createVariable(name, "f4", ("y", "x")); v._FillValue = np.float32(-9999.0); v.units = unit; v.long_name = ln
        v[:] = fl[name]
    v = nc.createVariable("lad", "f4", ("zlad", "y", "x")); v._FillValue = np.float32(-9999.0)
    v.units = "m2 m-3"; v.long_name = "leaf_area_density"; v[:] = fl["lad"]
    if thermal:            # surface types for PALM's land-surface model; exactly one of vegetation/pavement/water per cell
        sf = fl["surf"]
        for name, ln, val in (("vegetation_type", "vegetation_type_classification", np.where(sf == 1, 3, -127)),   # 3 short grass
                              ("pavement_type", "pavement_type_classification", np.where(sf == 2, 1, -127)),      # 1 asphalt/concrete
                              ("water_type", "water_type_classification", np.where(sf == 0, 3, -127)),            # 3 ocean (estuary)
                              ("soil_type", "soil_type_classification", np.where(sf > 0, 2, -127))):              # 2 medium soil
            v = nc.createVariable(name, "b", ("y", "x")); v._FillValue = np.int8(-127); v.units = "1"; v.long_name = ln
            if name == "soil_type": v.lod = np.int32(1)
            v[:] = val.astype(np.int8)
        nc.createDimension("nwater_pars", 7)
        wp = np.full((7,) + sf.shape, -9999.0, np.float32); wp[0][sf == 0] = thermal["water_temperature"]
        v = nc.createVariable("water_pars", "f4", ("nwater_pars", "y", "x")); v._FillValue = np.float32(-9999.0)
        v.units = "1"; v.long_name = "water_parameters"; v[:] = wp
    nc.close()


# ------------------------------------------------------------------ namelists
def profile_lines(prof, turning=None):
    """Inflow wind profile. With `turning` (dict with latitude) the wind turns and strengthens with height
    as in a real (Ekman) boundary layer, driven by an upper (geostrophic) wind; otherwise a log law, one direction."""
    if turning:
        hs = [0.0, 2.0, 5.0, 10.0, 20.0, 35.0, 50.0, 75.0, 100.0, 150.0, 200.0, 300.0, 400.0, 500.0, 600.0,
              800.0, 1000.0, 1250.0, 1500.0, 2000.0, 3000.0, 5000.0]
        p = ekman.profile(prof["u10"], prof["z0"], turning["latitude"], hs)
        lines = ["    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",",
                 "    u_profile  = " + ", ".join(f"{u:.3f}" for u in p["u"]) + ",",
                 "    v_profile  = " + ", ".join(f"{v:.3f}" for v in p["v"]) + ","]
        return lines, p
    if prof.get("points"):
        # measured shape: log law up to the first point, then straight lines between [height m, speed / u10,
        # direction offset deg (negative = backed, from the surface direction)], constant above the last point
        u10, z0 = prof["u10"], prof["z0"]; pts = sorted(prof["points"])
        hs = [0.0, 2.0, 5.0, 10.0, 20.0, 50.0] + [p[0] for p in pts] + [5000.0]
        def at(h):
            if h <= pts[0][0]:
                return (u10 * math.log(max(h, 1e-3) / z0) / math.log(10.0 / z0) if h > 0 else 0.0), 0.0
            for (z1, r1, d1), (z2, r2, d2) in zip(pts, pts[1:]):
                if h <= z2:
                    t = (h - z1) / (z2 - z1); return u10 * (r1 + t * (r2 - r1)), d1 + t * (d2 - d1)
            return u10 * pts[-1][1], pts[-1][2]
        sp = [at(h) for h in hs]
        us = [U * math.cos(math.radians(d)) for U, d in sp]; vs = [-U * math.sin(math.radians(d)) for U, d in sp]
        return ["    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",",
                "    u_profile  = " + ", ".join(f"{u:.3f}" for u in us) + ",",
                "    v_profile  = " + ", ".join(f"{v:.3f}" for v in vs) + ","], None
    u10, z0, cap = prof["u10"], prof["z0"], prof["cap_height"]
    hs = [0.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 400.0, cap, 5000.0]
    us = [0.0] + [u10 * math.log(min(h, cap) / z0) / math.log(10.0 / z0) for h in hs[1:]]
    return ["    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",",
            "    u_profile  = " + ", ".join(f"{u:.3f}" for u in us) + ",",
            "    v_profile  = " + ", ".join("0.0" for _ in hs) + ","], None


def thermal_lines(th):
    if not th:
        return []
    return ["&land_surface_parameters",
            "    soil_temperature = " + ", ".join(f"{th['soil_temperature'] - d:.2f}" for d in (0, 0, 0.2, 0.5, 1, 1.5, 2, 3)) + ",",
            f"    deep_soil_temperature = {th['soil_temperature'] - 3.5:.2f},",
            "    soil_moisture = 0.25, 0.25, 0.25, 0.26, 0.27, 0.28, 0.29, 0.30,",
            "/",
            "&radiation_parameters", "    radiation_scheme = 'clear-sky', dt_radiation = 60.0,", "/"]


def stg_profiles(path, nz, dz, start, u10, stg, plines):
    """STG_PROFILES for PALM's synthetic turbulence generator (outer model only), from PALM's own neutral
    parametrisation (synthetic_turbulence_generator_mod: parametrize_turbulence) with the friction velocity
    of wind coming off open water. Line format (one header line, then k = 0..nz):
    zu, luy, luz, tu, lvy, lvz, tv, lwy, lwz, tw, r11, r21, r22, r31, r32, r33, d1, d2, d3, d5
    d1, d2 are the MEAN INFLOW WIND (u, v) at each level: PALM copies them into mean_inflow_profiles and then
    u_init/v_init (stg_init, PALM 25.10.1), replacing the namelist profile. They must be the same wind as
    u_profile / v_profile (plines), or the inflow edge feeds in the wrong wind (0.0 here made SSE_N run backwards).
    d3 (temperature, not used by PALM) and d5 (initial SGS energy, max taken) stay 0."""
    # the namelist profile, interpolated linearly to each level as PALM does for u_init / v_init
    get = lambda key: [float(x) for x in next(l for l in plines if l.strip().startswith(key)).split("=")[1].strip().rstrip(",").split(",")]
    ph, pu, pv = get("uv_heights"), get("u_profile"), get("v_profile")
    def wind(z):
        if z <= ph[0]: return pu[0], pv[0]
        for k in range(1, len(ph)):
            if z <= ph[k]:
                t = (z - ph[k - 1]) / (ph[k] - ph[k - 1]); return pu[k - 1] + t * (pu[k] - pu[k - 1]), pv[k - 1] + t * (pv[k] - pv[k - 1])
        return pu[-1], pv[-1]
    zi = stg["bl_depth"]; us = 0.4 * u10 / math.log(10.0 / stg["z0"])
    # model levels: uniform dz, stretched by 1.08 per level above `start` up to 120 m (as in the namelist)
    zw = [0.0]; d = dz
    while len(zw) < nz + 2:
        if zw[-1] >= start: d = min(d * 1.08, 120.0)
        zw.append(zw[-1] + d)
    zu = [-dz / 2] + [(zw[k - 1] + zw[k]) / 2 for k in range(1, nz + 2)]
    rows = []
    def at(z):
        zz = min(max(z, dz / 2), zi) / zi
        r11 = us ** 2 * (5.0 - 4.0 * zz); r22 = us ** 2 * (2.0 - zz)
        r33 = us ** 2 * (1.5 * zz ** (2 / 3) * math.exp(-2 * zz) + 1.7 - zz)
        r31 = -us ** 2 * (1.0 - zz); r32 = 0.0; r21 = 0.5 * (r31 + r32)
        t = min(1800.0, 3.33 * zz * (1 - 0.67 * zz) / us * zi)
        lat = min(math.sqrt(r22) * t, zi); vert = min(math.sqrt(r33) * t, zi)
        return r11, r21, r22, r31, r32, r33, t, lat, vert
    top = at(zi)
    for k in range(nz + 1):
        z = zu[max(k, 1)]
        r11, r21, r22, r31, r32, r33, t, lat, vert = at(z)
        if z > zi:      # fade out above the turbulent layer, as PALM's blending does
            f = math.exp(-9.3 * (z - zi) / max(top[8], 100.0))
            r11, r21, r22, r31, r33 = [max(v * f, 1e-10) if v > 0 else min(v * f, -1e-10) for v in (r11, r21, r22, r31, r33)]
        lat = max(lat, 100.0); vert = max(vert, dz)
        mu, mv = wind(max(z, 0.0)) if k > 0 else (0.0, 0.0)          # k = 0 is below the ground: no wind
        rows.append(f"{z:10.2f} {lat:9.2f} {vert:9.2f} {t:9.2f} {lat:9.2f} {vert:9.2f} {t:9.2f} {lat:9.2f} {vert:9.2f} {t:9.2f} "
                    f"{r11:12.6e} {r21:12.6e} {r22:12.6e} {r31:12.6e} {r32:12.6e} {r33:12.6e} {mu:.4f} {mv:.4f} 0.0 0.0")
    with open(path, "w") as f:
        f.write("# zu luy luz tu lvy lvz tv lwy lwz tw r11 r21 r22 r31 r32 r33 d1 d2 d3 d5\n" + "\n".join(rows) + "\n")
    return us


def nz16(n):
    return int(math.ceil(n / 16.0)) * 16


def gust_mask(m, d, skip):
    """Masked output for a gust map: u and v on the first level above the surface over the whole grid, every 2 s."""
    return [f"    ! mask {m}: gust map (first level above the surface, every 2 s)",
            f"    data_output_masks({m},:) = 'u', 'v',",
            f"    mask_x_loop({m},:) = {d.dx / 2:.1f}, {d.L - d.dx / 2:.1f}, {d.dx:.1f},",
            f"    mask_y_loop({m},:) = {d.dx / 2:.1f}, {d.W - d.dx / 2:.1f}, {d.dx:.1f},",
            f"    mask_k_over_surface({m},:) = 1,",
            f"    dt_domask({m}) = 2.0, skip_time_domask({m}) = {skip:.1f},"]


def write_namelists(outdir, run, c, root, child, sr, sc, prof, sensors):
    # child: uniform grid to well above its terrain
    nzc = nz16((sc["zt_max"] + 500.0) / child.dz)
    child_top = nzc * child.dz
    # root: uniform dz up to above the child top and the ranges, then stretched
    start = math.ceil(max(child_top + 2 * root.dz, sr["zt_max"] + 400.0) / root.dz) * root.dz
    n, z, d = int(start / root.dz), start, root.dz
    # top: at least 2.8 km; a case can ask for more (stable nights: the absorbing layer above has to be deeper than the
    # gravity waves kunanyi makes in stable air, about 2 km tall)
    while z < max(start + 1000.0, float(c.get("top_min", 2800.0))):
        d = min(d * 1.08, 120.0); z += d; n += 1
    nzr = nz16(n + 2)
    th = c.get("thermal")
    if th:
        prof = dict(prof, u10=th["u10"])
    elif c.get("u10"):                         # a case's own wind strength (light-air or strong-wind versions)
        prof = dict(prof, u10=float(c["u10"]))
    end = th["end_time"] if th else c.get("end_time", 5460.0)
    skip = c.get("skip_time", 3600.0)
    if c.get("profile_points"):
        prof = dict(prof, points=c["profile_points"])
    plines, ek = profile_lines(prof, c.get("turning"))
    if ek:   # Earth's rotation on, driven by the upper wind, so the wind turns with height everywhere
        rot = [f"    neutral = .T., omega = {ekman.OMEGA:.6E}, latitude = {c['turning']['latitude']:.3f},",
               f"    ug_surface = {ek['ug']:.3f}, vg_surface = {ek['vg']:.3f},"]
    elif th:   # light wind, sun on the land, water held cool: stable layer over the water, convection over the hills
        rot = ["    neutral = .F., humidity = .T., omega = 0.0,",
               f"    pt_surface = {th['pt_surface']:.2f}, pt_vertical_gradient = 0.0, {th['lapse_above']:.2f},",
               f"    pt_vertical_gradient_level = 0.0, {th['inversion']:.1f},",
               f"    q_surface = {th['q_surface']:.4f}, q_vertical_gradient = 0.0, -0.0001, q_vertical_gradient_level = 0.0, {th['inversion']:.1f},",
               f"    origin_date_time = '{th['origin']}', latitude = {c.get('latitude', -42.88):.3f}, longitude = 147.35,"]
    elif c.get("stable"):   # dry stable stratification, no surface heating or cooling
        sb = c["stable"]
        rot = ["    neutral = .F., omega = 0.0,",
               f"    pt_surface = {sb['pt_surface']:.2f}, pt_vertical_gradient = {sb['gradient']:.3f}, pt_vertical_gradient_level = 0.0,",
               "    bc_pt_b = 'neumann', surface_heatflux = 0.0,"]
    else:
        rot = ["    neutral = .T., omega = 0.0,"]
    common = [*rot, "    topography = 'read_from_file',",
              f"    psolver = 'multigrid', cycle_mg = 'w', mg_cycles = {int(c.get('mg_cycles', 2))},", "    call_psolver_at_all_substeps = .T.,"]
    R = ["&nesting_parameters",
         f"    domain_layouts = 'root',  1, -1, {c['cores'][0]}, 0.0, 0.0, 0.0,",
         f"                     'reach', 2,  1, {c['cores'][1]}, {child.x0:.1f}, {child.y0:.1f}, 0.0,",
         "    nesting_mode = 'one-way',", "/",
         "&initialization_parameters",
         f"    nx = {root.nx - 1}, ny = {root.ny - 1}, nz = {nzr},",
         f"    dx = {root.dx}, dy = {root.dx}, dz = {root.dz},",
         f"    dz_stretch_level_start = {start:.1f}, dz_stretch_factor = 1.08, dz_max = 120.0,",
         "    initializing_actions = 'set_constant_profiles',", *plines, *common,
         "    roughness_length = 0.02,",
         "    bc_lr = 'dirichlet/radiation', bc_ns = 'cyclic', bc_uv_t = 'neumann',",
         "    inflow_disturbance_begin = 5, inflow_disturbance_end = 20,",
         f"    outflow_damping_factor = 0.05, outflow_damping_width = {bs.OUTFLOW_FLAT:.1f},",
         f"    rayleigh_damping_height = {start + 300:.1f}, rayleigh_damping_factor = 0.01,",
         "/",
         "&plant_canopy_parameters", f"    canopy_mode = 'read_from_file', canopy_drag_coeff = {CD_CANOPY},", "/",
         *thermal_lines(th),
         *([ "&stg_par", f"    boundary_layer_depth = {c['stg']['bl_depth']:.1f},", "/"] if c.get("stg") else []),
         "&runtime_parameters",
         f"    end_time = {end:.1f},",
         "    create_disturbances = .T., dt_disturb = 20.0, disturbance_amplitude = 0.25,",
         f"    disturbance_level_b = {3 * root.dz:.1f}, disturbance_level_t = 600.0,",
         "    dt_run_control = 60.0, dt_dots = 60.0,",
         "    data_output_masks(1,:) = 'u', 'v', 'w',",
         f"    mask_x_loop(1,:) = {root.dx / 2:.1f}, {root.L - root.dx / 2:.1f}, {root.dx:.1f},",
         f"    mask_y_loop(1,:) = {root.dx / 2:.1f}, {root.W - root.dx / 2:.1f}, {root.dx:.1f},",
         "    mask_k_over_surface(1,:) = 1, 2,",
         f"    dt_domask(1) = {float(c.get('map_dt', 300.0)):.1f}, skip_time_domask(1) = {skip:.1f},",
         *(gust_mask(2, root, skip) if c.get("gust_map") else []),
         "/"]
    open(os.path.join(outdir, f"{run}_p3d"), "w").write("\n".join(R) + "\n")
    if c.get("stg"):     # synthetic turbulence at the outer model's inflow edge (PALM allows it in the outer model only)
        us = stg_profiles(os.path.join(outdir, f"{run}_stg"), nzr, root.dz, start, prof["u10"], c["stg"], plines)
        print(f"  synthetic inflow turbulence: u* {us:.2f} m/s, layer {c['stg']['bl_depth']:.0f} m")
    C = ["&initialization_parameters",
         f"    nx = {child.nx - 1}, ny = {child.ny - 1}, nz = {nzc},",
         f"    dx = {child.dx}, dy = {child.dx}, dz = {child.dz},",
         "    initializing_actions = 'interpolate_from_parent',", *common,
         "    roughness_length = 0.02,",
         "/",
         "&plant_canopy_parameters", f"    canopy_mode = 'read_from_file', canopy_drag_coeff = {CD_CANOPY},", "/",
         *thermal_lines(th),
         "&runtime_parameters",
         f"    end_time = {end:.1f},",
         "    create_disturbances = .F.,",
         "    dt_run_control = 60.0, dt_dots = 60.0,",
         "    data_output_masks(1,:) = 'u', 'v', 'w',",
         f"    mask_x_loop(1,:) = {child.dx / 2:.1f}, {child.L - child.dx / 2:.1f}, {child.dx:.1f},",
         f"    mask_y_loop(1,:) = {child.dx / 2:.1f}, {child.W - child.dx / 2:.1f}, {child.dx:.1f},",
         "    mask_k_over_surface(1,:) = 1, 2, 3,",
         f"    dt_domask(1) = {float(c.get('map_dt', 300.0)):.1f}, skip_time_domask(1) = {skip:.1f},"]
    m = 1
    for s in sensors:
        if not s["inside"]:
            continue
        m += 1
        xs = ", ".join(f"{s['Xc'] + o:.1f}" for o in (-child.dx, 0.0, child.dx))
        ys = ", ".join(f"{s['Yc'] + o:.1f}" for o in (-child.dx, 0.0, child.dx))
        C += [f"    ! mask {m}: {s['name']}", f"    data_output_masks({m},:) = 'u', 'v', 'w',",
              f"    mask_x({m},:) = {xs},", f"    mask_y({m},:) = {ys},",
              f"    mask_k_over_surface({m},:) = " + ", ".join(str(k) for k in s["ks"]) + ",",
              f"    dt_domask({m}) = 2.0, skip_time_domask({m}) = {skip:.1f},"]
        s["mask"] = m
    gust = None
    if c.get("gust_map"):                      # the wind 1 level above the surface, every 2 s, over the whole grid
        C += gust_mask(m + 1, child, skip)
        gust = dict(root=2, child=m + 1)
    C.append("/")
    open(os.path.join(outdir, f"{run}_p3d_N02"), "w").write("\n".join(C) + "\n")
    turn = None
    if ek:
        turn = dict(upper_wind=ek["G"], surface_turned_deg=ek["turn"],
                    upper_from=(c["direction"] - ek["turn"]) % 360)
        print(f"  turning with height: upper wind {ek['G']:.1f} m/s from {turn['upper_from']:.1f} deg; "
              f"10 m wind from {c['direction']} deg ({ek['turn']:+.1f} deg)")
    return dict(nz_root=nzr, nz_child=nzc, child_top=child_top, root_stretch_start=start, root_top=z, turning=turn,
                gust_masks=gust)


# ------------------------------------------------------------------ main
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    synthetic = "--synthetic" in sys.argv
    name, outdir = args[0], args[1]
    cfg = json.load(open(os.path.join(ROOT, "cases", "cases.json")))
    c = cfg["nested"][name]
    global LAI_TREE
    LAI_TREE = c.get("lai_tree", LAI_TREE)
    run = f"hobart_{name.lower()}"
    os.makedirs(outdir, exist_ok=True)
    fr = root_frame(c, cfg["centre"])
    p, ch = c["parent"], c["child"]
    root = Dom(fr, 0.0, 0.0, p["length"], p["width"], p["dx"], p["dz"])
    child = Dom(fr, ch["x0"], ch["y0"], ch["length"], ch["width"], ch["dx"], ch["dz"])
    # nesting and solver constraints
    for d, label, per in ((root, "root", 32), (child, "child", 32)):
        if d.nx % per or d.ny % per:
            sys.exit(f"{label} grid {d.nx}x{d.ny} not a multiple of {per} cells")
    if (ch["x0"] % p["dx"]) or (ch["y0"] % p["dx"]) or (p["dx"] % ch["dx"]) or (p["dz"] % ch["dz"]):
        sys.exit("child must line up with the root grid (integer ratios, corner on a root grid line)")
    inner = (ch["x0"] > 3500 and ch["x0"] + ch["length"] < p["length"] - bs.OUTFLOW_FLAT - 1500
             and ch["y0"] > 1500 and ch["y0"] + ch["width"] < p["width"] - 1500)
    if not inner:
        sys.exit("child reaches into the root's tapered edges")
    print(f"{run}: wind from {c['direction']} deg; root {p['length'] / 1000:.1f} x {p['width'] / 1000:.1f} km at {p['dx']:.0f} m, "
          f"child {ch['length'] / 1000:.1f} x {ch['width'] / 1000:.1f} km at {ch['dx']:.0f} m")
    base = bs.Base(fr.en_bbox())
    layers = bs.synthetic_layers(base, fr) if synthetic else bs.real_layers(base, fr)
    lnz0 = z0_layer(base, fr, synthetic, layers)
    # buildings
    lon1, lat1 = bs.en_to_ll(base.xmin, base.ymin, fr.lat0, fr.lon0)[::-1]
    lon2, lat2 = bs.en_to_ll(base.xmax, base.ymax, fr.lat0, fr.lon0)[::-1]
    polys = synthetic_buildings(fr) if synthetic else fetch_buildings(fr, (lon1, lat1, lon2, lat2))
    H, chm_pack = building_heights(polys, fr, synthetic)
    if chm_pack is not None:
        list_trees(base, fr, chm_pack, layers)
    E, N, A, large = [], [], [], []
    for (ring, _), h in zip(polys, H):
        e, n, a, ce, cn = poly_metrics(ring, fr)
        E.append(ce); N.append(cn); A.append(a)
        if a >= SMALL_BUILDING:
            ne = max(4, int(math.sqrt(a) / 5))         # sample points every ~5 m across the footprint's box, keep inside
            ge, gn = np.meshgrid(np.linspace(e.min(), e.max(), ne), np.linspace(n.min(), n.max(), ne))
            inside = Path(np.column_stack([e, n])).contains_points(np.column_stack([ge.ravel(), gn.ravel()]))
            if inside.any():
                large.append((ge.ravel()[inside], gn.ravel()[inside], a, h))
    bld = dict(E=np.array(E), N=np.array(N), A=np.array(A), H=np.asarray(H, float), large=large)
    print(f"  buildings: {len(A)} ({len(large)} large ones spread over their footprints)")
    fr_root, sr = build_domain(root, base, layers, lnz0, bld, True, chm_pack)
    fr_child, sc = build_domain(child, base, layers, lnz0, bld, False, chm_pack)
    write_static(os.path.join(outdir, f"{run}_static"), fr_root, fr, c.get("thermal"))
    write_static(os.path.join(outdir, f"{run}_static_N02"), fr_child, fr, c.get("thermal"))
    np.save(os.path.join(outdir, "water.npy"), fr_root["water"]); np.save(os.path.join(outdir, "water_N02.npy"), fr_child["water"])
    sensors = []
    for s in cfg["sensors"]:
        e, n = bs.ll_to_en(s["lat"], s["lon"], fr.lat0, fr.lon0)
        X, Y = fr.en_to_model(e, n)
        Xc, Yc = float(X - child.x0), float(Y - child.y0)
        kmax = max(3, int(math.ceil((s["height_range"][1] + child.dz) / child.dz)))
        sensors.append(dict(s, X=float(X), Y=float(Y), Xc=Xc, Yc=Yc, ks=list(range(1, kmax + 1)),
                            inside=bool(200 < Xc < child.L - 200 and 200 < Yc < child.W - 200)))
    inflow = dict(cfg["inflow_profile"], **({"u10": c["thermal"]["u10"]} if c.get("thermal") else {"u10": float(c["u10"])} if c.get("u10") else {}))   # what the run really used
    vert = write_namelists(outdir, run, c, root, child, sr, sc, cfg["inflow_profile"], sensors)
    info = dict(run=run, case=name, direction=c["direction"], nested=True, source="synthetic" if synthetic else "real",
                frame=dict(lat0=fr.lat0, lon0=fr.lon0, L=fr.L, W=fr.W, Xc=fr.Xc, Yc=fr.Yc, xh=fr.xh.tolist(), yh=fr.yh.tolist()),
                root=dict(dx=root.dx, dz=root.dz, nx=root.nx, ny=root.ny), child=dict(dx=child.dx, dz=child.dz, nx=child.nx, ny=child.ny,
                x0=child.x0, y0=child.y0, L=child.L, W=child.W), dx=child.dx, dz=child.dz,
                stats_root=sr, stats_child=sc, vertical=vert, sensors=sensors, inflow_profile=inflow,
                thermal=c.get("thermal"), cores=c["cores"])
    json.dump(info, open(os.path.join(outdir, "case.json"), "w"), indent=1)
    pts = root.nx * root.ny * vert["nz_root"] + child.nx * child.ny * vert["nz_child"]
    print(f"  root {root.nx}x{root.ny}x{vert['nz_root']}, child {child.nx}x{child.ny}x{vert['nz_child']} = {pts / 1e6:.1f} M points; "
          f"child top {vert['child_top']:.0f} m, root uniform to {vert['root_stretch_start']:.0f} m, top {vert['root_top']:.0f} m")
    for lab, s in (("root", sr), ("child", sc)):
        print(f"  {lab}: highest ground on each edge (m): " + ", ".join(f"{k} {v:.0f}" for k, v in s['edges'].items()))
        print(f"  {lab}: terrain max {s['zt_max']:.0f} m; LiDAR {s['lidar_share'] * 100:.0f}%; water {s['water_share'] * 100:.0f}%, "
              f"treed {s['tree_share'] * 100:.0f}%, building cells {s['building_cells']}, building frontal area {s['building_frontal_m2'] / 1e6:.2f} km2; "
              f"bridge {s['bridge']}; land z0 median {s['z0_land_median']}")
    for s in sensors:
        print(f"  sensor {s['name']:20s} child x {s['Xc'] / 1000:6.2f} km, y {s['Yc'] / 1000:6.2f} km" + ("" if s["inside"] else "  OUTSIDE CHILD"))
    if not synthetic:
        probs = []
        if sr["zt_max"] < 900:
            probs.append(f"root terrain max only {sr['zt_max']:.0f} m - kunanyi missing?")
        if sc["bridge"]["cells"] == 0:
            probs.append("bridge not in the child")
        if sc["building_cells"] < 200:
            probs.append("almost no buildings in the child")
        if any(not s["inside"] for s in sensors if s["name"] != "Tasman Bridge North"):
            probs.append("a sensor is outside the child")
        if probs and c.get("test"):      # a small set-up test: domains too small for the sensors on purpose
            print("  (set-up test, not checked: " + "; ".join(probs) + ")")
        elif probs:
            sys.exit("Inputs look wrong: " + "; ".join(probs))


if __name__ == "__main__":
    main()
