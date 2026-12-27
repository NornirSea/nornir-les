#!/usr/bin/env python3
"""Worldwide tide-height tiles for Nornir Sea from EOT20 (DGFI-TUM, CC BY 4.0).

--inspect DIR       print the variables in one constituent file
DIR OUT             write OUT/index.json and OUT/{lat0}_{lon0}.bin (10 x 10 degree tiles, 1/8 degree, 81 x 81 points with
                    the shared edge), constituents Q1 O1 P1 K1 2N2 N2 M2 S2 K2 M4 as a = A cos g, b = A sin g (Greenwich
                    phase), int8 with a scale per tile, constituent and part; -128 = no ocean. Tiles with no ocean are left out.
Tile file: 'NTW1', nk (u8), n (u8 = 81), then nk*2 float32 scales (metres per step), then int8 [k][a|b][row from north][col from west].
"""
import sys, os, glob, json, struct, numpy as np
from netCDF4 import Dataset
NAMES = ['Q1', 'O1', 'P1', 'K1', '2N2', 'N2', 'M2', 'S2', 'K2', 'M4']

def find(dirn, name):
    fs = [f for f in glob.glob(os.path.join(dirn, '**', '*.nc'), recursive=True) if 'ocean' in f.lower() and os.path.basename(f).upper().startswith(name.upper() + '_')]
    if not fs: fs = [f for f in glob.glob(os.path.join(dirn, '**', '*.nc'), recursive=True) if 'load' not in f.lower() and os.path.basename(f).upper().split('_')[0] == name.upper()]
    if not fs: raise SystemExit(f'no file for {name}')
    return sorted(fs)[0]

def inspect(dirn):
    f = find(dirn, 'M2'); print('file', f)
    d = Dataset(f)
    for k, v in d.variables.items(): print(k, v.dimensions, v.shape, getattr(v, 'units', ''), getattr(v, 'long_name', ''))
    print({k: getattr(d, k) for k in d.ncattrs()})

def load(dirn, name):
    d = Dataset(find(dirn, name)); V = d.variables
    lat = np.array(V[[k for k in V if k.lower().startswith('lat')][0]][:], float)
    lon = np.array(V[[k for k in V if k.lower().startswith('lon')][0]][:], float)
    ka = [k for k in V if 'amp' in k.lower()]; kp = [k for k in V if 'pha' in k.lower()]
    if ka and kp:
        A = np.ma.filled(V[ka[0]][:].astype(float), np.nan); G = np.ma.filled(V[kp[0]][:].astype(float), np.nan)
        u = getattr(V[ka[0]], 'units', 'cm').lower(); A = A / (100 if 'cm' in u else 1)
        a, b = A * np.cos(np.radians(G)), A * np.sin(np.radians(G))
    else:
        kr = [k for k in V if 'real' in k.lower()][0]; ki = [k for k in V if 'imag' in k.lower()][0]
        u = getattr(V[kr], 'units', 'cm').lower(); s = 1 / (100 if 'cm' in u else 1)
        a = np.ma.filled(V[kr][:].astype(float), np.nan) * s; b = -np.ma.filled(V[ki][:].astype(float), np.nan) * s   # x + iy = A e^{-ig}
    if a.shape != (lat.size, lon.size): a, b = a.T, b.T
    if lat[0] > lat[-1]: lat, a, b = lat[::-1], a[::-1], b[::-1]
    if lon[-1] - lon[0] >= 360 - 1e-6: lon, a, b = lon[:-1], a[:, :-1], b[:, :-1]     # 0 and 360 both given: keep one
    a[~np.isfinite(a) | (np.abs(a) > 100)] = np.nan; b[~np.isfinite(b) | (np.abs(b) > 100)] = np.nan   # fill values -> no ocean
    lon = (lon + 360) % 360; o = np.argsort(lon); lon, a, b = lon[o], a[:, o], b[:, o]
    return lat, lon, a, b

def main(dirn, out):
    os.makedirs(out, exist_ok=True)
    data = [load(dirn, n) for n in NAMES]
    lat, lon = data[0][0], data[0][1]
    step = 0.125; assert abs(lat[1] - lat[0] - step) < 1e-6 and abs(lon[1] - lon[0] - step) < 1e-6, (lat[:3], lon[:3])
    # a regular grid -90..90 / 0..360 (wrapping in longitude), NaN where no ocean
    LAT = np.round(np.arange(-90, 90 + 1e-9, step), 4); LON = np.round(np.arange(0, 360 + 1e-9, step), 4)
    iy = np.round((lat - LAT[0]) / step).astype(int); ix = np.round(lon / step).astype(int) % (LON.size - 1)
    grids = []
    for (_, _, a, b) in data:
        G = np.full((2, LAT.size, LON.size), np.nan, np.float32)
        G[0][np.ix_(iy, ix)] = a; G[1][np.ix_(iy, ix)] = b; G[:, :, -1] = G[:, :, 0]
        grids.append(G)
    n = 81; tiles = []; total = 0
    for la0 in range(-90, 90, 10):
        for lo0 in range(-180, 180, 10):
            r0 = int(round((la0 + 10 - LAT[0]) / step))                 # north edge row; rows run north -> south in the file
            rows = [r0 - j for j in range(n)]
            cols = [int(round(((lo0 + i * step) % 360) / step)) for i in range(n)]
            block = np.stack([g[:, rows][:, :, cols] for g in grids])    # [k][2][n][n]
            if np.isnan(block).all(): continue
            sc = np.nanmax(np.abs(block), axis=(2, 3)); sc = np.where(np.isfinite(sc) & (sc > 0), sc / 127, 1e-4)
            q = np.round(block / sc[:, :, None, None]); q = np.where(np.isnan(block), -128, np.clip(q, -127, 127)).astype(np.int8)
            name = f'{la0}_{lo0}.bin'
            with open(os.path.join(out, name), 'wb') as f:
                f.write(b'NTW1' + struct.pack('BB', len(NAMES), n) + sc.astype('<f4').tobytes() + q.tobytes())
            tiles.append([la0, lo0]); total += os.path.getsize(os.path.join(out, name))
    json.dump({'source': 'EOT20 (DGFI-TUM), CC BY 4.0', 'names': NAMES, 'tile': 10, 'step': step, 'n': n, 'datum': 'mean sea level',
               'tiles': tiles}, open(os.path.join(out, 'index.json'), 'w'), separators=(',', ':'))
    print(f'{len(tiles)} tiles, {total / 1e6:.1f} MB')

if __name__ == '__main__':
    if sys.argv[1] == '--inspect': inspect(sys.argv[2])
    else: main(sys.argv[1], sys.argv[2])
