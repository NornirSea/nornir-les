#!/usr/bin/env python3
"""Chart-style depth shading for Tasmanian waters, as XYZ map tiles (web mercator PNGs).

Source: SeaMap Tasmania 5 m bathymetric contours (IMAS, University of Tasmania; CC BY 4.0),
with the coastline (0 m) from the Copernicus GLO-30 DEM. Depth between contours is
interpolated from the two nearest contour levels, so it is APPROXIMATE - not for navigation.

usage: tas_depth.py OUT_DIR                 (real data, run on a GitHub runner)
       tas_depth.py OUT_DIR --test GEOJSON  (small Derwent test from a local contour file, no downloads)
"""
import json, math, os, sys, time, urllib.parse, urllib.request
import numpy as np
from scipy import ndimage

R = 6378137.0
BBOX = (143.4, -43.8, 148.6, -39.3)          # lon/lat: Tasmania, King and Flinders Islands
RES = 50.0                                   # grid cell, web-mercator metres (about 37 m on the ground)
MAX_GAP_PX = 40                              # shade only within 2 km (mercator) of a contour or the coast
ZOOMS = range(6, 14)
VZOOMS = range(10, 15)                       # contour-line vector tiles
# Mean sea level above lowest astronomical tide (LAT, chart datum). SeaMap depths are below MSL, so the
# depth at lowest tide is the MSL depth minus this. 0.88 m in Storm Bay (IMAS); Burnie gauge MSL 1.949 m.
# Rounded up, so shown depths err shallow.
def z0(lat):
    return np.where(np.asarray(lat) > -41.4, 2.0, 0.9)
WFS = "https://geoserver.imas.utas.edu.au/geoserver/imas/wfs"
# depth bands (m) and their colours, like a paper chart: darker in the shallows, white offshore
BANDS = [(-99, 0, "#c7d9ae"), (0, 2, "#7db7e3"), (2, 5, "#9ccaee"), (5, 10, "#bcdcf3"), (10, 20, "#d6e9f7"), (20, 30, "#e6f1fa"), (30, 999, "#f3f8fc")]
CREDIT = "Depths at lowest astronomical tide (approx.): SeaMap Tasmania (IMAS, University of Tasmania), CC BY 4.0; coast: Copernicus GLO-30. Approximate - not for navigation."


def log(*a):
    print(*a, flush=True)


def merc(lon, lat):
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    return R * np.radians(lon), R * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


def fetch_contours():
    feats, start, count = [], 0, 1000
    while True:
        q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": "imas:SeamapTAS_contours_5m",
             "outputFormat": "application/json", "srsName": "EPSG:4326", "count": count, "startIndex": start,
             "sortBy": "OID"}
        for attempt in range(4):
            try:
                req = urllib.request.Request(WFS + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "nornir-sea-depth"})
                page = json.loads(urllib.request.urlopen(req, timeout=300).read())["features"]
                break
            except Exception as e:
                log(f"  page at {start}: {e} - retrying"); time.sleep(10 * (attempt + 1))
        else:
            sys.exit("could not download the SeaMap contours")
        feats += page
        log(f"  {len(feats)} contour lines so far")
        if len(page) < count:
            return feats
        start += count


def lines_of(feat):
    g = feat["geometry"]
    if not g:
        return []
    if g["type"] == "LineString":
        return [g["coordinates"]]
    if g["type"] == "MultiLineString":
        return g["coordinates"]
    if g["type"] == "Polygon":
        return g["coordinates"]
    if g["type"] == "MultiPolygon":
        return [r for p in g["coordinates"] for r in p]
    return []


def land_mask(shape, transform, x0, y1):
    """Land = Copernicus GLO-30 above 0.5 m, warped onto the mercator grid."""
    import rasterio
    from rasterio.warp import reproject, Resampling
    elev = np.full(shape, np.nan, np.float32)
    got = 0
    for s in range(math.floor(BBOX[1]), math.ceil(BBOX[3])):
        for w in range(math.floor(BBOX[0]), math.ceil(BBOX[2])):
            name = f"Copernicus_DSM_COG_10_{'S' if s < 0 else 'N'}{abs(s):02d}_00_E{w:03d}_00_DEM"
            url = f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
            try:
                with rasterio.open(url) as ds:
                    tmp = np.full(shape, np.nan, np.float32)
                    reproject(ds.read(1).astype(np.float32), tmp, src_transform=ds.transform, src_crs=ds.crs,
                              dst_transform=transform, dst_crs="EPSG:3857", resampling=Resampling.average, dst_nodata=np.nan)
                    elev = np.where(np.isfinite(tmp), tmp, elev); got += 1
            except Exception:
                pass                                  # all-sea tiles do not exist
    log(f"  Copernicus tiles read: {got}")
    return np.nan_to_num(elev, nan=0.0) > 0.5


def build(feats, land=None, bbox=BBOX):
    import rasterio.features
    from rasterio.transform import from_origin
    x0, y0 = merc(bbox[0], bbox[1]); x1, y1 = merc(bbox[2], bbox[3])
    nx, ny = int((x1 - x0) / RES) + 1, int((y1 - y0) / RES) + 1
    tr = from_origin(float(x0), float(y1), RES, RES)
    log(f"grid {nx} x {ny} at {RES:.0f} m (mercator)")
    if land is None:
        land = land_mask((ny, nx), tr, x0, y1)
    log(f"  land {land.mean() * 100:.0f}% of the box")
    # contour lines, burnt in by depth level (a cell keeps the shallowest level that touches it)
    shapes = {}
    for f in feats:
        v = f["properties"].get("CONTOUR")
        if v is None:
            continue
        v = abs(float(v))
        for ln in lines_of(f):
            a = np.asarray(ln, float)
            if len(a) < 2:
                continue
            mx, my = merc(a[:, 0], a[:, 1])
            shapes.setdefault(v, []).append({"type": "LineString", "coordinates": np.c_[mx, my].tolist()})
    levels = sorted(shapes)
    log(f"  contour levels: {levels}")
    water = ~land
    coast = water & ndimage.binary_dilation(land)
    INF = np.float32(1e9)
    d1 = np.full((ny, nx), INF, np.float32); v1 = np.zeros((ny, nx), np.float32)
    d2 = np.full((ny, nx), INF, np.float32); v2 = np.zeros((ny, nx), np.float32)
    for v in [0.0] + levels:
        if v == 0.0:
            m = coast
        else:
            m = rasterio.features.rasterize(shapes[v], out_shape=(ny, nx), transform=tr, all_touched=True, dtype="uint8").astype(bool)
        if not m.any():
            continue
        d = ndimage.distance_transform_edt(~m).astype(np.float32)
        # keep the two nearest DIFFERENT levels
        nearer = d < d1
        d2 = np.where(nearer, d1, np.where(d < d2, d, d2)); v2 = np.where(nearer, v1, np.where(d < d2, v, v2))
        d1 = np.where(nearer, d, d1); v1 = np.where(nearer, v, v1)
        del d, m, nearer
        log(f"  level {v:g} m done")
    depth = np.where(d2 < INF, (v1 * d2 + v2 * d1) / np.maximum(d1 + d2, 1e-3), v1).astype(np.float32)
    # shade only between two known levels: near a coast with no contours mapped (e.g. the west coast)
    # there is nothing to interpolate to, so leave it for the coarse worldwide layer
    depth[~water | (d1 > MAX_GAP_PX) | ((v1 == 0) & (d2 > MAX_GAP_PX))] = np.nan
    # to lowest tide: subtract MSL-above-LAT for each row's latitude
    lat_rows = np.degrees(2 * np.arctan(np.exp((float(y1) - (np.arange(ny) + 0.5) * RES) / R)) - np.pi / 2)
    depth -= z0(lat_rows)[:, None].astype(np.float32)
    log(f"  shaded cells: {np.isfinite(depth).mean() * 100:.1f}% of the box")
    return depth, float(x0), float(y1), bbox


def tiles(depth, x0, y1, bbox, out):
    """Raster tiles: depth sampled bilinearly at each tile pixel, so band edges are smooth curves
    and the outer edge fades over about one grid cell instead of stepping."""
    from PIL import Image
    ny, nx = depth.shape
    ok = np.isfinite(depth); dz = np.where(ok, depth, 0).astype(np.float32); ok = ok.astype(np.float32)
    pal, ALV = [0, 0, 0], (0.35, 0.7, 1.0)
    alpha = [0]
    for _, _, hexc in BANDS:
        for a in ALV:
            pal += [int(hexc[i:i + 2], 16) for i in (1, 3, 5)]; alpha.append(int(round(a * 255)))
    pal += [0] * (768 - len(pal))
    edges = np.array([lo for lo, _, _ in BANDS[1:]], np.float32)
    n_written = 0
    for z in ZOOMS:
        size = 2 * math.pi * R / 2 ** z
        tx0 = int((merc(bbox[0], 0)[0] + math.pi * R) // size); tx1 = int((merc(bbox[2], 0)[0] + math.pi * R) // size)
        ty0 = int((math.pi * R - merc(0, bbox[3])[1]) // size); ty1 = int((math.pi * R - merc(0, bbox[1])[1]) // size)
        px = (np.arange(256) + 0.5) / 256 * size
        for tx in range(tx0, tx1 + 1):
            fxs = (-math.pi * R + tx * size + px - x0) / RES - 0.5
            if fxs[-1] < -1 or fxs[0] > nx:
                continue
            ix0 = np.clip(np.floor(fxs).astype(int), 0, nx - 2); wx = np.clip(fxs - ix0, 0, 1)
            for ty in range(ty0, ty1 + 1):
                fys = (y1 - (math.pi * R - ty * size - px)) / RES - 0.5
                if fys[-1] < -1 or fys[0] > ny:
                    continue
                iy0 = np.clip(np.floor(fys).astype(int), 0, ny - 2); wy = np.clip(fys - iy0, 0, 1)
                if not ok[iy0[0]:iy0[-1] + 2, ix0[0]:ix0[-1] + 2].any():
                    continue
                Y0, X0 = np.meshgrid(iy0, ix0, indexing="ij"); WY, WX = np.meshgrid(wy, wx, indexing="ij")
                w00, w01, w10, w11 = (1 - WY) * (1 - WX), (1 - WY) * WX, WY * (1 - WX), WY * WX
                o = ok[Y0, X0] * w00 + ok[Y0, X0 + 1] * w01 + ok[Y0 + 1, X0] * w10 + ok[Y0 + 1, X0 + 1] * w11
                v = dz[Y0, X0] * w00 + dz[Y0, X0 + 1] * w01 + dz[Y0 + 1, X0] * w10 + dz[Y0 + 1, X0 + 1] * w11
                d = np.where(o > 0, v / np.maximum(o, 1e-6), np.nan)
                inside = (fxs[None, :] > -0.5) & (fxs[None, :] < nx - 0.5) & (fys[:, None] > -0.5) & (fys[:, None] < ny - 0.5)
                a = np.where(inside, o, 0)
                lev = np.digitize(a, [0.2, 0.5, 0.8])                       # 0 = clear, 1..3 alpha levels
                b = np.digitize(np.nan_to_num(d, nan=0), edges)              # band index 0..len-1
                tile = np.where(lev > 0, 1 + b * 3 + (lev - 1), 0).astype(np.uint8)
                if not tile.any():
                    continue
                im = Image.fromarray(tile, "P"); im.putpalette(pal); im.info["transparency"] = bytes(alpha + [255] * (256 - len(alpha)))
                dd = os.path.join(out, str(z), str(tx)); os.makedirs(dd, exist_ok=True)
                im.save(os.path.join(dd, f"{ty}.png"), transparency=bytes(alpha + [255] * (256 - len(alpha))), optimize=True)
                n_written += 1
        log(f"  zoom {z}: done ({n_written} tiles so far)")
    meta = dict(bounds=list(bbox), minzoom=min(ZOOMS), maxzoom=max(ZOOMS), bands=[[lo, hi, c] for lo, hi, c in BANDS], credit=CREDIT,
                datum="LAT (approx.): MSL depth minus 0.9 m south of 41.4S, 2.0 m north of it", built=time.strftime("%Y-%m-%d"))
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=1)
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(out) for f in fs)
    log(f"{n_written} tiles, {size / 1e6:.1f} MB -> {out}")


CHART_LEVELS = [2, 5, 10, 20, 30]           # depth contours at lowest tide, like a chart


def iso_lines(depth, x0, y1):
    """Lines at exactly 2, 5, 10, 20 and 30 m below lowest tide, traced from the depth surface
    (lightly smoothed so they follow the seabed rather than the 50 m grid)."""
    import contourpy
    from scipy.ndimage import gaussian_filter
    from shapely.geometry import LineString
    ok = np.isfinite(depth)
    w = gaussian_filter(ok.astype(np.float32), 1.0)
    z = gaussian_filter(np.where(ok, depth, 0).astype(np.float32), 1.0) / np.maximum(w, 1e-6)
    z = np.ma.masked_array(z, mask=~ok)
    gen = contourpy.contour_generator(z=z, name="serial", line_type="Separate")
    geoms, props = [], []
    for lev in CHART_LEVELS:
        for ln in gen.lines(lev):
            if len(ln) < 4:
                continue
            mx = x0 + (ln[:, 0] + 0.5) * RES; my = y1 - (ln[:, 1] + 0.5) * RES
            geoms.append(LineString(np.c_[mx, my])); props.append({"d": lev, "major": int(lev >= 10)})
        log(f"  {lev} m line traced")
    return geoms, props


def contour_tiles(geoms, props, out, bbox):
    """Vector tiles (MVT) of the depth lines."""
    import mapbox_vector_tile
    from shapely.geometry import box
    from shapely import STRtree, clip_by_rect
    from shapely.affinity import affine_transform
    tree = STRtree(geoms)
    n = 0
    for z in VZOOMS:
        size = 2 * math.pi * R / 2 ** z
        tol = size / 4096 * 1.5
        simp = [g.simplify(tol) for g in geoms] if z < max(VZOOMS) else geoms
        tx0 = int((merc(bbox[0], 0)[0] + math.pi * R) // size); tx1 = int((merc(bbox[2], 0)[0] + math.pi * R) // size)
        ty0 = int((math.pi * R - merc(0, bbox[3])[1]) // size); ty1 = int((math.pi * R - merc(0, bbox[1])[1]) // size)
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                minx = -math.pi * R + tx * size; maxy = math.pi * R - ty * size
                pad = size * 0.02
                hit = tree.query(box(minx - pad, maxy - size - pad, minx + size + pad, maxy + pad))
                if len(hit) == 0:
                    continue
                feats_t = []
                for k in hit:
                    g = clip_by_rect(simp[k], minx - pad, maxy - size - pad, minx + size + pad, maxy + pad)
                    if g.is_empty:
                        continue
                    g = affine_transform(g, [4096 / size, 0, 0, -4096 / size, -minx * 4096 / size, maxy * 4096 / size])
                    feats_t.append({"geometry": g, "properties": props[k]})
                if not feats_t:
                    continue
                data = mapbox_vector_tile.encode([{"name": "depth", "features": feats_t}],
                                                 default_options={"y_coord_down": True, "extents": 4096})
                dd = os.path.join(out, str(z), str(tx)); os.makedirs(dd, exist_ok=True)
                open(os.path.join(dd, f"{ty}.pbf"), "wb").write(data); n += 1
        log(f"  contour zoom {z}: {n} tiles so far")
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(out) for f in fs)
    log(f"{n} contour tiles, {size / 1e6:.1f} MB -> {out}")


def main():
    out = sys.argv[1]
    if "--test" in sys.argv:
        feats = json.load(open(sys.argv[sys.argv.index("--test") + 1]))["features"]
        bbox = (147.2, -43.1, 147.5, -42.8)
        x0, y0 = merc(bbox[0], bbox[1]); x1, y1 = merc(bbox[2], bbox[3])
        shape = (int((y1 - y0) / RES) + 1, int((x1 - x0) / RES) + 1)
        land = np.zeros(shape, bool); land[:, :20] = True           # stand-in coast down the west edge
        band, x0, y1, bbox = build(feats, land, bbox)
        tiles(band, x0, y1, bbox, out)
        contour_tiles(*iso_lines(band, x0, y1), out + "_contours", bbox)
        return
    else:
        log("Downloading SeaMap Tasmania contours ...")
        feats = fetch_contours()
        if len(feats) < 500:
            sys.exit(f"only {len(feats)} contours came back - stopping")
        band, x0, y1, bbox = build(feats)
    tiles(band, x0, y1, bbox, out)
    g, pr = iso_lines(band, x0, y1)
    del band
    contour_tiles(g, pr, out + "_contours", bbox)


if __name__ == "__main__":
    main()
