"""RTOFS around Banks Strait: which model cells are sea (prints only)."""
import sys, numpy as np
sys.path.insert(0, "scripts")
from world_currents import native_grid, fetch_step, find_day
day = find_day(24); la, lo, ang = native_grid(day); u, v = fetch_step(day, 24)
m = (la > -41.4) & (la < -39.4) & (lo > 146.4) & (lo < 149.0)
jj, ii = np.where(m); j0, j1, i0, i1 = jj.min(), jj.max(), ii.min(), ii.max()
print("rows", j0, j1, "cols", i0, i1, "lat step", la[j0 + 1, i0] - la[j0, i0], "lon step", lo[j0, i0 + 1] - lo[j0, i0])
sub = np.isfinite(u[j0:j1 + 1, i0:i1 + 1])[::-1]
print("sea # / land . (north at top, 146.4E..149E, 39.4S..41.4S, every 2nd cell)")
for r in sub[::2]: print("".join("#" if x else "." for x in r[::2]))
from scipy.spatial import cKDTree
from world_currents import xyz
tree = cKDTree(xyz(la.ravel(), lo.ravel()).astype(np.float32))
for nm, plo, pla in [("Banks Strait", 147.9, -40.75), ("off Bridport", 147.4, -40.95), ("Storm Bay", 147.5, -43.1)]:
    d, k = tree.query(xyz(np.array([pla]), np.array([plo])).astype(np.float32), k=4)
    print(nm, "nearest model points:", [(round(float(la.ravel()[q]), 3), round(float(lo.ravel()[q]), 3), round(float(np.degrees(dd)), 3), float(u.ravel()[q])) for dd, q in zip(d[0], k[0])])
