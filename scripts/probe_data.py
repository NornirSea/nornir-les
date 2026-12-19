"""Make current tiles for two forecast hours and read Banks Strait back (prints only)."""
import subprocess, json, gzip, sys
subprocess.run([sys.executable, "scripts/world_currents.py", "/tmp/cu", "--last-step", "6"], check=True)
m = json.load(open("/tmp/cu/latest.json")); L = m["levels"]["L2"]; n = L["n"]
b = bytearray(gzip.decompress(open(f"/tmp/cu/{m['run']}/L2/0/65_26.bin", "rb").read()))
for o in range(0, len(b), n):
    acc = 0
    for i in range(n): acc = (acc + b[o + i]) & 255; b[o + i] = acc
for hh in range(2):
    print("hour", hh, [("none" if b[hh * 2 * n * n + j * n + i] == 255 else round(b[hh * 2 * n * n + j * n + i] * 0.02 * 1.944, 2)) for (i, j) in [(29, 8), (24, 10), (25, 31)]])
    print("row j=8 (lat -40.8), lon 145..150:", "".join("." if b[hh * 2 * n * n + 8 * n + i] == 255 else "#" for i in range(n)))
