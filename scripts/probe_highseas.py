#!/usr/bin/env python3
"""Probe the high seas warning sources (21 Dec 2026): WMO WWMIWS bulletin sets for METAREA 10 and 14, and Bureau IDY2 files."""
import io, json, ftplib, urllib.request, os
UA = {"User-Agent": "Mozilla/5.0 (Nornir Sea probe; hello@jurimegarrity.com)"}
os.makedirs("probe_out", exist_ok=True)
for m in (10, 14):
    for kind in ("json", "txt"):
        u = f"https://wwmiws.wmo.int/index.php/metareas/bulletinset_download/{m}/{kind}"
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
            open(f"probe_out/meta{m}.{kind}", "wb").write(b); print(u, len(b))
        except Exception as e:
            print(u, e)
try:
    f = ftplib.FTP("ftp.bom.gov.au", timeout=60); f.login(); f.cwd("/anon/gen/fwo")
    names = sorted(n for n in f.nlst() if n.startswith("IDY2") or n.startswith("IDY1"))
    print("IDY files:", names)
    for n in names:
        if n.startswith("IDY21") or n.startswith("IDY102"):
            buf = io.BytesIO(); f.retrbinary("RETR " + n, buf.write); open("probe_out/" + n, "wb").write(buf.getvalue())
    f.quit()
except Exception as e:
    print("ftp", e)
for n in sorted(os.listdir("probe_out")):
    if n.endswith((".txt", ".json")) or n.endswith(".xml"):
        print(f"===== {n}\n" + open("probe_out/" + n, errors="replace").read()[:7000])
