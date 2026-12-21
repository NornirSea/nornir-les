#!/usr/bin/env python3
"""Bureau of Meteorology marine wind warnings for Nornir Sea, all of Australia (21 Dec 2026).

    bom_warnings.py OUT_DIR [--zones] [--fake FILE.cap.xml ...]

Reads every CAP warning file the Bureau publishes (anonymous FTP /anon/gen/fwo, about 15 files: the same products as its
public warnings pages) and keeps the marine wind warnings: strong wind, gale, storm force and hurricane force, for the
Bureau's marine zones (codes like TAS_MW014). Each state's Marine Wind Warning Summary (IDN20400 NSW, IDV20600 Vic,
IDT20100 Tas, IDS20201 SA, IDW20100 WA, and Qld / NT when they issue one) is found that way, so no product list to keep.
Writes OUT_DIR/marine.json: all of Australia's warnings in force or coming (a few kB; the app downloads all of it).

--zones also writes the zone shapes (Bureau marine zones, IDM00003, simplified), one file per state, which the app downloads
only when its map is near that state:
    OUT_DIR/zones/<STATE>.json   the state's zones, each with a label spot
    OUT_DIR/zones/index.json     each state's box (west, south, east, north) and file size
    OUT_DIR/zones.json           Tasmania's zones (read by Nornir Sea 1.104.0-1.104.1)

(21 Dec 2026) Also the high seas (ocean) gale, storm and hurricane force wind warnings for METAREA 10 (Bureau) and METAREA 14
(MetService, New Zealand), read by highseas_warnings.py from the WMO's WWMIWS site; each carries its own shapes ("zones").
If WWMIWS can't be read, the high seas warnings stay as they were until they run out.

Licence: the Bureau's free products are for non-commercial use with attribution, and each warning must link to the Bureau.
Fine for the free beta; before paid plans start this needs the Bureau's Registered User (commercial) licence.
"""
import io, json, os, re, sys, zipfile, ftplib, datetime as dt
import xml.etree.ElementTree as ET

LEVELS = [("hurricane force", "hurricane", 4), ("storm force", "storm", 3), ("gale", "gale", 2), ("strong wind", "strong", 1)]
NS = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}
MW = re.compile(r"^([A-Z]{2,3})_MW\d+$")


def ftp():
    f = ftplib.FTP("ftp.bom.gov.au", timeout=60); f.login(); return f


def get(f, path):
    buf = io.BytesIO(); f.retrbinary("RETR " + path, buf.write); return buf.getvalue()


def parse(cap, name):
    root = ET.fromstring(cap); out = []
    sent = root.findtext("c:sent", namespaces=NS)
    for info in root.findall("c:info", NS):
        head = (info.findtext("c:headline", default="", namespaces=NS) or "").strip()
        lv = next(((k, r) for w, k, r in LEVELS if w in head.lower()), None)
        if not lv:
            continue
        codes = [g.findtext("c:value", namespaces=NS) for a in info.findall("c:area", NS) for g in a.findall("c:geocode", NS)]
        codes = [c for c in codes if c and MW.match(c)]
        if not codes:
            continue
        areas = "; ".join((a.findtext("c:areaDesc", default="", namespaces=NS) or "").strip() for a in info.findall("c:area", NS))
        web = (info.findtext("c:web", namespaces=NS) or "https://www.bom.gov.au/australia/warnings").strip().replace("http://", "https://")
        out.append(dict(state=MW.match(codes[0]).group(1), level=lv[0], rank=lv[1], headline=head, areas=areas, aac=codes,
                        effective=info.findtext("c:effective", namespaces=NS), expires=info.findtext("c:expires", namespaces=NS),
                        web=web, sent=sent, product=name.split(".")[0]))
    return out, sent


def zones(f, out_dir):
    import shapefile
    from shapely.geometry import shape, mapping
    from shapely.ops import polylabel
    z = zipfile.ZipFile(io.BytesIO(get(f, "/anon/home/adfd/spatial/IDM00003.zip")))
    stem = [n[:-4] for n in z.namelist() if n.endswith(".shp")][0]
    r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), shx=io.BytesIO(z.read(stem + ".shx")), dbf=io.BytesIO(z.read(stem + ".dbf")))
    by = {}
    for sr in r.shapeRecords():
        d = sr.record.as_dict(); m = MW.match(str(d.get("AAC", "")))
        if not m:
            continue
        g = shape(sr.shape.__geo_interface__).simplify(0.002, preserve_topology=True)
        if g.is_empty:
            continue
        geo = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 4))
        big = max(getattr(g, "geoms", [g]), key=lambda p: p.area)                 # label spot: deepest point of the largest part
        lab = polylabel(big, tolerance=0.005)
        by.setdefault(m.group(1), []).append({"type": "Feature", "geometry": geo, "bounds": [round(v, 3) for v in g.bounds],
            "properties": {"aac": d["AAC"], "name": d["DIST_NAME"], "type": d["TYPE"], "lab": [round(lab.x, 4), round(lab.y, 4)]}})
    os.makedirs(os.path.join(out_dir, "zones"), exist_ok=True); idx = {}
    for st, feats in sorted(by.items()):
        b = [min(x["bounds"][0] for x in feats), min(x["bounds"][1] for x in feats), max(x["bounds"][2] for x in feats), max(x["bounds"][3] for x in feats)]
        for x in feats:
            x.pop("bounds")
        fc = {"type": "FeatureCollection", "source": "Bureau of Meteorology marine zones (IDM00003), simplified", "features": feats}
        p = os.path.join(out_dir, "zones", st + ".json"); json.dump(fc, open(p, "w"), separators=(",", ":"))
        idx[st] = {"bbox": b, "kB": round(os.path.getsize(p) / 1e3), "zones": len(feats)}
        if st == "TAS":
            json.dump(fc, open(os.path.join(out_dir, "zones.json"), "w"), separators=(",", ":"))
        print(f"zones {st}: {len(feats)} ({idx[st]['kB']} kB) box {b}")
    json.dump(idx, open(os.path.join(out_dir, "zones", "index.json"), "w"), indent=1)


def main():
    out_dir = sys.argv[1]; os.makedirs(out_dir, exist_ok=True)
    fakes = [a for a in sys.argv[2:] if a.endswith(".xml")]
    f = None if fakes and "--zones" not in sys.argv else ftp()
    if "--zones" in sys.argv:
        zones(f, out_dir)
    failed = []
    if fakes:
        caps = [(os.path.basename(p), open(p, "rb").read()) for p in fakes]
    else:
        f.cwd("/anon/gen/fwo"); names = sorted(n for n in f.nlst() if n.endswith(".cap.xml"))
        caps, failed = [], []
        for n in names:
            try:
                caps.append((n, get(f, n)))
            except Exception as e:
                print(f"{n}: {e}"); failed.append(n.split(".")[0])
    if f:
        try: f.quit()
        except Exception: pass
    allw, issued, seen = [], {}, set()
    for n, cap in caps:
        try:
            w, sent = parse(cap, n)
        except ET.ParseError as e:
            print(f"{n}: {e}"); failed.append(n.split(".")[0]); continue
        if not w:
            continue
        issued[n.split(".")[0]] = sent
        for x in w:
            k = (x["headline"], tuple(x["aac"]), x["effective"])
            if k not in seen:
                seen.add(k); allw.append(x)
        print(f"{n}: {len(w)} marine wind warning(s), sent {sent}")
    p = os.path.join(out_dir, "marine.json")
    old = json.load(open(p)) if os.path.exists(p) else None
    for x in (old or {}).get("warnings", []):        # a file that couldn't be read this time: its warnings stay as they were
        if x.get("product") in failed:
            allw.append(x); print(f"kept {x['product']}: {x['headline'][:60]}")
    now = dt.datetime.now(dt.timezone.utc)
    if "--no-highseas" not in sys.argv:            # (21 Dec 2026) high seas warnings, Australia and New Zealand
        try:
            import highseas_warnings as HS
            raw = HS.bulletins() if not fakes else {10: [], 14: []}
            hs = HS.build({k: v for k, v in raw.items() if v is not None}, now)
            down = {f"WWMIWS{k}" for k, v in raw.items() if v is None}
            hs += [x for x in (old or {}).get("warnings", []) if x.get("product") in down]
            allw += hs; print(f"high seas: {len(hs)} warning(s)" + (f", kept {sorted(down)}" if down else ""))
        except Exception as e:
            print("high seas: failed:", repr(e)); allw += [x for x in (old or {}).get("warnings", []) if str(x.get("product", "")).startswith("WWMIWS")]
    allw = [w for w in allw if not w["expires"] or dt.datetime.fromisoformat(w["expires"]) > now]
    allw.sort(key=lambda w: (w["state"], -w["rank"], w["effective"] or ""))
    body = {"issued": issued, "warnings": allw, "source": "Bureau of Meteorology; high seas: Bureau of Meteorology and MetService via WMO WWMIWS",
            "licence": "Bureau: non-commercial, with attribution"}
    if not caps:
        print("no warning files read: marine.json left as it was"); return
    if old and {k: v for k, v in old.items() if k != "fetched"} == body:
        print("unchanged"); return
    body["fetched"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(body, open(p, "w"), indent=1); print("written", p, len(allw), "warnings")


if __name__ == "__main__":
    main()
