#!/usr/bin/env python3
"""Magnetic declination grid for Nornir Sea's measuring tool (21 Dec 2026).

    make_declination.py OUT.json [YEAR]

World Magnetic Model (the newest WMM coefficients shipped with pygeomag) at sea level, every 5 degrees of latitude and
longitude, in tenths of a degree, east positive. The app interpolates between grid points (good to a few tenths of a
degree away from the poles) and shows magnetic bearing = true bearing - declination. Rebuild about once a year
(declination drifts up to about 0.2 degrees a year): run the "Declination grid" workflow.
"""
import json, sys, os, glob, datetime as dt
import pygeomag
from pygeomag import GeoMag

out = sys.argv[1]
now = dt.date.today(); year = float(sys.argv[2]) if len(sys.argv) > 2 else round(now.year + (now.timetuple().tm_yday + 182) / 365.25, 2)  # mid next six months
cofs = sorted(glob.glob(os.path.join(os.path.dirname(pygeomag.__file__), "**", "WMM*.COF"), recursive=True))
print("coefficient files:", [os.path.basename(c) for c in cofs])
cof = [c for c in cofs if "HR" not in os.path.basename(c).upper()][-1]
gm = GeoMag(coefficients_file=cof)
print("using", os.path.basename(cof), "for", year)
for nm, la, lo in (("Hobart", -42.88, 147.33), ("Devonport", -41.18, 146.36), ("Sydney", -33.86, 151.21), ("Perth", -31.95, 115.86),
                   ("Auckland", -36.85, 174.76), ("Wellington", -41.29, 174.78), ("London", 51.5, -0.12), ("Cambridge Bay", 69.12, -105.06)):
    print(f"  {nm:14s} {gm.calculate(glat=la, glon=lo, alt=0, time=year).d:+.2f}")
step = 5; lats = list(range(-90, 91, step)); lons = list(range(-180, 181, step)); v = []
for la in lats:
    la2 = max(-89.9, min(89.9, la))
    for lo in lons:
        v.append(round(gm.calculate(glat=la2, glon=lo, alt=0, time=year).d * 10))
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
json.dump({"model": os.path.basename(cof), "year": year, "step": step, "lat0": -90, "lon0": -180, "nlat": len(lats), "nlon": len(lons),
           "units": "tenths of a degree, east positive", "v": v}, open(out, "w"), separators=(",", ":"))
print("written", out, os.path.getsize(out), "bytes")
