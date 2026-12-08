#!/usr/bin/env python3
"""Nornir Sea's saved forecast (forecast.json): the ECMWF and GFS wind for Hobart from Open-Meteo, in the app's format.
The app uses it only when it can't reach Open-Meteo itself (offline). Run on every site build, so it is never more
than about an hour old. If Open-Meteo can't be reached, the file is left as it is and the build carries on.

usage: python3 sea_forecast.py OUT.json
"""
import datetime as dt
import json
import os
import sys
import urllib.request

URL = ("https://api.open-meteo.com/v1/forecast?latitude=-42.886&longitude=147.345"
       "&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&models=ecmwf_ifs025,gfs_seamless"
       "&wind_speed_unit=kn&timezone=Australia%2FHobart&forecast_days=8")


def build(j):
    h = j["hourly"]
    col = lambda k, m: h.get(f"{k}_{m}") or [None] * len(h["time"])
    ew, eg, ed = col("wind_speed_10m", "ecmwf_ifs025"), col("wind_gusts_10m", "ecmwf_ifs025"), col("wind_direction_10m", "ecmwf_ifs025")
    gw, gg, gd = col("wind_speed_10m", "gfs_seamless"), col("wind_gusts_10m", "gfs_seamless"), col("wind_direction_10m", "gfs_seamless")
    hours = []
    for i, t in enumerate(h["time"]):                       # t is Hobart time, e.g. 2026-12-08T15:00
        d = ed[i] if ed[i] is not None else gd[i]
        if d is None or (ew[i] is None and gw[i] is None):
            continue
        hours.append(dict(t=t, dir=d, ecmwf=[ew[i], eg[i]], gfs=[gw[i], gg[i]]))
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=j.get("utc_offset_seconds", 39600))
    return dict(issued=now.strftime("%Y-%m-%d %H:%M"), hours=hours)


def main(out):
    try:
        with urllib.request.urlopen(URL, timeout=30) as r:
            fc = build(json.load(r))
        if len(fc["hours"]) < 24:
            raise ValueError(f"only {len(fc['hours'])} hours")
    except Exception as e:                                   # keep the last good file
        print(f"saved forecast not refreshed ({e}); keeping {'the old one' if os.path.exists(out) else 'none'}")
        return
    tmp = out + ".tmp"
    with open(tmp, "w") as f:
        json.dump(fc, f, separators=(",", ":"))
    os.replace(tmp, out)
    print(f"saved forecast: {len(fc['hours'])} hours from {fc['hours'][0]['t']}, issued {fc['issued']} Hobart time")


if __name__ == "__main__":
    main(sys.argv[1])
