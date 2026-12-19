"""Look at RTOFS surface archive files (prints only)."""
import urllib.request, datetime as dt, re, urllib.parse
def get(u):
    with urllib.request.urlopen(u, timeout=120) as r: return r.read()
now = dt.datetime.now(dt.timezone.utc); day = (now - dt.timedelta(days=1)).strftime("%Y%m%d")
keys = []; tok = ""
while True:
    x = get(f"https://noaa-nws-rtofs-pds.s3.amazonaws.com/?list-type=2&prefix=rtofs.{day}/&max-keys=1000" + (f"&continuation-token={urllib.parse.quote(tok)}" if tok else "")).decode()
    keys += re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", x)
    m = re.search(r"<NextContinuationToken>([^<]+)<", x)
    if not m: break
    tok = m.group(1)
fs = [(k.split("/")[-1], int(s)) for k, s in keys if "archs" in k]
print(len(fs), "archs files; hours:", sorted({(re.search(r"\.([fn]\d+)\.", k) or re.search("(.*)", k)).group(1) for k, s in fs})[-40:])
for k, s in fs[:4] + [x for x in fs if ".f024." in x[0] or ".f24." in x[0] or ".f72." in x[0] or ".f072." in x[0]]: print(k, s // 1_000_000, "MB")
b = [k for k, s in fs if k.endswith(".b") and (".f024." in k or ".f24." in k)] or [k for k, s in fs if k.endswith(".b")]
print("----", b[0]); print(get(f"https://noaa-nws-rtofs-pds.s3.amazonaws.com/rtofs.{day}/{b[0]}").decode()[:4000])
