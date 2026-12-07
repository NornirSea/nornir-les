#!/usr/bin/env python3
"""Windfield sample spot pages: write studio/spots/<slug>/index.html and studio/spots/index.html from studio/spots/spots.json.

    python scripts/spot_pages.py            # write the pages
    python scripts/spot_pages.py --orders   # print the Studio order for each spot (input for the studio.yml manual run)

The pages are static HTML (text a search engine can read) plus studio/spots/spot.js, which finds the spot's models in
studio/orders/index.json when the page opens. So a finished run shows up without re-running this script; re-run it
only after changing spots.json or this file.
"""
import html, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOTS = os.path.join(ROOT, "studio", "spots")
SITE = "https://nornirsea.github.io/nornir-les/studio/"
# The landing page is still noindex while Windfield is a prototype; the spot pages follow it. Set True to let search
# engines in (and do the same on studio/index.html).
INDEXABLE = False
MAPLIBRE = ('<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/maplibre-gl.css" '
            'integrity="sha384-uTttxo/aOKbdE5RlD/SPzSDoDmNvGlUYPjONi2MN/b7c9HPSvW07OIuyP7uL6jxK" crossorigin="anonymous">',
            '<script src="https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/maplibre-gl.js" '
            'integrity="sha384-nXMl9YiLoSG5KBPTFgvxVuIqQQcqIvo0bFrvoEaGJC6r7IibIzF1S36Zbf/sKBtL" crossorigin="anonymous"></script>')
POINTS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
e = html.escape


def dir_name(d):
    k = round(d / 22.5)
    return POINTS[k % 16] if abs(d - k * 22.5) < 0.6 else f"{d}°"


def spot_bbox(s, orders):
    if "bbox" in s["run"]:
        return s["run"]["bbox"]
    return orders[s["run"]["add_to"]]["bbox"]


def order_for(s):
    """The Studio order that makes this spot's models (a new order, or more directions for an existing one)."""
    r = s["run"]
    o = {"directions": r["directions"], "dx": r.get("dx", 200)}
    if "add_to" in r:
        o["add_to"] = r["add_to"]
        o["name"] = "add"
    else:
        o["name"] = f"Sample spot ({s['slug']})"
        o["bbox"] = r["bbox"]
    return o


def head(title, desc, url, extra=""):
    robots = "index,follow" if INDEXABLE else "noindex,nofollow"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0b0f13">
<meta name="robots" content="{robots}">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<link rel="icon" href="../{'../' if extra else ''}favicon.svg" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Nornir Windfield">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}assets/og.jpg">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&family=Barlow:wght@400;500;600&display=swap">
{extra}<link rel="stylesheet" href="{'../' if extra else ''}spots.css">
</head>
<body>
"""


def nav(up):
    return f"""<nav><div class="wrap">
  <a class="logo" href="{up}../"><small>NORNIR</small><b>Wind<span>field</span></b></a>
  <div class="links"><a href="{up}">Sample spots</a><a href="{up}../#how">How it works</a><a href="{up}../#pricing">Pricing</a></div>
  <a class="btn go" href="{up}../app/">Open Windfield</a>
</div></nav>
"""


FOOTER = """<footer><div class="wrap">
  <div><div class="logo"><small>NORNIR</small><b>Wind<span>field</span></b></div><p>Made in Tasmania. Not for navigation or safety-critical use.</p></div>
  <div>Data: Copernicus DEM GLO-30 (© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA); ESA WorldCover 2021 (CC BY 4.0); Meta and World Resources Institute global canopy height (CC BY 4.0). Wind model: PALM (Leibniz University Hannover, GPL). Map: © Mapbox, © OpenStreetMap contributors; terrain shading Mapzen, AWS.</div>
</div></footer>
"""


def others(spots, slug, up):
    cards = "".join(f'<a href="{up}{s["slug"]}/"><b>{e(s["name"])}</b><span>{e(s["region"])}, {e(s["country"])}</span>'
                    f'<em>{e(", ".join(s["uses"]))}</em></a>' for s in spots if s["slug"] != slug)
    return f'<div class="spots">{cards}</div>'


def spot_page(s, spots, orders):
    bbox = spot_bbox(s, orders)
    url = f"{SITE}spots/{s['slug']}/"
    names = [w["name"].split(" (")[0].lower() for w in s["winds"]]
    title = f"Wind at {s['name']}: wind map by direction | Nornir Windfield"
    desc = (f"Free wind map of {s['place']}: how the terrain bends and blocks the wind in a "
            f"{' or '.join(names)}, cell by cell. For {', '.join(u.lower() for u in s['uses'])}.")
    soon = ("<b>Model coming soon.</b> This spot's wind model hasn't been run yet. "
            "Check back shortly, or <a href=\"../../app/\">model any area yourself in Windfield</a>.")
    cfg = dict(slug=s["slug"], bbox=bbox, models=s["models"], soon=soon, featured=s["featured"],
               winds=[dict(dir=w["dir"], name=w["name"]) for w in s["winds"]])
    lat, lon = (bbox[1] + bbox[3]) / 2, (bbox[0] + bbox[2]) / 2
    ld = {"@context": "https://schema.org", "@type": "WebPage", "name": title, "description": desc, "url": url,
          "about": {"@type": "Place", "name": s["place"],
                    "address": {"@type": "PostalAddress", "addressRegion": s["region"], "addressCountry": s["country"]},
                    "geo": {"@type": "GeoCoordinates", "latitude": round(lat, 4), "longitude": round(lon, 4)}},
          "isPartOf": {"@type": "WebSite", "name": "Nornir Windfield", "url": SITE}}
    winds = "".join(f"""
      <div class="card" data-wind="{w['dir']}">
        <div class="deg">{dir_name(w['dir'])}<small>{w['dir']}°</small></div>
        <h3>{e(w['name'])}{' <span class="feat">Featured</span>' if w['dir'] == s['featured'] else ''}</h3>
        <p>{e(w['note'])}</p>
        <div class="act"><button class="btn show" hidden>Show on the map</button><span class="soon">Model coming soon</span></div>
      </div>""" for w in s["winds"])
    ev = s["evidence"]
    return head(title, desc, url, MAPLIBRE[0] + "\n") + nav("../") + f"""
<header class="top"><div class="wrap">
  <div class="crumbs"><a href="../">Sample spots</a> / {e(s['country'])}</div>
  <p class="eyebrow">Free sample wind map · {e(s['region'])}, {e(s['country'])}</p>
  <h1>Wind at <span>{e(s['name'])}</span></h1>
  <p class="lead" style="margin-top:18px">{e(s['terrain'])}</p>
  <div class="chips">{''.join(f'<span>{e(u)}</span>' for u in s['uses'])}</div>
</div></header>

<section id="mapsec"><div class="wrap">
  <div class="mapwrap" id="mapwrap">
    <div id="map" role="region" aria-label="Wind map of {e(s['name'])}"></div><canvas class="ov" id="fl"></canvas><canvas class="ov" id="ov"></canvas>
    <div class="ctl" id="ctl" hidden>
      <p class="lab">WIND FROM</p><div class="seg" id="dirs"></div>
      <p class="lab">FORECAST WIND</p>
      <div class="kn"><input id="kn" type="range" min="5" max="35" step="1" value="15" aria-label="Forecast wind in knots"><output id="knv">15<small>kn</small></output></div>
      <div class="ramp" id="ramp"></div><div class="ticks" id="ticks"></div>
      <p class="lab" style="margin-top:12px">SHOW</p><div class="seg" id="show"><button data-k="flow">Flow lines</button><button data-k="arrows">Arrows</button></div>
      <p class="lab">HEIGHT ABOVE GROUND</p><div class="seg" id="lvl"></div>
      <div class="status" id="status">Loading the model…</div>
    </div>
    <div class="soonbox" id="status2"></div>
  </div>
  <p class="mapnote">Set the forecast wind for the spot and the map shows what each patch gets: the colours are wind speed in knots, and the moving lines (or arrows) follow the wind near the ground. The model is untuned (neutral air, free world-wide terrain and land-cover data), so read it for the pattern, where the wind speeds up, drops or swings, rather than exact numbers.</p>
</div></section>

<section class="alt"><div class="wrap">
  <p class="eyebrow">Best wind directions</p>
  <h2>How the wind behaves at {e(s['name'])}</h2>
  <p class="lead">Each direction is modelled on its own, over the real hills, trees and buildings. What to look for in each:</p>
  <div class="grid2">{winds}
  </div>
  <div class="facts">
    <div><b>Area</b>{e(s['place'])}</div>
    <div><b>Popular for</b>{e(', '.join(s['uses']))}</div>
    <div><b>Why it matters</b>{e(ev['text'])} (<a href="{e(ev['url'])}" rel="noopener">{e(ev['label'])}</a>)</div>
  </div>
</div></section>

<section><div class="wrap">
  <div class="final">
    <p class="eyebrow">Your spot, your directions</p>
    <h2>Model the wind anywhere you sail or fly</h2>
    <p class="lead">Draw your own area in Windfield, pick the wind directions and get the same kind of map for your club's course, launch or farm.</p>
    <div class="ctas"><a class="btn go" href="../../app/">Open Windfield</a><a class="btn" href="../../#how">How it works</a></div>
  </div>
  <h2 style="margin-top:64px">More sample spots</h2>
  {others(spots, s['slug'], '../')}
</div></section>

{FOOTER}
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<script type="application/json" id="spot">{json.dumps(cfg, ensure_ascii=False).replace('</', '<\\/')}</script>
{MAPLIBRE[1]}
<script src="../../mapbox.js"></script>
<script src="../spot.js"></script>
</body>
</html>
"""


def index_page(spots):
    url = f"{SITE}spots/"
    title = "Sample wind maps for Australia and New Zealand | Nornir Windfield"
    desc = ("Free wind maps of top sailing, kitesurfing and paragliding spots in Australia and New Zealand, "
            "modelled over the real terrain for each main wind direction.")
    groups = ""
    for country in ("Australia", "New Zealand"):
        cards = "".join(f'<a href="{s["slug"]}/"><b>{e(s["name"])}</b><span>{e(s["region"])}</span>'
                        f'<em>{e(", ".join(s["uses"]))} · {", ".join(dir_name(w["dir"]) for w in s["winds"])}</em></a>'
                        for s in spots if s["country"] == country)
        groups += f'<h2 style="margin-top:40px">{country}</h2><div class="spots">{cards}</div>\n'
    return head(title, desc, url) + nav("") + f"""
<header class="top"><div class="wrap">
  <p class="eyebrow">Free sample wind maps</p>
  <h1>Wind maps for <span>famous spots</span></h1>
  <p class="lead" style="margin-top:18px">A forecast gives one wind for a 9 km square. These maps show how the hills, cliffs and harbours at each spot bend that wind: where it funnels, where it drops and which way it swings, for each main wind direction.</p>
</div></header>
<section style="padding-top:8px"><div class="wrap">
{groups}
  <div class="final" style="margin-top:64px">
    <h2>Don't see your spot?</h2>
    <p class="lead">Draw any area in Windfield and model it for the wind directions you care about.</p>
    <div class="ctas"><a class="btn go" href="../app/">Open Windfield</a></div>
  </div>
</div></section>
{FOOTER}</body>
</html>
"""


def main():
    data = json.load(open(os.path.join(SPOTS, "spots.json")))
    spots = data["spots"]
    if "--orders" in sys.argv:
        for s in spots:
            print(s["slug"], json.dumps(order_for(s), separators=(",", ":")))
        return
    orders = {o["id"]: o for o in json.load(open(os.path.join(ROOT, "studio", "orders", "index.json")))["orders"]}
    for s in spots:
        os.makedirs(os.path.join(SPOTS, s["slug"]), exist_ok=True)
        open(os.path.join(SPOTS, s["slug"], "index.html"), "w").write(spot_page(s, spots, orders))
    open(os.path.join(SPOTS, "index.html"), "w").write(index_page(spots))
    print(f"wrote {len(spots)} spot pages and the index")


if __name__ == "__main__":
    main()
