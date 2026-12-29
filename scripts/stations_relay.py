#!/usr/bin/env python3
"""(30 Dec 2026, Nornir Sea Labs, staff test) Tasmanian weather station readings for the stations layer.
Takes the Bureau's anonymous-FTP file IDT60910.tgz (every Tasmanian station, last 72 hours) and writes a compact JSON:
{at, stations: [{wmo, name, lat, lon, obs: [[utc ms, from deg or null, kn, gust kn or null, air temp C or null, MSL pressure hPa or null], ... oldest first]}]}.
usage: stations_relay.py OUT.json [--file IDT60910.tgz [--xml IDT60920.xml]]   (prints counts only: the readings themselves are never logged)"""
import calendar, ftplib, io, json, sys, tarfile, time
PTS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']

def num(v):
    try: return None if v in (None, '', '-') else float(v)
    except (TypeError, ValueError): return None

def utc(s):
    s = str(s or '')
    return calendar.timegm(time.strptime(s[:12], '%Y%m%d%H%M')) * 1000 if len(s) >= 12 else None

def build(tgz):
    t = tarfile.open(fileobj=io.BytesIO(tgz), mode='r:gz'); out = []
    for n in t.getnames():
        if not n.endswith('.json'): continue
        try: data = json.load(t.extractfile(n))['observations']['data']
        except Exception: continue
        if not data: continue
        lat, lon = num(data[0].get('lat')), num(data[0].get('lon'))
        if lat is None or lon is None or not (-44.5 <= lat <= -39.0 and 143.0 <= lon <= 149.5): continue   # Tasmania and its islands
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

def latest10(xml):
    """(1.179.0) the Bureau's 10-minute file IDT60920.xml: the latest reading at each Tasmanian station (no history: the site keeps
    the history by merging each run into what it already has). Same shape as build(): [{wmo, name, lat, lon, obs: [[...]]}]."""
    import xml.etree.ElementTree as ET
    out = []
    for st in ET.fromstring(xml).iter('station'):
        lat, lon = num(st.get('lat')), num(st.get('lon'))
        if lat is None or lon is None or not (-44.5 <= lat <= -39.0 and 143.0 <= lon <= 149.5): continue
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

def merge(a, b):                       # station lists, b's readings added to a's (same time: b wins)
    by = {s['wmo']: s for s in a}
    for s in b:
        if s['wmo'] not in by: by[s['wmo']] = s; continue
        o = {x[0]: x for x in by[s['wmo']]['obs']}
        for x in s['obs']: o[x[0]] = x
        by[s['wmo']]['obs'] = sorted(o.values(), key=lambda x: x[0])
    return list(by.values())

if __name__ == '__main__':
    xml = None
    if '--file' in sys.argv:
        tgz = open(sys.argv[sys.argv.index('--file') + 1], 'rb').read()
        if '--xml' in sys.argv: xml = open(sys.argv[sys.argv.index('--xml') + 1], 'rb').read()
    else:
        f = ftplib.FTP('ftp.bom.gov.au', timeout=60); f.login(); f.cwd('/anon/gen/fwo')
        b = io.BytesIO(); f.retrbinary('RETR IDT60910.tgz', b.write); tgz = b.getvalue()
        try: b = io.BytesIO(); f.retrbinary('RETR IDT60920.xml', b.write); xml = b.getvalue()
        except Exception as e: print('no 10-minute file:', e)
        f.quit()
    st = build(tgz)
    if xml:
        try: n10 = latest10(xml); st = merge(st, n10); print(f'{len(n10)} latest 10-minute readings added')
        except Exception as e: print('10-minute file not read:', e)
    json.dump({'at': int(time.time() * 1000), 'stations': st}, open(sys.argv[1], 'w'), separators=(',', ':'))
    print(f'{len(st)} stations, {sum(len(s["obs"]) for s in st)} readings')
