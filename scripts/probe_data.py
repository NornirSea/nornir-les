"""Look at the outside data sources for waves and ocean currents (prints what's there; changes nothing)."""
import json, urllib.request, datetime as dt, re, collections, subprocess

def get(u, rng=None):
    req = urllib.request.Request(u, headers={"Range": f"bytes={rng}"} if rng else {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()
now = dt.datetime.now(dt.timezone.utc)
print("== ECMWF wave params")
for hb in range(0, 48, 6):
    t = now - dt.timedelta(hours=hb); run = t.strftime("%Y%m%d") + f"{t.hour // 6 * 6:02d}"
    try:
        idx = [json.loads(l) for l in get(f"https://data.ecmwf.int/forecasts/{run[:8]}/{run[8:]}z/ifs/0p25/wave/{run}0000-24h-wave-fc.index").decode().splitlines()]
        print(run, [(e["param"], e.get("levtype"), e["_length"]) for e in idx]); break
    except Exception as e: print(run, e)
for st in (0, 3, 90, 144, 150, 240):
    try: get(f"https://data.ecmwf.int/forecasts/{run[:8]}/{run[8:]}z/ifs/0p25/wave/{run}0000-{st}h-wave-fc.index"); print("step", st, "ok")
    except Exception as e: print("step", st, e)
print("== RTOFS names")
day = (now - dt.timedelta(days=1)).strftime("%Y%m%d")
keys = []; tok = ""
while True:
    x = get(f"https://noaa-nws-rtofs-pds.s3.amazonaws.com/?list-type=2&prefix=rtofs.{day}/&max-keys=1000" + (f"&continuation-token={urllib.parse.quote(tok)}" if tok else "")).decode()
    keys += re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", x)
    m = re.search(r"<NextContinuationToken>([^<]+)<", x)
    if not m: break
    tok = m.group(1)
pat = collections.Counter(re.sub(r"[fn]\d{3}", "fNNN", k.split("/")[-1]) for k, s in keys)
for p, n in sorted(pat.items()): print(n, p)
for k, s in keys:
    if "2ds" in k and "f024" in k: print(k, int(s) // 1_000_000, "MB")
subprocess.run(["pip", "install", "--quiet", "netCDF4"])
import netCDF4
for nm in ["rtofs_glo_2ds_f024_diag.nc", "rtofs_glo_2ds_f024_prog.nc"]:
    u = f"https://noaa-nws-rtofs-pds.s3.amazonaws.com/rtofs.{day}/{nm}"
    try:
        open("/tmp/x.nc", "wb").write(get(u))
        d = netCDF4.Dataset("/tmp/x.nc")
        print(nm, {k: (v.dimensions, v.shape, getattr(v, "units", "")) for k, v in d.variables.items()})
        if "Longitude" in d.variables:
            lo = d["Longitude"][:]; la = d["Latitude"][:]
            print(" lon range", float(lo.min()), float(lo.max()), " lat", float(la.min()), float(la.max()), "row0 lat", la[0, :3], "col lat", la[:3, 0], la[-3:, 0])
            print(" lat along col 0 at rows 0, 1000, 2000, 2500, 3000:", [float(la[r, 0]) for r in (0, 1000, 2000, 2500, 3000)])
            print(" lon along row 1500 cols 0..3, last:", lo[1500, :3], lo[1500, -2:])
        for k in ("u_velocity", "v_velocity", "u_barotropic_velocity", "ssh", "sst"):
            if k in d.variables: a = d[k][:]; print(" ", k, a.shape, "max", float(abs(a).max()), "fill", getattr(d[k], "_FillValue", None))
    except Exception as e: print(nm, e)
