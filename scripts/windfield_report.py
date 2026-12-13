#!/usr/bin/env python3
"""Windfield model report (PDF): the report a customer gets when their one-off wind model finishes.

Sample build from the tuned Hobart reach models (8 directions, 100 m outer / 50 m inner, results/<case>/).
usage: windfield_report.py OUT.pdf [--dem DEM.tif]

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
FIRA = "/usr/share/fonts/truetype/google-fonts/ofl/firasans/"
for w in ("Regular", "Medium", "SemiBold", "Bold", "Light"):
    fm.fontManager.addfont(FIRA + f"FiraSans-{w}.ttf")
plt.rcParams.update({"font.family": "Fira Sans", "font.size": 9, "axes.edgecolor": "#9aa4ad", "axes.linewidth": 0.6})

INK, MUTE, LINE, ACC = "#16202a", "#5b6670", "#d9dee3", "#0f6cbd"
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
    places=[("Sandy Bay start area", -42.9020, 147.3560), ("Off Battery Point", -42.8890, 147.3480),
            ("Off Bellerive Bluff", -42.8815, 147.3640), ("Tasman Bridge (south side)", -42.8700, 147.3480),
            ("Mid-river off Taroona", -42.9360, 147.3700)],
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
    for nm, la, lo in GAZ:
        ge, gn = ll_to_en(la, lo, lat0, lon0); dd = math.hypot(e - ge, n - gn)
        if best is None or dd < best[0]:
            best = (dd, nm)
    return best[1] if best[0] < 3000 else "the middle of the river"


def ang(a, b):
    return (np.asarray(a) - b + 540) % 360 - 180


def smooth_on(a, w, sig=6):
    """~300 m smoothing using water cells only (land doesn't bleed in)."""
    num = gaussian_filter(np.where(w, a, 0.0), sig); den = gaussian_filter(w.astype(float), sig)
    return np.where(w, num / np.maximum(den, 1e-6), np.nan)


def findings(D, E, N):
    w = D["water"] & np.isfinite(D["sp"])
    core = binary_erosion(w, iterations=3)                                          # at least 150 m from the shore
    sp = np.where(w, D["sp"], np.nan)
    mean = float(np.nanmean(sp)); p10, p90 = np.nanpercentile(sp, [10, 90])
    sm = np.where(core, smooth_on(D["sp"], w), np.nan)
    i_hi = np.nanargmax(sm); i_lo = np.nanargmin(sm)
    hi, lo = float(sm.flat[i_hi]), float(sm.flat[i_lo])
    r = np.radians(D["di"])                                                          # smoothed direction (vector mean)
    ss, cc = smooth_on(np.sin(r) * D["sp"], w), smooth_on(np.cos(r) * D["sp"], w)
    tsm = np.where(core & (sm >= 0.6 * mean), ang(np.degrees(np.arctan2(ss, cc)), D["dirn"]), np.nan)  # skip near-calm eddies
    a = np.abs(tsm); thr = np.nanpercentile(a, 95)                                   # robust: the 95th percentile, not one odd cell
    i_t = np.nanargmin(np.where(np.isfinite(a), np.abs(a - thr), np.inf)); tmax = float(tsm.flat[i_t])
    tmed = float(np.nanmedian(tsm))
    F = []
    F.append(f"Over the water the wind averages <b>{mean:.2f}×</b> the incoming wind; most of the water sits between "
             f"{p10:.2f}× and {p90:.2f}×.")
    F.append(f"Strongest area: around <b>{near(E.flat[i_hi], N.flat[i_hi])}</b>, about <b>{hi:.2f}×</b> "
             f"({(hi / mean - 1) * 100:+.0f}% on the water average).")
    F.append(f"Most sheltered water: near <b>{near(E.flat[i_lo], N.flat[i_lo])}</b>, about <b>{lo:.2f}×</b> "
             f"({(lo / mean - 1) * 100:+.0f}%).")
    side = "clockwise (veered)" if tmax > 0 else "anticlockwise (backed)"
    F.append(f"Direction: the wind on the water typically comes from <b>{(D['dirn'] + tmed) % 360:.0f}°</b>; it turns most "
             f"near <b>{near(E.flat[i_t], N.flat[i_t])}</b>, where it shifts by about <b>{abs(tmax):.0f}° {side}</b>.")
    spread = p90 / max(p10, 0.05)
    if spread > 1.6:
        F.append("Big differences across the water: pick your side of the course with care.")
    elif spread < 1.25:
        F.append("Fairly even across the water: few big gains or losses from position.")
    else:
        F.append("Moderate differences across the water: worth playing the stronger side.")
    return dict(mean=mean, p10=p10, p90=p90, hi=hi, lo=lo, tmed=tmed, tmax=tmax, spread=spread, text=F)


# --- figures ------------------------------------------------------------------------------------------------------
CMAP = LinearSegmentedColormap.from_list("wf", ["#2b3a67", "#3d6fb6", "#6fb3d9", "#b9e2c7", "#f6e58d", "#f4a259", "#d9534f", "#8e2c48"])
LEV = [0.0, 0.3, 0.45, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.6]
NORM = BoundaryNorm(LEV, CMAP.N)


def draw_map(ax, E, N, D, Z, stream=True, small=False):
    sp = D["sp"]; ex = [E.min() / 1000, E.max() / 1000, N.min() / 1000, N.max() / 1000]
    land = ~D["water"]
    ax.imshow(np.where(np.isfinite(sp), sp, np.nan), origin="lower", extent=ex, cmap=CMAP, norm=NORM, interpolation="bilinear")
    ax.imshow(np.where(land, 1.0, np.nan), origin="lower", extent=ex, cmap=LinearSegmentedColormap.from_list("l", ["#ecebe6", "#ecebe6"]))
    if Z is not None:
        ax.contour(E / 1000, N / 1000, np.where(land, Z, np.nan), levels=np.arange(100, 1300, 100), colors="#5b6670",
                   linewidths=0.25 if small else 0.35, alpha=0.8)
    ax.contour(E / 1000, N / 1000, D["water"].astype(float), levels=[0.5], colors=INK, linewidths=0.5 if small else 0.7)
    if stream:
        r = np.radians(D["di"]); u = -np.sin(r) * sp; v = -np.cos(r) * sp
        ax.streamplot(E[0] / 1000, N[:, 0] / 1000, np.nan_to_num(u), np.nan_to_num(v), density=(0.9 if small else 1.5),
                      color=(0.08, 0.13, 0.17, 0.55), linewidth=0.4 if small else 0.55, arrowsize=0.5 if small else 0.7)
    ax.set_xlim(ex[0], ex[1]); ax.set_ylim(ex[2], ex[3]); ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([])
    # incoming-wind arrow in the corner
    a = math.radians(D["dirn"]); cx, cy = ex[0] + 0.9, ex[3] - 0.9; L = 0.6
    ax.annotate("", xy=(cx - math.sin(a) * L, cy - math.cos(a) * L), xytext=(cx + math.sin(a) * L, cy + math.cos(a) * L),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.4 if not small else 1.0, mutation_scale=10))


def label_places(ax, E, N, small=False):
    lat0, lon0 = MODEL["centre"]
    for i, (nm, la, lo) in enumerate(MODEL["places"]):
        e, n = ll_to_en(la, lo, lat0, lon0)
        ax.plot(e / 1000, n / 1000, "o", ms=5 if not small else 3, mfc="white", mec=INK, mew=1)
        if not small:
            ax.text(e / 1000 + 0.18, n / 1000 + 0.05, str(i + 1), fontsize=8, fontweight="bold", color=INK,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))


def colorbar(fig, rect):
    cax = fig.add_axes(rect)
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=NORM, cmap=CMAP), cax=cax, orientation="horizontal", ticks=LEV[1:-1])
    cb.ax.tick_params(labelsize=7, length=2); cb.outline.set_linewidth(0.4)
    cb.set_label("Wind at 10 m ÷ incoming wind", fontsize=7.5, color=MUTE)


def scalebar(ax):
    x0, x1, y0, y1 = ax.get_xlim() + ax.get_ylim()
    xs, ys = x1 - 2.6, y0 + 0.5
    ax.plot([xs, xs + 2], [ys, ys], color=INK, lw=2); ax.text(xs + 1, ys + 0.18, "2 km", ha="center", fontsize=7, color=INK)
    ax.text(x1 - 0.35, y1 - 0.5, "N", ha="center", fontsize=9, fontweight="bold", color=INK)
    ax.annotate("", xy=(x1 - 0.35, y1 - 0.15), xytext=(x1 - 0.35, y1 - 0.4), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1))


def fig_direction(path, E, N, D, Z):
    fig = plt.figure(figsize=(6.6, 6.0), dpi=200)
    ax = fig.add_axes([0.0, 0.09, 1.0, 0.91])
    draw_map(ax, E, N, D, Z); label_places(ax, E, N); scalebar(ax)
    colorbar(fig, [0.18, 0.045, 0.64, 0.022])
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_grid(path, E, N, DS, Z):
    fig, axs = plt.subplots(2, 4, figsize=(7.2, 4.4), dpi=200)
    for ax, D in zip(axs.flat, DS):
        draw_map(ax, E, N, D, Z, small=True)
        ax.set_title(f"{D['name']}  ·  {D['dirn']:.0f}°", fontsize=8.5, color=INK, pad=3)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.93, bottom=0.12, wspace=0.04, hspace=0.16)
    colorbar(fig, [0.25, 0.05, 0.5, 0.025])
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_rose(path, DS, FS):
    fig = plt.figure(figsize=(3.4, 3.4), dpi=200); ax = fig.add_subplot(projection="polar")
    ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
    th = [math.radians(D["dirn"]) for D in DS]; r = [F["mean"] for F in FS]
    lo = [F["p10"] for F in FS]; hi = [F["p90"] for F in FS]
    ax.bar(th, r, width=math.radians(20), color=[CMAP(NORM(x)) for x in r], edgecolor="white", linewidth=0.8)
    for t, a, b in zip(th, lo, hi):
        ax.plot([t, t], [a, b], color=INK, lw=0.9)
    ax.set_xticks([math.radians(i * 45) for i in range(8)]); ax.set_xticklabels(["N", "NE", "E", "SE", "S", "SW", "W", "NW"], fontsize=8)
    ax.set_rlim(0, 1.3); ax.set_rticks([0.5, 1.0]); ax.set_yticklabels(["0.5×", "1.0×"], fontsize=6.5, color=MUTE)
    ax.grid(color=LINE, lw=0.5); ax.spines["polar"].set_color(LINE)
    fig.tight_layout(); fig.savefig(path, dpi=200); plt.close(fig)


def fig_cover(path, E, N, Z, DS):
    lat0, lon0 = MODEL["centre"]
    fig = plt.figure(figsize=(6.6, 5.2), dpi=200); ax = fig.add_axes([0, 0, 1, 1])
    D = DS[[d["name"] for d in DS].index("NW")]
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

    E, N, DS = load()
    Z = load_dem(E, N, dem) if dem and os.path.exists(dem) else None
    FS = [findings(D, E, N) for D in DS]
    tmp = os.path.join(os.path.dirname(os.path.abspath(out)), "_wf_fig"); os.makedirs(tmp, exist_ok=True)
    fig_cover(f"{tmp}/cover.png", E, N, Z, DS); fig_rose(f"{tmp}/rose.png", DS, FS); fig_grid(f"{tmp}/grid.png", E, N, DS, Z)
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
        c.setFont("Fira-L", 13); c.drawString(M, H - 52 * mm, f"{len(DS)} wind directions  ·  {MODEL['grid']}")
        c.setFont("Fira", 10); c.setFillColor(colors.HexColor("#b8c4cf"))
        c.drawString(M, H - 70 * mm, f"Prepared for: {MODEL['customer']}"); c.drawString(M, H - 76 * mm, f"Model ID: {MODEL['model_id']}   ·   Made {made}")
        c.restoreState()

    doc = BaseDocTemplate(out, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=20 * mm, bottomMargin=17 * mm,
                          title=f"Windfield report: {MODEL['name']}", author="Nornir Windfield")
    fr = Frame(M, 17 * mm, W - 2 * M, H - 37 * mm, id="f")
    frc = Frame(M, 17 * mm, W - 2 * M, H - 92 * mm - 25 * mm, id="c")
    doc.addPageTemplates([PageTemplate("cover", [frc], onPage=cover), PageTemplate("body", [fr], onPage=chrome)])
    S = []; CW = W - 2 * M

    # cover
    S += [Image(f"{tmp}/cover.png", width=CW, height=CW * 5.2 / 6.6),
          Paragraph("North-westerly wind over the area: colours show how strong the wind is at 10 m compared with the incoming "
                    "wind; the thin lines show which way it flows. Numbered dots are the places you marked.", SMALL),
          NextPageTemplate("body"), PageBreak()]

    # at a glance
    order = sorted(range(len(DS)), key=lambda i: FS[i]["mean"])
    windy, lee = DS[order[-1]], DS[order[0]]
    var = DS[max(range(len(DS)), key=lambda i: FS[i]["spread"])]
    rose = Image(f"{tmp}/rose.png", width=72 * mm, height=72 * mm)
    glance = [Paragraph("AT A GLANCE", KICK), Paragraph("What the wind does here", H1),
              Paragraph(f"We modelled the wind over <b>{MODEL['name']}</b> from {len(DS)} directions. The rose shows the average "
                        "wind over the water for each direction, compared with the incoming wind (the bar), and the range "
                        "across the water (the line).", P), Spacer(1, 6)]
    bullets = [
        f"<b>Windiest on the water:</b> {LONG[windy['name']]}s ({windy['dirn']:.0f}°), averaging {FS[order[-1]]['mean']:.2f}× the incoming wind.",
        f"<b>Most sheltered:</b> {LONG[lee['name']]}s ({lee['dirn']:.0f}°), averaging {FS[order[0]]['mean']:.2f}×.",
        f"<b>Most uneven:</b> {LONG[var['name']]}s, where the strongest water is about "
        f"{FS[DS.index(var)]['p90'] / FS[DS.index(var)]['p10']:.1f}× the lightest.",
        "The wind follows the river: on the water it usually turns towards the line of the Derwent, so expect shifts "
        "compared with the forecast direction, most of all near the headlands.",
    ]
    glance_tbl = Table([[rose, [Paragraph(b, BUL, bulletText="•") for b in bullets]]], colWidths=[76 * mm, CW - 76 * mm])
    glance_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    S += glance + [glance_tbl, Spacer(1, 8), Paragraph("Each direction in one line", H2)]
    rows = [["Wind from", "Water average", "Range on the water", "Usual direction on the water", "Biggest shift"]]
    for D, F in zip(DS, FS):
        rows.append([f"{D['name']}  {D['dirn']:.0f}°", f"{F['mean']:.2f}×", f"{F['p10']:.2f}–{F['p90']:.2f}×",
                     f"{(D['dirn'] + F['tmed']) % 360:.0f}°", f"{abs(F['tmax']):.0f}°"])
    t = Table(rows, colWidths=[30 * mm, 27 * mm, 33 * mm, 46 * mm, CW - 136 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Fira-SB", 8.5), ("FONT", (0, 1), (-1, -1), "Fira", 9),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(MUTE)), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK)),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))
    S += [t, PageBreak()]

    # how to read it
    ex = DS[[d["name"] for d in DS].index("NW")]; pl0 = MODEL["places"][0]
    lat0, lon0 = MODEL["centre"]
    def at(D, la, lo):
        e, n = ll_to_en(la, lo, lat0, lon0); j = int((n - N[0, 0]) / 50 + 0.5); i = int((e - E[0, 0]) / 50 + 0.5)
        win = (slice(max(j - 2, 0), j + 3), slice(max(i - 2, 0), i + 3))
        s = float(np.nanmean(D["sp"][win])); r = np.radians(D["di"][win])
        d = (math.degrees(math.atan2(np.nanmean(np.sin(r) * D["sp"][win]), np.nanmean(np.cos(r) * D["sp"][win]))) + 360) % 360
        return s, d
    s_ex, d_ex = at(ex, pl0[1], pl0[2])
    S += [Paragraph("HOW TO READ THIS REPORT", KICK), Paragraph("Using the model with a forecast", H1),
          Paragraph("Every map shows the wind 10 m above the water or ground, as a <b>multiple of the incoming wind</b>: the "
                    "wind arriving from outside the area, which is close to what a forecast gives for open, exposed places. "
                    "1.0× means the same as the incoming wind, 1.2× means 20% stronger, 0.6× means 40% lighter.", P), Spacer(1, 6),
          Paragraph("<b>Worked example.</b> The forecast is 20 knots from the north-west. At <b>" + pl0[0] + f"</b> the model "
                    f"gives {s_ex:.2f}× from {d_ex:.0f}°, so expect about <b>{20 * s_ex:.0f} knots from {d_ex:.0f}°</b> there.", P),
          Spacer(1, 6),
          Paragraph("For a forecast direction between two modelled directions, look at both pages: the real pattern sits "
                    "between them. Gusts and lulls come and go around these averages; the models show the steady pattern "
                    "the gusts ride on.", P),
          Paragraph("On the maps", H2)]
    for b in ["<b>Colours:</b> wind strength at 10 m compared with the incoming wind (scale under each map).",
              "<b>Thin dark lines with arrows:</b> the direction the air flows.",
              "<b>Black arrow (top left):</b> the incoming wind direction.",
              "<b>Grey lines on land:</b> height contours every 100 m. The colours are shown over the water only.",
              "<b>Numbered dots:</b> the places you marked (see Your places)."]:
        S.append(Paragraph(b, BUL, bulletText="•"))
    S.append(PageBreak())

    # one page per direction
    for D, F in zip(DS, FS):
        blk = [Paragraph(f"WIND FROM {D['dirn']:.0f}°", KICK), Paragraph(f"{LONG[D['name']].capitalize()} ({D['name']})", H1),
               Image(f"{tmp}/{D['name']}.png", width=CW, height=CW * 6.0 / 6.6), Spacer(1, 4)]
        blk += [Paragraph(x, BUL, bulletText="•") for x in F["text"]]
        S += [KeepTogether(blk), PageBreak()]

    # side by side
    S += [Paragraph("ALL DIRECTIONS", KICK), Paragraph("Side by side", H1),
          Paragraph("The same colour scale on every map, so you can see at a glance which directions favour which parts of the water.", P),
          Spacer(1, 6), Image(f"{tmp}/grid.png", width=CW, height=CW * 4.4 / 7.2), PageBreak()]

    # your places
    S += [Paragraph("YOUR PLACES", KICK), Paragraph("Wind at the places you marked", H1),
          Paragraph("For each place and direction: the wind at 10 m as a multiple of the incoming wind, and the direction it "
                    "comes from there. Multiply the forecast speed by the number.", P), Spacer(1, 6)]
    hdr = ["Place"] + [f"{D['name']}" for D in DS]
    rows = [hdr]
    for k, (nm, la, lo) in enumerate(MODEL["places"]):
        row = [Paragraph(f"<b>{k + 1}</b>  {nm}", st(fontSize=8.5, leading=10.5))]
        for D in DS:
            s, d = at(D, la, lo)
            row.append(Paragraph(f"<b>{s:.2f}×</b><br/><font color='{MUTE}'>{d:.0f}°</font>", st(fontSize=8.5, leading=10.5, alignment=1)))
        rows.append(row)
    cw0 = 46 * mm; t = Table(rows, colWidths=[cw0] + [(CW - cw0) / len(DS)] * len(DS))
    sty = [("FONT", (0, 0), (-1, 0), "Fira-SB", 8.5), ("ALIGN", (1, 0), (-1, 0), "CENTER"), ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(MUTE)),
           ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK)), ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)),
           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for r_, (nm, la, lo) in enumerate(MODEL["places"], start=1):
        for c_, D in enumerate(DS, start=1):
            s, _ = at(D, la, lo); col = CMAP(NORM(s))
            sty.append(("BACKGROUND", (c_, r_), (c_, r_), colors.Color(*col[:3], alpha=0.35)))
    t.setStyle(TableStyle(sty)); S += [t, PageBreak()]

    # methodology + compute + limits
    c0 = DS[0]["c"]; root, child = c0["root"], c0["child"]
    pts = root["nx"] * root["ny"] * c0["vertical"]["nz_root"] + child["nx"] * child["ny"] * c0["vertical"]["nz_child"]
    S += [Paragraph("METHOD", KICK), Paragraph("How the model was made", H1)]
    meth = [
        ("Model", "A large-eddy simulation (LES) with PALM, a research-grade model used for city and terrain wind studies. "
                  "LES works out the turbulent wind itself, eddy by eddy, rather than estimating it from rules of thumb, "
                  "so it captures speed-ups over ridges, shelter behind hills and buildings, and wind channelled along valleys."),
        ("Area and grid", f"An outer model {root['nx'] * root['dx'] / 1000:.0f} × {root['ny'] * root['dx'] / 1000:.1f} km at "
                          f"{root['dx']:.0f} m, with a {child['L'] / 1000:.1f} km square inside it at {child['dx']:.0f} m over the "
                          f"area of interest; {c0['vertical']['nz_root']} levels up to about {c0['vertical']['root_top'] / 1000:.1f} km. "
                          "Each direction has its own model, lined up with the wind."),
        ("Terrain and surface", f"Airborne LiDAR heights where available ({c0['stats_child']['lidar_share'] * 100:.0f}% of the land "
                                "here), elsewhere Copernicus 30 m terrain; ESA WorldCover land cover for surface roughness; trees "
                                "as a drag layer from canopy heights; buildings and the Tasman Bridge as solid shapes."),
        ("Incoming wind", "Each direction is driven by a steady incoming wind with a profile that strengthens with height, "
                          "set from measured upper winds over Hobart for that direction. Results are scaled so 1.0× is the "
                          "incoming wind at 10 m."),
        ("Averaging", "Each model runs until the flow has settled, then the wind is averaged over the final 30 minutes or "
                      "more of model time. The maps show those averages."),
        ("This sample", "A tuned model, checked against local wind sensors. A standard Windfield model is not tuned to "
                        "local sensors (see Limits)."),
    ]
    mt = Table([[Paragraph(f"<b>{a}</b>", P), Paragraph(b, P)] for a, b in meth], colWidths=[34 * mm, CW - 34 * mm])
    mt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor(LINE)),
                            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    S += [mt, Paragraph("Compute", H2)]
    comp = [["Directions", f"{len(DS)}"], ["Grid points per direction", f"{pts / 1e6:.1f} million"],
            ["Grid points, all directions", f"{pts * len(DS) / 1e6:.0f} million"],
            ["Model time per direction", "80 minutes (settling, then averaging)"],
            ["Processor time, all directions", "Taken from the run itself in live reports (not recorded for this sample)"]]
    ct = Table(comp, colWidths=[62 * mm, CW - 62 * mm])
    ct.setStyle(TableStyle([("FONT", (0, 0), (0, -1), "Fira-M", 9.5), ("FONT", (1, 0), (1, -1), "Fira", 9.5),
                            ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor(LINE)), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    S += [ct, Paragraph("Limits: please read", H2)]
    for b in ["<b>Steady winds.</b> Each map is one steady wind direction and strength. Real wind shifts and pulses around these patterns.",
              "<b>No warm or cold air effects.</b> Sea breezes, cold air drainage at night and heating over land are not included.",
              "<b>Only what is inside the area.</b> Hills and coastline outside the modelled area can change the wind arriving; "
              "if there is high ground just outside, consider a larger area.",
              "<b>Data detail.</b> Small features (single trees, moored boats, small buildings) are smaller than the grid and only "
              "felt as roughness.",
              "<b>Not for safety-critical decisions.</b> Use alongside official forecasts and your own judgement."]:
        S.append(Paragraph(b, BUL, bulletText="•"))
    doc.build(S)
    return out


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "windfield_report.pdf"
    dem = sys.argv[sys.argv.index("--dem") + 1] if "--dem" in sys.argv else None
    print(build(out, dem))
