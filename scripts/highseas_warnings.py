#!/usr/bin/env python3
"""High seas (ocean) gale, storm and hurricane force wind warnings for Nornir Sea (21 Dec 2026).

Read from the WMO's Worldwide Met-Ocean Information and Warning Service (WWMIWS, wwmiws.wmo.int), which carries the
GMDSS safety broadcasts for every METAREA:
  METAREA 10 (Australia, Bureau of Meteorology): bulletins WOAUnn AMMC (the Bureau's IDY21nnn high seas warnings)
  METAREA 14 (New Zealand, MetService): bulletins WWNZ40 NZKL (gale and storm warnings south of 25S)
The warnings give the area in words and positions; this turns each one into map shapes:
  "BOUNDED BY 55S123E 50S123E ..."                                      the polygon
  "IN A BELT 120 NAUTICAL MILES WIDE CENTRED ON A LINE 43S 176W ..."    the line widened 60 nm each side
  "WITHIN 240 NAUTICAL MILES OF LOW [IN NORTHWEST SEMICIRCLE | IN NORTHERN QUADRANT | IN SECTOR FROM W THROUGH N TO SE]"
  "WITHIN 180 NAUTICAL MILES EAST OF FRONT"                              the front line widened to the east only
  "OUTSIDE AREA 1 AND ..."                                               less the earlier areas
  "OVER WATERS EAST OF WESTERN BOUNDARY"                                 cut at METAREA 14's western edge
Distances are worked out on the sphere (an azimuthal equidistant plane centred on each feature), so circles are true
circles at sea. Each warning area is drawn at the time given ("AT 210600UTC"); its movement is given in words.

    highseas_warnings.py [--fake FILE]     prints what it reads (FILE: bulletins one after another, for testing)
The Nornir Sea warnings job (bom_warnings.py) calls read() and adds these to warnings/marine.json.
"""
import math, re, sys, urllib.request, datetime as dt
from shapely.geometry import Polygon, LineString, Point, mapping
from shapely.ops import unary_union, polylabel

UA = {"User-Agent": "Mozilla/5.0 (Nornir Sea marine warnings; hello@jurimegarrity.com)"}
SITE = "https://wwmiws.wmo.int/index.php/metareas/display/"
R_NM = 3440.065                                     # earth radius, nautical miles
LV = [(64, "hurricane", 4), (48, "storm", 3), (34, "gale", 2)]
D16 = ["NORTH", "NORTHNORTHEAST", "NORTHEAST", "EASTNORTHEAST", "EAST", "EASTSOUTHEAST", "SOUTHEAST", "SOUTHSOUTHEAST",
       "SOUTH", "SOUTHSOUTHWEST", "SOUTHWEST", "WESTSOUTHWEST", "WEST", "WESTNORTHWEST", "NORTHWEST", "NORTHNORTHWEST"]
BRG = {d: i * 22.5 for i, d in enumerate(D16)}
BRG.update({"NORTHERN": 0, "NORTHEASTERN": 45, "EASTERN": 90, "SOUTHEASTERN": 135, "SOUTHERN": 180, "SOUTHWESTERN": 225,
            "WESTERN": 270, "NORTHWESTERN": 315})
SHORT = {d: "".join(w[0] for w in re.findall(r"NORTH|SOUTH|EAST|WEST", d)) for d in D16}
# METAREA 14's western edge (25S 170E, 29S 170E, 40S 163E, 45S 160E, 55S 160E, then south): the part of the ocean east of it
M14 = Polygon([(170, -5), (170, -29), (163, -40), (160, -45), (160, -80), (300, -80), (300, -5)])


# ---------------------------------------------------------------- the sphere
class Plane:
    """Azimuthal equidistant plane (nautical miles) centred on lon0, lat0."""
    def __init__(s, lon0, lat0):
        s.l0, s.p0 = math.radians(lon0), math.radians(lat0)

    def fwd(s, lon, lat):
        l, p = math.radians(lon), math.radians(lat)
        c = math.acos(max(-1, min(1, math.sin(s.p0) * math.sin(p) + math.cos(s.p0) * math.cos(p) * math.cos(l - s.l0))))
        k = c / math.sin(c) if c > 1e-9 else 1
        return (R_NM * k * math.cos(p) * math.sin(l - s.l0),
                R_NM * k * (math.cos(s.p0) * math.sin(p) - math.sin(s.p0) * math.cos(p) * math.cos(l - s.l0)))

    def inv(s, x, y):
        r = math.hypot(x, y); c = r / R_NM
        if r < 1e-9:
            return math.degrees(s.l0), math.degrees(s.p0)
        p = math.asin(math.cos(c) * math.sin(s.p0) + y * math.sin(c) * math.cos(s.p0) / r)
        l = s.l0 + math.atan2(x * math.sin(c), r * math.cos(s.p0) * math.cos(c) - y * math.sin(s.p0) * math.sin(c))
        return math.degrees(l), math.degrees(p)

    def back(s, g):                                  # a plane shape back to lon/lat (longitudes kept continuous)
        def ring(cs):
            out = []
            for x, y in cs:
                lo, la = s.inv(x, y); lo0 = math.degrees(s.l0)
                lo += 360 * round((lo0 - lo) / 360); out.append((lo, la))
            return out
        polys = getattr(g, "geoms", [g]); res = []
        for p in polys:
            if p.is_empty or p.geom_type != "Polygon":
                continue
            seg = p.segmentize(30)                       # points every 30 nm so edges follow the sphere
            res.append(Polygon(ring(seg.exterior.coords), [ring(i.coords) for i in seg.interiors]))
        return unary_union(res) if res else Polygon()


def ll(t):
    """'43S 176W' / '43S176W' / '50S080E' / '61.5S 175E' -> (lon, lat), longitudes 0..360."""
    m = re.match(r"(\d+(?:\.\d+)?)([NS])\s?(\d+(?:\.\d+)?)([EW])", t)
    la = float(m.group(1)) * (-1 if m.group(2) == "S" else 1); lo = float(m.group(3))
    if m.group(4) == "W":
        lo = 360 - lo
    return lo % 360, la


PT = r"\d+(?:\.\d+)?[NS]\s?\d+(?:\.\d+)?[EW]"


def pts(t):
    return [ll(x) for x in re.findall(PT, t)]


def sector(plane, r, a0, a1):                        # a disc sector of radius r nm, bearings a0 clockwise to a1, in the plane
    if (a1 - a0) % 360 == 0:
        return Point(0, 0).buffer(r, 72)
    span = (a1 - a0) % 360; n = max(4, int(span / 4)); cs = [(0, 0)]
    for i in range(n + 1):
        b = math.radians(a0 + span * i / n); cs.append((r * math.sin(b), r * math.cos(b)))
    return Polygon(cs)


def dirspan(text):
    """'IN NORTHWEST SEMICIRCLE' / 'IN NORTHERN QUADRANT' / 'IN SECTOR FROM WEST THROUGH NORTH TO SOUTHEAST' -> (a0, a1)."""
    m = re.search(r"IN SECTOR FROM (\w+) THROUGH (\w+) TO (\w+)", text)
    if m:
        a, b, c = (BRG[x] for x in m.groups())
        return (a, c) if (b - a) % 360 < (c - a) % 360 else (c, a)
    m = re.search(r"IN (\w+) (SEMICIRCLE|QUADRANT)", text)
    if m:
        c = BRG[m.group(1)]; h = 90 if m.group(2) == "SEMICIRCLE" else 45
        return (c - h) % 360, (c + h) % 360
    return 0, 360


def one_side(plane, line, d, brg):                   # the line swept d nm towards a bearing (a front's "east" side)
    dx, dy = d * math.sin(math.radians(brg)), d * math.cos(math.radians(brg))
    cs = [plane.fwd(*p) for p in line]
    quads = [Polygon([a, b, (b[0] + dx, b[1] + dy), (a[0] + dx, a[1] + dy)]).buffer(0) for a, b in zip(cs, cs[1:])]
    return unary_union(quads + [Point(*cs[0]).buffer(1), Point(*cs[-1]).buffer(1)]).buffer(2).buffer(-2)


def polys(g):                                        # only the polygon parts of a shape (cuts can leave lines or points)
    if g is None or g.is_empty:
        return Polygon()
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    return unary_union([polys(x) for x in getattr(g, "geoms", [])] or [Polygon()])


def plain(t):                                         # 'WESTERLY 35KT DEVELOPING NEXT 6 HOURS. GALE AREA ...' -> 'Westerly 35 kt developing ...'
    t = re.sub(r"\s+", " ", t).strip(" .").lower()
    t = re.sub(r"(\d)\s?kt\b", r"\1 kt", t); t = re.sub(r"(\d)\s?nm\b", r"\1 nm", t)
    t = re.sub(r"\b(\d+(?:\.\d+)?)([ns])\s?(\d+(?:\.\d+)?)([ew])\b", lambda m: (m.group(1) + m.group(2) + " " + m.group(3) + m.group(4)).upper(), t)
    t = re.sub(r"\b(\d{6}) ?utc\b", lambda m: m.group(1) + " UTC", t)
    t = re.sub(r"(^|[.!?] )([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t + "." if t else t


def mid(points):
    lo = sum(p[0] for p in points) / len(points); la = sum(p[1] for p in points) / len(points); return lo, la


# ---------------------------------------------------------------- MetService (METAREA 14)
def feats(t):
    """The weather features named in a warning: LOW / FIRST LOW ... NEAR 42S 171E, FRONT 50S 178W 56S 176W ..."""
    f = {}
    for m in re.finditer(r"((?:FIRST |SECOND |THIRD )?(?:LOW|HIGH))\b[^.:]*?NEAR (" + PT + r")([^.]*)", t):
        f[m.group(1)] = dict(kind="point", pts=[ll(m.group(2))], move=m.group(3))
    for m in re.finditer(r"((?:FIRST |SECOND |THIRD )?(?:COLD |WARM |OCCLUDED )?(?:FRONT|TROUGH))((?:\s+" + PT + r")+)([^.]*)", t):
        name = re.sub(r"COLD |WARM |OCCLUDED ", "", m.group(1))
        f[name] = dict(kind="line", pts=pts(m.group(2)), move=m.group(3))
    return f


def motion(t):
    """'MOVING SOUTHEAST 25KT' -> ('SE', 25); 'SLOW MOVING' / 'QUASI-STATIONARY' -> ('slow', 0)."""
    m = re.search(r"MOVING (" + "|".join(sorted(BRG, key=len, reverse=True)) + r") (\d+)\s?KT", t)
    if m:
        return SHORT.get(m.group(1), m.group(1)[:1]), int(m.group(2)), BRG[m.group(1)]
    if re.search(r"SLOW MOVING|QUASI.STATIONARY|STATIONARY", t):
        return "slow", 0, None
    return None


def nz_area(seg, fs, done):
    """One numbered part of a warning -> (plane shape back in lon/lat, or None)."""
    geo = seg.split(":")[0]; g = None
    m = re.search(r"IN A BELT (\d+) NAUTICAL MILES WIDE CENTRED ON A LINE((?:\s+" + PT + r")+)", geo)
    if m:
        line = pts(m.group(2)); pl = Plane(*mid(line))
        g = pl.back(LineString([pl.fwd(*p) for p in line]).buffer(int(m.group(1)) / 2, 24))
    if g is None:
        m = re.search(r"(?:BETWEEN (\d+) AND )?WITHIN (\d+) NAUTICAL MILES OF ((?:FIRST |SECOND |THIRD )?(?:LOW|HIGH|FRONT|TROUGH)|" + PT + ")", geo) \
            or re.search(r"BETWEEN (\d+) AND (\d+) NAUTICAL MILES OF ((?:FIRST |SECOND |THIRD )?(?:LOW|HIGH|FRONT|TROUGH)|" + PT + ")", geo)
        if m:
            r0 = int(m.group(1) or 0); r = int(m.group(2)); who = m.group(3)
            f = fs.get(who) or (dict(kind="point", pts=[ll(who)]) if re.match(PT, who) else None)
            if not f:
                return None
            pl = Plane(*mid(f["pts"]))
            if f["kind"] == "point":
                a0, a1 = dirspan(geo); s = sector(pl, r, a0, a1)
                if r0:
                    s = s.difference(Point(0, 0).buffer(r0, 72))
            else:
                s = LineString([pl.fwd(*p) for p in f["pts"]]).buffer(r, 24)
            g = pl.back(s)
    if g is None:
        m = re.search(r"WITHIN (\d+) NAUTICAL MILES (\w+) OF ((?:FIRST |SECOND |THIRD )?(?:FRONT|TROUGH)|A LINE((?:\s+" + PT + r")+))", geo)
        if m and m.group(2) in BRG:
            line = pts(m.group(4)) if m.group(4) else (fs.get(m.group(3)) or {}).get("pts")
            if not line:
                return None
            pl = Plane(*mid(line)); g = pl.back(one_side(pl, line, int(m.group(1)), BRG[m.group(2)]))
    if g is None:
        m = re.search(r"BOUNDED BY((?:\s+" + PT + r")+)", geo)
        if m:
            p = pts(m.group(1)); g = Polygon(p).buffer(0)
    if g is None or g.is_empty:
        return None
    m = re.search(r"OUTSIDE AREAS? ([\d ,AND]+?) AND", geo)
    if m:
        for k in re.findall(r"\d+", m.group(1)):
            if done.get(int(k)) is not None:
                g = g.difference(done[int(k)])
    return g


def nz_parse(b, now):
    t = re.sub(r"\s+", " ", b.replace("=", " ")).strip()
    hd = re.match(r"WWNZ40 NZKL (\d{6})", t)
    w = re.search(r"\b(GALE|STORM|HURRICANE) WARNING (\d+)", t)
    if not hd or not w:
        return None
    at = re.search(r"\bAT (\d{6})UTC", t); t0 = when(at.group(1) if at else hd.group(1), now)
    sent = when(hd.group(1), now)
    rep = [int(x) for g in re.findall(r"CANCELS AND REPLACES WARNINGS? ([\d ,AND]+)", t) for x in re.findall(r"\d+", g)]
    ocean = re.search(r"THIS AFFECTS OCEAN AREAS?: (.*?) AT \d{6}UTC", t)
    body = t[at.end():] if at else t
    body = re.split(r"THIS WARNING CANCELS", body)[0]
    fs = feats(body)
    parts = re.split(r"(?:^|\s)(\d)\. ", body)
    if len(parts) > 1:
        segs = [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]
    else:
        m = re.search(r"(IN A BELT|WITHIN|BETWEEN|IN AREA|BOUNDED BY)", body)
        segs = [(1, body[m.start():])] if m else []
    clip = "WESTERN BOUNDARY" in body
    whole = motion(re.split(r"(?:IN A BELT|WITHIN|BETWEEN|BOUNDED BY)", body)[0])          # the low's or front's own motion
    out, done, bad = [], {}, []
    for k, seg in segs:
        g = nz_area(seg, fs, done)
        if g is None:
            bad.append(k); continue
        if clip:
            g = g.intersection(M14)
        g = polys(g)
        if g.is_empty:
            bad.append(k); continue
        done[k] = g
        wind = seg.split(":", 1)[1] if ":" in seg else seg
        kts = [int(x) for x in re.findall(r"(\d+)\s?KT\b", re.split(r"(?:GALE|STORM|HURRICANE|STORM AND GALE|GALE AND STORM) AREAS?", wind)[0])]
        lvl = next(((n, r) for k0, n, r in LV if kts and max(kts) >= k0), ("gale", 2))
        mv = motion(re.search(r"(?:GALE|STORM|HURRICANE)[A-Z ]* AREAS? (.*)", wind).group(1)) if re.search(r"(?:GALE|STORM|HURRICANE)[A-Z ]* AREAS? ", wind) else None
        if re.search(r"AREAS? (?:THEN )?MOVING WITH (LOW|FRONT|TROUGH)", wind) or (mv is None and whole):
            mv = whole
        text = re.sub(r"\s+", " ", wind).strip(" .")
        out.append(dict(k=k, g=g, level=lvl[0], rank=lvl[1], text=text, mv=mv))
    if bad:
        print(f"  MetService warning {w.group(2)}: couldn't read area {bad}: {t[:300]}")
    return dict(src="MetService", no=int(w.group(2)), kind=w.group(1), parts=out, t0=t0, sent=sent, t1=t0 + dt.timedelta(hours=7),
                ocean=(ocean.group(1).title().replace(" And ", " and ") if ocean else ""), replaces=rep, bad=bad, raw=t)


def when(ddhhmm, now):                               # 'ddhhmm' (UTC) -> datetime in the month that puts it nearest now
    d, h, mi = int(ddhhmm[:2]), int(ddhhmm[2:4]), int(ddhhmm[4:6]); best = None
    for mo in (-1, 0, 1):
        y, m = now.year, now.month + mo
        if m < 1: y, m = y - 1, 12
        if m > 12: y, m = y + 1, 1
        try:
            c = dt.datetime(y, m, d, h, mi, tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if best is None or abs((c - now).total_seconds()) < abs((best - now).total_seconds()):
            best = c
    return best


# ---------------------------------------------------------------- Bureau (METAREA 10)
MON = {m: i + 1 for i, m in enumerate(["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER",
                                       "OCTOBER", "NOVEMBER", "DECEMBER"])}


def au_time(hhmm, d, mon, y):
    return dt.datetime(int(y), MON[mon], int(d), int(hhmm[:2]), int(hhmm[2:]), tzinfo=dt.timezone.utc)


def au_parse(b, now):
    t = re.sub(r"\s+", " ", b.replace("=", " ")).strip().upper()
    idy = re.search(r"\b(IDY2\d{4})\b", t)
    w = re.search(r"\b(FINAL )?(GALE WIND|GALE|STORM FORCE WIND|STORM FORCE|STORM|HURRICANE FORCE WIND|HURRICANE FORCE|HURRICANE) WARNING (\d+) FOR (.*?) (?:AREAS?|SITUATION)\b", t)
    if not w or "BOUNDED BY" not in t:
        return None
    iss = re.search(r"ISSUED BY THE AUSTRALIAN GOVERNMENT BUREAU OF METEOROLOGY AT (\d{4}) ?UTC (\d+) (\w+) (\d{4})", t)
    nxt = re.search(r"NEXT ALERT WILL BE ISSUED BY (\d{4}) ?UTC (\d+) (\w+) (\d{4})", t)
    t0 = au_time(*iss.groups()) if iss else now
    t1 = au_time(*nxt.groups()) + dt.timedelta(hours=1) if nxt else t0 + dt.timedelta(hours=7)
    m = re.search(r"BOUNDED BY((?:\s+" + PT + r")+)", t); p = pts(m.group(1))
    if len(p) < 3:
        return None
    g = Polygon(p).buffer(0)
    if g.is_empty:
        return None
    k = w.group(2)
    lvl = ("hurricane", 4) if "HURRICANE" in k else ("storm", 3) if "STORM" in k else ("gale", 2)
    fc = re.search(r"AREA AFFECTED .*? FORECAST (.*?) PLEASE BE AWARE", t); sit = re.search(r"SITUATION AT \d{6} ?UTC (.*?) AREA AFFECTED", t)
    text = (fc.group(1) if fc else "").strip()
    return dict(src="Bureau", no=int(w.group(3)), kind=w.group(2), final=bool(w.group(1)), parts=[dict(k=1, g=g, level=lvl[0], rank=lvl[1],
                text=text, mv=None)], t0=t0, sent=t0, t1=t1, ocean=w.group(4).title() + (" area" if "AREAS" not in t[w.end() - 6:w.end()] else " areas"),
                replaces=[], bad=[], idy=idy.group(1) if idy else None, sit=(sit.group(1).strip() if sit else ""), raw=t)


# ---------------------------------------------------------------- reading the bulletins
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8", "replace")


def bulletins():
    """{metarea: [bulletin text, ...]} for METAREA 10 and 14, from WWMIWS. A failed area comes back as None."""
    out = {}
    for m, pat in ((10, r"WOAU\d\d_AMMC"), (14, r"WWNZ40_NZKL")):
        try:
            h = get(SITE + str(m))
            links = sorted(set(re.findall(r'href="(https://wwmiws\.wmo\.int/index\.php/metareas/display/bulletin_download/' + pat + r'/\d+)"', h)))
            out[m] = [get(u) for u in links]
            print(f"METAREA {m}: {len(links)} warning bulletin(s)")
        except Exception as e:
            print(f"METAREA {m}: {e}"); out[m] = None
    return out


def build(raw, now):
    """Bulletins -> Nornir Sea warnings (the same fields as the Bureau's coastal ones, plus their own zone shapes)."""
    ws = []
    for m, bs in raw.items():
        for b in bs or []:
            for part in re.split(r"(?=WWNZ40 NZKL \d{6})", b) if m == 14 else [b]:
                if not part.strip() or re.search(r"CANCEL WARNING", part[:60]):
                    continue
                x = (nz_parse if m == 14 else au_parse)(part, now)
                if x:
                    ws.append(x)
    cancel = {int(n) for bs in (raw.get(14) or []) for n in re.findall(r"WWNZ40 NZKL \d{6}\s+CANCEL WARNING (\d+)", re.sub(r"\s+", " ", bs))}
    best = {}
    for x in ws:                                     # each warning once (the Bureau sends the same one under several headers)
        k = (x["src"], x["no"])
        if k not in best or x["sent"] > best[k]["sent"]:
            best[k] = x
    gone = cancel | {r for x in best.values() if x["src"] == "MetService" for r in x["replaces"]}
    out = []
    for (src, no), x in sorted(best.items()):
        if src == "MetService" and no in gone or x["t1"] <= now or not x["parts"]:
            continue
        nm = "MetService" if src == "MetService" else "Bureau of Meteorology"
        bylv = {}
        for p in x["parts"]:
            bylv.setdefault((p["level"], p["rank"]), []).append(p)
        for (lv, rk), ps in sorted(bylv.items(), key=lambda kv: -kv[0][1]):
            zid = f"HS_{'NZ' if src == 'MetService' else 'AU'}{no}_{lv}"; feats = []
            for i, p in enumerate(ps):
                g = polys(p["g"].simplify(0.01, preserve_topology=True))
                if g.is_empty:
                    continue
                big = max(getattr(g, "geoms", [g]), key=lambda q: q.area); lab = polylabel(big, tolerance=0.02)
                lo_shift = -360 if g.bounds[0] >= 180 else 0              # whole shape west of 180: -180..180 longitudes
                geo = mapping(g)
                def sh(o):
                    return [sh(v) for v in o] if isinstance(o, (list, tuple)) and o and isinstance(o[0], (list, tuple)) else [round(o[0] + lo_shift, 3), round(o[1], 3)]
                geo = {"type": geo["type"], "coordinates": sh(geo["coordinates"])}
                mv = p["mv"]
                feats.append({"type": "Feature", "geometry": geo, "properties": {"aac": f"{zid}_{i}", "name": x["ocean"],
                    "lab": [round(lab.x + lo_shift, 3), round(lab.y, 3)], **({"mv": [mv[0], mv[1]]} if mv else {})}})
            if not feats:
                continue
            words = " ".join(dict.fromkeys(plain(p["text"]) for p in ps))
            head = f"{'Final ' if x.get('final') else ''}{x['kind'].title().replace('Wind', 'wind')} warning {x['no']} ({nm} high seas): {words}"
            mvs = [p["mv"] for p in ps if p["mv"]]
            out.append(dict(state="NZ" if src == "MetService" else "HS", level=lv, rank=rk, headline=head[:600],
                areas=f"High seas: {x['ocean']}", aac=[f["properties"]["aac"] for f in feats],
                effective=x["t0"].isoformat(), expires=x["t1"].isoformat(), sent=x["sent"].isoformat(),
                web="https://wwmiws.wmo.int/index.php/metareas/display/14" if src == "MetService" else "https://www.bom.gov.au/marine/high-seas.shtml",
                src=nm, product="WWMIWS14" if src == "MetService" else "WWMIWS10",
                move=(f"moving {mvs[0][0]} {mvs[0][1]} kn" if mvs and mvs[0][0] != "slow" else "slow moving" if mvs else ""), zones=feats))
    return out


def main():
    now = dt.datetime.now(dt.timezone.utc)
    if "--fake" in sys.argv:
        t = open(sys.argv[sys.argv.index("--fake") + 1]).read()
        raw = {14: [b for b in re.split(r"(?=WWNZ40 NZKL)", t) if b.startswith("WWNZ")], 10: [b for b in re.split(r"(?=WOAU\d\d AMMC)", t) if b.startswith("WOAU")]}
        if "--now" in sys.argv:
            now = dt.datetime.fromisoformat(sys.argv[sys.argv.index("--now") + 1])
    else:
        raw = bulletins()
    for w in build(raw, now):
        z = w["zones"]; print(w["level"], w["state"], w["headline"][:110], "|", w["move"], "|", len(z), "shape(s)", z[0]["properties"]["lab"])


if __name__ == "__main__":
    main()
