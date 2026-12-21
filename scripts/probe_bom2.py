#!/usr/bin/env python3
"""Find each state's Bureau marine wind warning summary (CAP) and count marine zones per state (one-off probe)."""
import ftplib, io, re, zipfile, json
f = ftplib.FTP("ftp.bom.gov.au", timeout=60); f.login(); f.cwd("/anon/gen/fwo")
names = f.nlst()
xml = sorted(n for n in names if re.match(r"ID[A-Z]\d{5}\.xml$", n))
print("product xml files:", len(xml))
for n in xml:
    buf = io.BytesIO()
    try: f.retrbinary("RETR " + n, buf.write, blocksize=4096)
    except Exception as e: print(n, e); continue
    t = buf.getvalue()[:6000].decode("utf8", "replace")
    m = re.search(r'warning_title">([^<]+)<', t) or re.search(r'<text type="product_title">([^<]+)<', t)
    title = m.group(1) if m else ""
    if re.search(r"marine|wind warning|coastal|gale|ocean|waters", title, re.I):
        cap = (n[:-4] + ".cap.xml") in names
        print(f"{n[:-4]}  cap={cap}  {title}")
f.cwd("/anon/home/adfd/spatial"); buf = io.BytesIO(); f.retrbinary("RETR IDM00003.zip", buf.write); f.quit()
import shapefile
z = zipfile.ZipFile(buf); st = [n[:-4] for n in z.namelist() if n.endswith(".shp")][0]
r = shapefile.Reader(shp=io.BytesIO(z.read(st + ".shp")), shx=io.BytesIO(z.read(st + ".shx")), dbf=io.BytesIO(z.read(st + ".dbf")))
cnt = {}
for rec in r.records():
    d = rec.as_dict(); k = (d["STATE_CODE"], d["AAC"].split("_")[1][:2] if "_" in d["AAC"] else d["AAC"][:4], d["TYPE"]); cnt[k] = cnt.get(k, 0) + 1
for k in sorted(cnt): print(k, cnt[k])
