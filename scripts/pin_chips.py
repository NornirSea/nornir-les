#!/usr/bin/env python3
"""Aerial-photo chips around each place pin, to check the pins by eye (21 Dec 2026).

    pin_chips.py places/pin_check/bars.json places/pin_check/ [span_m]

For each place: a square photo (TheLIST orthophoto, Tasmanian Government; Esri World Imagery if TheLIST fails) centred on
the pin, span_m across (default 2400 m), with a red cross on the pin and a labelled grid every 0.005 degrees, plus a wider
view (4 x the span) so the entrance is easy to recognise. Saves <id>.jpg (both views side by side) and an index.
"""
import io, json, math, os, sys, time
import requests
from PIL import Image, ImageDraw, ImageFont

SRC = [("TheLIST", "https://services.thelist.tas.gov.au/arcgis/rest/services/Basemaps/Orthophoto/MapServer/export"),
       ("Esri", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export")]
PX = 760


def fetch(lon0, lat0, lon1, lat1):
    for name, url in SRC:
        try:
            r = requests.get(url, params=dict(bbox=f"{lon0},{lat0},{lon1},{lat1}", bboxSR=4326, imageSR=4326,
                                              size=f"{PX},{PX}", format="jpg", f="image"), timeout=60)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                return name, Image.open(io.BytesIO(r.content)).convert("RGB")
            print(f"   {name}: HTTP {r.status_code} {r.headers.get('content-type')} {r.text[:120]!r}", flush=True)
        except Exception as e:
            print(f"   {name}: {e}", flush=True)
    return None, None


def view(lon, lat, span, grid):
    dlat = span / 111320 / 2; dlon = span / (111320 * math.cos(math.radians(lat))) / 2
    lon0, lat0, lon1, lat1 = lon - dlon, lat - dlat, lon + dlon, lat + dlat
    src, im = fetch(lon0, lat0, lon1, lat1)
    if im is None:
        im = Image.new("RGB", (PX, PX), (60, 60, 60)); src = "no image"
    d = ImageDraw.Draw(im); f = ImageFont.load_default()
    X = lambda x: (x - lon0) / (lon1 - lon0) * PX; Y = lambda y: (lat1 - y) / (lat1 - lat0) * PX
    g = grid
    x = math.ceil(lon0 / g) * g
    while x < lon1:
        d.line([(X(x), 0), (X(x), PX)], fill=(255, 255, 0), width=1); d.text((X(x) + 3, 3), f"{x:.3f}", fill=(255, 255, 0), font=f); x += g
    y = math.ceil(lat0 / g) * g
    while y < lat1:
        d.line([(0, Y(y)), (PX, Y(y))], fill=(255, 255, 0), width=1); d.text((3, Y(y) + 2), f"{y:.3f}", fill=(255, 255, 0), font=f); y += g
    cx, cy = X(lon), Y(lat)
    d.line([(cx - 16, cy), (cx + 16, cy)], fill=(255, 0, 0), width=3); d.line([(cx, cy - 16), (cx, cy + 16)], fill=(255, 0, 0), width=3)
    d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], outline=(255, 0, 0), width=2)
    d.rectangle([0, PX - 18, PX, PX], fill=(0, 0, 0)); d.text((4, PX - 15), f"{span} m across, grid {g} deg, {src}", fill=(255, 255, 255), font=f)
    return im


def main():
    places = json.load(open(sys.argv[1])); out = sys.argv[2]; span = int(sys.argv[3]) if len(sys.argv) > 3 else 2400
    os.makedirs(out, exist_ok=True)
    for p in places:
        lon, lat = p["ll"]
        a = view(lon, lat, span, 0.005); b = view(lon, lat, span * 4, 0.02)
        im = Image.new("RGB", (PX * 2 + 10, PX + 30), (0, 0, 0)); im.paste(a, (0, 30)); im.paste(b, (PX + 10, 30))
        ImageDraw.Draw(im).text((6, 8), f"{p['name']}   pin {lat:.4f}, {lon:.4f}", fill=(255, 255, 255), font=ImageFont.load_default())
        fn = os.path.join(out, p["id"].replace(":", "_") + ".jpg"); im.save(fn, quality=72)
        if os.environ.get("PRINT_B64"):              # public runs: the picture goes into the log, nothing is committed
            import base64, textwrap; b = base64.b64encode(open(fn, "rb").read()).decode()     # short lines: the log drops very long ones
            print(f"=====B64 {os.path.basename(fn)}\n" + "\n".join(textwrap.wrap(b, 800)) + "\n=====END", flush=True)
        print("  ", p["name"], flush=True); time.sleep(0.5)


if __name__ == "__main__":
    main()
