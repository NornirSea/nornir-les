#!/usr/bin/env python3
"""One-off probe: which CAP warning files name marine wind zones (…_MW…), for every state."""
import ftplib, io, re
f = ftplib.FTP("ftp.bom.gov.au", timeout=60); f.login(); f.cwd("/anon/gen/fwo")
names = f.nlst(); caps = sorted(n for n in names if n.endswith(".cap.xml"))
print("cap files:", len(caps))
for n in caps:
    buf = io.BytesIO()
    try: f.retrbinary("RETR " + n, buf.write)
    except Exception as e: print(n, e); continue
    t = buf.getvalue().decode("utf8", "replace")
    mw = sorted(set(re.findall(r"<value>([A-Z]{2,3}_MW\d+)</value>", t)))
    if mw or re.search(r"marine|gale|strong wind", t, re.I):
        hl = re.findall(r"<headline>([^<]+)</headline>", t)[:2]
        print(n, mw[:8], hl)
print("Q/D product files:", sorted(n for n in names if re.match(r"ID[QD]2\d{4}", n))[:80])
