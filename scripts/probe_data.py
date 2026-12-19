"""Is the published current tile at Banks Strait stale in the cache? (prints only)"""
import json, gzip, urllib.request, time
B = "https://getnornir.com/sea/app"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read(), dict(r.headers)
m = json.loads(get(f"{B}/currents/latest.json?x={time.time()}")[0]); L = m["levels"]["L2"]; T = L["tile"]; n = L["n"]
for q in ("",):
    raw, h = get(f"{B}/currents/{m['run']}/L2/0/65_26.bin{q}"); b = bytearray(gzip.decompress(raw))
    for o in range(0, len(b), n):
        acc = 0
        for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
    print("query" if q else "plain", "cf-cache-status", h.get("cf-cache-status"), "age", h.get("age"), "last-modified", h.get("last-modified"),
          [[("none" if b[hh * 2 * n * n + j * n + i] == 255 else round(b[hh * 2 * n * n + j * n + i] * 0.02 * 1.944, 2)) for (i, j) in [(29, 8), (24, 10), (25, 31)]] for hh in range(4)])
