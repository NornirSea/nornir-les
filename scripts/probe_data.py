"""Read back the published wave and current tiles at a few known places (prints only)."""
import json, gzip, urllib.request, math, time
B = "https://getnornir.com/sea/app"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read()
def at(base, lon, lat, ms):
    m = json.loads(get(f"{B}/{base}/latest.json")); h = (ms - m["base_ms"]) / 3.6e6
    k = min(range(len(m["steps"])), key=lambda i: abs(m["steps"][i] - h)); day, hh = k // m["chunk"], k % m["chunk"]
    for lv in ("L2", "L1"):
        L = m["levels"][lv]; T = L["tile"]; tx = int((lon + 180) // T); ty = int((90 - lat) // T)
        if lv == "L2" and f"{tx}_{ty}" not in L["tiles"]: continue
        b = bytearray(gzip.decompress(get(f"{B}/{base}/{m['run']}/{lv}/{day}/{tx}_{ty}.bin"))); n = L["n"]
        for o in range(0, len(b), n):
            acc = 0
            for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
        i = round((lon - (-180 + tx * T)) / L["res"]); j = round(((90 - ty * T) - lat) / L["res"])
        nf = len(m["fields"]["order"]); o = hh * nf * n * n + j * n + i
        vals = [b[o + f * n * n] for f in range(nf)]
        return lv, m["run"], m["steps"][k], vals, m["fields"]
now = time.time() * 1000
for nm, lo, la in [("EAC 27S", 153.9, -27.0), ("EAC 29S", 153.9, -29.0), ("EAC 30.5S", 153.6, -30.5), ("Agulhas 34S", 26.5, -34.5), ("Agulhas 35S", 25.5, -35.0), ("Kuroshio 31N", 133.5, 31.5)] if True else [("Storm Bay", 147.5, -43.1), ("Bass Strait", 146.0, -40.5), ("off Sydney (EAC)", 153.6, -33.9), ("Southern Ocean", 140, -50),
                   ("Gulf Stream", -72.0, 37.0), ("inland Tas", 146.5, -42.0), ("Beaufort Sea", -140, 72)]:
    for base in ("currents",):
        try:
            lv, run, st, v, f = at(base, lo, la, now)
            if base == "waves": txt = "land/none" if v[0] == 255 else f"{v[0]*0.1:.1f} m from {v[1]*360/256:.0f} deg, {v[2]*0.25:.1f} s"
            else: txt = "land/none" if v[0] == 255 else f"{v[0]*0.02*1.944:.2f} kn toward {v[1]*360/256:.0f} deg"
            print(f"{nm:18s} {base:8s} {lv} run {run} +{st}h: {txt}")
        except Exception as e: print(nm, base, "ERROR", e)
