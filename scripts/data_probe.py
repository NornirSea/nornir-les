#!/usr/bin/env python3
"""Check, from the GitHub runner, that every terrain/land-cover source for the LES works over Hobart.
Each check is independent; the report says what worked. Exit code is always 0 (it's a probe)."""
import io, math, os, sys, traceback
import numpy as np
import requests
import rasterio
from rasterio.io import MemoryFile
from rasterio.windows import from_bounds
from rasterio.warp import transform_bounds

OUT = sys.argv[1] if len(sys.argv) > 1 else "probe"
os.makedirs(OUT, exist_ok=True)
REPORT = []
def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); REPORT.append(s)

# small test boxes (lon_min, lat_min, lon_max, lat_max)
BOXES = {"Sandy Bay shore": (147.320, -42.905, 147.345, -42.885),
         "kunanyi summit": (147.225, -42.905, 147.250, -42.885)}

def stats(arr, nodata):
    a = arr.astype("float64")
    bad = ~np.isfinite(a)
    if nodata is not None:
        bad |= (a == nodata)
    bad |= (a < -100) | (a > 3000)
    good = a[~bad]
    if good.size == 0:
        return "all no-data"
    return f"{100 * bad.mean():.0f}% no-data, min {good.min():.1f}, max {good.max():.1f}"

def is_tiff(b):
    return b[:4] in (b"II*\x00", b"MM\x00*")

# ---------------------------------------------------------------- 1. GA 5 m LiDAR DEM (WCS)
WCS = "https://services.ga.gov.au/gis/services/DEM_LiDAR_5m_2025/MapServer/WCSServer"
def wcs_variants(b):
    lo1, la1, lo2, la2 = b
    w = int((lo2 - lo1) * 111320 * math.cos(math.radians(la1)) / 5)
    h = int((la2 - la1) * 111320 / 5)
    base = dict(service="WCS", request="GetCoverage")
    # Native GDA94 is the only form the server accepts (EPSG:4326 requests give HTTP 400/404)
    yield "1.0.0 GDA94 coverage 1", dict(base, version="1.0.0", coverage="1", crs="EPSG:4283",
                                         response_crs="EPSG:4283", bbox=f"{lo1},{la1},{lo2},{la2}",
                                         width=w, height=h, format="GeoTIFF")
    yield "1.0.0 EPSG:4326 GeoTIFF", dict(base, version="1.0.0", coverage="Coverage1", crs="EPSG:4326",
                                          bbox=f"{lo1},{la1},{lo2},{la2}", width=w, height=h, format="GeoTIFF")
    yield "1.0.0 EPSG:4326 image/tiff", dict(base, version="1.0.0", coverage="Coverage1", crs="EPSG:4326",
                                             bbox=f"{lo1},{la1},{lo2},{la2}", width=w, height=h, format="image/tiff")
    yield "2.0.1 Lat/Long", [("service", "WCS"), ("request", "GetCoverage"), ("version", "2.0.1"),
                             ("coverageId", "Coverage1"), ("format", "image/tiff"),
                             ("subset", f"Lat({la1},{la2})"), ("subset", f"Long({lo1},{lo2})")]
    yield "1.1.2 EPSG:4326", dict(base, version="1.1.2", identifier="Coverage1",
                                  boundingbox=f"{la1},{lo1},{la2},{lo2},urn:ogc:def:crs:EPSG::4326",
                                  format="image/tiff")

say("== 1. Geoscience Australia LiDAR 5 m elevation (bare ground)")
working = None
for name, b in BOXES.items():
    for vname, params in wcs_variants(b):
        if working and vname != working:
            continue
        try:
            r = requests.get(WCS, params=params, timeout=120)
            body = r.content
            if is_tiff(body):
                with MemoryFile(body) as mf, mf.open() as ds:
                    say(f"  {name}: OK via [{vname}] {ds.width}x{ds.height} px, crs {ds.crs}, res {ds.res}, "
                        + stats(ds.read(1), ds.nodata))
                    open(os.path.join(OUT, f"ga5m_{name.split()[0]}.tif"), "wb").write(body)
                working = vname
                break
            else:
                say(f"  {name}: [{vname}] not a GeoTIFF (HTTP {r.status_code}, {r.headers.get('content-type')}): "
                    + body[:200].decode("utf-8", "replace").replace("\n", " "))
        except Exception as e:
            say(f"  {name}: [{vname}] failed: {type(e).__name__}: {e}")
say("  -> request form to use:", working or "NONE WORKED")

# ---------------------------------------------------------------- 2. Copernicus GLO-30 (top of trees/buildings)
say("== 2. Copernicus 30 m surface model")
for tile in ("S43", "S44"):
    url = (f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{tile}_00_E147_00_DEM/"
           f"Copernicus_DSM_COG_10_{tile}_00_E147_00_DEM.tif")
    try:
        with rasterio.open(url) as ds:
            b = BOXES["kunanyi summit"] if tile == "S43" else (147.30, -43.10, 147.40, -43.05)
            win = from_bounds(*transform_bounds("EPSG:4326", ds.crs, *b), ds.transform)
            say(f"  {tile}: OK, crs {ds.crs}, " + stats(ds.read(1, window=win), ds.nodata))
    except Exception as e:
        say(f"  {tile}: failed: {type(e).__name__}: {e}")

# ---------------------------------------------------------------- 3. ESA WorldCover 10 m
say("== 3. ESA WorldCover 10 m land cover")
try:
    url = "/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_S45E147_Map.tif"
    with rasterio.open(url) as ds:
        win = from_bounds(*transform_bounds("EPSG:4326", ds.crs, *BOXES["Sandy Bay shore"]), ds.transform)
        a = ds.read(1, window=win)
        vals, cnt = np.unique(a, return_counts=True)
        say("  OK, classes in Sandy Bay box:", dict(zip(vals.tolist(), cnt.tolist())))
except Exception as e:
    say(f"  failed: {type(e).__name__}: {e}")

# ---------------------------------------------------------------- 4. Meta/WRI canopy height v2 (1 m)
say("== 4. Meta/WRI 1 m tree height")
def quadkey(lat, lon, z=10):
    n = 2 ** z; x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return "".join(str(((x >> (i - 1)) & 1) + 2 * ((y >> (i - 1)) & 1)) for i in range(z, 0, -1))
try:
    lat, lon = -42.866, 147.322          # Queens Domain - trees
    qk = quadkey(lat, lon)
    url = f"/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/dinov3_global_chm_v2_ml3/chm/{qk}.tif"
    with rasterio.open(url) as ds:
        b = (lon - 0.004, lat - 0.003, lon + 0.004, lat + 0.003)
        win = from_bounds(*transform_bounds("EPSG:4326", ds.crs, *b), ds.transform)
        a = ds.read(1, window=win).astype(float)
        say(f"  tile {qk}: OK, crs {ds.crs}, res {ds.res}, dtype {ds.dtypes[0]}, nodata {ds.nodata}, "
            f"heights in box: median {np.median(a):.1f}, 90th pct {np.percentile(a, 90):.1f}, max {a.max():.1f}")
except Exception as e:
    say(f"  failed: {type(e).__name__}: {e}")

open(os.path.join(OUT, "probe_report.txt"), "w").write("\n".join(REPORT) + "\n")
