"""Tag each GeoJSON feature (one per line) with the zoom its chart band starts at (tippecanoe minzoom), and print
a summary: feature count, geometry types and the attribute names with an example value.
Usage: nz_charts_tag.py IN.geojsons OUT.geojsons MINZOOM MAXZOOM"""
import json, sys

src, dst, z, zmax = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
n, kinds, example = 0, {}, {}
with open(src, encoding='utf-8') as fi, open(dst, 'w', encoding='utf-8') as fo:
    for line in fi:
        line = line.strip().lstrip('\x1e')
        if not line:
            continue
        f = json.loads(line)
        if f.get('type') != 'Feature' or not f.get('geometry'):
            continue
        f['tippecanoe'] = {'minzoom': z, 'maxzoom': zmax}
        g = f['geometry']['type']; kinds[g] = kinds.get(g, 0) + 1
        for k, v in (f.get('properties') or {}).items():
            if v not in (None, '') and k not in example:
                example[k] = v
        fo.write(json.dumps(f, separators=(',', ':')) + '\n'); n += 1
print(f'  {n} features {kinds}')
print('  fields: ' + ', '.join(f'{k}={str(v)[:24]}' for k, v in sorted(example.items())))
