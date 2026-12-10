"""Split one PMTiles file into pieces small enough for the website (Cloudflare Pages: 25 MiB a file).

Zooms up to LOW_MAX go in OUT_DIR/nz.pmtiles (all of New Zealand). Higher zooms are grouped by the zoom-6 square
they fall in and packed, north to south, into OUT_DIR/nz-1.pmtiles, nz-2.pmtiles, ... each under LIMIT bytes.
The pieces never share a tile. OUT_DIR/nz.json lists them with their bounds, for the app.

usage: python nz_charts_split.py IN.pmtiles OUT_DIR [--low-max 10] [--limit-mb 23]
"""
import argparse, gzip, json, math, os, struct

# ---------- PMTiles v3 (spec: github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md) ----------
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


def tileid_to_zxy(tid):
    acc = 0; z = 0
    while True:
        n = 4 ** z
        if tid < acc + n: break
        acc += n; z += 1
    d = tid - acc; x = y = 0; s = 1; n = 2 ** z
    while s < n:
        rx = 1 & (d // 2); ry = 1 & (d ^ rx)
        if ry == 0:
            if rx == 1: x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        x += s * rx; y += s * ry; d //= 4; s *= 2
    return z, x, y


def varint(b, v):
    while v >= 0x80: b.append((v & 0x7F) | 0x80); v >>= 7
    b.append(v)


def de_varint(b, i):
    v = s = 0
    while True:
        c = b[i]; i += 1; v |= (c & 0x7F) << s; s += 7
        if c < 0x80: return v, i


def ser_dir(entries):
    b = bytearray(); varint(b, len(entries)); last = 0
    for t, _, _, _ in entries: varint(b, t - last); last = t
    for _, rl, _, _ in entries: varint(b, rl)
    for _, _, _, ln in entries: varint(b, ln)
    for i, (_, _, off, ln) in enumerate(entries):
        varint(b, 0 if i and off == entries[i - 1][2] + entries[i - 1][3] else off + 1)
    return gzip.compress(bytes(b), mtime=0)


def parse_dir(raw, comp):
    b = gzip.decompress(raw) if comp == 2 else raw
    n, i = de_varint(b, 0); ids = []; last = 0
    for _ in range(n): d, i = de_varint(b, i); last += d; ids.append(last)
    rls = []; lns = []; offs = []
    for _ in range(n): v, i = de_varint(b, i); rls.append(v)
    for _ in range(n): v, i = de_varint(b, i); lns.append(v)
    for k in range(n):
        v, i = de_varint(b, i)
        offs.append(offs[k - 1] + lns[k - 1] if v == 0 and k else v - 1)
    return list(zip(ids, rls, offs, lns))


def read_all(path):
    """-> header dict, metadata dict, {tileid: bytes} (runs expanded)"""
    buf = open(path, 'rb').read()
    assert buf[:7] == b'PMTiles' and buf[7] == 3, 'not PMTiles v3'
    h = struct.unpack_from('<11Q', buf, 8)
    clustered, icomp, tcomp, ttype, zmin, zmax = struct.unpack_from('<BBBBBB', buf, 96)
    hdr = dict(icomp=icomp, tcomp=tcomp, ttype=ttype, zmin=zmin, zmax=zmax)
    meta = buf[h[2]:h[2] + h[3]]; meta = json.loads(gzip.decompress(meta) if icomp == 2 else meta)
    tiles = {}
    def walk(raw):
        for tid, rl, off, ln in parse_dir(raw, icomp):
            if rl == 0: walk(buf[h[4] + off:h[4] + off + ln]); continue
            data = buf[h[6] + off:h[6] + off + ln]
            for k in range(rl): tiles[tid + k] = data
    walk(buf[h[0]:h[0] + h[1]])
    return hdr, meta, tiles


def write(path, tiles, meta, hdr, zmin, zmax, bounds):
    """tiles: {tileid: bytes}; identical tiles stored once; bounds: (w, s, e, n)"""
    data = bytearray(); seen = {}; entries = []
    for tid in sorted(tiles):
        blob = tiles[tid]
        if blob not in seen: seen[blob] = (len(data), len(blob)); data += blob
        off, ln = seen[blob]
        if entries and entries[-1][0] + entries[-1][1] == tid and entries[-1][2] == off: entries[-1][1] += 1
        else: entries.append([tid, 1, off, ln])
    root = ser_dir(entries); leaves = b''
    if 127 + len(root) > 16384:
        size = 4096
        while True:
            leaves = bytearray(); rents = []
            for i in range(0, len(entries), size):
                blob = ser_dir(entries[i:i + size]); rents.append((entries[i][0], 0, len(leaves), len(blob))); leaves += blob
            root = ser_dir(rents)
            if 127 + len(root) <= 16384: break
            size *= 2
    m = dict(meta); m['minzoom'] = str(zmin); m['maxzoom'] = str(zmax)
    metab = gzip.compress(json.dumps(m).encode(), mtime=0)
    ro = 127; mo = ro + len(root); lo = mo + len(metab); do = lo + len(leaves)
    e7 = lambda v: int(round(v * 1e7))
    out = b'PMTiles' + bytes([3]) + struct.pack('<11Q', ro, len(root), mo, len(metab), lo, len(leaves), do, len(data),
                                                 len(tiles), len(entries), len(seen))
    out += struct.pack('<BBBBBB', 1, 2, hdr['tcomp'], hdr['ttype'], zmin, zmax)
    w, s, e, n = bounds
    out += struct.pack('<iiii', e7(w), e7(s), e7(e), e7(n))
    out += struct.pack('<Bii', zmin, e7((w + e) / 2), e7((s + n) / 2))
    assert len(out) == 127
    with open(path, 'wb') as f:
        f.write(out); f.write(root); f.write(metab); f.write(leaves); f.write(data)
    return os.path.getsize(path)


def tile_bounds(z, x, y):
    n = 2 ** z; lon = lambda v: v / n * 360 - 180
    lat = lambda v: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * v / n))))
    return lon(x), lat(y + 1), lon(x + 1), lat(y)


def union(bs):
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--low-max', type=int, default=10); ap.add_argument('--limit-mb', type=float, default=23)
    a = ap.parse_args(); limit = int(a.limit_mb * 1048576)
    hdr, meta, tiles = read_all(a.src)
    os.makedirs(a.out, exist_ok=True)
    zxy = {tid: tileid_to_zxy(tid) for tid in tiles}
    low = {t: b for t, b in tiles.items() if zxy[t][0] <= a.low_max}
    lowb = union([tile_bounds(*zxy[t]) for t in low])
    size = write(os.path.join(a.out, 'nz.pmtiles'), low, meta, hdr, hdr['zmin'], a.low_max, lowb)
    print(f'nz.pmtiles: zoom {hdr["zmin"]}-{a.low_max}, {len(low)} tiles, {size / 1048576:.1f} MB')
    assert size < limit + 2 * 1048576, 'the low-zoom file alone is too big'
    # higher zooms: grouped by zoom-6 square (a square too big on its own is split into its four zoom-7 squares,
    # and so on), packed north to south, then west to east
    def split(level, tids):
        out = {}
        for t in tids:
            z, x, y = zxy[t]; out.setdefault((level, y >> (z - level), x >> (z - level)), []).append(t)
        return out
    pending = split(6, [t for t in tiles if zxy[t][0] > a.low_max]); groups = {}
    while pending:
        k, tids = pending.popitem(); s = sum(len(b) for b in {tiles[t] for t in tids})
        if s >= limit and k[0] < a.low_max + 1: pending.update(split(k[0] + 1, tids))
        else:
            assert s < limit, f'square {k} alone is {s / 1048576:.1f} MB'
            groups[k] = (tids, s)
    pieces, cur = [], None
    for k in sorted(groups, key=lambda k: (k[1] / 2 ** k[0], k[2] / 2 ** k[0])):
        tids, s = groups[k]
        if cur and cur['size'] + s > limit: pieces.append(cur); cur = None
        cur = cur or {'keys': [], 'tiles': {}, 'size': 0}
        cur['keys'].append(k); cur['tiles'].update({t: tiles[t] for t in tids}); cur['size'] += s
    if cur: pieces.append(cur)
    index = {'low': {'file': 'nz.pmtiles', 'minzoom': hdr['zmin'], 'maxzoom': a.low_max, 'bounds': [round(v, 5) for v in lowb]},
             'high': [], 'attribution': meta.get('attribution', '')}
    for i, p in enumerate(pieces, 1):
        b = union([tile_bounds(l, x, y) for l, y, x in p['keys']]); name = f'nz-{i}.pmtiles'
        size = write(os.path.join(a.out, name), p['tiles'], meta, hdr, a.low_max + 1, hdr['zmax'], b)
        print(f'{name}: zoom {a.low_max + 1}-{hdr["zmax"]}, {len(p["tiles"])} tiles, {len(p["keys"])} squares, {size / 1048576:.1f} MB')
        assert size < 25 * 1048576
        index['high'].append({'file': name, 'minzoom': a.low_max + 1, 'maxzoom': hdr['zmax'], 'bounds': [round(v, 5) for v in b],
                              'squares': [[l, x, y] for l, y, x in p['keys']]})
    # every tile went somewhere, once
    n = len(low) + sum(len(p['tiles']) for p in pieces); assert n == len(tiles), (n, len(tiles))
    json.dump(index, open(os.path.join(a.out, 'nz.json'), 'w'), indent=1)
    print(f'{len(tiles)} tiles in {1 + len(pieces)} files')


if __name__ == '__main__':
    main()
