#!/usr/bin/env python3
"""Terrain and water for the web page's north-up map grid (for hillshade and contours).

usage:
  page_terrain.py OUT.npz W S E N [RES]            real data (GA LiDAR + Copernicus + WorldCover; GitHub runner)
  page_terrain.py OUT.npz W S E N [RES] --synthetic made-up terrain, for testing anywhere

W S E N are metres east/north of the model centre (cases.json "centre"); RES defaults to 50 m.
"""
import json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs


class Centre:
    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    synthetic = "--synthetic" in sys.argv
    out = args[0]
    bbox = [float(v) for v in args[1:5]]
    res = float(args[5]) if len(args) > 5 else 50.0
    cfg = json.load(open(os.path.join(bs.ROOT, "cases", "cases.json")))
    c = cfg["centre"]
    fr = Centre(c["lat"], c["lon"])
    base = bs.Base(bbox, res=res)
    print(f"page grid {base.nx} x {base.ny} at {res:.0f} m, E {base.xmin:.0f}..{base.xmax:.0f}, N {base.ymin:.0f}..{base.ymax:.0f}")
    layers = bs.synthetic_layers(base, fr) if synthetic else bs.real_layers(base, fr)
    dem = np.where(np.isfinite(layers["dem"]), layers["dem"], layers["dem_fallback"])
    gap = ~np.isfinite(dem)
    dem = np.where(gap, 0.0, dem)
    water = np.nan_to_num(layers["water"]) > 0.5
    print(f"  terrain: max {dem.max():.0f} m; LiDAR {np.isfinite(layers['dem']).mean() * 100:.0f}%, "
          f"no data {gap.mean() * 100:.1f}%; water {water.mean() * 100:.0f}%")
    if not synthetic and (dem.max() < 900 or water.mean() < 0.05):
        sys.exit("terrain looks wrong (kunanyi missing or no water) - stopping")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    np.savez_compressed(out, dem=dem.astype(np.float32), water=water, gap=gap,
                        E0=base.xmin, N1=base.ymax, res=res, lat0=fr.lat0, lon0=fr.lon0, source=layers["source"])
    print("saved", out)


if __name__ == "__main__":
    main()
