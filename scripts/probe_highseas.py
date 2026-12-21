#!/usr/bin/env python3
"""Probe the high seas warning sources (21 Dec 2026): print the METAREA 14 and 10 warning bulletins from WMO WWMIWS."""
import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Nornir Sea probe; hello@jurimegarrity.com)"}
def get(u):
    try:
        return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8", "replace")
    except Exception as e:
        return f"ERR {e}"
for m in (14, 10):
    h = get(f"https://wwmiws.wmo.int/index.php/metareas/display/{m}")
    for a in sorted(set(re.findall(r'href="(https://[^"]+bulletin_download/(?:W[OW][A-Z]{2}\d\d)_[A-Z]{4}/\d+)"', h))):
        print(f"===== {a}\n{get(a)}")
