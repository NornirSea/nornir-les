"""RTOFS: is the top-layer velocity in the surface archive the total or the part on top of the barotropic flow? (prints only)"""
import sys, urllib.request, tarfile, numpy as np
sys.path.insert(0, "scripts")
from world_currents import S3, fields_in_b, read_a, native_grid, find_day
from world_wind import get
day = find_day(24); stem = f"{S3}/rtofs.{day}/rtofs_glo.t00z.f24.archs"
idm, jdm, names = fields_in_b(get(stem + ".b").decode())
with urllib.request.urlopen(stem + ".a.tgz", timeout=600) as r, tarfile.open(fileobj=r, mode="r|gz") as tf:
    for m in tf:
        if m.name.endswith(".a"): f = read_a(tf.extractfile(m), idm, jdm, names); break
la, lo, ang = native_grid(day)
ub, vb, u1, v1 = f["u_btrop"], f["v_btrop"], f["u-vel."], f["v-vel."]
for nm, (u, v) in {"top layer only": (u1, v1), "barotropic only": (ub, vb), "sum": (ub + u1, vb + v1)}.items():
    s = np.hypot(u, v); p = np.nanpercentile(s, [50, 99, 99.9]); j, i = np.unravel_index(np.nanargmax(s), s.shape)
    print(f"{nm:16s} median {p[0]:.2f}  p99 {p[1]:.2f}  p99.9 {p[2]:.2f}  max {np.nanmax(s):.2f} m/s at {la[j, i]:.2f}, {lo[j, i]:.2f}")
    for place, (a, b) in {"Gulf Stream 36-40N 70-74W": ((36, 40), (-74, -70)), "EAC 30-36S 152-156E": ((-36, -30), (152, 156)),
                          "Bass Strait 39-41S 144-148E": ((-41, -39), (144, 148)), "Storm Bay 43-43.5S 147.3-147.8E": ((-43.5, -43), (147.3, 147.8))}.items():
        m = (la > a[0]) & (la < a[1]) & (lo > b[0]) & (lo < b[1])
        print(f"   {place}: max {np.nanmax(s[m]):.2f}, mean {np.nanmean(s[m]):.2f}")
# the angle north of 47 N
print("grid angle (deg) at rows 3000, 3200, cols 0, 1500, 3000:", np.degrees(ang[[3000, 3200]][:, [0, 1500, 3000]]).round(1))
