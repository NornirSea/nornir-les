"""Read back the published wind tiles of each model at the same time and places (prints only)."""
import json, gzip, urllib.request, time
B = "https://getnornir.com/sea/app"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read()
cache = {}
def at(base, lon, lat, ms, lv_only=None):
    m = cache.get(base) or cache.setdefault(base, json.loads(get(f"{B}/{base}/latest.json"))); h = (ms - m["base_ms"]) / 3.6e6
    k = min(range(len(m["steps"])), key=lambda i: abs(m["steps"][i] - h)); day, hh = k // m["chunk"], k % m["chunk"]
    for lv in (lv_only,) if lv_only else ("L2", "L1"):
        L = m["levels"][lv]; T = L["tile"]; tx = int((lon + 180) // T); ty = int((90 - lat) // T)
        if lv == "L2" and f"{tx}_{ty}" not in L["tiles"]: continue
        b = bytearray(gzip.decompress(get(f"{B}/{base}/{m['run']}/{lv}/{day}/{tx}_{ty}.bin"))); n = L["n"]
        for o in range(0, len(b), n):
            acc = 0
            for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
        i = round((lon - (-180 + tx * T)) / L["res"]); j = round(((90 - ty * T) - lat) / L["res"])
        o = hh * 3 * n * n + j * n + i
        return f"{lv} run {m['run']} +{m['steps'][k]:3d}h  {b[o]*0.25*1.944:4.0f} kn from {b[o+n*n]*360/256:3.0f}  gust {b[o+2*n*n]*0.25*1.944:3.0f}"
for hrs in (0, 48, 120):
    ms = (time.time() + hrs * 3600) * 1000
    print(f"--- now + {hrs} h")
    for nm, lo, la in [("Storm Bay", 147.5, -43.1), ("Bass Strait", 146.0, -40.0), ("Tasman Sea", 156.0, -38.0), ("south of Aus", 135.0, -45.0), ("NZ Cook Strait", 174.5, -41.3), ("N Atlantic", -30, 50)]:
        for base in ("wind", "wind-gfs", "wind-gem"):
            try: print(f"{nm:16s} {base:9s} {at(base, lo, la, ms)}")
            except Exception as e: print(nm, base, "ERROR", e)
