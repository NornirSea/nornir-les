#!/usr/bin/env python3
"""Which 0.25-degree cells of the world touch the sea (20 Dec 2026), for the wave and current jobs' coastal fill.

The wave model (0.25 deg) and the ocean current model have no values within about a cell of the coast, so the jobs carry
the nearest sea value a few cells in. On the models' own coarse grids a lake and an estuary are both land, so the fill
reached lakes near the sea (Lake Pedder got Southern Ocean swell). With this mask the fill only goes into cells that
contain some real sea: estuaries (the Derwent, the Tamar) yes, inland lakes no.

    sea_mask.py build   -> data/sea_mask_025.npz   (from Natural Earth 1:10m ocean, public domain; run on GitHub)
    from sea_mask import sea_cells, sea_at          (the jobs: the mask, or None if the file isn't there)

Grid: the wave model's points, latitude 90 to -90 and longitude -180 to 180 every 0.25 deg (721 x 1441); a point's cell
is the 0.25-degree square centred on it. Built from the ocean rasterised every 0.025 deg (10 x 10 per cell), touching pixels
counted, so narrow inlets still count where Natural Earth draws them.
"""
import os, sys, io, zipfile, urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "sea_mask_025.npz")
NJ, NI, RES, SUB = 721, 1441, 0.25, 10
URL = "https://naciscdn.org/naturalearth/10m/physical/ne_10m_ocean.zip"
_M = None


def sea_cells():
    global _M
    if _M is None:
        if not os.path.exists(OUT):
            print("  sea mask: data/sea_mask_025.npz not found - coastal fill goes everywhere near the coast", flush=True)
            _M = False
        else:
            z = np.load(OUT); _M = np.unpackbits(z["bits"])[:NJ * NI].reshape(NJ, NI).astype(bool)
    return _M if _M is not False else None


def sea_at(lat, lon):
    """-> bool array: does the 0.25-degree cell around each (lat, lon) touch the sea (True everywhere if no mask)."""
    m = sea_cells(); lat = np.asarray(lat); lon = np.asarray(lon)
    if m is None:
        return np.ones(np.broadcast(lat, lon).shape, bool)
    j = np.clip(np.rint((90 - lat) / RES).astype(int), 0, NJ - 1)
    i = np.clip(np.rint((((lon + 180) % 360)) / RES).astype(int), 0, NI - 1)
    return m[j, i]


def build():
    import shapefile                                  # pyshp
    from rasterio import features
    from rasterio.transform import from_origin
    print("downloading", URL, flush=True)
    raw = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "nornir-sea-mask"}), timeout=120).read()
    zf = zipfile.ZipFile(io.BytesIO(raw))
    stem = [n[:-4] for n in zf.namelist() if n.endswith(".shp")][0]
    r = shapefile.Reader(shp=io.BytesIO(zf.read(stem + ".shp")), shx=io.BytesIO(zf.read(stem + ".shx")), dbf=io.BytesIO(zf.read(stem + ".dbf")))
    geoms = [s.__geo_interface__ for s in r.shapes()]
    print(f"  {len(geoms)} ocean shapes", flush=True)
    px = RES / SUB
    H, W = NJ * SUB, NI * SUB                                         # pixels centred so each cell is SUB x SUB of them
    tr = from_origin(-180 - RES / 2, 90 + RES / 2, px, px)
    fine = features.rasterize(((g, 1) for g in geoms), out_shape=(H, W), transform=tr, fill=0, all_touched=True, dtype="uint8")
    # the grid's longitudes -180 and +180 are the same place: wrap the half-cells beyond the edges
    cells = fine.reshape(NJ, SUB, NI, SUB).max(axis=(1, 3)).astype(bool)
    cells[:, 0] |= cells[:, -1]; cells[:, -1] = cells[:, 0]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    np.savez_compressed(OUT, bits=np.packbits(cells.ravel()), shape=np.array([NJ, NI]), res=RES,
                        source="Natural Earth 1:10m ocean (public domain), rasterised every 0.025 deg, touching pixels")
    print(f"  {cells.sum()} of {cells.size} cells touch the sea -> {OUT} ({os.path.getsize(OUT) / 1e3:.0f} kB)", flush=True)
    for name, lat, lon in (("Derwent off Hobart", -42.9, 147.35), ("Derwent, New Norfolk", -42.78, 147.06), ("Tamar, Launceston", -41.43, 147.13),
                           ("Lake Pedder", -42.95, 146.1), ("Great Lake", -41.9, 146.7), ("Lake St Clair", -42.1, 146.2), ("Storm Bay", -43.1, 147.5)):
        j, i = int(round((90 - lat) / RES)), int(round((lon + 180) / RES))
        print(f"  {name:22s} cell {lat:.2f},{lon:.2f}: {'sea' if cells[j, i] else 'no sea'}", flush=True)


if __name__ == "__main__" and sys.argv[1:] == ["build"]:
    build()
