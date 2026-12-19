"""Debug the coastal fill of the current tiles (prints only)."""
import sys, numpy as np
sys.path.insert(0, "scripts")
from world_currents import native_grid, fetch_step, find_day, xyz
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree
day = find_day(24); la, lo, ang = native_grid(day); ux, vy = fetch_step(day, 6)
print("ux", ux.dtype, ux.shape, "nan", int(np.isnan(ux).sum()), "ang nan", int(np.isnan(ang).sum()), "la nan", int(np.isnan(la).sum()))
land = ~np.isfinite(ux); dist, (iy, ix) = distance_transform_edt(land, return_indices=True)
m = land & (dist <= 5); print("fill cells", int(m.sum()))
u2 = ux.copy(); u2[m] = ux[iy[m], ix[m]]
tree = cKDTree(xyz(la.ravel(), lo.ravel()).astype(np.float32))
for plo, pla in [(147.9, -40.8), (147.7, -40.8), (145.3, -40.8)]:
    d, k = tree.query(xyz(np.array([pla]), np.array([plo])).astype(np.float32)); j, i = np.unravel_index(k[0], la.shape)
    print(plo, pla, "->", (j, i), "dist", float(np.degrees(d[0])), "land", bool(land[j, i]), "edt", float(dist[j, i]), "src", (int(iy[j, i]), int(ix[j, i])), "u", float(ux[j, i]), "filled", float(u2[j, i]), "ang", float(ang[j, i]))
