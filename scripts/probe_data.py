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
    p = f"{m['run']}/{lv}/{d}/{tx}_{ty}.bin"; raw = get(B + p)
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
for name, lon, lat in (("Storm Bay", 147.5, -43.25), ("West of Macquarie Hbr", 144.5, -42.25), ("Bass Strait", 146.5, -39.75), ("Tasman Sea east of Maria", 148.5, -42.75)):
    for lv in ("L2", "L1"):
        v = at(lon, lat, lv); print(f"{name:26s} {lv}: {'land/none' if v is None else f'{v[0]:.1f} m from {v[1]:.0f} deg, {v[2]:.1f} s'}")
# the next two days' files too, so the local test can move through time
for d in (day + 1, day + 2):
    for lv, tx, ty in (("L1", 10, 4), ("L1", 11, 4), ("L2", 32, 13), ("L2", 33, 13), ("L2", 32, 12), ("L2", 33, 12)):
        try: tile(lv, tx, ty, d)
        except Exception as e: print("no", lv, d, tx, ty, e)
# the files themselves, printed (artifacts can't be fetched from the cloud session)
import base64
for root, _, fs in os.walk("probe-out/waves"):
    for fn in fs:
        p = os.path.join(root, fn); print("FILE", os.path.relpath(p, "probe-out/waves"), base64.b64encode(open(p, "rb").read()).decode())
