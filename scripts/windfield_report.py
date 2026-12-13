#!/usr/bin/env python3
"""Windfield model report (PDF): the report a customer gets when their one-off wind model finishes.

usage:
  windfield_report.py --studio ORDER_DIR OUT.pdf [--name NAME]    a finished Windfield order (studio/orders/<id>/:
                                                                  NNN.json, NNN.terrain.npz, NNN.meta.json; order.json optional)
  windfield_report.py OUT.pdf [--dem DEM.tif] [--cases A,B]       sample from the tuned Hobart reach models (results/<case>/)

Sections: cover, at a glance (wind rose + findings), how to read it, one page per direction (map + findings),
all directions side by side, your places (table), methodology, compute, limits.
Findings are worked out from the model numbers with fixed wording (no free text).
"""
import json, math, os, sys, datetime as dt
import numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter, binary_erosion
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = 6371000.0
FIRA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts") + "/"      # Fira Sans (OFL), kept in the repo
if not os.path.exists(FIRA + "FiraSans-Regular.ttf"):
    FIRA = "/usr/share/fonts/truetype/google-fonts/ofl/firasans/"
for w in ("Regular", "Medium", "SemiBold", "Bold", "Light"):
    fm.fontManager.addfont(FIRA + f"FiraSans-{w}.ttf")
plt.rcParams.update({"font.family": "Fira Sans", "font.size": 9, "axes.edgecolor": "#9aa4ad", "axes.linewidth": 0.6})

INK, MUTE, LINE, ACC = "#16202a", "#5b6670", "#d9dee3", "#0f6cbd"
HT = 10.0                     # height of the maps above the ground or water (m): a Windfield model's lowest level
NAMES16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
LONG = {"N": "northerly", "NNE": "north-north-easterly", "NE": "north-easterly", "ENE": "east-north-easterly", "E": "easterly",
        "ESE": "east-south-easterly", "SE": "south-easterly", "SSE": "south-south-easterly", "S": "southerly",
        "SSW": "south-south-westerly", "SW": "south-westerly", "WSW": "west-south-westerly", "W": "westerly",
        "WNW": "west-north-westerly", "NW": "north-westerly", "NNW": "north-north-westerly"}

# --- the sample model -------------------------------------------------------------------------------------------
MODEL = dict(
    name="Hobart reach, River Derwent", customer="Sample report", model_id="WF-SAMPLE-HOBART-01",
    centre=(-42.877, 147.348), box=(-5000.0, 6000.0, -8600.0, 3600.0),          # east min/max, north min/max (m)
    cases=["N_S", "NNW_S", "NW_S", "WNW_T", "WSW_P", "SSE_S", "SE_S", "E_S"],
    grid="50 m over the area of interest, inside a 100 m outer model",
    places=[("Sandy Bay", -42.9020, 147.3560), ("Battery Point", -42.8890, 147.3480),
            ("Bellerive Bluff", -42.8815, 147.3640), ("Tasman Bridge", -42.8700, 147.3480),
            ("Taroona", -42.9360, 147.3700), ("Mount Nelson", -42.9190, 147.3200)],
)
GAZ = [("Tasman Bridge", -42.8665, 147.3445), ("Cornelian Bay", -42.8510, 147.3270), ("Lindisfarne", -42.8480, 147.3650),
       ("Montagu Bay", -42.8620, 147.3580), ("Bellerive", -42.8745, 147.3705), ("Kangaroo Bluff", -42.8795, 147.3775),
       ("Battery Point", -42.8905, 147.3355), ("Sandy Bay", -42.8985, 147.3405), ("Wrest Point", -42.9040, 147.3500),
       ("Howrah", -42.8870, 147.4010), ("Tranmere", -42.9170, 147.4100), ("Taroona", -42.9470, 147.3500),
       ("the city waterfront", -42.8830, 147.3330), ("Sullivans Cove", -42.8850, 147.3370), ("Bellerive Bluff", -42.8815, 147.3700)]


def ll_to_en(lat, lon, lat0, lon0):
    return R * np.radians(np.asarray(lon) - lon0) * math.cos(math.radians(lat0)), R * np.radians(np.asarray(lat) - lat0)


def en_to_ll(e, n, lat0, lon0):
    return lat0 + np.degrees(np.asarray(n) / R), lon0 + np.degrees(np.asarray(e) / (R * math.cos(math.radians(lat0))))


# --- data: each direction's 10 m wind, resampled onto one north-up 50 m grid --------------------------------------
def load():
    lat0, lon0 = MODEL["centre"]; e0, e1, n0, n1 = MODEL["box"]; d = 50.0
    E, N = np.meshgrid(np.arange(e0 + d / 2, e1, d), np.arange(n0 + d / 2, n1, d))
    out = []
    for case in MODEL["cases"]:
        c = json.load(open(f"{ROOT}/results/{case}/case.json")); f = c["frame"]
        de, dn = ll_to_en(f["lat0"], f["lon0"], lat0, lon0)              # frame origin vs report origin (same here)
        ee, nn = E - de, N - dn
        X = f["Xc"] + ee * f["xh"][0] + nn * f["xh"][1]; Y = f["Yc"] + ee * f["yh"][0] + nn * f["yh"][1]
        res = {}
        for fn, x0, y0, dx in (("maps_root.npz", 0.0, 0.0, c["root"]["dx"]), ("maps.npz", c["child"]["x0"], c["child"]["y0"], c["child"]["dx"])):
            m = np.load(f"{ROOT}/results/{case}/{fn}")
            ix, iy = (X - x0) / dx - 0.5, (Y - y0) / dx - 0.5
            ny, nx = m["water"].shape
            inside = (ix >= 0) & (iy >= 0) & (ix <= nx - 1) & (iy <= ny - 1)
            sp = map_coordinates(m["speed_ratio"][0], [iy, ix], order=1, mode="nearest")
            dr = np.radians(m["direction"][0])
            sx = map_coordinates(np.sin(dr) * m["speed_ratio"][0], [iy, ix], order=1, mode="nearest")
            cx = map_coordinates(np.cos(dr) * m["speed_ratio"][0], [iy, ix], order=1, mode="nearest")
            wt = map_coordinates(m["water"], [iy, ix], order=1, mode="nearest")
            res[fn] = (inside, sp, (np.degrees(np.arctan2(sx, cx)) + 360) % 360, wt)
        ri, rs, rd, rw = res["maps_root.npz"]; ci, cs, cd, cw = res["maps.npz"]
        sp = np.where(ci, cs, np.where(ri, rs, np.nan)); di = np.where(ci, cd, rd); wa = np.where(ci, cw, rw)
        out.append(dict(case=case, dirn=float(c["direction"]), name=NAMES16[int(round(c["direction"] / 22.5)) % 16],
                        sp=sp, di=di, water=wa > 0.5, fine=ci, c=c))
    return E, N, out


def gazetteer_osm(bbox):
    """Named places inside the area from OpenStreetMap (towns, suburbs, peaks, capes, bays, islands); [] if unreachable."""
    w, s_, e, n = bbox
    q = (f'[out:json][timeout:25];(node["place"~"^(city|town|village|suburb|hamlet|neighbourhood|locality|island|islet)$"]["name"]'
         f'({s_},{w},{n},{e});node["natural"~"^(peak|cape|bay|beach|hill|saddle)$"]["name"]({s_},{w},{n},{e}););out 400;')
    try:
        import requests
        r = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, timeout=40,
                          headers={"User-Agent": "Nornir-Windfield-report/1.0"})
        r.raise_for_status()
        return [(el["tags"]["name"], el["lat"], el["lon"]) for el in r.json().get("elements", []) if "name" in el.get("tags", {})]
    except Exception as ex:
        print("place names unavailable:", ex)
        return []


def from_b64(t, ny, nx):
    import base64
    return np.frombuffer(base64.b64decode(t), dtype=np.uint8).reshape(ny, nx)


def load_studio(odir):
    """A finished Windfield order: each NNN.json is one direction on its own rotated grid (rows from the left of the
    wind, columns from upwind); resample all of them onto one north-up grid over the area that was drawn."""
    fs = sorted(f for f in os.listdir(odir) if f.endswith(".json") and f[:3].isdigit() and ".meta" not in f)
    docs = [json.load(open(os.path.join(odir, f))) for f in fs]
    if not docs:
        raise SystemExit("no finished directions in " + odir)
    order = {}
    # a model already in the list (directions added to it) keeps its name from there; a new one uses the order
    for cand in (os.path.join(os.path.dirname(os.path.abspath(odir)), "index.json"), os.path.join(odir, "order.json")):
        try:
            j = json.load(open(cand))
            order = j if "bbox" in j else next((o for o in j["orders"] if o["id"] == docs[0]["order"]), {})
            if order:
                break
        except (OSError, ValueError, StopIteration):
            pass
    lons = [c[0] for d in docs for c in d["corners"]]; lats = [c[1] for d in docs for c in d["corners"]]
    bbox = order.get("bbox") or [min(lons), min(lats), max(lons), max(lats)]
    lat0, lon0 = (bbox[1] + bbox[3]) / 2, (bbox[0] + bbox[2]) / 2
    dx = min(d["dx"] for d in docs); d_ = dx
    ex0, ny0 = ll_to_en(bbox[1], bbox[0], lat0, lon0); ex1, ny1 = ll_to_en(bbox[3], bbox[2], lat0, lon0)
    E, N = np.meshgrid(np.arange(float(ex0) + d_ / 2, float(ex1), d_), np.arange(float(ny0) + d_ / 2, float(ny1), d_))
    MODEL.update(name=order.get("name") or MODEL.get("name_arg") or "Wind model", customer=None, model_id=docs[0]["order"],
                 centre=(lat0, lon0), box=(float(ex0), float(ex1), float(ny0), float(ny1)), places=order.get("places", []),
                 grid=f"{dx:g} m grid", studio=True, step=d_)
    DS, Zs, metas, warns = [], [], [], []
    la, lo = en_to_ll(E, N, lat0, lon0)
    for f, d in zip(fs, docs):
        fr = d["frame"]
        e, n = ll_to_en(la, lo, fr["lat0"], fr["lon0"])                  # into the direction's own frame
        X = fr["Xc"] + e * fr["xh"][0] + n * fr["xh"][1]; Y = fr["Yc"] + e * fr["yh"][0] + n * fr["yh"][1]
        col = (X - fr["X0"]) / d["dx"] - 0.5; row = (fr["Y1"] - Y) / d["dx"] - 0.5
        inside = (col >= 0) & (row >= 0) & (col <= d["nx"] - 1) & (row <= d["ny"] - 1)
        rq = from_b64(d["ratio"][0], d["ny"], d["nx"]).astype(float)
        dg = from_b64(d["dir"][0], d["ny"], d["nx"]).astype(float) * 360 / 256
        for k in range(1, min(3, len(d["ratio"]))):                   # steep ground: no 10 m value, use the next level up
            gap = rq >= 255
            if not gap.any():
                break
            r2 = from_b64(d["ratio"][k], d["ny"], d["nx"]).astype(float); d2 = from_b64(d["dir"][k], d["ny"], d["nx"]).astype(float) * 360 / 256
            rq = np.where(gap, r2, rq); dg = np.where(gap, d2, dg)
        ok = rq < 255
        r_ = np.where(ok, rq / 100.0, 0.0)
        sx = np.sin(np.radians(dg)) * r_; cx = np.cos(np.radians(dg)) * r_
        S_ = map_coordinates(r_, [row, col], order=1, mode="nearest"); OK = map_coordinates(ok.astype(float), [row, col], order=1, mode="nearest")
        SX = map_coordinates(sx, [row, col], order=1, mode="nearest"); CX = map_coordinates(cx, [row, col], order=1, mode="nearest")
        wt = map_coordinates(from_b64(d["water"], d["ny"], d["nx"]).astype(float) / 100, [row, col], order=1, mode="nearest")
        good = inside & (OK > 0.99)
        dirn = float(d["direction"])
        DS.append(dict(case=f, dirn=dirn, name=NAMES16[int(round(dirn / 22.5)) % 16], sp=np.where(good, S_, np.nan),
                       di=(np.degrees(np.arctan2(SX, CX)) + 360) % 360, water=wt > 0.5, fine=good, c=d))
        tf = os.path.join(odir, f[:-5] + ".terrain.npz")
        if os.path.exists(tf):
            zt = np.load(tf)["zt"].astype(float)
            Zs.append(np.where(inside, map_coordinates(zt, [row, col], order=1, mode="nearest"), np.nan))
        mf = os.path.join(odir, f[:-5] + ".meta.json")
        if os.path.exists(mf):
            metas.append(json.load(open(mf)))
        warns += [w for w in d.get("warnings", []) if w not in warns]
    Z = np.nanmax(np.stack(Zs), axis=0) if Zs else None
    # directions that fall on the same 16-point name keep their exact bearing in the name
    names = [D["name"] for D in DS]
    for D in DS:
        if names.count(D["name"]) > 1 or abs(D["dirn"] - round(D["dirn"] / 22.5) * 22.5) > 0.5:
            D["name"] = f"{D['dirn']:g}°"
    DS.sort(key=lambda D: D["dirn"])
    GAZ[:] = gazetteer_osm(bbox)
    MODEL.update(metas=metas, warns=warns, docs=docs)
    global HT
    HT = min(float(d["heights"][0]) for d in docs)
    return E, N, DS, Z


def load_dem(E, N, path):
    try:
        import rasterio
        from rasterio.warp import transform
    except ImportError:
        return None
    lat0, lon0 = MODEL["centre"]; la, lo = en_to_ll(E, N, lat0, lon0)
    with rasterio.open(path) as r:
        xs, ys = transform("EPSG:4326", r.crs, lo.ravel().tolist(), la.ravel().tolist())
        a = r.read(1).astype(float); t = r.transform
        col = (np.array(xs) - t.c) / t.a - 0.5; row = (np.array(ys) - t.f) / t.e - 0.5
        ok = (col >= 0) & (row >= 0) & (col <= a.shape[1] - 1) & (row <= a.shape[0] - 1)
        z = map_coordinates(a, [row, col], order=1, mode="nearest"); z[~ok] = np.nan
    return z.reshape(E.shape)


# --- findings (fixed wording from the numbers) --------------------------------------------------------------------
def near(e, n):
    lat0, lon0 = MODEL["centre"]; best = None
    if not GAZ:
        best = None
    for nm, la, lo in GAZ:
        ge, gn = ll_to_en(la, lo, lat0, lon0); dd = math.hypot(e - ge, n - gn)
        if best is None or dd < best[0]:
            best = (dd, nm)
    if best and best[0] < 3000:
        return best[1]
    e0, e1, n0, n1 = MODEL["box"]; fx = (e - e0) / (e1 - e0); fy = (n - n0) / (n1 - n0)
    ns = "north" if fy > 0.62 else "south" if fy < 0.38 else ""; ew = "east" if fx > 0.62 else "west" if fx < 0.38 else ""
    return f"the {ns + ('-' if ns and ew else '') + ew} of the area" if ns or ew else "the middle of the area"


def ang(a, b):
    return (np.asarray(a) - b + 540) % 360 - 180


def smooth_on(a, w, sig=6):
    """~300 m smoothing using only cells in w (nothing outside bleeds in)."""
    num = gaussian_filter(np.where(w, a, 0.0), sig); den = gaussian_filter(w.astype(float), sig)
    return np.where(w, num / np.maximum(den, 1e-6), np.nan)


def where_txt(e, n, Z, E, N):
    """'near X' plus the ground height when it is high ground."""
    txt = near(e, n)
    if Z is not None:
        st_ = MODEL.get("step", 50.0); j = int(round((n - N[0, 0]) / st_)); i = int(round((e - E[0, 0]) / st_))
        z = Z[min(max(j, 0), Z.shape[0] - 1), min(max(i, 0), Z.shape[1] - 1)]
        if np.isfinite(z) and z > 80:
            txt += f" (ground about {z:.0f} m up)"
    return txt


def findings(D, E, N, Z):
    ok = np.isfinite(D["sp"])
    core = binary_erosion(ok, iterations=6)                                          # 300 m in from the model's edge
    sp = np.where(ok, D["sp"], np.nan); wat = D["water"] & ok; lnd = ~D["water"] & ok
    mean = float(np.nanmean(sp)); p10, p25, p75, p90 = np.nanpercentile(sp, [10, 25, 75, 90])
    sm = np.where(core, smooth_on(D["sp"], ok), np.nan)
    i_hi = np.nanargmax(sm); i_lo = np.nanargmin(sm)
    hi, lo = float(sm.flat[i_hi]), float(sm.flat[i_lo])
    r = np.radians(D["di"])
    ss, cc = smooth_on(np.sin(r) * D["sp"], ok), smooth_on(np.cos(r) * D["sp"], ok)
    tsm = np.where(core & (sm >= 0.6 * mean), ang(np.degrees(np.arctan2(ss, cc)), D["dirn"]), np.nan)   # skip near-calm eddies
    a = np.abs(tsm); thr = np.nanpercentile(a, 95)                                     # robust: 95th percentile
    i_t = np.nanargmin(np.where(np.isfinite(a), np.abs(a - thr), np.inf)); tmax = float(tsm.flat[i_t])
    tmed = float(np.nanmedian(tsm))
    fw, fl = wat.mean() / ok.mean(), lnd.mean() / ok.mean()
    mw = float(np.nanmean(D["sp"][wat])) if fw > 0.05 else None
    ml = float(np.nanmean(D["sp"][lnd])) if fl > 0.05 else None
    F = [f"Across the whole area the wind at {HT:g} m averages <b>{mean:.2f}×</b> the incoming wind; most places sit between "
         f"{p10:.2f}× and {p90:.2f}×."]
    if mw is not None and ml is not None:
        F.append(f"Over water it averages <b>{mw:.2f}×</b>; over land <b>{ml:.2f}×</b>"
                 + (" (trees, buildings and rough ground slow the wind near the surface)." if ml < mw * 0.85 else "."))
    F.append(f"Strongest wind: near <b>{where_txt(E.flat[i_hi], N.flat[i_hi], Z, E, N)}</b>, about <b>{hi:.2f}×</b>.")
    F.append(f"Most sheltered: near <b>{where_txt(E.flat[i_lo], N.flat[i_lo], Z, E, N)}</b>, about <b>{lo:.2f}×</b>.")
    side = "clockwise" if tmax > 0 else "anticlockwise"
    F.append(f"Direction: near the surface the wind mostly comes from <b>{(D['dirn'] + tmed) % 360:.0f}°</b> "
             f"(incoming {D['dirn']:.0f}°). The largest steady shift is near <b>{near(E.flat[i_t], N.flat[i_t])}</b>, "
             f"about <b>{abs(tmax):.0f}° {side}</b>.")
    spread = p75 / max(p25, 0.02)                     # middle half of places: steady against odd cells
    F.append("The wind varies a lot from place to place in this direction." if spread > 2.5 else
             "The wind is fairly even across the area in this direction." if spread < 1.4 else
             "The wind varies moderately from place to place in this direction.")
    return dict(mean=mean, p10=p10, p90=p90, hi=hi, lo=lo, tmed=tmed, tmax=tmax, spread=spread, mw=mw, ml=ml, text=F)


# --- figures ------------------------------------------------------------------------------------------------------
CMAP = LinearSegmentedColormap.from_list("wf", ["#1d1a3d", "#3b3f8f", "#3d6fb6", "#6fb3d9", "#b9e2c7", "#f6e58d", "#f4a259", "#d9534f", "#8e2c48"])
LEV = [0.0, 0.1, 0.2, 0.3, 0.45, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.6]
NORM = BoundaryNorm(LEV, CMAP.N)


def draw_map(ax, E, N, D, Z, stream=True, small=False):
    sp = D["sp"]; ex = [E.min() / 1000, E.max() / 1000, N.min() / 1000, N.max() / 1000]
    land = ~D["water"]
    ax.imshow(np.where(np.isfinite(sp), sp, np.nan), origin="lower", extent=ex, cmap=CMAP, norm=NORM, interpolation="bilinear")
    if Z is not None:
        ax.contour(E / 1000, N / 1000, np.where(land, Z, np.nan), levels=np.arange(100, 1300, 100), colors="#26313b",
                   linewidths=0.25 if small else 0.35, alpha=0.8)
    ax.contour(E / 1000, N / 1000, D["water"].astype(float), levels=[0.5], colors=INK, linewidths=0.5 if small else 0.7)
    if stream:
        r = np.radians(D["di"]); u = -np.sin(r) * sp; v = -np.cos(r) * sp
        ax.streamplot(E[0] / 1000, N[:, 0] / 1000, np.nan_to_num(u), np.nan_to_num(v), density=(0.9 if small else 1.5),
                      color=(0.08, 0.13, 0.17, 0.55), linewidth=0.4 if small else 0.55, arrowsize=0.5 if small else 0.7)
    ax.set_xlim(ex[0], ex[1]); ax.set_ylim(ex[2], ex[3]); ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([])
    # incoming-wind arrow in the corner
    u = (ex[1] - ex[0]) / 30; a = math.radians(D["dirn"]); cx, cy = ex[0] + 2.6 * u, ex[3] - 2.6 * u; L = 1.7 * u
    ax.annotate("", xy=(cx - math.sin(a) * L, cy - math.cos(a) * L), xytext=(cx + math.sin(a) * L, cy + math.cos(a) * L),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.4 if not small else 1.0, mutation_scale=10))


def places():
    return [(p["name"], p["lat"], p["lon"]) if isinstance(p, dict) else tuple(p) for p in MODEL.get("places") or []]


def label_places(ax, E, N, small=False):
    lat0, lon0 = MODEL["centre"]
    for i, (nm, la, lo) in enumerate(places()):
        e, n = ll_to_en(la, lo, lat0, lon0)
        ax.plot(e / 1000, n / 1000, "o", ms=5 if not small else 3, mfc="white", mec=INK, mew=1)
        if not small:
            u = (E.max() - E.min()) / 30000
            ax.text(e / 1000 + 0.5 * u, n / 1000 + 0.15 * u, str(i + 1), fontsize=8, fontweight="bold", color=INK,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))


def colorbar(fig, rect):
    cax = fig.add_axes(rect)
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=NORM, cmap=CMAP), cax=cax, orientation="horizontal", ticks=LEV[1:-1])
    cb.ax.tick_params(labelsize=7, length=2); cb.outline.set_linewidth(0.4)
    cb.set_label(f"Wind at {HT:g} m ÷ incoming wind", fontsize=7.5, color=MUTE)


def scalebar(ax):
    x0, x1, y0, y1 = ax.get_xlim() + ax.get_ylim()
    w = x1 - x0; u = w / 30                                         # one "unit" = 1/30 of the map width
    L = next(v for v in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50) if v >= w / 6)
    xs, ys = x1 - L - 2 * u, y0 + 1.5 * u
    ax.plot([xs, xs + L], [ys, ys], color=INK, lw=2)
    ax.text(xs + L / 2, ys + 0.5 * u, f"{L * 1000:.0f} m" if L < 1 else f"{L:g} km", ha="center", fontsize=7, color=INK)
    ax.text(x1 - u, y1 - 1.6 * u, "N", ha="center", fontsize=9, fontweight="bold", color=INK)
    ax.annotate("", xy=(x1 - u, y1 - 0.4 * u), xytext=(x1 - u, y1 - 1.2 * u), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1))


def fig_direction(path, E, N, D, Z):
    fig = plt.figure(figsize=(6.6, 6.0), dpi=200)
    ax = fig.add_axes([0.0, 0.09, 1.0, 0.91])
    draw_map(ax, E, N, D, Z); label_places(ax, E, N); scalebar(ax)
    colorbar(fig, [0.18, 0.045, 0.64, 0.022])
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_grid(path, E, N, DS, Z):
    n = len(DS); cols = 2 if n <= 2 else 3 if n in (3, 5, 6, 9) else 4; rows = math.ceil(n / cols)
    fig, axs = plt.subplots(rows, cols, figsize=(7.2, 7.2 / cols * 1.1 * rows + 0.6), dpi=200, squeeze=False)
    for ax in axs.flat[n:]:
        ax.axis("off")
    for ax, D in zip(axs.flat, DS):
        draw_map(ax, E, N, D, Z, small=True)
        ax.set_title(f"{D['name']}  ·  {D['dirn']:.0f}°", fontsize=8.5, color=INK, pad=3)
    h = fig.get_figheight()
    fig.subplots_adjust(left=0.01, right=0.99, top=1 - 0.25 / h, bottom=0.55 / h, wspace=0.04, hspace=0.16)
    colorbar(fig, [0.25, 0.18 / h, 0.5, 0.11 / h])
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_rose(path, DS, FS):
    fig = plt.figure(figsize=(3.4, 3.4), dpi=200); ax = fig.add_subplot(projection="polar")
    ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
    th = [math.radians(D["dirn"]) for D in DS]; r = [F["mean"] for F in FS]
    lo = [F["p10"] for F in FS]; hi = [F["p90"] for F in FS]
    ax.bar(th, r, width=math.radians(20), color=[CMAP(NORM(x)) for x in r], edgecolor="white", linewidth=0.8)
    for t, a, b in zip(th, lo, hi):
        ax.plot([t, t], [a, min(b, max(r) * 1.45)], color=INK, lw=0.9)
    ax.set_xticks([math.radians(i * 45) for i in range(8)]); ax.set_xticklabels(["N", "NE", "E", "SE", "S", "SW", "W", "NW"], fontsize=8)
    top = max(r) * 1.45; step = 0.1 if top <= 0.5 else 0.25 if top <= 1.2 else 0.5   # range lines that go past are clipped
    ticks = [t for t in np.arange(step, top, step)][:4]
    ax.set_rlim(0, top); ax.set_rticks(ticks); ax.set_yticklabels([f"{t:.2g}×" for t in ticks], fontsize=6.5, color=MUTE)
    ax.grid(color=LINE, lw=0.5); ax.spines["polar"].set_color(LINE)
    fig.tight_layout(); fig.savefig(path, dpi=200); plt.close(fig)


def fig_cover(path, E, N, Z, DS):
    lat0, lon0 = MODEL["centre"]
    fig = plt.figure(figsize=(6.6, 5.2), dpi=200); ax = fig.add_axes([0, 0, 1, 1])
    names = [d["name"] for d in DS]; D = DS[names.index("NW")] if "NW" in names else DS[0]
    draw_map(ax, E, N, D, Z, stream=True); label_places(ax, E, N); scalebar(ax)
    fig.savefig(path, dpi=200); plt.close(fig)


# --- the PDF ------------------------------------------------------------------------------------------------------
def build(out, dem):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Image, Table, TableStyle,
                                    PageBreak, KeepTogether, NextPageTemplate)
    for nm, f in (("Fira", "Regular"), ("Fira-M", "Medium"), ("Fira-SB", "SemiBold"), ("Fira-B", "Bold"), ("Fira-L", "Light")):
        pdfmetrics.registerFont(TTFont(nm, FIRA + f"FiraSans-{f}.ttf"))
    pdfmetrics.registerFontFamily("Fira", normal="Fira", bold="Fira-SB", italic="Fira", boldItalic="Fira-B")

    if MODEL.get("studio_dir"):
        E, N, DS, Z = load_studio(MODEL["studio_dir"])
    else:
        E, N, DS = load()
        Z = load_dem(E, N, dem) if dem and os.path.exists(dem) else None
    FS = [findings(D, E, N, Z) for D in DS]
    one = len(DS) == 1
    tmp = os.path.join(os.path.dirname(os.path.abspath(out)), "_wf_fig"); os.makedirs(tmp, exist_ok=True)
    fig_cover(f"{tmp}/cover.png", E, N, Z, DS)
    if len(DS) >= 3:
        fig_rose(f"{tmp}/rose.png", DS, FS)
    gh = None
    if len(DS) >= 2:
        n = len(DS); cols = 2 if n <= 2 else 3 if n in (3, 5, 6, 9) else 4
        gh = 7.2 / cols * 1.1 * math.ceil(n / cols) + 0.6
        fig_grid(f"{tmp}/grid.png", E, N, DS, Z)
    for D in DS:
        fig_direction(f"{tmp}/{D['name']}.png", E, N, D, Z)

    W, H = A4; M = 18 * mm
    st = lambda **k: ParagraphStyle("x", **dict(dict(fontName="Fira", fontSize=10, leading=14.2, textColor=colors.HexColor(INK)), **k))
    P = st(); SMALL = st(fontSize=8.5, leading=11.5, textColor=colors.HexColor(MUTE))
    H1 = st(fontName="Fira-SB", fontSize=19, leading=23, spaceAfter=4)
    H2 = st(fontName="Fira-SB", fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=4)
    KICK = st(fontName="Fira-M", fontSize=8.5, leading=11, textColor=colors.HexColor(ACC))
    BUL = st(leftIndent=11, bulletIndent=0, spaceAfter=3)
    made = dt.date.today().strftime("%-d %B %Y")

    def chrome(c, doc):
        c.saveState(); c.setFont("Fira-M", 8); c.setFillColor(colors.HexColor(MUTE))
        c.drawString(M, H - 11 * mm, "NORNIR WINDFIELD"); c.drawRightString(W - M, H - 11 * mm, f"{MODEL['name']}  ·  {MODEL['model_id']}")
        c.setStrokeColor(colors.HexColor(LINE)); c.setLineWidth(0.5); c.line(M, H - 13 * mm, W - M, H - 13 * mm)
        c.setFont("Fira", 8); c.drawString(M, 10 * mm, f"Made {made}"); c.drawRightString(W - M, 10 * mm, f"{doc.page}")
        c.restoreState()

    def cover(c, doc):
        c.saveState(); c.setFillColor(colors.HexColor("#0d1b2a")); c.rect(0, H - 92 * mm, W, 92 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("Fira-M", 10); c.drawString(M, H - 22 * mm, "NORNIR WINDFIELD  ·  WIND FLOW MODEL REPORT")
        c.setFont("Fira-SB", 30); c.drawString(M, H - 42 * mm, MODEL["name"])
        c.setFont("Fira-L", 13); c.drawString(M, H - 52 * mm, f"{len(DS)} wind direction{'s' if len(DS) > 1 else ''}  ·  {MODEL['grid']}")
        c.setFont("Fira", 10); c.setFillColor(colors.HexColor("#b8c4cf"))
        if MODEL.get("customer"):
            c.drawString(M, H - 70 * mm, f"Prepared for: {MODEL['customer']}")
        c.drawString(M, H - 76 * mm, f"Model ID: {MODEL['model_id']}   ·   Made {made}")
        c.restoreState()

    doc = BaseDocTemplate(out, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=20 * mm, bottomMargin=17 * mm,
                          title=f"Windfield report: {MODEL['name']}", author="Nornir Windfield")
    fr = Frame(M, 17 * mm, W - 2 * M, H - 37 * mm, id="f")
    frc = Frame(M, 17 * mm, W - 2 * M, H - 92 * mm - 25 * mm, id="c")
    doc.addPageTemplates([PageTemplate("cover", [frc], onPage=cover), PageTemplate("body", [fr], onPage=chrome)])
    S = []; CW = W - 2 * M

    # cover
    names = [d["name"] for d in DS]; Dc = DS[names.index("NW")] if "NW" in names else DS[0]
    S += [Image(f"{tmp}/cover.png", width=CW, height=CW * 5.2 / 6.6),
          Paragraph(f"Wind from {Dc['dirn']:.0f}° ({LONG[Dc['name']]}) across the modelled area. Colours show how strong the wind "
                    f"is {HT:g} m above the ground or water compared with the incoming wind; thin lines show which way it flows. "
                    + (" Numbered dots are the places you marked." if places() else ""), SMALL),
          NextPageTemplate("body"), PageBreak()]

    lat0, lon0 = MODEL["centre"]
    def at(D, la, lo):
        st_ = MODEL.get("step", 50.0); e, n = ll_to_en(la, lo, lat0, lon0); j = int((n - N[0, 0]) / st_ + 0.5); i = int((e - E[0, 0]) / st_ + 0.5)
        win = (slice(max(j - 2, 0), j + 3), slice(max(i - 2, 0), i + 3))
        s_ = float(np.nanmean(D["sp"][win])); r = np.radians(D["di"][win])
        d = (math.degrees(math.atan2(np.nanmean(np.sin(r) * D["sp"][win]), np.nanmean(np.cos(r) * D["sp"][win]))) + 360) % 360
        return s_, d

    # at a glance
    S += [Paragraph("AT A GLANCE", KICK), Paragraph("What the wind does here", H1)]
    if one:
        D, F = DS[0], FS[0]
        S += [Paragraph(f"This model shows the wind over <b>{MODEL['name']}</b> when it blows from <b>{D['dirn']:.0f}°</b> "
                        f"({LONG[D['name']]}).", P), Spacer(1, 6)]
        S += [Paragraph(x, BUL, bulletText="•") for x in F["text"]]
        kv = [["Incoming wind direction", f"{D['dirn']:.0f}° ({D['name']})"], ["Whole-area average", f"{F['mean']:.2f}×"],
              ["Range (most places)", f"{F['p10']:.2f}–{F['p90']:.2f}×"]]
        if F["mw"] is not None and F["ml"] is not None:
            kv += [["Over water", f"{F['mw']:.2f}×"], ["Over land", f"{F['ml']:.2f}×"]]
        kv += [["Usual direction near the surface", f"{(D['dirn'] + F['tmed']) % 360:.0f}°"], ["Largest steady shift", f"{abs(F['tmax']):.0f}°"]]
        t = Table(kv, colWidths=[70 * mm, CW - 70 * mm])
        t.setStyle(TableStyle([("FONT", (0, 0), (0, -1), "Fira-M", 9.5), ("FONT", (1, 0), (1, -1), "Fira", 9.5),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor(LINE)), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        S += [Spacer(1, 8), t, Spacer(1, 10),
              Paragraph("Want to see other directions? The wind pattern can change completely with direction, because "
                        "different hills and features shelter or speed it up. Further directions can be added to this model.", SMALL),
              PageBreak()]
    else:
        order = sorted(range(len(DS)), key=lambda i: FS[i]["mean"])
        windy, lee = DS[order[-1]], DS[order[0]]
        iv = max(range(len(DS)), key=lambda i: FS[i]["spread"]); var = DS[iv]
        # places that are windy / sheltered whatever the direction: average factor over all directions
        allm = np.nanmean([D["sp"] for D in DS], axis=0); ok = np.isfinite(allm); core = binary_erosion(ok, iterations=6)
        am = np.where(core, smooth_on(allm, ok), np.nan); ih, il = np.nanargmax(am), np.nanargmin(am)
        bullets = [
            f"<b>Windiest direction:</b> {LONG[windy['name']]} ({windy['dirn']:.0f}°), averaging {FS[order[-1]]['mean']:.2f}× the incoming wind across the area.",
            f"<b>Most sheltered direction:</b> {LONG[lee['name']]} ({lee['dirn']:.0f}°), averaging {FS[order[0]]['mean']:.2f}×.",
            f"<b>Windy in most directions:</b> near {where_txt(E.flat[ih], N.flat[ih], Z, E, N)} ({am.flat[ih]:.2f}× on average).",
            f"<b>Sheltered in most directions:</b> near {where_txt(E.flat[il], N.flat[il], Z, E, N)} ({am.flat[il]:.2f}× on average).",
        ]
        S.append(Paragraph(f"We modelled the wind over <b>{MODEL['name']}</b> from {len(DS)} directions."
                           + (" The rose shows the average wind across the area for each direction, compared with the incoming "
                              "wind (the bar), and the range from calmer to windier places (the line)." if len(DS) >= 3 else ""), P))
        S.append(Spacer(1, 6))
        bl = [Paragraph(b, BUL, bulletText="•") for b in bullets]
        if len(DS) >= 3:
            gt = Table([[Image(f"{tmp}/rose.png", width=72 * mm, height=72 * mm), bl]], colWidths=[76 * mm, CW - 76 * mm])
            gt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
            S.append(gt)
        else:
            S += bl
        S += [Spacer(1, 8), Paragraph("Each direction in one line", H2)]
        mixed = all(F["mw"] is not None and F["ml"] is not None for F in FS)
        hdr = ["Wind from", "Whole area"] + (["Water", "Land"] if mixed else []) + ["Range", "Usual direction", "Largest shift"]
        rows = [hdr]
        for D, F in zip(DS, FS):
            rows.append([f"{D['name']}  {D['dirn']:.0f}°", f"{F['mean']:.2f}×"] + ([f"{F['mw']:.2f}×", f"{F['ml']:.2f}×"] if mixed else [])
                        + [f"{F['p10']:.2f}–{F['p90']:.2f}×", f"{(D['dirn'] + F['tmed']) % 360:.0f}°", f"{abs(F['tmax']):.0f}°"])
        t = Table(rows, repeatRows=1)
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Fira-SB", 8.5), ("FONT", (0, 1), (-1, -1), "Fira", 9),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(MUTE)), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK)),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
        S += [t, PageBreak()]

    # how to read it
    ex = DS[names.index("NW")] if "NW" in names else DS[0]
    if places():
        pl0 = places()[0]; s_ex, d_ex = at(ex, pl0[1], pl0[2])
    else:                                       # no marked places: the windiest spot of that direction
        okx = np.isfinite(ex["sp"]); smx = np.where(binary_erosion(okx, iterations=6), smooth_on(ex["sp"], okx), np.nan)
        ix = np.nanargmax(smx); la_, lo_ = en_to_ll(E.flat[ix], N.flat[ix], lat0, lon0)
        pl0 = (f"its windiest spot, near {near(E.flat[ix], N.flat[ix])}", la_, lo_); s_ex, d_ex = at(ex, la_, lo_)
    S += [Paragraph("HOW TO READ THIS REPORT", KICK), Paragraph("Using the model with a forecast", H1),
          Paragraph(f"Every map shows the average wind {HT:g} m above the ground or water, as a <b>multiple of the incoming wind</b>: "
                    "the wind arriving from outside the area, which is close to what a forecast gives for open, exposed "
                    "places. 1.0× means the same as the incoming wind, 1.2× means 20% stronger, 0.6× means 40% lighter.", P), Spacer(1, 6),
          Paragraph(f"<b>Worked example.</b> The forecast is 30 km/h from {ex['dirn']:.0f}° ({LONG[ex['name']]}). At <b>{pl0[0]}</b> "
                    f"the model gives {s_ex:.2f}× from {d_ex:.0f}°, so expect an average of about <b>{30 * s_ex:.0f} km/h from "
                    f"{d_ex:.0f}°</b> there. The same works in knots, m/s or any other unit.", P), Spacer(1, 6)]
    if not one:
        S.append(Paragraph("For a forecast direction between two modelled directions, look at both pages: the real pattern sits "
                           "between them.", P))
    S += [Paragraph("Gusts and lulls come and go around these averages; the maps show the steady pattern underneath them.", P),
          Paragraph("On the maps", H2)]
    for b in [f"<b>Colours:</b> average wind strength at {HT:g} m compared with the incoming wind (scale under each map).",
              "<b>Thin dark lines with arrows:</b> the direction the air flows near the surface.",
              "<b>Black arrow (top left):</b> the incoming wind direction.",
              "<b>Grey lines:</b> ground height contours every 100 m. <b>Black outline:</b> the edge of water.",
              f"<b>Over forest and towns</b> {HT:g} m is within or just above the trees and roofs, so the wind there is much "
              "lighter than over open ground or water.",
              ] + (["<b>Numbered dots:</b> the places you marked (see Your places)."] if places() else []):
        S.append(Paragraph(b, BUL, bulletText="•"))
    S.append(PageBreak())

    # one page per direction
    for D, F in zip(DS, FS):
        blk = [Paragraph(f"WIND FROM {D['dirn']:.0f}°", KICK), Paragraph(f"{LONG[D['name']].capitalize()} ({D['name']})", H1),
               Image(f"{tmp}/{D['name']}.png", width=CW, height=CW * 6.0 / 6.6), Spacer(1, 4)]
        blk += [Paragraph(x, BUL, bulletText="•") for x in F["text"]]
        S += [KeepTogether(blk), PageBreak()]

    # side by side
    if len(DS) >= 2:
        S += [Paragraph("ALL DIRECTIONS", KICK), Paragraph("Side by side", H1),
              Paragraph("The same colour scale on every map, so you can see at a glance which directions favour which places.", P),
              Spacer(1, 6), Image(f"{tmp}/grid.png", width=CW, height=CW * gh / 7.2), PageBreak()]

    # your places (only when the customer marked some)
    if places():
        S += [Paragraph("YOUR PLACES", KICK), Paragraph("Wind at the places you marked", H1),
              Paragraph(f"The average wind at {HT:g} m as a multiple of the incoming wind, and the direction it comes from there. "
                        "Multiply the forecast speed by the number.", P), Spacer(1, 6)]
        if one:
            D = DS[0]; rows = [["Place", "Wind factor", "Comes from", "With a 30 km/h forecast"]]
            sty = [("FONT", (0, 0), (-1, 0), "Fira-SB", 8.5), ("FONT", (0, 1), (-1, -1), "Fira", 9.5), ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(MUTE)),
                   ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK)), ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)),
                   ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 4)]
            for k, (nm, la, lo) in enumerate(places(), start=1):
                s_, d_ = at(D, la, lo); rows.append([f"{k}  {nm}", f"{s_:.2f}×", f"{d_:.0f}°", f"about {30 * s_:.0f} km/h"])
                sty.append(("BACKGROUND", (1, k), (1, k), colors.Color(*CMAP(NORM(s_))[:3], alpha=0.35)))
            t = Table(rows, colWidths=[60 * mm, 30 * mm, 30 * mm, CW - 120 * mm]); t.setStyle(TableStyle(sty))
        else:
            rows = [["Place"] + [f"{D['name']}" for D in DS]]
            for k, (nm, la, lo) in enumerate(places()):
                row = [Paragraph(f"<b>{k + 1}</b>  {nm}", st(fontSize=8.5, leading=10.5))]
                for D in DS:
                    s_, d_ = at(D, la, lo)
                    row.append(Paragraph(f"<b>{s_:.2f}×</b><br/><font color='{MUTE}'>{d_:.0f}°</font>", st(fontSize=8.5, leading=10.5, alignment=1)))
                rows.append(row)
            cw0 = 42 * mm; t = Table(rows, colWidths=[cw0] + [(CW - cw0) / len(DS)] * len(DS))
            sty = [("FONT", (0, 0), (-1, 0), "Fira-SB", 8.5), ("ALIGN", (1, 0), (-1, 0), "CENTER"), ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(MUTE)),
                   ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK)), ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)),
                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
            for r_, (nm, la, lo) in enumerate(places(), start=1):
                for c_, D in enumerate(DS, start=1):
                    s_, _ = at(D, la, lo)
                    sty.append(("BACKGROUND", (c_, r_), (c_, r_), colors.Color(*CMAP(NORM(s_))[:3], alpha=0.35)))
            t.setStyle(TableStyle(sty))
        S += [t, PageBreak()]

    # methodology + compute + limits
    S += [Paragraph("METHOD", KICK), Paragraph("How the model was made", H1)]
    LES = ("Model", "A large-eddy simulation (LES) with PALM, a research-grade model used for city and terrain wind studies. "
                    "LES works out the turbulent wind itself, eddy by eddy, rather than estimating it from rules of thumb, "
                    "so it captures speed-ups over ridges, shelter behind hills and buildings, and wind channelled along valleys.")
    lined = "Each direction has its own model, lined up with the wind." if len(DS) > 1 else "The model is lined up with the wind."
    if MODEL.get("studio"):
        d0, ms = DS[0]["c"], MODEL.get("metas") or []
        lev = next((m["levels"] for m in ms if m.get("levels")), None)
        st0 = d0.get("stats", {})
        meth = [LES,
                ("Area and grid", f"The area you drew at {d0['dx']:g} m, inside a larger model area that adds room upwind and at the "
                                  f"sides ({st0.get('nx', 0) * d0['dx'] / 1000:.1f} × {st0.get('ny', 0) * d0['dx'] / 1000:.1f} km"
                                  + (f", {lev} levels" if lev else "") + "). Near the model's outer edges the ground is lowered "
                                  "smoothly to sea level, so hills well outside the area you drew are not in the model. " + lined),
                ("Terrain and surface", "Copernicus 30 m world terrain; ESA WorldCover land cover (water, built-up areas, roughness); "
                                        "trees as a drag layer from world canopy-height maps."),
                ("Incoming wind", "A steady wind arriving from outside the area, strengthening with height as over open, level "
                                  "ground, with neutral air (no warm or cold air effects). Results are ratios, so they scale to any "
                                  "wind speed: 1.0× is the incoming wind at 10 m."),
                ("Averaging", "Each model runs until the flow has settled, then the wind is averaged over the last part of the "
                              "run. The maps show those averages."),
                ("Accuracy", "Made from freely available world data and not tuned to local measurements. Expect some "
                             "difference from measured wind, most in sheltered spots and complex terrain.")]
        cells = [m["cells"][0] * m["cells"][1] * (m.get("levels") or 0) for m in ms if m.get("cells")]
        sec = [m.get("palm_seconds") for m in ms if m.get("palm_seconds")]
        cpu = sum(m["palm_seconds"] * (m.get("cores") or 1) for m in ms if m.get("palm_seconds")) / 3600
        mtime = next((m["model_seconds"] for m in ms if m.get("model_seconds")), None)
        comp = [["Directions", f"{len(DS)}"]]
        if cells and all(cells):
            comp.append(["Grid points per direction", f"{np.mean(cells) / 1e6:.1f} million"])
        if mtime:
            comp.append(["Model time per direction", f"{mtime / 60:.0f} minutes (settling, then averaging)"])
        if sec:
            comp += [["Run time", f"{max(sec) / 3600:.1f} h (directions run side by side)"], ["Processor time, all directions", f"{cpu:.0f} processor-hours"]]
    else:
        c0 = DS[0]["c"]; root, child = c0["root"], c0["child"]
        pts = root["nx"] * root["ny"] * c0["vertical"]["nz_root"] + child["nx"] * child["ny"] * c0["vertical"]["nz_child"]
        meth = [LES,
                ("Area and grid", f"An outer model {root['nx'] * root['dx'] / 1000:.0f} × {root['ny'] * root['dx'] / 1000:.1f} km at "
                                  f"{root['dx']:.0f} m, with a {child['L'] / 1000:.1f} km square inside it at {child['dx']:.0f} m over the "
                                  f"area of interest; {c0['vertical']['nz_root']} levels up to about {c0['vertical']['root_top'] / 1000:.1f} km. " + lined),
                ("Terrain and surface", f"Airborne LiDAR heights where available ({c0['stats_child']['lidar_share'] * 100:.0f}% of the land "
                                        "here), elsewhere Copernicus 30 m terrain; ESA WorldCover land cover for surface roughness; trees "
                                        "as a drag layer from canopy heights; buildings and large structures as solid shapes."),
                ("Incoming wind", "Each direction is driven by a steady incoming wind that strengthens with height, set from "
                                  "weather-model winds for the area. Results are scaled so 1.0× is the incoming wind at 10 m."),
                ("Averaging", "Each model runs until the flow has settled, then the wind is averaged over the final 30 minutes or "
                              "more of model time. The maps show those averages."),
                ("This sample", "Built from a model that was also checked against local wind measurements. A standard Windfield "
                                "model is made from freely available world data and is not tuned to local measurements (see Limits).")]
        comp = [["Directions", f"{len(DS)}"], ["Grid points per direction", f"{pts / 1e6:.1f} million"]]
        if len(DS) > 1:
            comp.append(["Grid points, all directions", f"{pts * len(DS) / 1e6:.0f} million"])
        comp += [["Model time per direction", "80 minutes (settling, then averaging)"],
                 ["Processor time", "Taken from the run itself in live reports (not recorded for this sample)"]]
    mt = Table([[Paragraph(f"<b>{a}</b>", P), Paragraph(b, P)] for a, b in meth], colWidths=[34 * mm, CW - 34 * mm])
    mt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor(LINE)),
                            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    S += [mt, Paragraph("Compute", H2)]
    ct = Table(comp, colWidths=[62 * mm, CW - 62 * mm])
    ct.setStyle(TableStyle([("FONT", (0, 0), (0, -1), "Fira-M", 9.5), ("FONT", (1, 0), (1, -1), "Fira", 9.5),
                            ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor(LINE)), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    S += [ct, Paragraph("Limits: please read", H2)]
    for b in ["<b>Steady winds.</b> Each map is one steady wind direction and strength. Real wind shifts and pulses around these patterns.",
              "<b>No warm or cold air effects.</b> Sea breezes, cold air drainage at night and heating over land are not included.",
              "<b>Only what is inside the area.</b> Hills and coastline outside the modelled area can change the wind arriving; "
              "if there is high ground just outside, consider a larger area.",
              "<b>Data detail.</b> Features smaller than the grid (single trees, sheds, small buildings) are only felt as roughness.",
              "<b>Averages, not extremes.</b> The maps show average wind; they are not design wind speeds for buildings or structures.",
              "<b>Not for safety-critical decisions.</b> Use alongside official forecasts, standards and professional advice."]:
        S.append(Paragraph(b, BUL, bulletText="•"))
    if MODEL.get("warns"):
        S.append(Paragraph("Notes on this model", H2))
        for w in MODEL["warns"]:
            S.append(Paragraph(w, BUL, bulletText="•"))
    doc.build(S)
    return out


if __name__ == "__main__":
    if "--studio" in sys.argv:
        k = sys.argv.index("--studio"); MODEL["studio_dir"] = sys.argv[k + 1]; out = sys.argv[k + 2]
        if "--name" in sys.argv:
            MODEL["name_arg"] = sys.argv[sys.argv.index("--name") + 1]
        print(build(out, None)); sys.exit()
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "windfield_report.pdf"
    dem = sys.argv[sys.argv.index("--dem") + 1] if "--dem" in sys.argv else None
    if "--cases" in sys.argv:
        MODEL["cases"] = sys.argv[sys.argv.index("--cases") + 1].split(",")
    print(build(out, dem))
