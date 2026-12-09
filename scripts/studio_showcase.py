#!/usr/bin/env python3
"""Pictures and hero data for the Windfield Studio landing page, from the Hobart reach LES pack.

usage: studio_showcase.py LES_PACK.json OUT_DIR

Reads the Windfield app's Hobart reach pack (published model output: terrain, water and the wind speed and
direction for each modelled wind) and writes:
  hero.jpg            dark relief, height lines and the south-easterly's wind field (turned to blow across the page), background
                      for the animated hero
  hero.json           the same wind field at 100 m for the hero's moving streaks (speed and direction, one byte each)
  ex_<case>.jpg       gallery pictures: relief, wind colours in knots, streamlines
  compare.jpg         what a 9 km forecast grid sees next to what the LES model sees
"""
import base64, gzip, json, math, os, sys, zlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource

# the Nornir wind scale (knots), the same as the Windfield and Nornir Sea apps
STOPS = [(0, (120, 70, 190)), (5, (60, 100, 230)), (7.5, (40, 160, 190)), (10, (80, 190, 110)), (12.5, (160, 210, 70)), (15, (240, 220, 70)),
         (17.5, (250, 180, 50)), (20, (245, 130, 40)), (22.5, (235, 85, 45)), (25, (215, 40, 50)), (30, (170, 20, 60)), (35, (125, 15, 75)),
         (40, (85, 10, 70)), (45, (50, 10, 45)), (50, (110, 110, 120))]


def colours(kn):
    xs = np.array([s[0] for s in STOPS]); cs = np.array([s[1] for s in STOPS], float) / 255
    k = np.clip(kn, 0, 50)
    return np.stack([np.interp(k, xs, cs[:, i]) for i in range(3)], -1)


def load(path):
    d = json.load(open(path))
    raw = base64.b64decode(d["bin"])
    for f in (gzip.decompress, zlib.decompress):
        try:
            raw = f(raw); break
        except Exception:
            pass
    nx, ny = d["nx"], d["ny"]

    def part(n, dt):
        o, l = d["parts"][n]
        return np.frombuffer(raw[o:o + l], dt)
    out = dict(meta=d, dem=part("dem", np.uint16).reshape(ny, nx) / 4.0, water=part("water", np.uint8).reshape(ny, nx) > 0)
    for c in d["cases"]:
        n = c["name"]
        out[n] = (part(n + "_sp", np.uint8).reshape(ny, nx), part(n + "_dr", np.uint8).reshape(ny, nx))
    return out


def fields(P, case, ref_kn):
    sp, dr = P[case]
    ok = sp < 255
    kn = np.where(ok, sp / 100.0 * ref_kn, np.nan)
    to = np.radians(dr * 360.0 / 256 + 180)
    return kn, np.where(ok, np.sin(to), np.nan), np.where(ok, np.cos(to), np.nan)


def relief(dem, water, dark=True):
    ls = LightSource(azdeg=315, altdeg=40)
    hs = ls.hillshade(dem, vert_exag=2.2, dx=50, dy=50)
    land = np.stack([0.11 + 0.30 * hs] * 3, -1) if dark else np.stack([0.55 + 0.42 * hs] * 3, -1)
    sea = np.array([0.04, 0.09, 0.14]) if dark else np.array([0.70, 0.80, 0.88])
    return np.where(water[..., None], sea, land), hs


def picture(P, case, ref_kn, crop, out, w_px=1200, stream=True, title=None):
    j0, j1, i0, i1 = crop
    if (j1 - j0) > 0.8 * (i1 - i0):
        w_px = 1000                                              # squarer pictures: keep them under ~250 kB
    dem, water = P["dem"][j0:j1, i0:i1], P["water"][j0:j1, i0:i1]
    kn, ue, vn = (a[j0:j1, i0:i1] for a in fields(P, case, ref_kn))
    base, hs = relief(dem, water)
    col = colours(np.nan_to_num(kn))
    a = np.where(np.isfinite(kn), np.where(water, 0.9, 0.42), 0.0)[..., None]
    shade = (0.45 + 0.55 * hs)[..., None]
    img = base * (1 - a) + col * np.where(water[..., None], 1.0, shade) * a
    ny, nx = dem.shape
    fig = plt.figure(figsize=(w_px / 100, w_px / 100 * ny / nx), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
    ax.imshow(img, origin="upper", extent=[0, nx, ny, 0], interpolation="bilinear")
    ax.contour(np.arange(nx) + 0.5, np.arange(ny) + 0.5, water.astype(float), levels=[0.5], colors=[(1, 1, 1, 0.55)], linewidths=0.7)
    if stream:
        X, Y = np.meshgrid(np.arange(nx) + 0.5, np.arange(ny) + 0.5)
        U, V = np.nan_to_num(ue), -np.nan_to_num(vn)                 # image rows run south
        mag = np.nan_to_num(kn)
        U[mag < 1.5] = 0; V[mag < 1.5] = 0
        ax.streamplot(X, Y, U, V, density=(2.6, 2.6 * ny / nx), color=(1, 1, 1, 0.55), linewidth=0.55, arrowsize=0.55,
                      broken_streamlines=True, maxlength=1.2, integration_direction="forward")
    ax.set_xlim(0, nx); ax.set_ylim(ny, 0)
    fig.savefig(out, dpi=100, pil_kwargs=dict(quality=84, optimize=True, progressive=True))
    plt.close(fig)
    print(f"{out}: {os.path.getsize(out) / 1e3:.0f} kB")


PLACES = [("Hobart", -42.8826, 147.3257), ("Sandy Bay", -42.8990, 147.3290), ("Bellerive", -42.8750, 147.3700),
          ("Lindisfarne", -42.8490, 147.3600), ("Tasman Bridge", -42.8640, 147.3420),
          ("Taroona", -42.9450, 147.3440), ("Howrah", -42.8860, 147.4040), ("New Town", -42.8570, 147.3090)]


def place_xy(meta, crop, lat, lon):
    k0 = math.cos(math.radians(meta["lat0"]))
    e = math.radians(lon - meta["lon0"]) * 6371000 * k0
    n = math.radians(lat - meta["lat0"]) * 6371000
    return (e - meta["E0"]) / meta["res"] - crop[2], (meta["N1"] - n) / meta["res"] - crop[0]


def compare(P, case, ref_kn, crop, out, w_px=1400, block_km=9.0, stacked=False):
    """Forecast grid (one speed and direction per 9 km square) next to the 50 m LES model, both with height lines,
    light enough that the relief, shoreline and place names read through."""
    import matplotlib.patheffects as pe
    j0, j1, i0, i1 = crop
    dem, water = P["dem"][j0:j1, i0:i1], P["water"][j0:j1, i0:i1]
    kn, ue, vn = (a[j0:j1, i0:i1] for a in fields(P, case, ref_kn))
    ls = LightSource(azdeg=315, altdeg=40)
    hs = ls.hillshade(dem, vert_exag=2.5, dx=50, dy=50)
    base = np.where(water[..., None], np.array([0.08, 0.17, 0.25]), np.stack([0.16 + 0.55 * hs] * 3, -1))
    ny, nx = dem.shape
    b = int(block_km * 1000 / 50)
    ck, cu, cv = (np.full_like(kn, np.nan) for _ in range(3))
    for j in range(0, ny, b):
        for i in range(0, nx, b):
            sl = (slice(j, j + b), slice(i, i + b))
            if np.isfinite(kn[sl]).mean() > 0.3:
                ck[sl] = np.nanmean(kn[sl])
                u, v = np.nanmean(kn[sl] * ue[sl]), np.nanmean(kn[sl] * vn[sl]); m = math.hypot(u, v) or 1
                cu[sl], cv[sl] = u / m, v / m
    if stacked:                                                  # phones: forecast grid above, model below
        fig, axs = plt.subplots(2, 1, figsize=(w_px / 100, w_px / 100 * 2 * ny / nx * 1.012), dpi=100)
        fig.subplots_adjust(0, 0, 1, 1, 0, 0.012)
    else:
        fig, axs = plt.subplots(1, 2, figsize=(w_px / 100, w_px / 100 / 2 * ny / nx), dpi=100)
        fig.subplots_adjust(0, 0, 1, 1, 0.012, 0)
    X, Y = np.meshgrid(np.arange(nx), np.arange(ny))
    halo = [pe.withStroke(linewidth=2.6, foreground=(0.04, 0.06, 0.08, 0.85))]
    fs = 9.5 if not stacked else 10.5
    for ax, (f, u, v) in zip(axs, ((ck, cu, cv), (kn, ue, vn))):
        coarse = f is ck
        a = np.where(np.isfinite(f), np.where(water, 0.72, 0.30), 0.0)[..., None]
        shade = np.where(water[..., None], 1.0, (0.55 + 0.6 * hs)[..., None])
        img = np.clip(base * (1 - a) + colours(np.nan_to_num(f)) * shade * a, 0, 1)
        ax.imshow(img, interpolation="nearest" if coarse else "bilinear"); ax.axis("off")
        ax.contour(water.astype(float), levels=[0.5], colors=[(1, 1, 1, 0.8)], linewidths=0.8)
        # (moving streaks are drawn on top by the page, from cmp.json)
        contours(ax, dem, water, light=False, minor=50, major=250, scale=0.9 if stacked else 1.0, alpha=1.9)   # how the land rises
        if coarse:
            for j in range(0, ny, b):
                for i in range(0, nx, b):
                    if np.isfinite(ck[min(j + 1, ny - 1), min(i + 1, nx - 1)]) and i + b * 0.5 < nx and j + b * 0.5 < ny:
                        ax.text(i + 10, j + 62, f"{ck[j + 1, i + 1]:.0f} kn", color="white", fontsize=fs + 3, fontweight="bold", path_effects=halo)
        for name, la, lo in PLACES:
            x, y = place_xy(P["meta"], crop, la, lo)
            if 8 < x < nx - 40 and 8 < y < ny - 8:
                ax.plot(x, y, "o", ms=2.6, color="white", mec=(0, 0, 0, 0.7), mew=0.6)
                ax.text(x + 4, y - 3, name, color="white", fontsize=fs, path_effects=halo)
        ax.set_xlim(-0.5, nx - 0.5); ax.set_ylim(ny - 0.5, -0.5)
    fig.savefig(out, dpi=100, pil_kwargs=dict(quality=86, optimize=True, progressive=True))
    plt.close(fig)
    print(f"{out}: {os.path.getsize(out) / 1e3:.0f} kB")
    # wind for the page's moving streaks: both halves on a 100 m grid, speed (knots x 4) and direction (x256/360)
    st = 2
    def enc(k, u, v):
        k2, u2, v2 = k[::st, ::st], u[::st, ::st], v[::st, ::st]
        spd = np.where(np.isfinite(k2), np.clip(np.rint(k2 * 4), 0, 254), 255).astype(np.uint8)
        d = np.where(np.isfinite(u2), np.rint((np.degrees(np.arctan2(u2, v2)) + 180) % 360 / 360 * 256) % 256, 0).astype(np.uint8)   # direction it blows FROM
        return base64.b64encode(spd.tobytes()).decode(), base64.b64encode(d.tobytes()).decode()
    cs, cd = enc(ck, cu, cv); fs_, fd = enc(kn, ue, vn)
    json.dump(dict(nx=int(math.ceil(nx / st)), ny=int(math.ceil(ny / st)), gap=0.012, coarse=[cs, cd], fine=[fs_, fd]),
              open(os.path.join(os.path.dirname(out), "cmp.json"), "w"), separators=(",", ":"))


def rotated(P, case, ref_kn, turn):
    """The case's whole model area turned `turn` degrees clockwise (so its long side and the wind run across the
    picture), cropped to the part with wind everywhere. Wind directions turn with it."""
    from scipy import ndimage
    kn, ue, vn = fields(P, case, ref_kn)
    R = lambda a, o=1: ndimage.rotate(a, -turn, reshape=True, order=o, mode="constant", cval=0)
    ok = R(np.isfinite(kn).astype(float), 0) > 0.5
    dem, water = R(P["dem"]), R(P["water"].astype(float), 0) > 0.5
    k = R(np.nan_to_num(kn)); e, n = R(np.nan_to_num(ue)), R(np.nan_to_num(vn))
    t = math.radians(turn)
    e, n = e * math.cos(t) + n * math.sin(t), -e * math.sin(t) + n * math.cos(t)    # bearings + turn
    m = np.hypot(e, n); m[m == 0] = 1; e, n = e / m, n / m
    # small gaps inside the model area (pockets of water along the shore) take the wind of the nearest cell
    full = ndimage.binary_fill_holes(ok)
    idx = ndimage.distance_transform_edt(~ok, return_distances=False, return_indices=True)
    k, e, n = (x[idx[0], idx[1]] for x in (k, e, n))
    j0, j1, i0, i1 = biggest_box(full)
    sl = (slice(j0 + 2, j1 - 2), slice(i0 + 2, i1 - 2))                            # a little in from the edge
    return dict(dem=dem[sl], water=water[sl], ok=full[sl], kn=k[sl], ue=e[sl], vn=n[sl])


def biggest_box(ok):
    """Largest upright rectangle (rows j0:j1, columns i0:i1) inside the True cells."""
    ny, nx = ok.shape; h = np.zeros(nx, int); best = (0, None)
    for j in range(ny):
        h = np.where(ok[j], h + 1, 0); st = []
        for i in range(nx + 1):
            cur = h[i] if i < nx else 0; start = i
            while st and st[-1][1] >= cur:
                s0, hh = st.pop(); area = hh * (i - s0)
                if area > best[0]: best = (area, (j - hh + 1, j + 1, s0, i))
                start = s0
            st.append((start, cur))
    return best[1]


def contours(ax, dem, water, light=True, minor=50, major=250, scale=1.0, alpha=1.0):
    """Height lines over the land: thin every `minor` m, heavier every `major` m."""
    land = np.where(water, np.nan, dem)
    top = np.nanmax(land) if np.isfinite(land).any() else 0
    if top < minor: return
    ys, xs = np.arange(dem.shape[0]), np.arange(dem.shape[1])
    lv = np.arange(minor, top, minor); mj = lv[lv % major == 0]; mn = lv[lv % major != 0]
    c = (1, 1, 1) if light else (0.1, 0.07, 0.04)
    if len(mn): ax.contour(xs, ys, land, levels=mn, colors=[c + (min(1, 0.22 * alpha),)], linewidths=0.55 * scale)
    if len(mj): ax.contour(xs, ys, land, levels=mj, colors=[c + (min(1, 0.45 * alpha),)], linewidths=1.0 * scale)


def hero(P, case, ref_kn, turn, out_dir, step=2, px=3):
    """Hero background (dark relief, wind colours, height lines) and the wind for its moving streaks."""
    F = rotated(P, case, ref_kn, turn)
    dem, water, kn, ok = F["dem"], F["water"], np.nan_to_num(F["kn"]), F["ok"]
    base, hs = relief(dem, water)
    # strong colour on the water (the long streaks and eddies), a light wash over the dark hills
    a = np.where(ok, np.where(water, 0.8, 0.13), 0)[..., None]
    img = base * (1 - a) + colours(kn) * a * np.where(water[..., None], 1.0, 0.6 + 0.4 * hs[..., None])
    ny, nx = dem.shape
    fig = plt.figure(figsize=(nx * px / 100, ny * px / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off"); ax.imshow(img, interpolation="bilinear")
    contours(ax, dem, water, minor=100, major=500, scale=1.4, alpha=2.6)   # height lines: the wind bends round the mountain
    ax.contour(water.astype(float), levels=[0.5], colors=[(1, 1, 1, 0.7)], linewidths=1.3)     # a clear coastline
    ax.set_xlim(-0.5, nx - 0.5); ax.set_ylim(ny - 0.5, -0.5)
    fig.savefig(os.path.join(out_dir, "hero.jpg"), dpi=100, pil_kwargs=dict(quality=80, optimize=True, progressive=True))
    plt.close(fig)
    k2, e2, n2, o2 = (x[::step, ::step] for x in (F["kn"], F["ue"], F["vn"], ok))
    sp = np.where(o2, np.clip(np.rint(np.nan_to_num(k2) / ref_kn * 100), 0, 254), 255).astype(np.uint8)
    dr = np.where(o2, np.rint((np.degrees(np.arctan2(np.nan_to_num(e2), np.nan_to_num(n2))) + 180) % 360 / 360 * 256) % 256, 0).astype(np.uint8)
    # the middle of the river, as a fraction of the picture: the page keeps it in view
    jw, iw = np.where(water); jm, im = np.median(jw), np.median(iw)        # the middle of the river
    doc = dict(nx=int(sp.shape[1]), ny=int(sp.shape[0]), ref_kn=ref_kn, case=case, turn=turn,
               focus=[round(im / nx, 3), round(jm / ny, 3)],
               sp=base64.b64encode(np.ascontiguousarray(sp).tobytes()).decode(),
               dr=base64.b64encode(np.ascontiguousarray(dr).tobytes()).decode())
    json.dump(doc, open(os.path.join(out_dir, "hero.json"), "w"), separators=(",", ":"))
    for f in ("hero.jpg", "hero.json"):
        print(f"{f}: {os.path.getsize(os.path.join(out_dir, f)) / 1e3:.0f} kB")
    print("hero", nx * 0.05, "x", ny * 0.05, "km, river at", doc["focus"])


def stats(P, case, ref_kn, crop):
    j0, j1, i0, i1 = crop
    kn = fields(P, case, ref_kn)[0][j0:j1, i0:i1]
    w = P["water"][j0:j1, i0:i1] & np.isfinite(kn)
    lo, hi = np.percentile(kn[w], [5, 95])
    return dict(lo=round(float(lo)), hi=round(float(hi)))


def shrink(ok, box, need=0.995):
    j0, j1, i0, i1 = box
    while ok[j0:j1, i0:i1].mean() < need and j1 - j0 > 40 and i1 - i0 > 40:
        sides = {"t": ok[j0, i0:i1].mean(), "b": ok[j1 - 1, i0:i1].mean(), "l": ok[j0:j1, i0].mean(), "r": ok[j0:j1, i1 - 1].mean()}
        w = min(sides, key=sides.get)
        j0, j1, i0, i1 = j0 + (w == "t"), j1 - (w == "b"), i0 + (w == "l"), i1 - (w == "r")
    return (j0, j1, i0, i1)


def main():
    P = load(sys.argv[1]); out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    # largest box (by trimming edges) where every case shown has the wind field: no rotated model edges in the pictures
    ok = np.ones_like(P["water"])
    ok &= P["WNW"][0] < 255
    jj, ii = np.where(ok)
    j0, j1, i0, i1 = int(jj.min()), int(jj.max()) + 1, int(ii.min()), int(ii.max()) + 1
    while ok[j0:j1, i0:i1].mean() < 0.995:
        sides = {"t": ok[j0, i0:i1].mean(), "b": ok[j1 - 1, i0:i1].mean(), "l": ok[j0:j1, i0].mean(), "r": ok[j0:j1, i1 - 1].mean()}
        w = min(sides, key=sides.get)
        j0, j1, i0, i1 = j0 + (w == "t"), j1 - (w == "b"), i0 + (w == "l"), i1 - (w == "r")
    crop = (j0, j1, i0, i1)
    print("hero crop", crop, f"{(i1 - i0) * 0.05:.1f} x {(j1 - j0) * 0.05:.1f} km")
    hero(P, "SE_S", 15, 315, out)       # the south-easterly, turned so it blows across the page, the open river on the right
    crop = (j0, j1, i0 + int(0.4 * (i1 - i0)), i1)          # gallery: the river and its hills, about 13 x 9 km
    print("gallery crop", crop)
    ex = {}
    boxes = {"WNW": crop, "N_S": (150, 400, 186, 490), "NW_S": (193, 415, 279, 499), "SE_SEABREEZE": (277, 506, 337, 567), "S": (150, 400, 186, 490)}
    for case, kn in (("WNW", 15), ("N_S", 15), ("NW_S", 15), ("SE_SEABREEZE", 12), ("S", 15)):
        c = shrink(P[case][0] < 255, boxes[case])              # each picture keeps inside its own model's area
        picture(P, case, kn, c, os.path.join(out, f"ex_{case.lower()}.jpg"))
        ex[case] = dict(stats(P, case, kn, c), ref=kn, km=[round((c[3] - c[2]) * 0.05, 1), round((c[1] - c[0]) * 0.05, 1)])
    compare(P, "WNW", 15, crop, os.path.join(out, "compare.jpg"))
    compare(P, "WNW", 15, crop, os.path.join(out, "compare_tall.jpg"), w_px=800, stacked=True)
    json.dump(ex, open(os.path.join(out, "examples.json"), "w"), indent=1)
    print(json.dumps(ex))


if __name__ == "__main__":
    main()
