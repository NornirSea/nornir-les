"""Print what a built case puts upwind of each sensor: terrain, water, trees/buildings/bridge drag (LAD), z0.
usage: python inspect_case.py BUILD_DIR"""
import sys, json, glob, numpy as np
from scipy.io import netcdf_file
d = sys.argv[1]
c = json.load(open(f"{d}/case.json"))
st = glob.glob(f"{d}/*_static_N02")[0]
nc = netcdf_file(st, "r", mmap=False); V = {k: nc.variables[k][:].copy() for k in nc.variables}; nc.close()
zt, lad, z0 = V["zt"], V["lad"], V.get("z0")
zlad = V.get("zlad"); dx = c["dx"]["child"] if isinstance(c["dx"], dict) else 50.0
print("static vars:", list(V), "lad", lad.shape, "zlad", None if zlad is None else zlad[:6])
for s in c["sensors"]:
    if not s.get("inside") or s["name"] == "Tasman Bridge North": continue
    i0, j0 = int(s["Xc"] // dx), int(s["Yc"] // dx)
    print(f"\n{s['name']} (child cell {i0},{j0}); going upwind (wind blows +x); every 100 m:")
    print("  dist  terrain  LAD per level (0-10,10-30,30-50,50-70 m)   sum*dz  z0")
    for dd in range(0, 3001, 100):
        i = i0 - int(dd // dx)
        if i < 0: break
        col = lad[:, j0, i]
        print(f"  {dd:4d}  {zt[j0, i]:6.1f}   " + " ".join(f"{v:5.3f}" for v in col[:4]) + f"   {col.sum() * 20:5.2f}" + (f"  {z0[j0, i]:.3f}" if z0 is not None else ""))
