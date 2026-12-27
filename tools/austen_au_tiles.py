"""Australia-wide tide tiles for Nornir Sea (heights and tidal currents) from the CSIRO AUSTEn national tidal model
(CC BY-SA 4.0), the same model as the statewide Tasmania pack (nornir-forecast tools/windfield/make_tide_tas.py).

usage: python3 austen_au_tiles.py CSIRO_tidal_const_v12.nc OUTDIR

Every model cell is kept, with its distance to the nearest other cell: the app takes tidal currents from all of
them (the worldwide model has none) but tide heights only where the cells are 6 km or less apart (finer than the
worldwide model; elsewhere it falls back to that). The cells are triangulated once for the whole country (sinusoidal projection about 132E), long
triangles that span land are dropped as in the Tasmania pack, and each triangle goes to the 5 x 5 degree tile that
holds its centre. A tile holds its triangles and every cell they use, each cell with a country-wide id, so the app
joins tiles without seams or doubled cells.

Tile file (gzip of): b'NAU2', u32 ncell, u32 ntri, u8 nk, 3 pad bytes, f32 W E S N (box of the tile's cells),
  u32 gid[ncell], u16 x[ncell], u16 y[ncell] (0..65535 across the box, y from the north), u16 spacing_m[ncell],
  i16 h[ncell][2*nk] (tide height a1 b1 a2 b2 ... mm),
  i16 ab[ncell][4*nk] (u a1 b1 ... then v a1 b1 ... mm/s: depth-averaged current, east and north),
  u32 tri[ntri][3] (local cell numbers).
"""
import sys, os, json, gzip, struct
import numpy as np
from scipy.spatial import cKDTree, Delaunay

KEEP = ['M2', 'S2', 'N2', 'K2', 'K1', 'O1', 'P1', 'Q1', 'M4', 'MS4']
TILE, LON0 = 5, 132.0


def ellipse_to_uv(maj, mn, inc, pha):
    """t_tide ep2ap: ellipse (major, signed minor, inclination deg CCW from east, phase deg) -> u, v amp and phase (deg)."""
    ecc = np.where(maj > 0, mn / np.where(maj > 0, maj, 1), 0)
    wp = (1 + ecc) / 2 * maj * np.exp(1j * np.radians(inc - pha))
    wm = (1 - ecc) / 2 * maj * np.exp(1j * np.radians(inc + pha))
    cu, cv = wp + np.conj(wm), -1j * (wp - np.conj(wm))
    return np.abs(cu), -np.degrees(np.angle(cu)), np.abs(cv), -np.degrees(np.angle(cv))


def load(src):
    import xarray as xr
    ds = xr.open_dataset(src, decode_times=False)
    names = [n.decode().strip() if isinstance(n, bytes) else str(n).strip() for n in ds['constituent_name'].values]
    keep = [n for n in KEEP if n in names]
    ci = [names.index(n) for n in keep]
    lon, lat = ds['Mesh2_face_x'].values.astype(float), ds['Mesh2_face_y'].values.astype(float)
    def col(k):
        a = ds[k].values
        if a.shape[0] != lon.size: a = a.T                  # (cell, constituent)
        return a[:, ci].astype(float)
    V = {k: col(k) for k in ('h_amp', 'h_pha', 'u_maj', 'u_min', 'u_inc', 'u_pha')}
    print('constituents in file', names, '-> kept', keep, '| units', {k: ds[k].attrs.get('units') for k in V})
    return keep, lon, lat, V


def clean(lon, lat, V):
    ok = np.isfinite(lon) & np.isfinite(lat)
    for k in V: ok &= np.isfinite(V[k]).all(1)
    ok &= (np.nan_to_num(V['h_amp'], nan=99) < 20).all(1)
    lo, la = np.where(ok, lon, 0), np.where(ok, lat, 0)
    xyz = np.c_[np.cos(np.radians(la)) * np.cos(np.radians(lo)), np.cos(np.radians(la)) * np.sin(np.radians(lo)), np.sin(np.radians(la))] * 6371
    xyz[~ok] = 1e6 * (1 + np.arange((~ok).sum()))[:, None]     # far away: never anyone's neighbour
    sp = cKDTree(xyz).query(xyz, k=2)[0][:, 1]
    fine = ok
    print(f'{ok.sum()} of {lon.size} cells usable (kept); {(ok & (sp <= 6)).sum()} are 6 km or less from their neighbour')
    gid = np.flatnonzero(fine)
    return gid, lon[fine], lat[fine], {k: v[fine] for k, v in V.items()}, sp[fine]


def coefs(V):
    nk = V['h_amp'].shape[1]
    g = np.radians(V['h_pha'])
    H = np.zeros((len(g), 2 * nk)); H[:, 0::2], H[:, 1::2] = V['h_amp'] * 1000 * np.cos(g), V['h_amp'] * 1000 * np.sin(g)
    au, pu, av, pv = ellipse_to_uv(V['u_maj'], V['u_min'], V['u_inc'], V['u_pha'])
    AB = np.zeros((len(g), 4 * nk))
    AB[:, 0:2 * nk:2], AB[:, 1:2 * nk:2] = au * np.cos(np.radians(pu)) * 1000, au * np.sin(np.radians(pu)) * 1000
    AB[:, 2 * nk::2], AB[:, 2 * nk + 1::2] = av * np.cos(np.radians(pv)) * 1000, av * np.sin(np.radians(pv)) * 1000
    clip = lambda a: np.clip(np.rint(a), -32767, 32767).astype('<i2')
    return clip(H), clip(AB)


def triangles(lon, lat, sp):
    xy = np.c_[(lon - LON0) * np.cos(np.radians(lat)) * 111.2, lat * 111.2]     # sinusoidal, km
    T = Delaunay(xy).simplices
    e = np.max([np.hypot(*(xy[T[:, a]] - xy[T[:, b]]).T) for a, b in ((0, 1), (1, 2), (2, 0))], axis=0)
    keep = e <= 2.5 * sp[T].max(1)
    print(f'{keep.sum()} of {len(T)} triangles kept')
    return T[keep]


def write(out, keep, gid, lon, lat, sp, H, AB, T):
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith('.bin'): os.remove(os.path.join(out, f))
    nk = len(keep)
    tla = (np.floor(lat[T].mean(1) / TILE) * TILE).astype(int); tlo = (np.floor(lon[T].mean(1) / TILE) * TILE).astype(int)
    made, total = [], 0
    for la0, lo0 in sorted(set(zip(tla.tolist(), tlo.tolist()))):
        tri = T[(tla == la0) & (tlo == lo0)]
        cells = np.unique(tri)
        x, y = lon[cells], lat[cells]
        o = np.lexsort((x, np.floor((y.max() - y) / 0.05))); cells = cells[o]
        loc = np.full(len(lon), -1, np.int64); loc[cells] = np.arange(len(cells))
        W, E, S, N = lon[cells].min(), lon[cells].max(), lat[cells].min(), lat[cells].max()
        E, N = max(E, W + 1e-4), max(N, S + 1e-4)
        qx = np.rint((lon[cells] - W) / (E - W) * 65535).astype('<u2'); qy = np.rint((N - lat[cells]) / (N - S) * 65535).astype('<u2')
        spm = np.clip(np.rint(sp[cells] * 1000), 0, 65535).astype('<u2')
        lt = loc[tri]; assert lt.min() >= 0
        raw = (b'NAU2' + struct.pack('<IIB3x4f', len(cells), len(tri), nk, W, E, S, N) + gid[cells].astype('<u4').tobytes()
               + qx.tobytes() + qy.tobytes() + spm.tobytes() + H[cells].tobytes() + AB[cells].tobytes() + lt.astype('<u4').tobytes())
        k = f'{la0}_{lo0}'
        path = os.path.join(out, k + '.bin'); open(path, 'wb').write(gzip.compress(raw, 9))
        sz = os.path.getsize(path); total += sz; made.append(k)
        print(f'  {k}: {len(cells)} cells, {len(tri)} triangles, median spacing {np.median(sp[cells]):.2f} km, {sz / 1e6:.2f} MB')
    ver = f'{len(made)}-{total}'
    json.dump(dict(source='CSIRO AUSTEn national tidal model (Griffin, Herzfeld & Hemer), CC BY-SA 4.0', names=keep, tile=TILE,
                   datum='mean sea level', format='NAU2', ver=ver, scale=1000, tiles=made),
              open(os.path.join(out, 'index.json'), 'w'), separators=(',', ':'))
    print(f'{len(made)} tiles, {total / 1e6:.1f} MB (version {ver})')


def main():
    src, out = sys.argv[1:3]
    keep, lon, lat, V = load(src)
    gid, lon, lat, V, sp = clean(lon, lat, V)
    H, AB = coefs(V)
    T = triangles(lon, lat, sp)
    write(out, keep, gid, lon, lat, sp, H, AB, T)


if __name__ == '__main__':
    main()
