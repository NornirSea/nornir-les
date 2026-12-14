#!/usr/bin/env python3
"""Audit a built regional case (no PALM run): checks the inputs against independent references and writes a
report and a picture.
usage: region_audit.py BUILD_DIR OUT_DIR NE_LAND.shp [NE_ISLANDS.shp ...]
  - water / land against the Natural Earth 10 m coastline (cells more than 1 km from that coastline)
  - terrain heights at known peaks and places
  - roughness by surface type, trees, buildings, the tapered edges
  - sensors and the 50 m box, namelist values
Exit code 1 if anything is clearly wrong."""
import json, math, os, sys, glob
import numpy as np
from scipy.io import netcdf_file
from scipy import ndimage
import shapefile, shapely
from shapely.geometry import shape, box
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs

build, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
info = json.load(open(os.path.join(build, "case.json"))); f = info["frame"]; run = info["run"]
fr = bs.Frame(dict(direction=info["direction"], length=f["L"], width=f["W"], centre_from_inflow=f["Xc"]), dict(lat=f["lat0"], lon=f["lon0"])); fr.Yc = f["Yc"]
nc = netcdf_file(os.path.join(build, f"{run}_static"), "r", mmap=False)
zt = nc.variables["zt"][:].astype(float); z0 = nc.variables["z0"][:].astype(float)
lad = nc.variables["lad"][:].astype(float); lad[lad < -1000] = 0
x = nc.variables["x"][:].astype(float); y = nc.variables["y"][:].astype(float)
nc.close()
water = np.load(os.path.join(build, "water.npy")) > 0.5
ny, nx = zt.shape; dx = info["dx"]
XX, YY = np.meshgrid(x, y)
E, N = fr.model_to_en(XX, YY)
LAT, LON = bs.en_to_ll(E, N, fr.lat0, fr.lon0)
problems, notes = [], []
rep = [f"# {run}: wind from {info['direction']:.1f} deg, grid {nx} x {ny} at {dx:.0f} m"]

# 1. water / land against Natural Earth
bb = box(LON.min() - 0.1, LAT.min() - 0.1, LON.max() + 0.1, LAT.max() + 0.1)
geoms = []
for shp in sys.argv[3:]:
    for sr in shapefile.Reader(shp).iterShapes():
        if sr.bbox[2] < bb.bounds[0] or sr.bbox[0] > bb.bounds[2] or sr.bbox[3] < bb.bounds[1] or sr.bbox[1] > bb.bounds[3]:
            continue
        g = shape(sr.__geo_interface__)
        if not g.is_valid:
            g = g.buffer(0)
        g = g.intersection(bb)
        if not g.is_empty:
            geoms.append(g)
land_ref = shapely.union_all(geoms) if geoms else None
ref = shapely.contains_xy(land_ref, LON, LAT) if land_ref is not None else np.zeros_like(water)
OSM = os.environ.get("OSM_WATER")                 # OpenStreetMap water polygons (detailed coastline), if given
if OSM and os.path.exists(OSM):
    og = []
    for sr in shapefile.Reader(OSM).iterShapes():
        if sr.bbox[2] < bb.bounds[0] or sr.bbox[0] > bb.bounds[2] or sr.bbox[3] < bb.bounds[1] or sr.bbox[1] > bb.bounds[3]:
            continue
        g = shape(sr.__geo_interface__)
        og.append(g if g.is_valid else g.buffer(0))
    osm_water = shapely.contains_xy(shapely.union_all(og), LON, LAT) if og else np.zeros_like(water)
    ref = ~osm_water                               # land = not OSM sea water
    rep.append("reference coastline: OpenStreetMap water polygons")
else:
    rep.append("reference coastline: Natural Earth 10 m (coarse: small bays and rivers show as land)")
inner = np.ones_like(water)                               # ignore the tapered edges (flattened on purpose)
e = int(round(3500 / dx)); inner[:, :e] = False; inner[:, -int(round(3000 / dx)):] = False
s_ = int(round(1500 / dx)); inner[:s_] = False; inner[-s_:] = False
k = max(1, int(round(1000 / dx)))
sure_land = ndimage.binary_erosion(ref, iterations=k) & inner
sure_sea = ndimage.binary_erosion(~ref, iterations=k) & inner
bad_sea = sure_land & water                               # water where the reference says solid land
bad_land = sure_sea & ~water                              # land where the reference says open sea
rep.append(f"water {water.mean()*100:.1f}% of cells; reference land {ref.mean()*100:.1f}%")
rep.append(f"vs Natural Earth (cells >1 km from its coast): {bad_land.sum()} sea cells marked land ({bad_land.sum()/max(1,sure_sea.sum())*100:.2f}% of open sea), "
           f"{bad_sea.sum()} land cells marked water ({bad_sea.sum()/max(1,sure_land.sum())*100:.2f}% of solid land)")
for lab, m in (("sea marked land", bad_land), ("land marked water", bad_sea)):
    lb, nlb = ndimage.label(m)
    if nlb:
        sizes = ndimage.sum(m, lb, range(1, nlb + 1)); order = np.argsort(sizes)[::-1][:5]
        for o in order:
            if sizes[o] * (dx / 1000) ** 2 < 0.5:
                continue
            jj, ii = np.argwhere(lb == o + 1).mean(0).astype(int)
            rep.append(f"   {lab}: {sizes[o]*(dx/1000)**2:.1f} km2 around {LAT[jj,ii]:.3f}, {LON[jj,ii]:.3f}")
if bad_land.sum() / max(1, sure_sea.sum()) > 0.005:
    problems.append(f"{bad_land.sum()/max(1,sure_sea.sum())*100:.1f}% of open sea is marked as land")
if bad_sea.sum() / max(1, sure_land.sum()) > 0.005:
    if OSM and os.path.exists(OSM):   # OSM sea polygons leave out lakes, dams and the upper reaches of tidal rivers (Huon, Derwent)
        rep.append("   (water the OSM sea polygons leave out: lakes, dams and tidal rivers - check the patches above are real water)")
    else:
        problems.append(f"{bad_sea.sum()/max(1,sure_land.sum())*100:.1f}% of solid land is marked as water")

# 2. places: terrain and water
places = [("kunanyi / Mt Wellington summit", -42.8956, 147.2370, 1271, "land"), ("Hartz Peak", -43.2454, 146.7680, 1254, "land"),
          ("Mt Field East", -42.6767, 146.6081, 1270, "land"),
          ("Tasman Island (lighthouse)", -43.2394, 148.0011, 276, "land"), ("Cape Pillar", -43.2203, 147.9811, 250, "land"),
          ("Cape Raoul", -43.2264, 147.7908, 230, "land"), ("Bruny Is: Mt Mangana", -43.3833, 147.3000, 571, "land"),
          ("Hobart CBD", -42.8821, 147.3272, None, "land"), ("Sandy Bay racing water", -42.905, 147.345, 0, "water"),
          ("Iron Pot", -43.059, 147.422, None, "water"), ("Storm Bay middle", -43.15, 147.55, 0, "water"),
          ("off Tasman Island, 5 km E", -43.24, 148.07, 0, "water"), ("south of Cape Bruny, 5 km", -43.54, 147.15, 0, "water"),
          ("Frederick Henry Bay", -42.95, 147.62, 0, "water"), ("Channel off Kettering", -43.125, 147.26, 0, "water"),
          ("Norfolk Bay", -43.0, 147.78, 0, "water"),
          ("Maria Is: Cape Boullanger (N tip)", -42.5709, 148.0731, None, "land"), ("Maria Is: Mt Maria", -42.6216, 148.1061, 711, "land"),
          ("Maria Is: Mistaken Cape (E)", -42.6486, 148.1682, None, "land"), ("Mercury Passage", -42.62, 147.98, 0, "water"),
          ("Bruny: Tasman Head (SE)", -43.5142, 147.2959, None, "land"), ("Bruny: Cape Bruny lighthouse", -43.4911, 147.1422, None, "land")]
rep.append("\nplace                                   in grid   cell type  terrain (m)  max within 1 km  expected")
for name, la, lo, hgt, kind in places:
    en = bs.ll_to_en(la, lo, fr.lat0, fr.lon0); X, Y = fr.en_to_model(*en)
    i, j = int(X // dx), int(Y // dx)
    if not (0 <= i < nx and 0 <= j < ny):
        rep.append(f"{name:38s}  outside"); continue
    r = int(round(1000 / dx))
    zz = zt[max(0, j-r):j+r+1, max(0, i-r):i+r+1]
    typ = "water" if water[j, i] else "land"
    ok = ""
    if kind == "water" and typ != "water" and inner[j, i]:
        ok = "  <-- should be water"; problems.append(f"{name} is land in the model")
    if hgt and kind == "land" and inner[j, i] and zz.max() < 0.75 * hgt:
        ok = "  <-- too low"; problems.append(f"{name}: terrain only {zz.max():.0f} m (real {hgt} m)")
    rep.append(f"{name:38s}  {'yes' if inner[j,i] else 'edge':7s}   {typ:9s}  {zt[j,i]:9.0f}  {zz.max():13.0f}   {hgt if hgt is not None else '-'}{ok}")

# 3. roughness, trees, buildings, edges
st = info["stats_root"]
zw = z0[water]; zl = z0[~water & inner]
rep.append(f"\nroughness: water median {np.median(zw):.5f} m (expect 0.0002); land median {np.median(zl):.3f} m, 90% {np.percentile(zl,90):.3f} m, max {zl.max():.2f} m")
if abs(np.median(zw) - 2e-4) > 1e-4:
    problems.append(f"water roughness {np.median(zw)} m")
treed = lad.max(0) > 0
rep.append(f"trees: {treed.mean()*100:.1f}% of cells, {treed[~water].mean()*100:.1f}% of land; over water {(treed & water).sum()} cells")
if (treed & water).sum() > 0.001 * water.sum():
    problems.append(f"{(treed & water).sum()} water cells have trees")
rep.append(f"buildings: {st.get('building_cells')} cells with building drag; terrain max {zt.max():.0f} m; LiDAR share {st.get('lidar_share',0)*100:.0f}%")
edge = np.concatenate([zt[:, :3].ravel(), zt[:, -3:].ravel()])
rep.append(f"edges: inflow/outflow columns max terrain {edge.max():.1f} m (expect 0)")
if edge.max() > 0.5:
    problems.append("terrain not flat at the inflow/outflow edges")
steep = np.hypot(*np.gradient(zt, dx))
rep.append(f"slopes: 99.9% under {np.percentile(steep, 99.9):.2f}, max {steep.max():.2f} (rise/run per cell); {int((steep > 2).sum())} cells steeper than 2")
rep.append(f"inland water above sea level kept at its height: {st.get('lake_cells', 'n/a')} cells, highest {st.get('lake_max_height', 0):.0f} m")
if steep.max() > 3:
    jj, ii = np.unravel_index(np.argmax(steep), steep.shape)
    problems.append(f"terrain step of {steep.max()*dx:.0f} m in one cell at {LAT[jj,ii]:.3f}, {LON[jj,ii]:.3f}")

# 4. sensors, box, namelist
for s in info["sensors"]:
    i, j = int(s["X"] // dx), int(s["Y"] // dx)
    rep.append(f"sensor {s['name']:22s} {'inside' if s['inside'] else 'OUTSIDE'}  cell {'water' if water[j,i] else 'land'}  mask {s.get('mask')}")
    if not s["inside"]:
        problems.append(f"sensor {s['name']} outside the grid")
b = info.get("edge_box")
if b:
    sub = water[int(b['y0']//dx):int(b['y1']//dx), int(b['x0']//dx):int(b['x1']//dx)]
    rep.append(f"50 m box: {(b['x1']-b['x0'])/1000:.1f} x {(b['y1']-b['y0'])/1000:.1f} km, top {b['top']:.0f} m, every {b['dt']:.0f} s; {sub.mean()*100:.0f}% water inside; terrain max in box "
               f"{zt[int(b['y0']//dx):int(b['y1']//dx), int(b['x0']//dx):int(b['x1']//dx)].max():.0f} m")
v = info["vertical"]
rep.append(f"vertical: nz {v['nz_root']}, uniform {info['dz']:.0f} m to {v['root_stretch_start']:.0f} m, top {v['root_top']:.0f} m; terrain max {zt.max():.0f} m")
if v["root_stretch_start"] < zt.max() + 300:
    problems.append("vertical grid stretches too close to the terrain top")
rep.append(f"times: end {v['end_time']:.0f} s, averaging from {v['skip_time']:.0f} s, gusts from {v['gust_from']:.0f} s; masks {v['masks']}")
p3d = open(os.path.join(build, f"{run}_p3d")).read()
for key in ("neutral", "pt_vertical_gradient", "ug_surface", "dt_domask(1)", "bc_lr", "end_time"):
    for line in p3d.splitlines():
        if key in line:
            rep.append("   p3d: " + line.strip()[:120]); break
rep.append(f"setup: {info['setup'].get('source', '')}")

# picture
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, ax = plt.subplots(2, 2, figsize=(14, 12))
ext = [0, f["L"] / 1000, 0, f["W"] / 1000]
im = ax[0, 0].imshow(np.where(water, np.nan, zt), origin="lower", extent=ext, cmap="terrain", vmin=0, vmax=1300); ax[0, 0].set_title("terrain (m), water blank"); plt.colorbar(im, ax=ax[0, 0], shrink=0.8)
im = ax[0, 1].imshow(np.log10(z0), origin="lower", extent=ext, cmap="viridis"); ax[0, 1].set_title("roughness log10(z0 m)"); plt.colorbar(im, ax=ax[0, 1], shrink=0.8)
cmp_ = np.zeros(water.shape); cmp_[water] = 1; cmp_[bad_land] = 2; cmp_[bad_sea] = 3
ax[1, 0].imshow(cmp_, origin="lower", extent=ext, cmap=matplotlib.colors.ListedColormap(["#d9c9a3", "#9cc7e8", "#e8000b", "#7a00e8"]), vmin=-0.5, vmax=3.5, interpolation="nearest")
ax[1, 0].contour(XX / 1000, YY / 1000, ref.astype(float), [0.5], colors="k", linewidths=0.4)
ax[1, 0].set_title("water (blue) vs Natural Earth coast (black): red = sea marked land, purple = land marked water")
im = ax[1, 1].imshow(lad.max(0), origin="lower", extent=ext, cmap="Greens", vmin=0, vmax=1); ax[1, 1].set_title("tree leaf area density max (m2/m3)"); plt.colorbar(im, ax=ax[1, 1], shrink=0.8)
for a in ax.ravel():
    a.set_xlabel("km downwind"); a.set_ylabel("km across")
fig.suptitle(f"{run}: wind from {info['direction']:.1f} deg (blows left to right)"); fig.tight_layout()
fig.savefig(os.path.join(out, f"{run}_audit.png"), dpi=80)
rep.append("\nPROBLEMS: " + ("; ".join(problems) if problems else "none"))
open(os.path.join(out, f"{run}_audit.txt"), "w").write("\n".join(rep) + "\n")
print("\n".join(rep))
sys.exit(1 if problems else 0)
