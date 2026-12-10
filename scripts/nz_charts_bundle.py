"""Pack the NZ chart tiles into small bundle files the website can serve whole.

The website (Cloudflare Pages) ignores byte-range requests and always sends a whole file, so one big PMTiles file
can't be read a piece at a time there. Instead, the tiles of each zoom are grouped by the square GROUP zooms up
(16 x 16 tiles for GROUP 4), and each group is one small file: OUT/z{z}/{x}-{y}.bin. The app downloads the
bundle for the part of the map on screen and reads its tiles out of it; the offline store keeps bundles it has seen.

Bundle format (little-endian): b'NZB1', uint32 count, then count x (uint8 dx, uint8 dy, uint32 offset, uint32
length) where dx, dy are the tile's place in the group square and offset is from the start of the tile data that
follows the table; each tile is a gzip-compressed Mapbox Vector Tile, as tippecanoe wrote it.
OUT/nz.json lists the bundles that exist, so the app never asks for one that doesn't.

usage: python nz_charts_bundle.py OUT_DIR IN.pmtiles [IN2.pmtiles ...] [--group 4]
"""
import argparse, json, os, shutil, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nz_charts_split import read_all, tileid_to_zxy

MAX_FILES = 15000


def pack(tiles):
    """tiles: [(dx, dy, blob)] -> bundle bytes"""
    table = bytearray(b'NZB1') + struct.pack('<I', len(tiles)); data = bytearray()
    for dx, dy, blob in sorted(tiles):
        table += struct.pack('<BBII', dx, dy, len(data), len(blob)); data += blob
    return bytes(table + data)


def unpack(buf):
    assert buf[:4] == b'NZB1'
    n, = struct.unpack_from('<I', buf, 4); base = 8 + 10 * n; out = {}
    for i in range(n):
        dx, dy, off, ln = struct.unpack_from('<BBII', buf, 8 + 10 * i)
        out[(dx, dy)] = buf[base + off:base + off + ln]
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('src', nargs='+'); ap.add_argument('--group', type=int, default=4)
    a = ap.parse_args(); G = a.group
    tiles = {}; zs = []
    for src in a.src:
        hdr, meta, t = read_all(src); tiles.update(t); zs += [hdr['zmin'], hdr['zmax']]
        assert hdr['tcomp'] == 2 and hdr['ttype'] == 1, 'expected gzip vector tiles'
    hdr = dict(hdr, zmin=min(zs), zmax=max(zs))
    groups = {}
    for tid, blob in tiles.items():
        z, x, y = tileid_to_zxy(tid); g = max(0, z - G); s = z - g
        groups.setdefault((z, x >> s, y >> s), []).append((x - ((x >> s) << s), y - ((y >> s) << s), blob))
    assert len(groups) < MAX_FILES, f'{len(groups)} bundles: too many files for the website'
    if os.path.isdir(a.out): shutil.rmtree(a.out)
    sizes = []; index = {}
    for (z, bx, by), ts in groups.items():
        d = os.path.join(a.out, f'z{z}'); os.makedirs(d, exist_ok=True)
        b = pack(ts); open(os.path.join(d, f'{bx}-{by}.bin'), 'wb').write(b); sizes.append(len(b))
        index.setdefault(str(z), []).append(f'{bx}-{by}')
    # read every bundle back and compare with the source
    for (z, bx, by), ts in groups.items():
        got = unpack(open(os.path.join(a.out, f'z{z}', f'{bx}-{by}.bin'), 'rb').read())
        assert got == {(dx, dy): b for dx, dy, b in ts}, (z, bx, by)
    v = time.strftime('%Y%m%d%H%M', time.gmtime())
    json.dump({'format': 'NZB1', 'group': G, 'minzoom': hdr['zmin'], 'maxzoom': hdr['zmax'], 'v': v,
               'attribution': 'LINZ, CC BY 4.0', 'bundles': {z: sorted(index[z]) for z in sorted(index, key=int)}},
              open(os.path.join(a.out, 'nz.json'), 'w'), separators=(',', ':'))
    sizes.sort()
    print(f'{len(tiles)} tiles in {len(groups)} bundles, {sum(sizes) / 1048576:.1f} MB; bundle sizes: median '
          f'{sizes[len(sizes) // 2] / 1024:.0f} KB, 95% under {sizes[int(len(sizes) * .95)] / 1024:.0f} KB, largest {sizes[-1] / 1024:.0f} KB')
    for z in sorted(index, key=int): print(f'  zoom {z}: {len(index[z])} bundles')


if __name__ == '__main__':
    main()
