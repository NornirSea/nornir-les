#!/usr/bin/env python3
"""Sensor readings from a nested run's 50 m maps as the average of the 3 x 3 cells around each sensor (about 150 m
across), so one odd cell (a bridge pier, a leftover roll) can't throw a result. usage: sensor_avg.py RESULT_DIR [...]"""
import json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs

cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cases", "cases.json")))
for d in sys.argv[1:]:
    info = json.load(open(os.path.join(d, "case.json"))); m = np.load(os.path.join(d, "maps.npz"))
    r, di, hs = m["speed_ratio"], m["direction"], [float(h) for h in m["heights"]]
    ch = info["child"]; dx = ch["dx"]; F = info["frame"]
    fr = bs.Frame(dict(direction=info["direction"], length=1, width=1, centre_from_inflow=0), cfg["centre"])
    fr.lat0, fr.lon0, fr.Xc, fr.Yc = F["lat0"], F["lon0"], F["Xc"], F["Yc"]
    print(f"{os.path.basename(d.rstrip('/'))} (inflow {info['direction']:g} deg): speed / incoming 10 m wind, 3 x 3 cells")
    for s in cfg["sensors"]:
        X, Y = fr.en_to_model(*bs.ll_to_en(s["lat"], s["lon"], fr.lat0, fr.lon0))
        i, j = int((X - ch["x0"]) // dx), int((Y - ch["y0"]) // dx)
        k = int(np.argmin([abs(h - max(10.0, s["height"])) for h in hs]))
        if not (1 <= i < r.shape[2] - 1 and 1 <= j < r.shape[1] - 1):
            continue
        blk = r[k, j - 1:j + 2, i - 1:i + 2]; bd = di[k, j - 1:j + 2, i - 1:i + 2]
        ok = np.isfinite(blk) & np.isfinite(bd)
        u = np.mean(blk[ok] * np.sin(np.radians(bd[ok]))); v = np.mean(blk[ok] * np.cos(np.radians(bd[ok])))
        print(f"  {s['name']:22s} {hs[k]:3.0f} m  3x3 {np.mean(blk[ok]):4.2f} from {math.degrees(math.atan2(u, v)) % 360:3.0f}  "
              f"(single cell {r[k, j, i]:4.2f}, range {np.nanmin(blk):4.2f}-{np.nanmax(blk):4.2f})")
