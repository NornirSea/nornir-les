"""Read back the published current tiles at coastal spots that used to be blank (prints only)."""
import json, gzip, urllib.request, time
B = "https://getnornir.com/sea/app"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read()
m = json.loads(get(f"{B}/currents/latest.json")); print("run", m["run"], "made", m["made"])
L = m["levels"]["L2"]; T = L["tile"]; n = L["n"]
for nm, lo, la in [("Banks Strait", 147.9, -40.75), ("Ringarooma Bay", 147.75, -40.9), ("Franklin Sound", 148.15, -40.25), ("off Bridport", 147.4, -40.95), ("Storm Bay", 147.5, -43.1), ("Derwent Hobart", 147.35, -42.9)]:
    tx = int((lo + 180) // T); ty = int((90 - la) // T)
    b = bytearray(gzip.decompress(get(f"{B}/currents/{m['run']}/L2/0/{tx}_{ty}.bin")))
    for o in range(0, len(b), n):
        acc = 0
        for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
    i = round((lo - (-180 + tx * T)) / L["res"]); j = round(((90 - ty * T) - la) / L["res"])
    v = b[j * n + i]; print(f"{nm:16s}", "none" if v == 255 else f"{v*0.02*1.944:.2f} kn toward {b[n*n + j*n + i]*360/256:.0f}")
