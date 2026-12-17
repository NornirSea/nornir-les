#!/usr/bin/env python3
"""Free check of the regional model's wind direction against Bureau stations out on the water.

Reads the Bureau's Daily Weather Observations (9 am and 3 pm wind, last ~14 months) for a few stations around
Storm Bay, picks the observations made when the wind ~1.5 km up (850 hPa, ECMWF at Hobart) was from the NW
(293-338 deg, 12 m/s or more), and compares the surface direction and how far it is turned from the 850 hPa wind
with the model (results/setas/NW/maps.npz). Prints summaries only; the Bureau data is not saved.

    bom_dwo_check.py DWO_DIR [--model results/setas/NW]

DWO_DIR holds IDCJDW<code>.<YYYYMM>.csv files (downloaded by the workflow).
"""
import csv, glob, io, json, math, os, sys, datetime
from zoneinfo import ZoneInfo
import numpy as np

STATIONS = {   # DWO code: name, lat, lon, height above ground (m) or sea for cliff-top sites
    "7040": ("Dennes Point (N tip of Bruny)", -43.06, 147.36, 6),
    "7054": ("Tasman Island (cliff top 240 m)", -43.24, 148.00, 240),
    "7010": ("Maria Island (Point Lesueur)", -42.66, 148.02, 28),
    "7007": ("Cape Bruny", -43.49, 147.15, 55),
    "7061": ("Dunalley", -42.89, 147.81, 10),
    "7021": ("Hobart (Ellerslie Rd)", -42.89, 147.33, 10),
}
PTS = {p: i * 22.5 for i, p in enumerate("N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split())}
TZ = ZoneInfo("Australia/Hobart")
R = 6371000.0


def upper():
    rows = {}
    for f in ("results/era5/hobart_upper.json", "results/era5/hobart_upper_recent.json"):
        if not os.path.exists(f):
            continue
        h = json.load(open(f))["hourly"]
        for i, t in enumerate(h["time"]):
            d, s = h["wind_direction_850hPa"][i], h["wind_speed_850hPa"][i]
            if d is not None and s is not None:
                rows[t] = (float(d), float(s))
    return rows


def read_dwo(path):
    raw = open(path, "rb").read().decode("latin-1")
    lines = raw.splitlines()
    k = next((i for i, l in enumerate(lines) if '"Date"' in l or l.startswith(",Date") or ",Date," in l), None)
    if k is None:
        return []
    rd = csv.reader(io.StringIO("\n".join(lines[k:])))
    head = [c.strip().lower() for c in next(rd)]
    col = lambda name: next((i for i, c in enumerate(head) if c.startswith(name)), None)
    di = col("date")
    out = []
    for r in rd:
        if not r or di is None or len(r) <= di or not r[di].strip()[:4].isdigit():
            continue
        y, m, d = (int(x) for x in r[di].strip().split("-"))
        for hh, tag in ((9, "9am"), (15, "3pm")):
            a, b = col(f"{tag} wind direction"), col(f"{tag} wind speed")
            if a is None or b is None or len(r) <= max(a, b):
                continue
            dd, ss = r[a].strip().upper(), r[b].strip()
            if dd not in PTS or not ss.replace(".", "").isdigit():
                continue            # calm or missing
            t = datetime.datetime(y, m, d, hh, tzinfo=TZ).astimezone(datetime.timezone.utc)
            out.append((t.strftime("%Y-%m-%dT%H:00"), PTS[dd], float(ss) / 3.6))
    return out


def cmean(a):
    a = np.radians(np.asarray(a, float))
    return (math.degrees(math.atan2(np.sin(a).mean(), np.cos(a).mean())) + 360) % 360


def turn(a, b):
    return (np.asarray(a, float) - np.asarray(b, float) + 180) % 360 - 180


def model_at(mdir, lat, lon, height):
    info = json.load(open(os.path.join(mdir, "case.json")))
    m = np.load(os.path.join(mdir, "maps.npz"))
    fr, dx = info["frame"], float(m["dx"])
    n = math.radians(lat - fr["lat0"]) * R
    e = math.radians(lon - fr["lon0"]) * R * math.cos(math.radians(fr["lat0"]))
    a, b, c, d = fr["xh"][0], fr["yh"][0], fr["xh"][1], fr["yh"][1]
    det = a * d - b * c
    X, Y = fr["Xc"] + (e * d - b * n) / det, fr["Yc"] + (a * n - c * e) / det
    i, j = int(Y // dx), int(X // dx)
    ny, nx = m["water"].shape
    if not (0 <= i < ny and 0 <= j < nx):
        return None
    hs = list(m["heights"]); k = int(np.argmin([abs(h - min(height, 50)) for h in hs]))
    sl = (slice(max(0, i - 2), i + 3), slice(max(0, j - 2), j + 3))     # 500 m box: the station's 100 m cell can be a cliff
    return dict(level=hs[k], dir=cmean(m["direction"][k][sl]), ratio=float(np.median(m["speed_ratio"][k][sl])),
                water=bool(m["water"][i, j]), geo=json.load(open(os.path.join(mdir, "case.json"))).get("geostrophic_dir"))


def main():
    dwo = sys.argv[1]
    mdir = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "results/setas/NW"
    up = upper()
    case = json.load(open(os.path.join(mdir, "case.json")))
    sfc = float(case.get("direction", 315.0))
    geo = case.get("geostrophic_dir") or (case.get("geostrophic") or {}).get("upper_from") or \
          (case.get("turning") or {}).get("upper_from") or (sfc - 10.0)   # upper wind ~10 deg backed
    geo = float(geo)
    print(f"850 hPa hours available: {len(up)} ({min(up)} .. {max(up)})")
    print(f"model: {mdir}; surface wind from {sfc:.0f} deg, upper wind from {geo:.0f} deg; "
          f"observations used when the 850 hPa wind was within 22.5 deg of {geo:.0f}, 12 m/s or more\n")
    obs_all = {}
    for code in STATIONS:
        obs = []
        for f in sorted(glob.glob(os.path.join(dwo, f"IDCJDW{code}.*.csv"))):
            obs += read_dwo(f)
        obs_all[code] = {o[0]: o for o in obs if o[0] in up and abs(turn(up[o[0]][0], geo)) <= 22.5 and up[o[0]][1] >= 12}
    REF = "7040"   # Dennes Point: exposed shore at the Derwent mouth (Hobart's Ellerslie Rd sits among buildings)
    hob = obs_all.get(REF, {})
    mh = model_at(mdir, *STATIONS[REF][1:3], STATIONS[REF][3])
    print(f"{'station':34s} {'obs':>4s} {'surface':>8s} {'x Dennes':>9s} | {'model dir':>9s} {'x Dennes':>9s} {'model/inflow':>12s}")
    for code, (name, lat, lon, h) in STATIONS.items():
        sel = obs_all[code]
        md = model_at(mdir, lat, lon, h)
        if not md:
            print(f"{name:34s} outside the model"); continue
        both = [t for t in sel if t in hob and hob[t][2] > 1.0]
        meas = np.median([sel[t][2] / hob[t][2] for t in both]) if len(both) >= 5 else float("nan")
        mrat = md["ratio"] / mh["ratio"] if mh else float("nan")
        sd = cmean([o[1] for o in sel.values()]) if sel else float("nan")
        print(f"{name:34s} {len(sel):4d} {sd:8.0f} {meas:9.2f} | {md['dir']:9.0f} {mrat:9.2f} {md['ratio']:12.2f}   (pairs: {len(both)})")
    print("\n'x Dennes': station wind speed over Dennes Point (N tip of Bruny) at the same 9 am / 3 pm observation (median), "
          "and the model's speed at the station over its speed at Dennes Point. Cliff-top and hill sites are compared at the "
          "model's highest map level (50 m).")


if __name__ == "__main__":
    main()
