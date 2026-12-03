"""Cut the CSIRO AusTEn tidal constituents (CSIRO_tidal_const_v12.nc, CC BY-SA 4.0) down to Tasmania and Bass Strait.
Keeps the face (cell) centres, depth and the tidal ellipse and height constituents, as published.
usage: python austen_subset.py IN.nc OUT.npz"""
import sys, numpy as np, xarray as xr
src, out = sys.argv[1:3]
ds = xr.open_dataset(src, decode_times=False)
lo, la = ds['Mesh2_face_x'].values, ds['Mesh2_face_y'].values
sel = np.where((la > -45.0) & (la < -38.3) & (lo > 142.5) & (lo < 150.5))[0]
print(f'{sel.size} of {lo.size} cells in the Tasmania box')
keep = {k: ds[k].values[sel].astype(np.float32) for k in
        ['u_maj', 'u_min', 'u_inc', 'u_pha', 'u_maj_err', 'h_amp', 'h_pha', 'Mesh2_depth']}
names = [n.decode().strip() if isinstance(n, bytes) else str(n).strip() for n in ds['constituent_name'].values]
attrs = {k: str(v) for k, v in ds.attrs.items()}
for k in ['u_maj', 'u_min', 'u_inc', 'u_pha', 'h_pha']: print(k, ds[k].attrs)
print('constituents', names, ds['constituent_frequency'].values)
print('modelled_period', ds['modelled_period'].values, ds['modelled_period'].attrs)
for k in ('Acknowledgement', 'History', 'Abstract', 'Disclaimer'): print(k, ':', attrs.get(k))
np.savez_compressed(out, lon=lo[sel], lat=la[sel], names=np.array(names), freq=ds['constituent_frequency'].values,
                    period=ds['modelled_period'].values, attrs=np.array(repr(attrs)), **keep,
                    xb=ds['Mesh2_face_xbnds'].values[sel].astype(np.float32), yb=ds['Mesh2_face_ybnds'].values[sel].astype(np.float32))
