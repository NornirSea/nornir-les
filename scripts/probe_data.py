"""GFS (NOAA AWS) and GEM global (MSC Datamart): what files and fields are there (prints only)."""
import urllib.request, datetime as dt, re
def get(u, n=None):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read() if n is None else r.read(n)
now = dt.datetime.now(dt.timezone.utc)
print("== GFS")
for h in range(3, 30, 6):
    t = now - dt.timedelta(hours=h); d, hh = t.strftime("%Y%m%d"), f"{t.hour // 6 * 6:02d}"
    u = f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d}/{hh}/atmos/gfs.t{hh}z.pgrb2.0p25.f144.idx"
    try:
        idx = get(u).decode(); print("run", d, hh, "f144 ok"); print("\n".join(l for l in idx.splitlines() if re.search(r":(UGRD|VGRD):10 m above|:GUST:surface", l)))
        idx0 = get(u.replace("f144", "f000")).decode(); print("f000:", [l for l in idx0.splitlines() if ":GUST:surface" in l]); break
    except Exception as e: print(d, hh, e)
print("== GEM")
for p in ["https://dd.weather.gc.ca/today/model_gem_global/15km/grib2/lat_lon/", "https://dd.weather.gc.ca/model_gem_global/15km/grib2/lat_lon/",
          "https://dd.weather.gc.ca/today/model_gdps/", "https://dd.weather.gc.ca/"]:
    try: x = get(p).decode(errors="replace"); print(p, re.findall(r'href="([^"?]+)"', x)[:40])
    except Exception as e: print(p, e)
