"""Look at what CSIRO's coastal model server (CEM THREDDS: CoCOMA, TASSE) and the Sydney Harbour Observatory publish.
Prints catalogues, variable lists and licence/attribute text only; downloads no model data."""
import urllib.request, re, xml.etree.ElementTree as ET, ssl, sys
CTX = ssl.create_default_context()
UA = {'User-Agent': 'Mozilla/5.0 (nornir data check)'}
def get(u, n=400000):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40, context=CTX) as r:
            return r.status, r.read(n).decode('utf-8', 'replace')
    except Exception as e:
        return None, f'ERR {e}'
NS = {'t': 'http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0', 'x': 'http://www.w3.org/1999/xlink'}
seen, files = set(), []
def crawl(url, depth=0):
    if url in seen or depth > 6 or len(seen) > 120: return
    seen.add(url); st, txt = get(url)
    if st is None: print('  ' * depth + f'{url}: {txt}'); return
    try: root = ET.fromstring(txt)
    except Exception as e: print('  ' * depth + f'{url}: not XML ({e}) {txt[:200]!r}'); return
    svc = {s.get('name'): s.get('base') for s in root.iter('{%s}service' % NS['t'])}
    for ds in root.iter('{%s}dataset' % NS['t']):
        p = ds.get('urlPath')
        if p:
            size = ds.find('t:dataSize', NS); date = ds.find('t:date', NS)
            files.append((p, (size.text + ' ' + size.get('units', '')) if size is not None else '', date.text if date is not None else ''))
            print('  ' * depth + f'- {p}  {files[-1][1]}  {files[-1][2]}')
    for ref in root.iter('{%s}catalogRef' % NS['t']):
        h = ref.get('{%s}href' % NS['x']); title = ref.get('{%s}title' % NS['x'])
        print('  ' * depth + f'+ {title} -> {h}')
        crawl(urllib.parse.urljoin(url, h), depth + 1)
import urllib.parse
print('=== CEM THREDDS catalogue')
for u in ['https://cem.csiro.au/thredds/catalog.xml', 'https://cem.csiro.au/thredds/catalog/COMPAS/catalog.xml', 'https://cem.csiro.au/thredds/catalog/COMPAS/CoCOMA/catalog.xml',
          'https://cem.csiro.au/thredds/catalog/SHOC/TASSE/catalog.xml', 'http://cem.csiro.au/thredds/catalog.xml', 'https://cem.csiro.au/thredds/catalog.html']:
    st, txt = get(u, 3000); print(f'  try {u}: {st} {re.sub(chr(10), " ", txt[:300])}')
    if st == 200 and u.endswith('.xml'): crawl(u)
print(f'\n{len(files)} datasets')
# variables and attributes for a few datasets (CoCOMA first, then TASSE)
pick = [f for f in files if 'CoCOMA' in f[0] or 'cocoma' in f[0].lower()][:3] + [f for f in files if 'TASSE' in f[0]][:1]
for p, s, d in pick:
    for ext in ('.das', '.dds'):
        st, txt = get('https://cem.csiro.au/thredds/dodsC/' + p + ext, 120000)
        print(f'\n=== {p}{ext} ({st})'); print(txt[:6000])
print('\n=== CSIRO pages')
for u in ['https://research.csiro.au/cem/projects/current-projects/cocoma/', 'https://research.csiro.au/cem/software/ems/', 'https://data.csiro.au/dap/ws/v2/collections?q=CoCOMA', 'https://data.csiro.au/dap/ws/v2/collections?q=COMPAS%20tidal']:
    st, txt = get(u, 300000); t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', txt))
    print(f'\n--- {u} ({st})'); print('links:', sorted(set(re.findall(r'https?://[^"\' <>]*(?:thredds|dodsC|\.nc|licen[cs]e|creativecommons)[^"\' <>]*', txt)))[:40]); print(t[:2500])
print('\n=== Sydney Harbour Observatory')
for u in ['http://sho.sydney.edu.au', 'https://sho.sydney.edu.au', 'http://sho.sydney.edu.au/col/1', 'https://www.sydney.edu.au/science/our-research/research-areas/geosciences/sydney-harbour-observatory.html']:
    st, txt = get(u, 20000); print(f'\n--- {u} ({st})'); print(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', txt))[:1500])
