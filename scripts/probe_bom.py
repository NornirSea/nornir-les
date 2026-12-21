#!/usr/bin/env python3
"""Probe the Bureau's free marine warning feeds and marine zone shapes (21 Dec 2026), printing what they hold."""
import io, re, sys, zipfile, urllib.request, ftplib
UA = {"User-Agent": "Mozilla/5.0 (Nornir Sea probe; hello@jurimegarrity.com)"}
def get(u, n=None):
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        print(f"--- {u}: {len(b)} bytes"); return b
    except Exception as e:
        print(f"--- {u}: {e}"); return None
# RSS catalogue and guide: every .xml link
for u in ("https://www.bom.gov.au/rss/", "http://www.bom.gov.au/rss/index.shtml"):
    b = get(u)
    if b:
        links = sorted(set(re.findall(rb'href="([^"]+\.xml)"', b)))
        print("   xml links:", [l.decode() for l in links][:80]); break
# anonymous FTP: Tasmanian (IDT) and national marine products
try:
    f = ftplib.FTP("ftp.bom.gov.au", timeout=60); f.login(); f.cwd("/anon/gen/fwo")
    names = f.nlst(); print(f"--- ftp /anon/gen/fwo: {len(names)} files")
    tas = sorted(n for n in names if n.startswith("IDT"))
    print("   IDT files:", tas[:200])
    for want in [n for n in tas if re.match(r"IDT2\d{4}\.(xml|txt|cap\.xml)$", n)][:12]:
        buf = io.BytesIO(); f.retrbinary("RETR " + want, buf.write); t = buf.getvalue().decode("utf-8", "replace")
        print(f"===== {want} ({len(t)} chars)\n{t[:2500]}\n=====")
    f.cwd("/anon/home/adfd/spatial"); sp = f.nlst(); print("--- spatial:", [n for n in sp if "IDM" in n][:40])
    buf = io.BytesIO(); f.retrbinary("RETR IDM00003.zip", buf.write); z = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    print("   IDM00003.zip:", z.namelist(), len(buf.getvalue()), "bytes")
    import shapefile
    stem = [n[:-4] for n in z.namelist() if n.endswith(".shp")][0]
    r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), shx=io.BytesIO(z.read(stem + ".shx")), dbf=io.BytesIO(z.read(stem + ".dbf")))
    print("   fields:", r.fields[1:])
    for rec in r.records():
        d = rec.as_dict()
        if any("TAS" in str(v).upper() or "TASMAN" in str(v).upper() for v in d.values()): print("   ", d)
    f.quit()
except Exception as e:
    print("ftp:", repr(e))
