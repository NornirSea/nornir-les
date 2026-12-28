"""Merge the LINZ chart scale bands into one consistent chart per zoom range, fitted to OpenStreetMap's coastline.

Why: the app draws on Mapbox maps, whose land, roads and shoreline come from OpenStreetMap. Chart data laid over
them shows two coastlines (water over land, roads in the water) and, with several chart scales stacked, general
charts' rough coasts wherever no detailed chart exists. So, for each zoom range:

  1. One depth picture: every place takes the most detailed chart that covers it (a chart covers its depth areas
     and its land); the general charts are cut away under it.
  2. OpenStreetMap decides the shoreline: depth areas, depth lines and soundings are trimmed to OSM water.
  3. Where OSM has water inside the charts but the chart has none (new marinas, reclaimed land since removed,
     coast differences), the gap is filled as 0-2 m and marked gap=1: never deeper than the chart vouches for.
  4. Rocks, wrecks and obstructions are kept wherever they are, even on the OSM land side.

Zoom ranges (tile zooms): l0 3-6 general chart only; l1 7-8 adds 1:350k-1.5M; l2 9-10 adds 1:90k-350k;
l3 11-12 adds 1:22k-90k and 1:4k-22k (shown enlarged beyond 12). Output layers, one file each, features tagged
with their tile zooms: dep (depth areas: drval1, drval2, gap), cnt (valdco), snd (depth), haz (kind, valsou, watlev).

usage: nz_charts_merge.py IN_DIR WATER.geojsons OUT_DIR
  IN_DIR holds {dep,cnt,snd,rck,wrk,obs,lnd}_b{0..4}.geojsons (one GeoJSON feature per line, longitudes in -180..180)
"""
import json, os, sys, time
import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import shape, mapping, box

BANDS = ['b0', 'b1', 'b2', 'b3', 'b4']
MKEEP = ['catlit', 'colour', 'litchr', 'sigper', 'siggrp', 'valnmr', 'height', 'orient', 'objnam', 'boyshp', 'bcnshp', 'catlam', 'catcam',
         'catspm', 'colpat', 'topshp', 'catmor', 'cathaf', 'catrea', 'restrn', 'catach', 'inform', 'catmfa', 'cattrk', 'catnav', 'trafic', 'catpip']
LEVELS = [('l0', 1, 3, 6), ('l1', 2, 7, 8), ('l2', 3, 9, 10), ('l3', 5, 11, 12)]   # name, bands used, tile zooms
REGION = shapely.union_all([box(165, -53, 180, -28), box(-180, -45, -175, -42)])     # NZ waters and the Chathams
T0 = time.time()


def log(*a): print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def load(path, keep=None):
    """-> (geometries array, properties list); only features in REGION, repaired"""
    gs, ps = [], []
    if not os.path.exists(path): return np.array([], dtype=object), []
    for line in open(path, encoding='utf-8'):
        line = line.strip().lstrip('\x1e')
        if not line: continue
        f = json.loads(line)
        if not f.get('geometry'): continue
        g = shape(f['geometry'])
        if not g.is_valid: g = shapely.make_valid(g)
        if g.is_empty or not g.intersects(REGION): continue
        p = f.get('properties') or {}
        gs.append(g); ps.append({k: p[k] for k in keep if p.get(k) is not None} if keep else {})
    return np.array(gs, dtype=object), ps


def polys(g):
    """polygonal parts of a geometry (difference and intersection can return mixed collections)"""
    out = [p for p in shapely.get_parts(g) if p.geom_type in ('Polygon', 'MultiPolygon') and not p.is_empty]
    return shapely.union_all(out) if len(out) > 1 else (out[0] if out else None)


def lines(g):
    out = [p for p in shapely.get_parts(g) if p.geom_type in ('LineString', 'MultiLineString') and not p.is_empty]
    return shapely.union_all(out) if len(out) > 1 else (out[0] if out else None)


class Cover:
    """a set of polygons that can be cut out of other shapes, looked up locally"""
    def __init__(self, geoms):
        self.g = np.array([p for p in geoms if p is not None and not p.is_empty], dtype=object); self.t = STRtree(self.g)

    def minus(self, g):
        idx = self.t.query(g, predicate='intersects')
        if not len(idx): return g
        return g.difference(shapely.union_all(self.g[idx]))

    def covers(self, pts):
        """points -> bool array: inside any polygon"""
        hit = np.zeros(len(pts), bool)
        if not len(pts) or not len(self.g): return hit
        pi, _ = self.t.query(pts, predicate='intersects'); hit[pi] = True
        return hit

    def clip(self, g):
        idx = self.t.query(g, predicate='intersects')
        if not len(idx): return None
        parts = shapely.intersection(g, self.g[idx])
        parts = [p for p in parts if not p.is_empty]
        return shapely.union_all(parts) if parts else None


def write(path, items, zmin, zmax):
    n = 0
    with open(path, 'a', encoding='utf-8') as fo:
        for g, p in items:
            if g is None or g.is_empty: continue
            fo.write(json.dumps({'type': 'Feature', 'properties': p, 'geometry': mapping(g),
                                 'tippecanoe': {'minzoom': zmin, 'maxzoom': zmax}}, separators=(',', ':')) + '\n'); n += 1
    return n


def main():
    src, water_path, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    for k in ('dep', 'cnt', 'snd', 'haz', 'nav', 'are', 'lin'): open(os.path.join(out, k + '.geojsons'), 'w').close()
    water_g, _ = load(water_path)
    water = Cover(water_g); log(f'OSM water: {len(water_g)} pieces')
    D = {}
    for b in BANDS:
        D[b] = {'dep': load(f'{src}/dep_{b}.geojsons', ['drval1', 'drval2']), 'cnt': load(f'{src}/cnt_{b}.geojsons', ['valdco']),
                'snd': load(f'{src}/snd_{b}.geojsons', ['depth']), 'lnd': load(f'{src}/lnd_{b}.geojsons'),
                'haz': [(load(f'{src}/{k}_{b}.geojsons', ['valsou', 'watlev', 'catwrk', 'catobs']), k) for k in ('rck', 'wrk', 'obs')]}
        D[b]['cover'] = list(D[b]['dep'][0]) + [polys(g) for g in D[b]['lnd'][0]]
        # (1.172.0) marks, areas and lines: one list per band, each feature tagged with its kind
        D[b]['nav'], D[b]['are'], D[b]['lin'] = [], [], []
        for fn in sorted(os.listdir(src)):
            if not (fn.startswith('m_') and fn.endswith(f'_{b}.geojsons')): continue
            kind = fn[2:-len(f'_{b}.geojsons')]; g, p = load(f'{src}/{fn}', MKEEP)
            for gg, pp in zip(g, p):
                t = gg.geom_type; pp = dict(pp, kind=kind)
                (D[b]['nav'] if 'Point' in t else D[b]['are'] if 'Polygon' in t else D[b]['lin']).append((gg, pp))
        log(b, {k: len(D[b][k][0]) for k in ('dep', 'cnt', 'snd', 'lnd')})
    for name, nb, zmin, zmax in LEVELS:
        used = BANDS[:nb]; counts = {}
        dep_out, cnt_out, snd_out, haz_out = [], [], [], []
        for j, b in enumerate(used):
            finer = Cover([p for fb in used[j + 1:] for p in D[fb]['cover']])
            dg, dp = D[b]['dep']
            for g, p in zip(dg, dp):
                g = polys(finer.minus(g)) if len(finer.g) else g
                if g is None: continue
                g = water.clip(g); g = polys(g) if g is not None else None
                if g is not None: dep_out.append((g, dict(p, gap=0)))
            cg, cp = D[b]['cnt']
            for g, p in zip(cg, cp):
                g = lines(finer.minus(g)) if len(finer.g) else g
                if g is None: continue
                g = water.clip(g); g = lines(g) if g is not None else None
                if g is not None: cnt_out.append((g, p))
            sg, sp = D[b]['snd']
            if len(sg):
                keep = ~finer.covers(sg) & water.covers(sg)
                snd_out += [(g, p) for g, p, k in zip(sg, sp, keep) if k]
            for (hg, hp), kind in D[b]['haz']:
                if not len(hg): continue
                keep = ~finer.covers(hg)
                haz_out += [(g, dict(p, kind=kind)) for g, p, k in zip(hg, hp, keep) if k]
        nav_out, are_out, lin_out = [], [], []
        for j, b in enumerate(used):          # (1.172.0) where a more detailed chart covers, its marks, areas and lines are used instead
            finer = Cover([p for fb in used[j + 1:] for p in D[fb]['cover']])
            if D[b]['nav']:
                pts = np.array([g for g, _ in D[b]['nav']], dtype=object); keep = ~finer.covers(pts)
                nav_out += [it for it, k in zip(D[b]['nav'], keep) if k]
            for g, p in D[b]['are']:
                g = polys(finer.minus(g)) if len(finer.g) else g
                if g is not None: are_out.append((g, p))
            for g, p in D[b]['lin']:
                g = lines(finer.minus(g)) if len(finer.g) else g
                if g is not None: lin_out.append((g, p))
        # gaps: OSM water inside this level's charts that no depth area covers -> 0-2 m, marked
        cov = Cover([p for b in used for p in D[b]['cover']]); deps = Cover([g for g, _ in dep_out])
        tiny = (360 / 256 / 2 ** zmax * 2) ** 2           # about 2 x 2 screen pixels at the level's top zoom, in degrees^2
        gaps = 0
        for w in water.g:
            inside = cov.clip(w)
            if inside is None: continue
            gap = polys(deps.minus(inside))
            if gap is None: continue
            for part in shapely.get_parts(gap):
                if part.area > tiny: dep_out.append((part, {'drval1': 0, 'drval2': 2, 'gap': 1})); gaps += 1
        counts = {'dep': write(f'{out}/dep.geojsons', dep_out, zmin, zmax), 'cnt': write(f'{out}/cnt.geojsons', cnt_out, zmin, zmax),
                  'snd': write(f'{out}/snd.geojsons', snd_out, zmin, zmax), 'haz': write(f'{out}/haz.geojsons', haz_out, zmin, zmax),
                  'nav': write(f'{out}/nav.geojsons', nav_out, zmin, zmax), 'are': write(f'{out}/are.geojsons', are_out, zmin, zmax),
                  'lin': write(f'{out}/lin.geojsons', lin_out, zmin, zmax), 'gaps': gaps}
        log(f'{name} (tile zooms {zmin}-{zmax}, bands {used[0]}-{used[-1]}):', counts)


if __name__ == '__main__':
    main()
