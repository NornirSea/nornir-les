// Nornir Sea base maps: the same three Mapbox styles as Windfield (Mapbox Studio, account "nornir"); edits
// published there show up here on the next load.
// The token is a public one that only works on Nornir's own web addresses. It is kept out of the repositories and
// put in when getnornir.com is built (NornirSea/nornir-les, scripts/build_site.sh, variable MAPBOX_TOKEN).
// Without it (the old github.io address, or a local copy) Nornir Sea uses its earlier free maps instead.
'use strict';
const MB = {token: '__MAPBOX_TOKEN__',
  ids: {light: 'cmxbj2xl100og01sv3v9g1vue', dark: 'cmxbj4em400ag01r6hcr72qt3', satellite: 'cmxbj5atq00am01sq7xzo3dyi'}};
MB.on = MB.token.startsWith('pk.');
MB.blank = name => ({version: 8, sources: {}, layers: [{id: 'bg', type: 'background',
  paint: {'background-color': name === 'light' ? '#e9edf0' : '#11161b'}}]});
MB.style = name => MB.on ? `mapbox://styles/nornir/${MB.ids[name] || MB.ids.light}` : MB.blank(name);
// MapLibre can't read mapbox:// addresses, so url() turns them into the web addresses Mapbox's own map library uses
MB.url = url => {
  if (!url.startsWith('mapbox://') && !url.startsWith('https://api.mapbox.com/')) return url;
  let u = url, m;
  if ((m = u.match(/^mapbox:\/\/styles\/([^/]+)\/([^/?]+)/))) u = `https://api.mapbox.com/styles/v1/${m[1]}/${m[2]}`;
  else if ((m = u.match(/^mapbox:\/\/sprites\/([^/]+)\/([^/]+)(?:\/([^/@.]+))?(@2x)?\.(json|png)/)))
    u = `https://api.mapbox.com/styles/v1/${m[1]}/${m[2]}${m[3] ? '/' + m[3] : ''}/sprite${m[4] || ''}.${m[5]}`;
  else if ((m = u.match(/^mapbox:\/\/fonts\/(.+)/))) u = `https://api.mapbox.com/fonts/v1/${m[1]}`;
  else if ((m = u.match(/^mapbox:\/\/([^?]+)/))) u = `https://api.mapbox.com/v4/${m[1]}.json?secure`;
  return u.includes('access_token=') ? u : u + (u.includes('?') ? '&' : '?') + 'access_token=' + MB.token;
};
MB.transformRequest = url => ({url: MB.url(url)});
// Mapbox styles carry fields MapLibre doesn't know (owner, created, draft, terrain, fog, projection, layer slots);
// its style checker then refuses the whole style, so those are removed before it is used
MB.DROP = ['created', 'modified', 'owner', 'id', 'visibility', 'protected', 'draft', 'terrain', 'fog', 'projection', 'imports', 'camera', 'lights', 'color-theme'];
MB.clean = (prev, st) => {
  if (!st?.owner && !String(st?.sprite || '').startsWith('mapbox://')) return st;
  st = {...st}; for (const k of MB.DROP) delete st[k];
  st.layers = st.layers.map(l => { const {slot, ...rest} = l; return rest; }).filter(l => !MB.roadNumber(l)); return st;
};
// (20 Dec 2026) no road numbers (the A6 / B66 shields): too big and no use on the water. Also used on the free maps
MB.roadNumber = l => l.type === 'symbol' && (/shield|road-number|road_number|road-exit|highway-number|highway_number/i.test(l.id)
  || /shield/i.test(JSON.stringify(l.layout?.['icon-image'] || '')));
// load a style through clean() (the map's first style can't be cleaned, so maps start blank and call this)
MB.set = (map, name) => map.setStyle(MB.style(name), {transformStyle: MB.clean, validate: false});
// the Mapbox wordmark their terms ask for, in the map's corner
MB.logo = (parent, cls) => {
  if (!MB.on) return null;
  const a = document.createElement('a'); a.className = cls || 'mblogo'; a.href = 'https://www.mapbox.com/about/maps/';
  a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'mapbox'; parent.appendChild(a); return a;
};
