#!/usr/bin/env python3
"""Probe (21 Dec 2026): collect sample METAREA 14 (WWNZ40 NZKL) and METAREA 10 (WOAU AMMC) gale warnings from the
Iowa State text archive, to test the high seas warning reader on many real layouts."""
import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Nornir Sea probe; hello@jurimegarrity.com)"}
seen = set()
for d in range(1, 32):
    u = f"http://metfs1.agron.iastate.edu/data/text/Severe/Severe.{d:02d}"
    try:
        t = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("latin-1")
    except Exception as e:
        print(u, e); continue
    for m in re.finditer(r"(?:WWNZ40 NZKL|WOAU\d\d AMMC) \d{6}.*?=", t, re.S):
        b = re.sub(r"\r", "", m.group(0)); k = re.sub(r"\s+", " ", b)[:200]
        if k in seen or "CANCEL" in b[:60]: continue
        seen.add(k); print("#####\n" + b)
print("TOTAL", len(seen))
