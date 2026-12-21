#!/usr/bin/env python3
"""One-off probe: which Mapbox style layers draw the green marine-park labels (e.g. 'Huon Multiple Use Zone')."""
import os, json, math, urllib.request, gzip
T = os.environ["MAPBOX_TOKEN"]; IDS = {"light": "cmxbj2xl100og01sv3v9g1vue", "dark": "cmxbj4em400ag01r6hcr72qt3"}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"Referer": "https://getnornir.com/"}), timeout=60).read()
st = json.loads(get(f"https://api.mapbox.com/styles/v1/nornir/{IDS['light']}?access_token={T}"))
print("sources:", {k: v.get("url") for k, v in st["sources"].items()})
for l in st["layers"]:
    if l["type"] == "symbol":
        print("SYM", l["id"], "|", l.get("source-layer"), "|", json.dumps(l.get("filter"))[:300], "|", json.dumps(l.get("paint", {}).get("text-color"))[:160])
import mapbox_vector_tile as mvt
src = [v["url"] for v in st["sources"].values() if "streets" in (v.get("url") or "")][0].replace("mapbox://", "")
z = 9
def tile(lon, lat): n = 2 ** z; return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
seen = set()
for lon in (146.6, 147.2, 147.8, 148.4):
    for lat in (-43.2, -43.7, -44.2):
        x, y = tile(lon, lat)
        if (x, y) in seen: continue
        seen.add((x, y))
        raw = get(f"https://api.mapbox.com/v4/{src}/{z}/{x}/{y}.vector.pbf?access_token={T}")
        try: raw = gzip.decompress(raw)
        except OSError: pass
        d = mvt.decode(raw)
        for lyr, v in d.items():
            for f in v["features"]:
                p = f["properties"]; nm = str(p.get("name", ""))
                if any(w in nm for w in ("Zone", "Marine", "Sanctuary", "Reserve", "Park")):
                    print("FEAT", z, x, y, lyr, {k: p[k] for k in p if k in ("name", "class", "type", "maki", "filterrank", "sizerank")})
