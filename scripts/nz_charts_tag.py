"""Tag each GeoJSON feature (one per line) with the zoom range of its chart band (tippecanoe minzoom/maxzoom), and print
a summary: feature count, geometry types and the attribute names with an example value.

LINZ gives longitudes east of 180 as 180-360 (Chatham Islands, Kermadecs). Tippecanoe wraps those round the world,
which drew features as bands right across the map, so they are moved to -180..-180 here, and anything that crosses
the 180 line is cut there and its two halves kept as one feature.
Usage: nz_charts_tag.py IN.geojsons OUT.geojsons MINZOOM MAXZOOM"""
import json, sys
from shapely.geometry import shape, mapping, box
from shapely import affinity

src, dst, z, zmax = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
WEST, EAST = box(-180, -90, 180, 90), box(180, -90, 540, 90)


def lons(c):
    if isinstance(c[0], (int, float)): yield c[0]
    else:
        for p in c: yield from lons(p)


def fix_dateline(g):
    """geometry dict -> geometry dict inside -180..180, or None if nothing is left"""
    xs = list(lons(g['coordinates']))
    geom = None
    if max(xs) - min(xs) > 180:          # crosses 180 written with negative longitudes (179 ... -179): make it 179 ... 181
        geom = shape(shift_neg(g)); xs = [x + 360 if x < 0 else x for x in xs]
    if max(xs) <= 180 and min(xs) >= -180: return g
    geom = geom or shape(g)
    if min(xs) >= 180: return mapping(affinity.translate(geom, -360))
    w = geom.intersection(WEST); e = affinity.translate(geom.intersection(EAST), -360)
    parts = [p for p in (w, e) if not p.is_empty]
    if not parts: return None
    u = parts[0] if len(parts) == 1 else parts[0].union(parts[1]) if geom.geom_type.endswith('Point') else type_join(parts)
    return mapping(u)


def shift_neg(g):
    def f(c):
        if isinstance(c[0], (int, float)): return [c[0] + 360 if c[0] < 0 else c[0], *c[1:]]
        return [f(p) for p in c]
    return {'type': g['type'], 'coordinates': f(g['coordinates'])}


def type_join(parts):
    from shapely.geometry import MultiPolygon, MultiLineString, GeometryCollection
    flat = []
    for p in parts: flat += list(getattr(p, 'geoms', [p]))
    polys = [p for p in flat if p.geom_type == 'Polygon']; lines = [p for p in flat if p.geom_type == 'LineString']
    if polys and not lines: return MultiPolygon(polys)
    if lines and not polys: return MultiLineString(lines)
    return GeometryCollection(flat)


moved = 0
n, kinds, example = 0, {}, {}
with open(src, encoding='utf-8') as fi, open(dst, 'w', encoding='utf-8') as fo:
    for line in fi:
        line = line.strip().lstrip('\x1e')
        if not line:
            continue
        f = json.loads(line)
        if f.get('type') != 'Feature' or not f.get('geometry'):
            continue
        g = fix_dateline(f['geometry'])
        if g is None: continue
        if g is not f['geometry']: moved += 1; f['geometry'] = g
        f['tippecanoe'] = {'minzoom': z, 'maxzoom': zmax}
        g = f['geometry']['type']; kinds[g] = kinds.get(g, 0) + 1
        for k, v in (f.get('properties') or {}).items():
            if v not in (None, '') and k not in example:
                example[k] = v
        fo.write(json.dumps(f, separators=(',', ':')) + '\n'); n += 1
print(f'  {n} features {kinds}, {moved} moved or cut at the 180 line')
print('  fields: ' + ', '.join(f'{k}={str(v)[:24]}' for k, v in sorted(example.items())))
