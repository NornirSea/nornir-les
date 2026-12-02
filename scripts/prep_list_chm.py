#!/usr/bin/env python3
"""One-off: cut the Hobart area out of the LIST 2 m LiDAR canopy/feature height model.

The LIST publishes it only as one 10 GB BigTIFF inside a 26 GB zip, compressed with deflate,
with its tile index 7 GB into the file - so the whole member has to be downloaded and unpacked
once. The cut-out is saved as a small compressed GeoTIFF (heights in 0.5 m steps, uint8,
255 = no data) and cached by the workflow for every later run.

usage: prep_list_chm.py OUT.tif WORKDIR [lon1 lat1 lon2 lat2]
"""
import os, shutil, struct, sys, time, zlib
import numpy as np

URL = "https://listdata.thelist.tas.gov.au/opendata/data/CHM_2M_STATEWIDE.zip"
MEMBER = "CHM_2m/TAS_CHM_2m.tif"
BBOX = (147.05, -43.05, 147.60, -42.70)     # covers the Hobart test domains with room to spare
CHUNK = 16 * 1024 * 1024


def http_range(url, a, b, tries=6):
    import requests
    for i in range(tries):
        try:
            r = requests.get(url, headers={"Range": f"bytes={a}-{b}"}, timeout=120)
            if r.status_code == 206:
                return r.content
            raise RuntimeError(f"HTTP {r.status_code}")
        except Exception as ex:
            if i == tries - 1:
                raise
            print(f"  range {a}-{b} failed ({ex}), retrying", flush=True)
            time.sleep(2 ** i)


def http_size(url):
    import requests
    r = requests.head(url, timeout=60, allow_redirects=True)
    return int(r.headers["Content-Length"])


def find_member(get, size, name):
    """Locate a member in a (zip64) archive using only ranged reads. Returns (data_start, csize, usize, method)."""
    tail = get(max(0, size - 262144), size - 1)
    base = size - len(tail)
    e = tail.rfind(b"PK\x05\x06")
    if e < 0:
        raise RuntimeError("zip end record not found")
    n, cd_size, cd_off = struct.unpack("<HII", tail[e + 10:e + 20])
    if cd_off == 0xFFFFFFFF or n == 0xFFFF:
        loc = tail.rfind(b"PK\x06\x07")
        z64 = struct.unpack("<Q", tail[loc + 8:loc + 16])[0] - base
        n, cd_size, cd_off = struct.unpack("<QQQ", tail[z64 + 32:z64 + 56])
    cd = get(cd_off, cd_off + cd_size - 1)
    p = 0
    for _ in range(n):
        meth = struct.unpack("<H", cd[p + 10:p + 12])[0]
        cs, us = struct.unpack("<II", cd[p + 20:p + 28])
        nl, el, cl = struct.unpack("<HHH", cd[p + 28:p + 34])
        off = struct.unpack("<I", cd[p + 42:p + 46])[0]
        nm = cd[p + 46:p + 46 + nl].decode("utf-8", "replace")
        q, end = p + 46 + nl, p + 46 + nl + el
        while q < end:
            hid, hsz = struct.unpack("<HH", cd[q:q + 4])
            if hid == 1:
                o = q + 4
                if us == 0xFFFFFFFF:
                    us = struct.unpack("<Q", cd[o:o + 8])[0]; o += 8
                if cs == 0xFFFFFFFF:
                    cs = struct.unpack("<Q", cd[o:o + 8])[0]; o += 8
                if off == 0xFFFFFFFF:
                    off = struct.unpack("<Q", cd[o:o + 8])[0]; o += 8
            q += 4 + hsz
        if nm == name:
            lh = get(off, off + 29)
            lnl, lel = struct.unpack("<HH", lh[26:30])
            return off + 30 + lnl + lel, cs, us, meth
        p = end + cl
    raise RuntimeError(f"{name} not in archive")


def fetch_member(get, start, csize, meth, out_path):
    """Download the member in chunks and inflate it straight to disk (no temporary copy)."""
    if meth not in (0, 8):
        raise RuntimeError(f"unsupported zip method {meth}")
    d = zlib.decompressobj(-15) if meth == 8 else None
    done, written, t0, next_report = 0, 0, time.time(), 0
    with open(out_path, "wb") as f:
        while done < csize:
            b = get(start + done, start + min(done + CHUNK, csize) - 1)
            done += len(b)
            out = d.decompress(b) if d else b
            f.write(out); written += len(out)
            if done >= next_report:
                rate = done / max(time.time() - t0, 1e-3) / 1e6
                print(f"  {done / 1e9:5.2f} of {csize / 1e9:.2f} GB downloaded ({rate:.0f} MB/s), {written / 1e9:.2f} GB written", flush=True)
                next_report += 500 * 1024 * 1024
        if d:
            f.write(d.flush())
    return written


def crop(src_path, out_path, bbox):
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds
    with rasterio.open(src_path) as ds:
        print(f"source: {ds.width}x{ds.height}, crs {ds.crs}, res {ds.res}, dtype {ds.dtypes[0]}, nodata {ds.nodata}, "
              f"compression {ds.compression}, tiled {ds.profile.get('tiled')}")
        b = transform_bounds("EPSG:4326", ds.crs, *bbox)
        win = from_bounds(*b, ds.transform).round_offsets().round_lengths()
        win = win.intersection(rasterio.windows.Window(0, 0, ds.width, ds.height))
        a = ds.read(1, window=win).astype(np.float32)
        nod = ds.nodata
        bad = ~np.isfinite(a) | (a < -1) | (a > 150)
        if nod is not None:
            bad |= a == nod
        q = np.clip(np.round(np.maximum(a, 0) * 2), 0, 254).astype(np.uint8)
        q[bad] = 255
        prof = dict(driver="GTiff", width=q.shape[1], height=q.shape[0], count=1, dtype="uint8", crs=ds.crs,
                    transform=ds.window_transform(win), nodata=255, compress="deflate", predictor=2,
                    tiled=True, blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER")
        with rasterio.open(out_path, "w", **prof) as o:
            o.write(q, 1)
            o.update_tags(units="height above ground in 0.5 m steps (255 = no data)",
                          source="LIST Tree Canopy Height (CHM_2M_STATEWIDE) (c) State of Tasmania, CC BY 3.0 AU")
        good = q[q != 255]
        print(f"cut-out {q.shape[1]}x{q.shape[0]} px; no data {bad.mean() * 100:.1f}%; "
              f"height > 3 m on {(good >= 6).mean() * 100:.1f}% of valid px; 99th pct {np.percentile(good, 99) / 2 if good.size else 0:.1f} m; "
              f"file {os.path.getsize(out_path) / 1e6:.0f} MB")
        if good.size == 0 or bad.mean() > 0.9:
            sys.exit("cut-out is (nearly) empty - check the bbox and source")


def main():
    out, work = sys.argv[1], sys.argv[2]
    bbox = tuple(float(v) for v in sys.argv[3:7]) if len(sys.argv) >= 7 else BBOX
    os.makedirs(work, exist_ok=True)
    get = lambda a, b: http_range(URL, a, b)
    size = http_size(URL)
    start, cs, us, meth = find_member(get, size, MEMBER)
    print(f"archive {size / 1e9:.1f} GB; {MEMBER}: {cs / 1e9:.2f} GB compressed, {us / 1e9:.2f} GB unpacked, method {meth}")
    free = shutil.disk_usage(work).free
    print(f"free space in {work}: {free / 1e9:.1f} GB")
    if free < us * 1.05 + 1e9:
        sys.exit(f"not enough disk space in {work} for the {us / 1e9:.1f} GB file")
    tif = os.path.join(work, "TAS_CHM_2m.tif")
    n = fetch_member(get, start, cs, meth, tif)
    if n != us:
        sys.exit(f"unpacked {n} bytes, expected {us}")
    crop(tif, out, bbox)
    os.remove(tif)


if __name__ == "__main__":
    main()
