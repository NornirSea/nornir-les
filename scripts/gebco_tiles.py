"""Shallow-water depth bands from the GEBCO 2026 world grid, as one PMTiles file of PNG tiles.

Depths are used exactly as GEBCO publishes them (whole metres below mean sea level, one value
per 15 arc-second cell). Nothing is shifted to a tide datum, smoothed or interpolated: every
map pixel takes the band of the single GEBCO cell it falls in (nearest cell).

A cell is shaded only when GEBCO's own Type Identifier grid does not mark it as land (TID 0)
and its elevation is below zero. Bands (depth d in metres below MSL, GEBCO values are whole metres):
  1: d <= 2   2: 2 < d <= 5   3: 5 < d <= 10   4: 10 < d <= 20   5: 20 < d <= 30
Deeper than 30 m and land are transparent. Tiles with nothing to shade are left out.

usage: python gebco_tiles.py OUT.pmtiles ELEV_GEOTIFF.zip TID_GEOTIFF.zip [--zmin 6] [--zmax 8]
"""
import argparse, gzip, hashlib, io, json, math, os, re, shutil, struct, sys, tempfile, zipfile
import numpy as np
from PIL import Image

BANDS = [(0, 2, '#7db7e3'), (2, 5, '#9ccaee'), (5, 10, '#bcdcf3'), (10, 20, '#d6e9f7'), (20, 30, '#e6f1fa')]
CITE = ('GEBCO Bathymetric Compilation Group 2026 (2026) The GEBCO_2026 Grid - a continuous terrain model '
        'for oceans and land at 15 arc-second intervals. doi:10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa')
NAME_RE = re.compile(r'n(-?[\d.]+)_s(-?[\d.]+)_w(-?[\d.]+)_e(-?[\d.]+)(?:_geotiff)?\.tif$', re.I)


def classify(elev, tid):
    """GEBCO elevation (m, + up) and TID -> band index 0..5 (0 = not shaded)."""
    d = -elev.astype(np.int32)
    sea = (elev < 0) & (tid != 0)
    c = np.zeros(elev.shape, np.uint8)
    c[sea & (d >= 1) & (d <= BANDS[0][1])] = 1
    for i, (lo, hi, _) in enumerate(BANDS[1:], 2):
        c[sea & (d > lo) & (d <= hi)] = i
    return c


def members(zpath):
    with zipfile.ZipFile(zpath) as z:
        out = {}
        for n in z.namelist():
            m = NAME_RE.search(n)
            if m: out[tuple(float(v) for v in m.groups())] = n
        return out


def extract(zpath, name, tmp):
    p = os.path.join(tmp, os.path.basename(name))
    with zipfile.ZipFile(zpath) as z, z.open(name) as src, open(p, 'wb') as dst:
        shutil.copyfileobj(src, dst, 1 << 24)
    return p


def read_tif(p):
    import rasterio
    with rasterio.open(p) as r:
        return r.read(1), r.bounds


def build_grid(elev_zip, tid_zip):
    em, tm = members(elev_zip), members(tid_zip)
    if len(em) != 8 or set(em) != set(tm):
        sys.exit(f'expected the same 8 GEBCO tiles in both zips, got {len(em)} and {len(tm)}')
    G = cpd = None
    with tempfile.TemporaryDirectory() as tmp:
        for key in sorted(em):
            n, s, w, e = key
            pe = extract(elev_zip, em[key], tmp); elev, b = read_tif(pe); os.remove(pe)
            pt = extract(tid_zip, tm[key], tmp); tid, bt = read_tif(pt); os.remove(pt)
            if elev.shape != tid.shape: sys.exit(f'shape mismatch {em[key]}')
            for v, want in ((b.top, n), (b.bottom, s), (b.left, w), (b.right, e)):
                if abs(v - want) > 1e-6: sys.exit(f'bounds of {em[key]} do not match its name: {b}')
            c = round(elev.shape[1] / (e - w))
            if elev.shape != (round((n - s) * c), round((e - w) * c)): sys.exit('not a regular grid')
            if G is None:
                cpd = c; G = np.zeros((180 * cpd, 360 * cpd), np.uint8)
                print(f'grid {G.shape[1]} x {G.shape[0]} ({cpd} cells per degree)', flush=True)
            elif c != cpd: sys.exit('tiles have different cell sizes')
            r0, c0 = round((90 - n) * cpd), round((w + 180) * cpd)
            for k in range(0, elev.shape[0], 2048):
                part = classify(elev[k:k + 2048], tid[k:k + 2048])
                G[r0 + k:r0 + k + part.shape[0], c0:c0 + part.shape[1]] = part
            print(f'  {os.path.basename(em[key])}: {np.count_nonzero(G[r0:r0 + elev.shape[0], c0:c0 + elev.shape[1]]):,} shaded cells', flush=True)
            del elev, tid
    return G, cpd


# ---------- tiles ----------
def tile_lat(y, n):
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))


PAL = [0, 0, 0] + sum([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, _, c in BANDS], [])
ALPHA = bytes([0] + [255] * len(BANDS))


def png(a):
    im = Image.fromarray(a, 'P'); im.putpalette(PAL)
    buf = io.BytesIO(); im.save(buf, 'PNG', transparency=ALPHA, optimize=True)
    return buf.getvalue()


def make_tiles(G, cpd, zmin, zmax):
    step = max(1, cpd // 4)                      # presence map: 0.25 degree cells
    R, C = G.shape[0] // step, G.shape[1] // step
    pres = np.zeros((R, C), bool)
    for r in range(0, R, 64):                     # in strips, to keep memory down
        r1 = min(R, r + 64)
        pres[r:r1] = (G[r * step:r1 * step, :C * step].reshape(r1 - r, step, C, step) > 0).any(axis=(1, 3))
    pix = (np.arange(256) + .5) / 256
    for z in range(zmin, zmax + 1):
        n = 2 ** z; cnt = 0
        for y in range(n):
            lat_t, lat_b = tile_lat(y, n), tile_lat(y + 1, n)
            pr0, pr1 = int((90 - lat_t) * cpd) // step, min(R, int((90 - lat_b) * cpd) // step + 1)
            lats = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + pix) / n))))
            rows = np.clip(((90 - lats) * cpd).astype(np.int64), 0, G.shape[0] - 1)
            band_has = pres[pr0:pr1].any(axis=0)
            for x in range(n):
                lon_w = x / n * 360 - 180
                pc0, pc1 = int((lon_w + 180) * cpd) // step, min(C, int((lon_w + 360 / n + 180) * cpd) // step + 1)
                if not band_has[pc0:pc1].any(): continue
                lons = (x + pix) / n * 360 - 180
                cols = np.clip(((lons + 180) * cpd).astype(np.int64), 0, G.shape[1] - 1)
                a = G[np.ix_(rows, cols)]
                if not a.any(): continue
                cnt += 1
                yield z, x, y, png(a)
        print(f'  zoom {z}: {cnt:,} tiles', flush=True)


# ---------- PMTiles v3 writer ----------
def zxy_to_tileid(z, x, y):
    acc = sum(4 ** t for t in range(z)); n = 2 ** z; d = 0; s = n // 2
    while s > 0:
        rx = 1 if x & s else 0; ry = 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1: x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        s //= 2
    return acc + d


def varint(b, v):
    while v >= 0x80: b.append((v & 0x7F) | 0x80); v >>= 7
    b.append(v)


def ser_dir(entries):
    b = bytearray(); varint(b, len(entries)); last = 0
    for t, _, _, _ in entries: varint(b, t - last); last = t
    for _, rl, _, _ in entries: varint(b, rl)
    for _, _, _, ln in entries: varint(b, ln)
    for i, (_, _, off, ln) in enumerate(entries):
        varint(b, 0 if i and off == entries[i - 1][2] + entries[i - 1][3] else off + 1)
    return gzip.compress(bytes(b), mtime=0)


def write_pmtiles(path, tiles, meta, zmin, zmax):
    data = bytearray(); seen = {}; entries = []; addressed = 0
    for z, x, y, blob in tiles:
        tid = zxy_to_tileid(z, x, y); h = hashlib.sha256(blob).digest()
        if h not in seen: seen[h] = (len(data), len(blob)); data += blob
        off, ln = seen[h]; addressed += 1
        entries.append([tid, 1, off, ln])
    entries.sort()
    runs = []
    for e in entries:
        if runs and runs[-1][0] + runs[-1][1] == e[0] and runs[-1][2] == e[2]: runs[-1][1] += 1
        else: runs.append(list(e))
    root = ser_dir(runs); leaves = b''
    if 127 + len(root) > 16384:
        size = 4096
        while True:
            leaves = bytearray(); rents = []
            for i in range(0, len(runs), size):
                blob = ser_dir(runs[i:i + size]); rents.append((runs[i][0], 0, len(leaves), len(blob))); leaves += blob
            root = ser_dir(rents)
            if 127 + len(root) <= 16384: break
            size *= 2
    metab = gzip.compress(json.dumps(meta).encode(), mtime=0)
    ro = 127; mo = ro + len(root); lo = mo + len(metab); do = lo + len(leaves)
    e7 = lambda v: int(round(v * 1e7))
    hdr = b'PMTiles' + bytes([3]) + struct.pack('<11Q', ro, len(root), mo, len(metab), lo, len(leaves), do, len(data),
                                                 addressed, len(runs), len(seen))
    hdr += struct.pack('<BBBBBB', 1, 2, 1, 2, zmin, zmax)          # clustered, gzip dirs, tiles uncompressed, PNG
    hdr += struct.pack('<iiii', e7(-180), e7(-85.0511), e7(180), e7(85.0511))
    hdr += struct.pack('<Bii', zmax, e7(147.33), e7(-42.88))
    assert len(hdr) == 127
    with open(path, 'wb') as f:
        f.write(hdr); f.write(root); f.write(metab); f.write(leaves); f.write(data)
    return addressed, len(seen)


# ---------- reader (self-check) ----------
def de_varint(b, i):
    v = s = 0
    while True:
        c = b[i]; i += 1; v |= (c & 0x7F) << s; s += 7
        if c < 0x80: return v, i


def parse_dir(raw):
    b = gzip.decompress(raw); n, i = de_varint(b, 0); ids = []; last = 0
    for _ in range(n): d, i = de_varint(b, i); last += d; ids.append(last)
    rls = []; lns = []; offs = []
    for _ in range(n): v, i = de_varint(b, i); rls.append(v)
    for _ in range(n): v, i = de_varint(b, i); lns.append(v)
    for k in range(n):
        v, i = de_varint(b, i)
        offs.append(offs[k - 1] + lns[k - 1] if v == 0 and k else v - 1)
    return list(zip(ids, rls, offs, lns))


def read_tile(buf, z, x, y):
    h = struct.unpack_from('<11Q', buf, 8); tid = zxy_to_tileid(z, x, y)
    ent = parse_dir(buf[h[0]:h[0] + h[1]])
    for _ in range(4):
        cand = [e for e in ent if e[0] <= tid]
        if not cand: return None
        t, rl, off, ln = cand[-1]
        if rl == 0: ent = parse_dir(buf[h[4] + off:h[4] + off + ln]); continue
        return buf[h[6] + off:h[6] + off + ln] if tid < t + rl else None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out'); ap.add_argument('elev_zip'); ap.add_argument('tid_zip')
    ap.add_argument('--zmin', type=int, default=6); ap.add_argument('--zmax', type=int, default=8)
    a = ap.parse_args()
    G, cpd = build_grid(a.elev_zip, a.tid_zip)
    meta = {'name': 'GEBCO 2026 shallow water', 'attribution': '<a href="https://www.gebco.net">GEBCO 2026 Grid</a>',
            'citation': CITE, 'format': 'png', 'type': 'overlay',
            'description': 'Depth bands below mean sea level from GEBCO 2026, as published (nearest cell, no '
                           'interpolation, no tide datum shift). Not for navigation.',
            'bands_m_below_msl': [[lo, hi] for lo, hi, _ in BANDS], 'colours': [c for _, _, c in BANDS]}
    kept = []
    def tiles():
        for t in make_tiles(G, cpd, a.zmin, a.zmax):
            if len(kept) < 400: kept.append(t)
            yield t
    addressed, unique = write_pmtiles(a.out, tiles(), meta, a.zmin, a.zmax)
    print(f'wrote {a.out}: {os.path.getsize(a.out) / 1e6:.1f} MB, {addressed:,} tiles ({unique:,} distinct)')
    buf = open(a.out, 'rb').read()
    for z, x, y, blob in kept:
        assert read_tile(buf, z, x, y) == blob, (z, x, y)
    print(f'self-check: {len(kept)} tiles read back identically')


if __name__ == '__main__':
    main()
