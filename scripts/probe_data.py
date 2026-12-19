"""Read the live current tiles along 40.8 S off north-east and north-west Tasmania (prints only)."""
import json, gzip, urllib.request, time
B = "https://getnornir.com/sea/app"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read()
m = json.loads(get(f"{B}/currents/latest.json?x={time.time()}")); L = m["levels"]["L2"]; n = L["n"]
print("dir", m.get("dir"), "made", m["made"])
b = bytearray(gzip.decompress(get(f"{B}/currents/{m.get('dir') or m['run']}/L2/0/65_26.bin")))
for o in range(0, len(b), n):
    acc = 0
    for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
for j in (6, 8, 10):
    print(f"lat {-40 - j / 10:.1f}, lon 145..150:", "".join("." if b[j * n + i] == 255 else "#" for i in range(n)))
