"""Probe: AODN national wave buoy feed (CC BY 4.0). Prints columns, sites and sample rows. Prints only."""
import urllib.request, urllib.parse, csv, io, datetime as dt, collections, sys
BASE = 'https://geoserver-123.aodn.org.au/geoserver/ows'
since = (dt.datetime.utcnow() - dt.timedelta(hours=6)).strftime('%Y-%m-%dT%H:%M:%SZ')
def get(params):
    u = BASE + '?' + urllib.parse.urlencode(params)
    print('GET', u[:300]); sys.stdout.flush()
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'nornir-probe'}), timeout=90) as r:
        b = r.read(); print('bytes', len(b)); return b.decode('utf-8', 'replace')
# layer fields
try: print(get({'service': 'WFS', 'version': '1.0.0', 'request': 'DescribeFeatureType', 'typeName': 'aodn:aodn_wave_nrt_v2_timeseries_data'})[:4000])
except Exception as e: print('describe err', e)
for layer in ['aodn:aodn_wave_nrt_v2_timeseries_data', 'aodn:aodn_wave_nrt_v2_timeseries_map']:
    try:
        t = get({'service': 'WFS', 'version': '1.0.0', 'request': 'GetFeature', 'typeName': layer, 'outputFormat': 'csv',
                 'CQL_FILTER': f"TIME >= '{since}'" if 'data' in layer else 'INCLUDE', 'maxFeatures': '20000'})
        rows = list(csv.DictReader(io.StringIO(t)))
        print(layer, 'rows', len(rows)); print('cols', list(rows[0].keys()) if rows else t[:1500])
        for r in rows[:3]: print(r)
        k = next((c for c in (rows[0].keys() if rows else []) if c.lower() in ('site_name', 'site_code', 'station_id', 'site')), None)
        if k:
            c = collections.Counter(r[k] for r in rows)
            for name, n in sorted(c.items()):
                r = next(x for x in rows if x[k] == name)
                print(f"  {name!r}: {n} rows  lat={r.get('LATITUDE') or r.get('latitude')} lon={r.get('LONGITUDE') or r.get('longitude')} last={max(x.get('TIME','') for x in rows if x[k]==name)}")
    except Exception as e: print(layer, 'err', e)
