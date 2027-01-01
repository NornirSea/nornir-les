"""Wave buoys relay (1 Jan 2027, Nornir Sea Labs, region pack).

Every 30 minutes (GitHub Actions, .github/workflows/waves.yml) the national near-real-time wave buoy feed is read from the
Australian Ocean Data Network (IMOS AODN WFS layer aodn:aodn_wave_nrt_v2_timeseries_data; Creative Commons Attribution 4.0,
operators: BOM, Qld DETSI, WA DoT, NSW MHL and DCCEEW, IMOS, UWA, Deakin, Flinders/SARDI, Gippsland Ports, Pilbara Ports...),
turned into one compact file and sent to /api/waves, which stores it for the app.

Only measured values are passed on: nothing is filled in or estimated. Readings flagged bad or suspect by the feed's own
quality flag (3, 4) and impossible values are dropped; readings are thinned to one per 30 minutes (the latest in each half hour).

usage: waves_relay.py                     fetch, build and send to the site (GitHub Actions: needs its OIDC token)
       waves_relay.py --dry OUT.json      fetch and build, write the file, send nothing
       waves_relay.py --file IN.csv OUT.json   build from a saved CSV (testing), send nothing
"""
import csv, io, json, os, sys, time, urllib.parse, urllib.request, datetime as dt

WFS = 'https://geoserver-123.aodn.org.au/geoserver/ows'
SITE = 'https://getnornir.com/api/waves'
HOURS = 48
FIELDS = ['site_name', 'institution', 'TIME', 'LATITUDE', 'LONGITUDE', 'WSSH', 'WPPE', 'WPFM', 'SSWMD', 'WPDI', 'WMXH', 'WHTH', 'WPSM', 'WPMH', 'WAVE_quality_control']
SHORT = [   # operator names as shown in the app's credit line (the feed's own names are long)
    ('Bureau Of Meteorology', 'Bureau of Meteorology'), ('The University of Western Australia', 'UWA'),
    ('Manly Hydraulics Laboratory', 'Manly Hydraulics Laboratory (NSW)'), ('Department of Transport WA', 'WA Department of Transport'),
    ('Queensland Department of Environment and Science/', 'Queensland Government · '), ('Queensland Department of Environment and Science', 'Queensland Government'),
    ('IMOS Coastal Wave Buoys Facility', 'IMOS Coastal Wave Buoys'), ('Pilbara Port Authority', 'Pilbara Ports'),
]
# (1 Jan 2027) the feed's site names, corrected to the names the operators themselves publish: the Bureau's product pages
# (Cape du Couedic), the Queensland Government's wave monitoring sites page (Albatross Bay (Weipa)) and AusWaves, the IMOS /
# UWA national wave buoy site (Coral Bay, Shark Bay, the FAD buoys, Collaroy-Narrabeen). Checked against those pages.
NAMES = {
    'Cape Du Couedic': 'Cape du Couedic', 'Albatross Bay': 'Albatross Bay (Weipa)',
    'Coral Bay 02': 'Coral Bay', 'Shark Bay 02': 'Shark Bay', 'Collaroy Narrabeen': 'Collaroy-Narrabeen',
    'Dampier Fad 41': 'Dampier FAD 41', 'Jurien Fad 29': 'Jurien FAD29', 'Woodmans Point Fad 05': 'Woodmans Point FAD05',
}
def short(op):
    op = (op or '').strip()
    for a, b in SHORT:
        if op.startswith(a): return (b + op[len(a):]) if b.endswith('· ') else b
    return op


def fetch_csv():
    """The last HOURS hours, asked for 6 hours at a time: the server stops at a few thousand rows per request (a single
    48-hour request came back with only some of the operators), so the pieces are joined here. Returns CSV text."""
    now = dt.datetime.now(dt.timezone.utc); head, parts = None, []
    for k in range(0, HOURS, 6):
        t1, t0 = now - dt.timedelta(hours=k), now - dt.timedelta(hours=k + 6)
        cql = f"TIME >= '{t0:%Y-%m-%dT%H:%M:%SZ}' AND TIME < '{t1:%Y-%m-%dT%H:%M:%SZ}'" if k else f"TIME >= '{t0:%Y-%m-%dT%H:%M:%SZ}'"
        q = {'service': 'WFS', 'version': '1.0.0', 'request': 'GetFeature', 'typeName': 'aodn:aodn_wave_nrt_v2_timeseries_data',
             'outputFormat': 'csv', 'propertyName': ','.join(FIELDS), 'CQL_FILTER': cql, 'maxFeatures': '50000'}
        u = WFS + '?' + urllib.parse.urlencode(q); text = None
        for i in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'nornir-waves-relay'}), timeout=120) as r:
                    text = r.read().decode('utf-8', 'replace'); break
            except Exception as e:
                print('AODN try', i + 1, 'failed:', e); time.sleep(10 * (i + 1))
        if text is None:
            if k == 0: raise SystemExit('AODN feed not reachable')
            continue                                               # an older piece missing: the graph has a gap, the latest is still right
        lines = text.splitlines(); print(f'  hours {k}-{k + 6} ago: {len(lines) - 1} rows')
        if not lines: continue
        head = head or lines[0]; parts += lines[1:]
    return '\n'.join([head or ''] + parts)


def num(v, lo, hi):
    try: x = float(v)
    except (TypeError, ValueError): return None
    return x if lo <= x <= hi else None


def build(text, now_ms=None):
    now_ms = now_ms or int(time.time() * 1000)
    sites = {}
    for r in csv.DictReader(io.StringIO(text)):
        name = (r.get('site_name') or '').strip()
        name = NAMES.get(name, name)
        if not name: continue
        qc = (r.get('WAVE_quality_control') or '').strip()
        if qc in ('3', '4', '3.0', '4.0'): continue                 # flagged suspect or bad by the operator's checks
        try: t = int(dt.datetime.fromisoformat(r['TIME'].replace('Z', '')).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
        except Exception: continue
        if t > now_ms + 30 * 60e3: continue
        # significant height: the spectral one (WSSH, Hm0: Spotter buoys) or, from the older Waverider networks (Bureau, NSW, Qld,
        # WA Transport), the zero-crossing one (WHTH, H1/3). Both are measured 'significant wave height'; the buoy gives one or the other
        hs = num(r.get('WSSH'), 0, 25)
        if hs is None: hs = num(r.get('WHTH'), 0, 25)
        if hs is None: continue                                     # no wave height: nothing to show
        lat, lon = num(r.get('LATITUDE'), -60, 0), num(r.get('LONGITUDE'), 90, 180)
        if lat is None or lon is None: continue
        tp = num(r.get('WPPE'), 1, 30)
        tm = next((v for v in (num(r.get(k), 1, 30) for k in ('WPFM', 'WPSM', 'WPMH')) if v is not None), None)   # mean period, whichever the buoy gives
        dm, dp = num(r.get('SSWMD'), 0, 360), num(r.get('WPDI'), 0, 360)
        hx = num(r.get('WMXH'), 0, 40)
        s = sites.setdefault(name, {'n': name, 'op': short(r.get('institution')), 'b': {}})
        k = t // (30 * 60000)                                       # one reading per half hour: the latest in it
        if k not in s['b'] or s['b'][k][0] <= t:
            s['b'][k] = [t, round(hs, 2), tp and round(tp, 1), tm and round(tm, 1), dm and round(dm), dp and round(dp), hx and round(hx, 2), lat, lon]
    out = []
    for s in sites.values():
        obs = [s['b'][k] for k in sorted(s['b'])]
        if not obs or now_ms - obs[-1][0] > 24 * 3.6e6: continue    # nothing in the last day: buoy off station or broken
        lat, lon = obs[-1][7], obs[-1][8]                           # where it is now (Spotter buoys move a little on their moorings)
        out.append({'n': s['n'], 'op': s['op'], 'lat': round(lat, 4), 'lon': round(lon, 4), 'obs': [o[:7] for o in obs]})
    out.sort(key=lambda s: s['n'])
    return {'at': now_ms, 'src': 'IMOS AODN, Wave buoys Observations - Australia - near real-time (CC BY 4.0)', 'buoys': out}


def oidc():
    u, t = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_URL'), os.environ.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN')
    if not u or not t: raise SystemExit('no GitHub OIDC token (run from the Wave buoys relay workflow, or use --dry)')
    r = urllib.request.Request(u + '&audience=nornir-waves', headers={'Authorization': 'bearer ' + t})
    return json.load(urllib.request.urlopen(r, timeout=30))['value']


def summary(j):
    n = sum(len(b['obs']) for b in j['buoys'])
    print(f"{len(j['buoys'])} buoys, {n} readings")
    for b in j['buoys']:
        o = b['obs'][-1]
        print(f"  {b['n']}: {b['lat']},{b['lon']} · {b['op']} · {len(b['obs'])} readings · latest {dt.datetime.fromtimestamp(o[0] / 1000, dt.timezone.utc):%d %H:%M}Z Hs {o[1]} Tp {o[2]} dir {o[4]}")


def main(a):
    if a[:1] == ['--file']:
        j = build(open(a[1]).read()); open(a[2], 'w').write(json.dumps(j, separators=(',', ':'))); summary(j); return
    j = build(fetch_csv()); body = json.dumps(j, separators=(',', ':')).encode()
    summary(j); print('size', len(body), 'bytes')
    if a[:1] == ['--dry']: open(a[1], 'wb').write(body); return
    if not j['buoys']: raise SystemExit('no buoys: not sending (the last good file stays)')
    r = urllib.request.Request(SITE, data=body, method='POST', headers={'Authorization': 'Bearer ' + oidc(), 'Content-Type': 'application/json', 'User-Agent': 'nornir-waves-relay'})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: print('site replied', x.status)
    except urllib.error.HTTPError as e: raise SystemExit(f'site replied {e.code}: {e.read()[:200]}')


if __name__ == '__main__':
    main(sys.argv[1:])
