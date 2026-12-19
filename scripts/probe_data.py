"""GEM global (MSC Datamart): files and fields (prints only)."""
import urllib.request, re
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read()
def ls(p):
    try: x = get(p).decode(errors="replace"); return [h for h in re.findall(r'href="([^"?]+)"', x) if not h.startswith("/") and not h.startswith("?")]
    except Exception as e: return [str(e)]
for b in ["https://dd.weather.gc.ca/20261218/", "https://dd.weather.gc.ca/20261218/WXO-DD/", "https://dd.weather.gc.ca/20261218/WXO-DD/model_gdps/",
          "https://dd.weather.gc.ca/20261218/WXO-DD/model_gdps/15km/", "https://dd.weather.gc.ca/20261218/WXO-DD/model_gdps/10km/"]:
    print(b, ls(b)[:30])
for b in ["https://dd.weather.gc.ca/20261218/WXO-DD/model_gdps/15km/12/", "https://dd.weather.gc.ca/20261218/WXO-DD/model_gdps/10km/12/",
          "https://dd.weather.gc.ca/20261218/WXO-DD/model_gdps/15km/00/"]:
    l = ls(b); print(b, len(l), l[:6], l[-3:])
    if l and re.match(r"\d{3}/", l[0]):
        st = [x for x in l if x.startswith("144")] or l[-1:]
        f = ls(b + st[0]); print("  ", len(f), "files at", st[0]); print("  ", [x for x in f if re.search(r"Wind|Gust", x, re.I)][:20])
