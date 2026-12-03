"""Cut the CSIRO AusTEn tidal constituents (CSIRO_tidal_const_v12.nc, CC BY-SA 4.0) down to Tasmania and Bass Strait,
and describe what is in the file. usage: python austen_subset.py IN.nc OUT.nc"""
import sys, numpy as np, xarray as xr
src, out = sys.argv[1:3]
ds = xr.open_dataset(src, decode_times=False)
print(ds)
for k, v in ds.attrs.items(): print('ATTR', k, '=', str(v)[:300])
for n, v in ds.variables.items(): print('VAR', n, v.dims, v.dtype, {a: str(b)[:80] for a, b in v.attrs.items()})
def find(words):
    for n, v in ds.variables.items():
        u = str(v.attrs.get('units', '')).lower(); sn = str(v.attrs.get('standard_name', '')).lower()
        if any(w in u or w in sn or n.lower().startswith(w) for w in words) and v.ndim == 1: return n
lat = find(['degrees_north', 'latitude', 'lat']); lon = find(['degrees_east', 'longitude', 'lon'])
print('using', lat, lon)
la, lo = ds[lat].values, ds[lon].values; dim = ds[lat].dims[0]
sel = (la > -45.0) & (la < -38.3) & (lo > 142.5) & (lo < 150.5)
print(f'{sel.sum()} of {sel.size} points in the Tasmania box')
sub = ds.isel({dim: np.where(sel)[0]})
sub.to_netcdf(out)
pts = np.c_[lo[sel] * 111e3 * np.cos(np.radians(42)), la[sel] * 111e3]
from scipy.spatial import cKDTree
d, _ = cKDTree(pts).query(pts, k=2)
for name, (a, b, c, e) in {'Storm Bay': (-43.3, -42.8, 147.0, 147.7), 'Bass Strait mid': (-40.5, -39.0, 144.5, 147.5),
                            'Devonport coast': (-41.2, -40.9, 145.9, 146.6), 'Tamar mouth': (-41.15, -40.95, 146.7, 146.95),
                            'Banks Strait': (-40.8, -40.5, 147.9, 148.4)}.items():
    m = (la[sel] > a) & (la[sel] < b) & (lo[sel] > c) & (lo[sel] < e)
    print(f'spacing {name}: {np.median(d[m, 1]) / 1000 if m.any() else float("nan"):.2f} km over {m.sum()} points')
