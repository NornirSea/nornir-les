#!/usr/bin/env python3
"""Bureau of Meteorology marine wind warnings for Nornir Sea (21 Dec 2026).

    bom_warnings.py OUT_DIR [--zones] [--fake FILE.cap.xml]

Reads the Bureau's free CAP marine wind warning summary for each state listed below (anonymous FTP, the same products as its
public warnings pages) and writes OUT_DIR/marine.json: the warnings in force or coming (strong wind, gale, storm force,
hurricane force), with the Bureau's marine zone codes they cover. --zones also writes OUT_DIR/zones.json, the zone shapes
(Bureau marine zones, IDM00003, simplified) for those states. The app draws each warning as a hatched zone.

Licence: the Bureau's free products are for non-commercial use with attribution, and each warning must link to the Bureau.
Fine for the free beta; before paid plans start this needs the Bureau's Registered User (commercial) licence.
"""
import io, json, os, re, sys, zipfile, ftplib, datetime as dt
import xml.etree.ElementTree as ET

STATES = {"TAS": {"product": "IDT20100", "web": "https://www.bom.gov.au/tas/warnings/"}}    # more states: add their summary here
LEVELS = [("hurricane force", "hurricane", 4), ("storm force", "storm", 3), ("gale", "gale", 2), ("strong wind", "strong", 1)]
NS = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}


def ftp_get(path):
    f = ftplib.FTP("ftp.bom.gov.au", timeout=60); f.login(); buf = io.BytesIO(); f.retrbinary("RETR " + path, buf.write); f.quit()
    return buf.getvalue()


def parse(cap, state, web):
    root = ET.fromstring(cap); out = []
    sent = root.findtext("c:sent", namespaces=NS)
    for info in root.findall("c:info", NS):
        head = (info.findtext("c:headline", default="", namespaces=NS) or "").strip()
        lv = next(((k, r) for w, k, r in LEVELS if w in head.lower()), None)
        if not lv:
            continue
        codes = [g.findtext("c:value", namespaces=NS) for a in info.findall("c:area", NS) for g in a.findall("c:geocode", NS)]
        codes = [c for c in codes if c and c.startswith(state + "_MW")]
        if not codes:
            continue
        areas = "; ".join((a.findtext("c:areaDesc", default="", namespaces=NS) or "").strip() for a in info.findall("c:area", NS))
        out.append(dict(state=state, level=lv[0], rank=lv[1], headline=head, areas=areas, aac=codes,
                        effective=info.findtext("c:effective", namespaces=NS), expires=info.findtext("c:expires", namespaces=NS),
                        web=(info.findtext("c:web", namespaces=NS) or web).strip().replace("http://", "https://"), sent=sent))
    return out, sent


def zones(out_dir):
    import shapefile
    from shapely.geometry import shape, mapping
    from shapely.ops import polylabel
    z = zipfile.ZipFile(io.BytesIO(ftp_get("/anon/home/adfd/spatial/IDM00003.zip")))
    stem = [n[:-4] for n in z.namelist() if n.endswith(".shp")][0]
    r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), shx=io.BytesIO(z.read(stem + ".shx")), dbf=io.BytesIO(z.read(stem + ".dbf")))
    feats = []
    for sr in r.shapeRecords():
        d = sr.record.as_dict()
        if d.get("STATE_CODE") not in STATES or not str(d.get("AAC", "")).startswith(d["STATE_CODE"] + "_MW"):
            continue
        g = shape(sr.shape.__geo_interface__).simplify(0.002, preserve_topology=True)
        m = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 4))
        big = max(getattr(g, "geoms", [g]), key=lambda p: p.area)                 # label spot: deepest point of the largest part
        lab = polylabel(big, tolerance=0.005)
        feats.append({"type": "Feature", "properties": {"aac": d["AAC"], "name": d["DIST_NAME"], "type": d["TYPE"],
                                                        "lab": [round(lab.x, 4), round(lab.y, 4)]}, "geometry": m})
    json.dump({"type": "FeatureCollection", "source": "Bureau of Meteorology marine zones (IDM00003), simplified", "features": feats},
              open(os.path.join(out_dir, "zones.json"), "w"), separators=(",", ":"))
    print(f"zones: {len(feats)} ({os.path.getsize(os.path.join(out_dir, 'zones.json')) / 1e3:.0f} kB)")


def main():
    out_dir = sys.argv[1]; os.makedirs(out_dir, exist_ok=True)
    if "--zones" in sys.argv:
        zones(out_dir)
    fake = sys.argv[sys.argv.index("--fake") + 1] if "--fake" in sys.argv else None
    allw, issued = [], {}
    for st, c in STATES.items():
        try:
            cap = open(fake, "rb").read() if fake else ftp_get(f"/anon/gen/fwo/{c['product']}.cap.xml")
        except Exception as e:
            print(f"{st}: {e}"); continue
        w, sent = parse(cap, st, c["web"]); allw += w; issued[st] = sent
        print(f"{st}: {len(w)} warning(s), sent {sent}")
    now = dt.datetime.now(dt.timezone.utc)
    allw = [w for w in allw if not w["expires"] or dt.datetime.fromisoformat(w["expires"]) > now]
    body = {"issued": issued, "warnings": allw, "source": "Bureau of Meteorology", "licence": "non-commercial, with attribution"}
    p = os.path.join(out_dir, "marine.json")
    old = json.load(open(p)) if os.path.exists(p) else None
    if old and {k: v for k, v in old.items() if k != "fetched"} == body:
        print("unchanged"); return
    body["fetched"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(body, open(p, "w"), indent=1); print("written", p)


if __name__ == "__main__":
    main()
