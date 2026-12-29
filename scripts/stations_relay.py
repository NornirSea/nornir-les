#!/usr/bin/env python3
"""(30 Dec 2026, Nornir Sea Labs, staff test) Tasmanian weather station readings for the stations layer.
Takes the Bureau's anonymous-FTP file IDT60910.tgz (every Tasmanian station, last 72 hours) and writes a compact JSON:
{at, stations: [{wmo, name, lat, lon, obs: [[utc ms, from deg or null, kn, gust kn or null, air temp C or null, MSL pressure hPa or null], ... oldest first]}]}.
usage: stations_relay.py OUT.json [--file IDT60910.tgz]   (prints counts only: the readings themselves are never logged)"""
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

if __name__ == '__main__':
    if '--file' in sys.argv: tgz = open(sys.argv[sys.argv.index('--file') + 1], 'rb').read()
    else:
        f = ftplib.FTP('ftp.bom.gov.au', timeout=60); f.login(); f.cwd('/anon/gen/fwo')
        b = io.BytesIO(); f.retrbinary('RETR IDT60910.tgz', b.write); f.quit(); tgz = b.getvalue()
    st = build(tgz)
    json.dump({'at': int(time.time() * 1000), 'stations': st}, open(sys.argv[1], 'w'), separators=(',', ':'))
    print(f'{len(st)} stations, {sum(len(s["obs"]) for s in st)} readings')
