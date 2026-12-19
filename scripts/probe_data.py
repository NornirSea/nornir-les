#!/usr/bin/env python3
"""Free check (prints only): the live wave tiles on getnornir.com around Tasmania for the current hour - values, land,
and a copy of the files for a local app test (uploaded as the run's artifact)."""
import json, gzip, os, time, urllib.request, math
B = "https://getnornir.com/sea/app/waves/"
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-probe"}), timeout=30); return r.read()
os.makedirs("probe-out/waves", exist_ok=True)
lj = get(B + "latest.json"); open("probe-out/waves/latest.json", "wb").write(lj); m = json.loads(lj)
print("run", m["run"], "made", m.get("made"), "steps", len(m["steps"]), "levels", {k: (v["res"], v["tile"], v["n"]) for k, v in m["levels"].items()})
now = time.time() * 1000; h = (now - m["base_ms"]) / 3.6e6
k = min(range(len(m["steps"])), key=lambda i: abs(m["steps"][i] - h)); day, hh = k // m["chunk"], k % m["chunk"]
print(f"now = +{h:.1f} h -> step {k} (+{m['steps'][k]} h), day file {day}, hour {hh}")
f = m["fields"]; NONE = f["none"]
def tile(lv, tx, ty, d=day):
    p = f"{m.get('dir') or m['run']}/{lv}/{d}/{tx}_{ty}.bin"; raw = get(B + p)
    os.makedirs(os.path.dirname("probe-out/waves/" + p), exist_ok=True); open("probe-out/waves/" + p, "wb").write(raw)
    b = bytearray(gzip.decompress(raw)); n = m["levels"][lv]["n"]
    for o in range(0, len(b), n):
        acc = 0
        for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
    return b, n
def at(lon, lat, lv):
    L = m["levels"][lv]; T = L["tile"]; tx = int((lon + 180) // T); ty = int((90 - lat) // T)
    if lv == "L2" and f"{tx}_{ty}" not in L["tiles"]: return None
    key = (lv, tx, ty)
    if key not in cache: cache[key] = tile(lv, tx, ty)
    b, n = cache[key]; n2 = n * n; o = hh * 3 * n2
    i = round((lon - (-180 + tx * T)) / L["res"]); j = round(((90 - ty * T) - lat) / L["res"])
    v = b[o + j * n + i]; return None if v == NONE else (v * f["height_step"], b[o + n2 + j * n + i] * f["dir_step"], b[o + 2 * n2 + j * n + i] * f["period_step"])
cache = {}
for lv in ("L1", "L2"):
    print(f"\n{lv}: wave height (m) around Tasmania, '.' = land / no data")
    print("        " + " ".join(f"{lo:5.1f}" for lo in [x / 2 for x in range(284, 302)]))
    for lat2 in range(-78, -90, -1):
        lat = lat2 / 2; row = []
        for lo2 in range(284, 302):
            v = at(lo2 / 2, lat, lv); row.append("  .  " if v is None else f"{v[0]:5.1f}")
        print(f"{lat:6.1f}  " + " ".join(row))
for name, lon, lat in (("Storm Bay (outer)", 147.5, -43.25), ("Storm Bay (inner)", 147.25, -43.0), ("Derwent off Hobart", 147.35, -42.9), ("Derwent, New Norfolk", 147.06, -42.78), ("D'Entrecasteaux Channel", 147.2, -43.15), ("Frederick Henry Bay", 147.65, -42.95), ("Tamar mouth", 146.8, -41.1), ("Lake Pedder (inland)", 146.1, -42.95), ("Great Lake (inland)", 146.7, -41.9), ("West of Macquarie Hbr", 144.5, -42.25)):
    for lv in ("L2", "L1"):
        v = at(lon, lat, lv); print(f"{name:26s} {lv}: {'land/none' if v is None else f'{v[0]:.1f} m from {v[1]:.0f} deg, {v[2]:.1f} s'}")
# the next two days' files too, so the local test can move through time
for d in (day + 1, day + 2):
    for lv, tx, ty in (("L1", 10, 4), ("L1", 11, 4), ("L2", 32, 13), ("L2", 33, 13), ("L2", 32, 12), ("L2", 33, 12)):
        try: tile(lv, tx, ty, d)
        except Exception as e: print("no", lv, d, tx, ty, e)

# (20 Dec 2026) what the APP shows over Tasmania's lakes: the same blend as glAt in the app (the 4 surrounding points,
# land points left out, nothing if under a quarter of the weight is sea), on the zoomed-out (L1) and zoomed-in (L2) tiles
def app_at(lon, lat, lv):
    L = m["levels"][lv]; T = L["tile"]; tx = int((lon + 180) // T); ty = int((90 - lat) // T)
    if lv == "L2" and f"{tx}_{ty}" not in L["tiles"]: return None
    key = (lv, tx, ty)
    if key not in cache: cache[key] = tile(lv, tx, ty)
    b, n = cache[key]; n2 = n * n; o = hh * 3 * n2
    fx = (lon - (-180 + tx * T)) / L["res"]; fy = ((90 - ty * T) - lat) / L["res"]
    i = min(n - 2, max(0, int(fx))); j = min(n - 2, max(0, int(fy))); a = fx - i; c = fy - j; W = s = 0
    for kk, w in ((j * n + i, (1 - a) * (1 - c)), (j * n + i + 1, a * (1 - c)), ((j + 1) * n + i, (1 - a) * c), ((j + 1) * n + i + 1, a * c)):
        v = b[o + kk]
        if v != NONE and w > 0: s += v * f["height_step"] * w; W += w
    return None if W < .25 else s / W
LAKES = (("Lake Pedder", 146.17, -42.93), ("Lake Gordon", 146.05, -42.72), ("Great Lake", 146.73, -41.88), ("Arthurs Lake", 146.88, -41.98),
         ("Lake St Clair", 146.18, -42.08), ("Lake King William", 146.25, -42.2), ("Lake Echo", 146.63, -42.17), ("Lake Sorell", 147.17, -42.1),
         ("Lake Crescent", 147.15, -42.17), ("Meadowbank Lake", 146.85, -42.6), ("Lake Burbury", 145.65, -42.1), ("Lake Pieman", 145.4, -41.68),
         ("Lake Rosebery", 145.55, -41.75), ("Lake Mackintosh", 145.63, -41.7), ("Lake Rowallan", 146.2, -41.75), ("Lake Barrington", 146.27, -41.35),
         ("Lake Trevallyn", 147.1, -41.45), ("Lake Leake", 147.8, -42.0), ("Tooms Lake", 147.78, -42.23), ("Lake Parangana", 146.15, -41.65))
print("\nwhat the app shows on lakes (m): zoomed out (L1) / zoomed in (L2)")
for nm, lo, la in LAKES:
    a1, a2 = app_at(lo, la, "L1"), app_at(lo, la, "L2")
    print(f"  {nm:18s} {'-' if a1 is None else f'{a1:.1f}':>5s} / {'-' if a2 is None else f'{a2:.1f}':>5s}")
print("\nL2 at every 0.25 deg (what the tiles hold), '.' = none")
L = m["levels"]["L2"]
print("        " + "".join(f"{x/4:7.2f}" for x in range(576, 597)))
for jj in range(-162, -175, -1):
    print(f"{jj/4:7.2f} " + "".join(("    .  " if (v := at(x / 4, jj / 4, "L2")) is None else f"{v[0]:7.1f}") for x in range(576, 597)))
r = urllib.request.urlopen(urllib.request.Request(B + f"{m.get('dir') or m['run']}/L2/{day}/32_13.bin", method="HEAD", headers={"User-Agent": "nornir-probe"}), timeout=30)
print("\ntile headers:", {k: v for k, v in r.headers.items() if k.lower() in ("cache-control", "age", "last-modified", "cf-cache-status", "expires", "x-cache")})
