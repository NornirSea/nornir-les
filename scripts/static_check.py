#!/usr/bin/env python3
"""Print a check of a nested case's PALM static files (diagnostics only; changes nothing).

usage: static_check.py BUILDDIR
For each *_static* file: every variable's range and any non-finite or fill values, then the ground and surface
along the outflow (last columns), inflow (first columns) and the two side rows of the grid, where PALM's open
boundaries are. Used to compare a case that crashed at its outflow edge with one that ran.
"""
import glob, os, sys
import numpy as np
from scipy.io import netcdf_file


def strip(name, a, sl):
    s = a[sl]
    return f"{name}: max {np.nanmax(s):.1f} mean {np.nanmean(s):.1f}"


def main(d):
    for p in sorted(glob.glob(os.path.join(d, "*_static*"))):
        f = netcdf_file(p, "r", mmap=False)
        print(f"== {os.path.basename(p)}")
        for k, v in f.variables.items():
            a = np.array(v.data, dtype=float)
            fill = getattr(v, "_FillValue", None)
            nfill = int((a == float(fill)).sum()) if fill is not None else 0
            bad = int((~np.isfinite(a)).sum())
            g = a[np.isfinite(a)]
            if fill is not None:
                g = g[g != float(fill)]
            print(f"  {k:16} {str(a.shape):16} min {g.min() if g.size else float('nan'):10.3f} max {g.max() if g.size else float('nan'):10.3f}"
                  f"  non-finite {bad}  fill {nfill}")
        zt = np.array(f.variables["zt"].data, dtype=float)
        wt = np.array(f.variables["water_type"].data, dtype=float)
        wfill = float(getattr(f.variables["water_type"], "_FillValue", -127))
        water = wt != wfill
        ny, nx = zt.shape
        print(f"  grid {nx} x {ny}")
        for lab, sl in (("outflow  last 5 cols", np.s_[:, -5:]), ("outflow cols -20..-5", np.s_[:, -20:-5]),
                        ("inflow  first 5 cols", np.s_[:, :5]), ("inflow   cols 5..20", np.s_[:, 5:20]),
                        ("side0    first 5 rows", np.s_[:5, :]), ("side1    last 5 rows", np.s_[-5:, :])):
            print(f"  {lab}: {strip('ground', zt, sl)} m, water {water[sl].mean() * 100:.0f}%")
        # the steepest step between neighbouring cells, and where it is (cell units)
        gx = np.abs(np.diff(zt, axis=1)); gy = np.abs(np.diff(zt, axis=0))
        j, i = np.unravel_index(np.argmax(gx), gx.shape); print(f"  steepest step along the wind {gx.max():.0f} m at i={i}, j={j}")
        j, i = np.unravel_index(np.argmax(gy), gy.shape); print(f"  steepest step across the wind {gy.max():.0f} m at i={i}, j={j}")
        # cyclic sides: the two side rows meet each other in PALM
        print(f"  side rows: ground differs by up to {np.abs(zt[0] - zt[-1]).max():.0f} m; water differs in {(water[0] != water[-1]).sum()} of {nx} cells")
        # ground and water per kilometre in the last 3 km before the outflow edge
        k = int(round(1000 / (float(f.variables['x'].data[1]) - float(f.variables['x'].data[0]))))
        for c in range(3):
            sl = np.s_[:, nx - (c + 1) * k: nx - c * k]
            print(f"  outflow km {c + 1} from the edge: ground max {zt[sl].max():.0f} m, water {water[sl].mean() * 100:.0f}%,"
                  f" land rows with ground > 50 m: {int((zt[sl] > 50).any(axis=1).sum())}")
        f.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "build")
