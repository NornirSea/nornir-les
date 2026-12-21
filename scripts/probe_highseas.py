#!/usr/bin/env python3
"""Probe the high seas warning sources (21 Dec 2026): where the WMO WWMIWS site lists METAREA 14 and 10 gale warnings."""
import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Nornir Sea probe; hello@jurimegarrity.com)"}
def get(u):
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8", "replace"); print(f"--- {u}: {len(b)}"); return b
    except Exception as e:
        print(f"--- {u}: {e}"); return ""
for m in (14, 10):
    h = get(f"https://wwmiws.wmo.int/index.php/metareas/display/{m}")
    for a in sorted(set(re.findall(r'href="([^"]+)"', h))):
        if "bulletin" in a or "warn" in a.lower(): print("  ", a)
    txt = re.sub(r"<[^>]+>", " ", h); txt = re.sub(r"\s+", " ", txt); print(txt[:4000])
