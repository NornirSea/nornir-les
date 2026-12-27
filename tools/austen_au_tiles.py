"""Australia-wide tide height tiles for Nornir Sea from the CSIRO AUSTEn national tidal model (CC BY-SA 4.0).

usage: python3 austen_au_tiles.py CSIRO_tidal_const_v12.nc OUTDIR

The model cells are cut into 5 x 5 degree tiles (with a 0.3 degree overlap so triangles near a tile edge are
whole in the tile the app opens). Each tile holds the cell centres, the tide height constituents as
a*cos + b*sin in mm (Greenwich phase lags, as published; only cells 6 km or less apart, where the model is finer than the worldwide one) and the triangles between cell centres, exactly as
the statewide Tasmania pack (make_tide_tas.py) does, so the app blends across a triangle the same way.

Tile file (gzip of): b'NAU1', u32 ncell, u32 ntri, u8 nk, 3 pad bytes, f32 W E S N,
  u16 x[ncell], u16 y[ncell] (0..65535 across the box, y from the north),
  i16 h[ncell][2*nk] (a1 b1 a2 b2 ... mm), u32 tri[ntri][3].
"""
import sys, os, json, gzip, math, struct
import numpy as np
from scipy.spatial import cKDTree, Delaunay

KEEP = ['M2', 'S2', 'N2', 'K2', 'K1', 'O1', 'P1', 'Q1', 'M4', 'MS4']
TILE, PAD, MAXKM = 5, 0.3, 6.0


def load(src):
    import xarray as xr
    ds = xr.open_dataset(src, decode_times=False)
    names = [n.decode().strip() if isinstance(n, bytes) else str(n).strip() for n in ds['constituent_name'].values]
    keep = [n for n in KEEP if n in names]
    ci = [names.index(n) for n in keep]
    lon, lat = ds['Mesh2_face_x'].values.astype(float), ds['Mesh2_face_y'].values.astype(float)
    amp, pha = ds['h_amp'].values, ds['h_pha'].values
    if amp.shape[0] != lon.size: amp, pha = amp.T, pha.T          # (cell, constituent)
    amp, pha = amp[:, ci].astype(float), pha[:, ci].astype(float)
    print('constituents in file', names, '-> kept', keep, '| h_amp units', ds['h_amp'].attrs.get('units'), '| h_pha units', ds['h_pha'].attrs.get('units'))
    ok = np.isfinite(lon) & np.isfinite(lat) & np.isfinite(amp).all(1) & np.isfinite(pha).all(1) & (amp < 20).all(1)
    print(f'{ok.sum()} of {lon.size} cells usable; lon {lon[ok].min():.2f}..{lon[ok].max():.2f}, lat {lat[ok].min():.2f}..{lat[ok].max():.2f}; '
          f'largest M2 amplitude {amp[ok, 0].max():.2f} m')
    lon, lat, amp, pha = lon[ok], lat[ok], amp[ok], pha[ok]
    # only where the model is finer than the worldwide model (cells MAXKM apart or closer); elsewhere the app falls back to it
    xyz = np.c_[np.cos(np.radians(lat)) * np.cos(np.radians(lon)), np.cos(np.radians(lat)) * np.sin(np.radians(lon)), np.sin(np.radians(lat))] * 6371
    sp = cKDTree(xyz).query(xyz, k=2)[0][:, 1]
    fine = sp <= MAXKM
    print(f'{fine.sum()} of {lon.size} cells are {MAXKM:g} km or less from their neighbour (kept)')
    return keep, lon[fine], lat[fine], amp[fine], pha[fine]


def tiles(keep, lon, lat, amp, pha, out):
    os.makedirs(out, exist_ok=True)
    nk = len(keep)
    H = np.zeros((lon.size, 2 * nk)); g = np.radians(pha)
    H[:, 0::2], H[:, 1::2] = amp * 1000 * np.cos(g), amp * 1000 * np.sin(g)
    H = np.clip(np.rint(H), -32767, 32767).astype('<i2')
    made, total, spac = [], 0, []
    for la0 in range(-50, 0, TILE):
        for lo0 in range(105, 160, TILE):
            W, E, S, N = lo0 - PAD, lo0 + TILE + PAD, la0 - PAD, la0 + TILE + PAD
            sel = np.flatnonzero((lon >= W) & (lon <= E) & (lat >= S) & (lat <= N))
            core = ((lon[sel] >= lo0) & (lon[sel] < lo0 + TILE) & (lat[sel] >= la0) & (lat[sel] < la0 + TILE)).sum()
            if core < 3: continue
            x, y = lon[sel], lat[sel]
            o = np.lexsort((x, np.floor((N - y) / 0.05))); sel, x, y = sel[o], x[o], y[o]     # map order: gzips better
            k0 = math.cos(math.radians(la0 + TILE / 2))
            xy = np.c_[x * 111.2 * k0, y * 111.2]
            sp = cKDTree(xy).query(xy, k=2)[0][:, 1]
            T = Delaunay(xy).simplices
            e = np.max([np.hypot(*(xy[T[:, a]] - xy[T[:, b]]).T) for a, b in ((0, 1), (1, 2), (2, 0))], axis=0)
            tri = T[e <= 2.5 * sp[T].max(1)].astype('<u4')          # as the statewide pack: long triangles span land
            qx = np.rint((x - W) / (E - W) * 65535).astype('<u2'); qy = np.rint((N - y) / (N - S) * 65535).astype('<u2')
            raw = b'NAU1' + struct.pack('<IIB3x4f', sel.size, len(tri), nk, W, E, S, N) + qx.tobytes() + qy.tobytes() + H[sel].tobytes() + tri.tobytes()
            k = f'{la0}_{lo0}'
            open(os.path.join(out, k + '.bin'), 'wb').write(gzip.compress(raw, 9))
            sz = os.path.getsize(os.path.join(out, k + '.bin')); total += sz; made.append(k); spac.append(np.median(sp))
            print(f'  {k}: {core} cells ({sel.size} with overlap), {len(tri)} triangles, median spacing {np.median(sp):.2f} km, {sz / 1e6:.2f} MB')
    json.dump(dict(source='CSIRO AUSTEn national tidal model (Griffin, Herzfeld & Hemer), CC BY-SA 4.0', names=keep, tile=TILE,
                   datum='mean sea level', tiles=made), open(os.path.join(out, 'index.json'), 'w'), separators=(',', ':'))
    print(f'{len(made)} tiles, {total / 1e6:.1f} MB; median cell spacing across tiles {np.median(spac):.2f} km')


def main():
    src, out = sys.argv[1:3]
    tiles(*load(src), out)


if __name__ == '__main__':
    main()
