"""GEM global (MSC Datamart): files and fields (prints only)."""
import urllib.request, re
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nornir-check"}), timeout=60) as r: return r.read()
def ls(p):
    try: x = get(p).decode(errors="replace"); return [h for h in re.findall(r'href="([^"?]+)"', x) if not h.startswith("/")]
    except Exception as e: return [str(e)]
b = "https://dd.weather.gc.ca/today/model_gdps/10km/"
l1 = ls(b); print(b, l1[:20])
for run in [x for x in l1 if re.match(r"\d\d/", x)][-1:]:
    l2 = ls(b + run); print(run, l2[:10], "...", l2[-5:])
    st = [x for x in l2 if x.startswith("144")] or l2[-1:]
    f = ls(b + run + st[0]); print(len(f), "files at", st[0])
    print([x for x in f if re.search(r"Wind|Gust|UGRD|VGRD|GUST", x, re.I)][:30])
