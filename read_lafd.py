"""Reads LAFD's public alerts and keeps a list of recent city brush and grass fires (lafd-fires.json)."""
import datetime as dt, json, math, os, re, sys, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
LA = ZoneInfo('America/Los_Angeles'); OUT = 'lafd-fires.json'; KEEP = 35
UA = {'User-Agent': 'WatchpointResearch/1.0 (info@watchpointresearch.com)'}
NUM = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, half=.5)
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r: return r.read().decode('utf-8', 'replace')
def val(s):
    s = s.lower()
    if s in NUM: return NUM[s]
    if '/' in s: a, b = s.split('/'); return float(a) / float(b) if float(b) else 0
    return float(s.replace(',', ''))
def acres(x):
    v = []; n = r'(\d+/\d+|\d[\d,]*\.?\d*|\.\d+|' + '|'.join(NUM) + r')'
    for m in re.finditer(n + r'(?:\s*(?:-|to)\s*' + n + r')?[\s-]*(?:an?\s+)?acres?\b', x, re.I): v += [val(g) for g in m.groups() if g]
    for m in re.finditer(r'(\d+/\d+) of (?:light|medium|heavy)', x, re.I): v.append(val(m[1]))
    for m in re.finditer(r"(\d+)\s*(?:'|’|foot|feet|ft)\s*(?:x|by)\s*(\d+)\s*(?:'|’|foot|feet|ft)", x, re.I): v.append(int(m[1]) * int(m[2]) / 43560)
    return round(max(v), 2) if v else None
def parse(title, body):
    d = re.search(r'(\d\d)/(\d\d)/(\d{4}) INC#(\d+)', title)
    if not d or not re.search(r'brush|grass|vegetation', title, re.I): return None
    m = re.search(r'INC#' + d[4] + r';\s*(\d\d):(\d\d)([AP]M);\s*([^;]*);\s*(?:https?://\S+?;\s*)?([^;]*);\s*(.*)', body, re.S)
    if not m or re.search(r'outside city', body, re.I): return None
    h = int(m[1]) % 12 + (12 if m[3] == 'PM' else 0)
    t = dt.datetime(int(d[3]), int(d[1]), int(d[2]), h, int(m[2]), tzinfo=LA)
    return dict(id=f'{d[3]}{d[1]}{d[2]}-{d[4]}', t=t.isoformat(), addr=m[4].strip(), hood=m[5].strip(), ac=acres(re.split(r';\s*(?:FS \d|Batt )', m[6])[0]))
def mi(a, b):
    p = math.pi / 180; x = math.sin((b[0]-a[0])*p/2)**2 + math.cos(a[0]*p)*math.cos(b[0]*p)*math.sin((b[1]-a[1])*p/2)**2
    return 7917.5 * math.asin(math.sqrt(x))
def osm(q):
    time.sleep(1.2)
    j = json.loads(get('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(dict(q=q, format='json', limit=1, viewbox='-118.70,34.35,-118.13,33.69', bounded=1))))
    return (round(float(j[0]['lat']), 4), round(float(j[0]['lon']), 4)) if j else None
def locate(f):
    """Street address if it lands near the neighborhood LAFD names; otherwise the neighborhood itself, marked approximate."""
    hood = pt = None
    try: hood = osm(f['hood'] + ', Los Angeles, California')
    except Exception as e: print('neighborhood lookup', e)
    a = re.sub(r'\bBl\b', 'Blvd', re.sub(r'\bAv\b', 'Ave', f['addr']))
    if re.match(r'[1-9]\d* ', a):
        try:
            j = json.loads(get('https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?' + urllib.parse.urlencode(dict(address=a + ', Los Angeles, CA', benchmark='Public_AR_Current', format='json'))))
            for m in j['result']['addressMatches']:
                c = (round(m['coordinates']['y'], 4), round(m['coordinates']['x'], 4))
                if hood and mi(c, hood) < 5: pt = c; break
        except Exception as e: print('address lookup', e)
        if not pt:
            try:
                c = osm(a + ', Los Angeles, California')
                if c and hood and mi(c, hood) < 5: pt = c
            except Exception as e: print('street lookup', e)
    f['approx'] = not pt; pt = pt or hood
    f['lat'], f['lon'] = pt if pt else (None, None)
def merge(old, new):
    for f in new:
        o = old.get(f['id'])
        if not o: old[f['id']] = f; continue
        o['t'] = min(o['t'], f['t'], key=dt.datetime.fromisoformat)
        if f['ac'] is not None: o['ac'] = max(o['ac'] or 0, f['ac'])
    return old
def main(pages):
    from bs4 import BeautifulSoup
    old = {f['id']: f for f in json.load(open(OUT))['fires']} if os.path.exists(OUT) else {}
    new, seen = [], 0
    for p in range(pages):
        for a in BeautifulSoup(get(f'https://lafd.org/alerts?page={p}'), 'html.parser').select("h2 a[href*='/alert/']"):
            seen += 1; f = parse(a.get_text(' ', strip=True), a.find_parent('h2').parent.get_text(' ', strip=True))
            if f: f['u'] = 'https://lafd.org' + a['href']; new.append(f)
        time.sleep(1)
    if not seen: sys.exit('No alerts found: the LAFD page may have changed. List left as it was.')
    now = dt.datetime.now(LA)
    keep = [f for f in merge(old, new).values() if (now - dt.datetime.fromisoformat(f['t'])).days <= KEEP]
    for f in keep:
        if f.get('lat') is None: locate(f)
    keep.sort(key=lambda f: f['t'], reverse=True)
    json.dump(dict(read=now.isoformat(timespec='seconds'), fires=keep), open(OUT, 'w'), indent=1)
    print(seen, 'alerts read,', len(keep), 'fires kept')
if __name__ == '__main__': main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
