"""Look at the outside data sources for waves and ocean currents (prints what's there; changes nothing)."""
import json, urllib.request, datetime as dt, re

def get(u, n=None, rng=None):
    req = urllib.request.Request(u, headers={"Range": f"bytes={rng}"} if rng else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read() if n is None else r.read(n)

print("== Open-Meteo marine")
V = "wave_height,wave_direction,wave_period,wind_wave_height,wind_wave_direction,wind_wave_period,swell_wave_height,swell_wave_direction,swell_wave_period,secondary_swell_wave_height"
for name, la, lo in [("Storm Bay", -43.10, 147.50), ("Derwent Sandy Bay", -42.905, 147.345), ("Bass Strait", -40.5, 146.0),
                     ("Devonport heads", -41.16, 146.37), ("inland Tas", -42.0, 146.5)]:
    for extra in ["", "&cell_selection=sea"]:
        u = f"https://marine-api.open-meteo.com/v1/marine?latitude={la}&longitude={lo}&hourly={V}&timeformat=unixtime&timezone=auto&forecast_days=8&past_days=1{extra}"
        try:
            j = json.loads(get(u)); h = j.get("hourly", {})
            i = len(h.get("time", [])) // 8
            print(name, extra or "(default)", "grid", j.get("latitude"), j.get("longitude"), "n", len(h.get("time", [])),
                  {k: h[k][i] for k in V.split(",") if k in h}, "units", j.get("hourly_units", {}).get("wave_height"))
        except Exception as e:
            print(name, extra, "ERROR", getattr(e, "read", lambda: b"")()[:200] or e)
u = f"https://marine-api.open-meteo.com/v1/marine?latitude=-43.1&longitude=147.5&hourly=wave_height,swell_wave_height&models=ecmwf_wam,meteofrance_wave,ncep_gfswave025&forecast_days=2"
try: j = json.loads(get(u)); print("models:", sorted(j["hourly"].keys()))
except Exception as e: print("models ERROR", getattr(e, "read", lambda: b"")()[:300])

print("== ECMWF open data waves")
now = dt.datetime.now(dt.timezone.utc)
for hb in range(6, 48, 6):
    t = now - dt.timedelta(hours=hb); run = t.strftime("%Y%m%d") + f"{t.hour // 6 * 6:02d}"
    for res in ["0p25"]:
        for stream in ["wave", "scwv"]:
            typ = "fc"
            stem = f"https://data.ecmwf.int/forecasts/{run[:8]}/{run[8:]}z/ifs/{res}/{stream}/{run}0000-24h-{stream}-{typ}.index"
            try:
                idx = get(stem).decode().splitlines()
                params = sorted({json.loads(l)["param"] for l in idx})
                lens = {json.loads(l)["param"]: json.loads(l)["_length"] for l in idx}
                print(run, res, stream, params, lens)
            except Exception as e:
                print(run, res, stream, "no", e)
    break
for hb in range(6, 48, 6):
    t = now - dt.timedelta(hours=hb); run = t.strftime("%Y%m%d") + f"{t.hour // 6 * 6:02d}"
    try:
        idx = get(f"https://data.ecmwf.int/forecasts/{run[:8]}/{run[8:]}z/ifs/0p25/wave/{run}0000-144h-wave-fc.index").decode()
        print("wave 144h ok for run", run); break
    except Exception as e: print("wave 144h", run, e)

print("== RTOFS on AWS")
for d in range(0, 3):
    day = (now - dt.timedelta(days=d)).strftime("%Y%m%d")
    try:
        x = get(f"https://noaa-nws-rtofs-pds.s3.amazonaws.com/?list-type=2&prefix=rtofs.{day}/&max-keys=1000").decode()
        keys = re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>.*?<Size>(\d+)</Size>", x)
        print(day, len(keys), "files")
        for k, m, s in keys:
            if "2ds" in k and ("f024" in k or "n024" in k or "f192" in k or "f003" in k): print("  ", k, m, int(s) // 1_000_000, "MB")
        if keys: break
    except Exception as e: print(day, e)
print("== RTOFS on NOMADS (OPeNDAP)")
for p in ["https://nomads.ncep.noaa.gov/dods/rtofs", "https://nomads.ncep.noaa.gov/pub/data/nccf/com/rtofs/prod/"]:
    try: print(p, get(p, 3000).decode(errors="replace")[:1500])
    except Exception as e: print(p, e)
