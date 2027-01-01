#!/usr/bin/env python3
"""(30 Dec 2026, Nornir Sea Labs, staff test) Bureau weather station readings for the stations layer.
(1.196.0, 1 Jan 2027) Every state: for each, the Bureau's anonymous-FTP file ID?60910.tgz (every station, last 72 hours, half-hourly)
plus ID?60920.xml (the latest 10-minute reading), merged here into what the site already holds for that state (last 80 hours,
same station and time: the new reading wins) and sent to /api/stations?st=<state>. Each state is its own file, so the app loads only
the states on screen. File shape: {at, st, stations: [{wmo, name, lat, lon, obs: [[utc ms, from deg or null, kn, gust kn or null,
air temp C or null, MSL pressure hPa or null], ... oldest first]}]}.
usage: stations_relay.py                       run for every state and send to the site (GitHub Actions: needs its OIDC token)
       stations_relay.py --dry OUT_DIR         fetch every state, write OUT_DIR/<st>.json, send nothing
       stations_relay.py --file X.tgz [--xml X.xml] --st tas OUT.json   (stand-in files, for testing)
Prints counts only: the readings themselves are never logged."""
import calendar, ftplib, io, json, os, sys, tarfile, time, urllib.request
PTS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
# state -> Bureau product letter and the area its stations are kept within (Tasmania as before; the rest: the mainland, its near
# islands, Lord Howe and the Coral Sea stations; Antarctic and sub-Antarctic stations are left out)
STATES = {'tas': ('T', (-44.5, -39.0, 143.0, 149.5)), 'vic': ('V', (-45, -9, 110, 160)), 'nsw': ('N', (-45, -9, 110, 160)),
          'qld': ('Q', (-45, -9, 110, 160)), 'sa': ('S', (-45, -9, 110, 160)), 'wa': ('W', (-45, -9, 110, 160)), 'nt': ('D', (-45, -9, 110, 160))}
KEEP_H = 80
SITE = 'https://getnornir.com/api/stations'

def num(v):
    try: return None if v in (None, '', '-') else float(v)
    except (TypeError, ValueError): return None

def utc(s):
    s = str(s or '')
    return calendar.timegm(time.strptime(s[:12], '%Y%m%d%H%M')) * 1000 if len(s) >= 12 else None

def inside(box, lat, lon): return box[0] <= lat <= box[1] and box[2] <= lon <= box[3]

def build(tgz, box):
    t = tarfile.open(fileobj=io.BytesIO(tgz), mode='r:gz'); out = []
    for n in t.getnames():
        if not n.endswith('.json'): continue
        try: data = json.load(t.extractfile(n))['observations']['data']
        except Exception: continue
        if not data: continue
        lat, lon = num(data[0].get('lat')), num(data[0].get('lon'))
        if lat is None or lon is None or not inside(box, lat, lon): continue
        obs = []
        for o in data:
            tm = utc(o.get('aifstime_utc'))
            if tm is None: continue
            d = str(o.get('wind_dir') or '').upper(); kn = num(o.get('wind_spd_kt'))
            obs.append([tm, None if d == 'CALM' or d not in PTS else PTS.index(d) * 22.5, 0 if d == 'CALM' else kn, num(o.get('gust_kt')),
                        num(o.get('air_temp')), num(o.get('press_msl'))])   # (1.177.1) temperature and pressure, to confirm a change
        obs.sort(key=lambda x: x[0])
        if obs: out.append({'wmo': n.split('.')[-2], 'name': data[0].get('name'), 'lat': lat, 'lon': lon, 'obs': obs})
    return out

def latest10(xml, box):
    """(1.179.0) the Bureau's 10-minute file ID?60920.xml: the latest reading at each station (no history: the history comes from
    merging each run into what the site already holds). Same shape as build()."""
    import xml.etree.ElementTree as ET
    out = []
    for st in ET.fromstring(xml).iter('station'):
        lat, lon = num(st.get('lat')), num(st.get('lon'))
        if lat is None or lon is None or not inside(box, lat, lon): continue
        per = st.find('period')
        if per is None: continue
        tm = per.get('time-utc') or ''
        try: t = calendar.timegm(time.strptime(tm[:16], '%Y-%m-%dT%H:%M')) * 1000
        except ValueError: continue
        el = {e.get('type'): (e.text or '').strip() for e in per.iter('element')}
        d = el.get('wind_dir', '').upper(); deg = num(el.get('wind_dir_deg'))
        kn = num(el.get('wind_spd')) if el.get('wind_spd') not in (None, '') else (num(el.get('wind_spd_kmh')) / 1.852 if num(el.get('wind_spd_kmh')) is not None else None)
        calm = d == 'CALM' or kn == 0
        dirn = None if calm else (deg if deg is not None else (PTS.index(d) * 22.5 if d in PTS else None))
        gust = num(el.get('wind_gust_spd')) if el.get('wind_gust_spd') else (num(el.get('gust_kmh')) / 1.852 if num(el.get('gust_kmh')) is not None else None)
        out.append({'wmo': st.get('wmo-id'), 'name': (st.get('description') or st.get('stn-name') or '').strip(), 'lat': lat, 'lon': lon,
                    'obs': [[t, dirn, 0 if calm else kn, gust, num(el.get('air_temperature')), num(el.get('msl_pres'))]]})
    return out

def merge(a, b):                       # station lists, b's readings added to a's (same time: b wins); names and places from b
    by = {s['wmo']: s for s in a}
    for s in b:
        if s['wmo'] not in by: by[s['wmo']] = s; continue
        o = {x[0]: x for x in by[s['wmo']].get('obs', [])}
        for x in s['obs']: o[x[0]] = x
        by[s['wmo']] = {**by[s['wmo']], **{k: v for k, v in s.items() if k != 'obs'}, 'obs': sorted(o.values(), key=lambda x: x[0])}
    return list(by.values())

def trim(st, now):
    cut = now - KEEP_H * 3.6e6
    for s in st: s['obs'] = [x for x in s['obs'] if x[0] >= cut]
    return [s for s in st if s['obs'] and s.get('wmo')]

def fetch_state(f, letter, box):
    b = io.BytesIO(); f.retrbinary(f'RETR ID{letter}60910.tgz', b.write); st = build(b.getvalue(), box)
    try:
        b = io.BytesIO(); f.retrbinary(f'RETR ID{letter}60920.xml', b.write); st = merge(st, latest10(b.getvalue(), box))
    except Exception as e: print(f'  ID{letter}60920 not read: {e}')
    return st

def oidc():
    u, t = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_URL'), os.environ.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN')
    if not u or not t: raise SystemExit('no GitHub OIDC token (run from the Stations relay workflow, or use --dry)')
    r = urllib.request.Request(u + '&audience=nornir-stations', headers={'Authorization': 'bearer ' + t})
    return json.load(urllib.request.urlopen(r, timeout=30))['value']

def site(method, st, token, body=None):
    r = urllib.request.Request(f'{SITE}?st={st}', data=body, method=method,
                               headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'nornir-stations-relay'})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return x.status, x.read()
    except urllib.error.HTTPError as e: return e.code, e.read()

if __name__ == '__main__':
    a = sys.argv[1:]; now = int(time.time() * 1000)
    if '--file' in a:                  # stand-in files, one state
        stn = a[a.index('--st') + 1] if '--st' in a else 'tas'; box = STATES[stn][1]
        st = build(open(a[a.index('--file') + 1], 'rb').read(), box)
        if '--xml' in a: st = merge(st, latest10(open(a[a.index('--xml') + 1], 'rb').read(), box))
        st = trim(st, now); json.dump({'at': now, 'st': stn, 'stations': st}, open(a[-1], 'w'), separators=(',', ':'))
        print(f'{stn}: {len(st)} stations, {sum(len(s["obs"]) for s in st)} readings'); sys.exit()
    dry = '--dry' in a; out_dir = a[a.index('--dry') + 1] if dry else None
    token = None if dry else oidc()
    f = ftplib.FTP('ftp.bom.gov.au', timeout=60); f.login(); f.cwd('/anon/gen/fwo')
    bad = 0
    for stn, (letter, box) in STATES.items():
        try:
            st = fetch_state(f, letter, box)
            if not dry:                # what the site already holds for this state (keeps the 10-minute readings between runs)
                code, body = site('GET', stn, token)
                if code == 200:
                    try: st = merge([x for x in json.loads(body).get('stations', []) if x.get('lat') is not None and inside(box, x['lat'], x['lon'])], st)   # only this state's area (an older run once mixed states)
                    except Exception: pass
            st = trim(st, now); data = json.dumps({'at': now, 'st': stn, 'stations': st}, separators=(',', ':')).encode()
            msg = f'{stn}: {len(st)} stations, {sum(len(s["obs"]) for s in st)} readings, {len(data) / 1e6:.2f} MB'
            if dry: open(os.path.join(out_dir, stn + '.json'), 'wb').write(data); print(msg)
            else:
                code, body = site('POST', stn, token, data); print(f'{msg}; site replied {code}')
                if code != 200: bad += 1; print('  ', body[:200])
        except Exception as e: bad += 1; print(f'{stn}: failed: {e}')
    f.quit()
    if bad == len(STATES): raise SystemExit('every state failed')
