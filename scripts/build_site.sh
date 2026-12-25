#!/usr/bin/env bash
# Puts the Nornir website together in one folder, for Cloudflare Pages (see .github/workflows/site.yml).
# usage: scripts/build_site.sh OUT_DIR SITE_URL
#   OUT_DIR   folder to create (emptied first)
#   SITE_URL  e.g. https://getnornir.com
# Everything comes from this repository; nothing depends on the iMac. Nornir Sea's saved forecast is fetched from
# Open-Meteo during the build (scripts/sea_forecast.py).
# Environment: MAPBOX_TOKEN (optional) is put into Windfield's map settings.
set -euo pipefail
OUT=$1 SITE=${2%/}
[ -f studio/index.html ] || { echo "run from the repository root"; exit 1; }
[ -f sea-app/index.html ] && [ -f sea-app/packs/catalog.json ] || { echo "sea-app/ is missing the Nornir Sea app or its packs"; exit 1; }

rm -rf -- "$OUT" && mkdir -p "$OUT" && OUT=$(cd "$OUT" && pwd)

# / : Nornir home
cp -r home/. "$OUT/"

# /windfield/ : Windfield (landing, app, spot pages, finished models)
mkdir -p "$OUT/windfield" && cp -r studio/. "$OUT/windfield/"
# links shared on social media and search engines point at the new address
grep -rlZ --include='*.html' 'https://nornirsea.github.io/nornir-les/studio/' "$OUT/windfield" | xargs -0 -r \
  sed -i "s#https://nornirsea.github.io/nornir-les/studio/#$SITE/windfield/#g"
if [ -n "${MAPBOX_TOKEN:-}" ]; then sed -i "s|__MAPBOX_TOKEN__|$MAPBOX_TOKEN|" "$OUT/windfield/mapbox.js"; fi
# the Windfield landing page stays hidden from search on the github.io copy, but is found on the real site. The app and
# the spot pages keep their noindex (spot pages without a finished model aren't worth finding yet).
sed -i '/<meta name="robots" content="noindex,nofollow">/d' "$OUT/windfield/index.html"

# /legal/ : terms and privacy (also kept at /windfield/legal/, where Windfield links to them)
mkdir -p "$OUT/legal" && cp -r studio/legal/. "$OUT/legal/"

# /sea/ : Nornir Sea's own page (sea-site/), with the app itself at /sea/app/ (like /windfield/ and /windfield/app/).
# The app (was Nornir Regatta): code and packs from sea-app/ (copied there with each Nornir Sea release), plus a fresh
# saved forecast. The iMac's own forecast pages are personal and not published here.
mkdir -p "$OUT/sea" && cp -r sea-site/. "$OUT/sea/"
A="$OUT/sea/app"
mkdir -p "$A" && cp -r sea-app/. "$A/" && rm -f "$A/README.md"
# the app sits one folder deeper than the copy in NornirSea/nornir-forecast expects: point it at Windfield's models
sed -i "s#'\.\./windfield/orders/'#'../../windfield/orders/'#" "$A/index.html"
grep -q "'\.\./\.\./windfield/orders/'" "$A/index.html" || { echo "Nornir Sea: couldn't point the app at ../../windfield/orders/"; exit 1; }
# phones that opened the app when it lived at /sea/ still have its offline worker there: this one replaces it, removes
# itself and reloads, so /sea/ shows the new page (the app's own worker at /sea/app/ takes over inside the app)
cat > "$OUT/sea/sw.js" <<'JS'
// Nornir Sea moved to /sea/app/. This replaces the old offline worker at /sea/: it removes itself and reloads any open
// page, so /sea/ shows the Nornir Sea page again. The offline data caches are shared with the app and are kept.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil((async () => {
  await self.registration.unregister();
  for (const c of await self.clients.matchAll({ type: 'window' })) c.navigate(c.url).catch(() => {});
})()));
JS
python3 scripts/sea_forecast.py "$A/forecast.json"
# /sea/app/wind/ : worldwide wind forecast tiles (ECMWF open data), newest set only; made by world_wind.yml
if [ -f wind-out/latest.json ]; then
  RUN=$(python3 -c "import json; print(json.load(open('wind-out/latest.json'))['run'])")
  mkdir -p "$A/wind" && cp wind-out/latest.json "$A/wind/" && cp -r "wind-out/$RUN" "$A/wind/"
  echo "World wind tiles: run $RUN, $(find "$A/wind" -type f | wc -l) files, $(du -sh "$A/wind" | cut -f1)"
else
  echo "No world wind tiles yet (world_wind.yml hasn't saved a set); Nornir Sea shows the map without them"
fi
# /sea/app/waves/ : worldwide wave forecast tiles (ECMWF open data), newest set only; made by world_waves.yml
if [ -f waves-out/latest.json ]; then
  RUN=$(python3 -c "import json; m = json.load(open('waves-out/latest.json')); print(m.get('dir') or m['run'])")
  mkdir -p "$A/waves" && cp waves-out/latest.json "$A/waves/" && cp -r "waves-out/$RUN" "$A/waves/"
  echo "World wave tiles: run $RUN, $(find "$A/waves" -type f | wc -l) files, $(du -sh "$A/waves" | cut -f1)"
else
  echo "No world wave tiles yet (world_waves.yml hasn't saved a set)"
fi
# /sea/app/currents/ : worldwide ocean current tiles (NOAA RTOFS), newest set only; made by world_currents.yml
if [ -f currents-out/latest.json ]; then
  RUN=$(python3 -c "import json; m = json.load(open('currents-out/latest.json')); print(m.get('dir') or m['run'])")
  mkdir -p "$A/currents" && cp currents-out/latest.json "$A/currents/" && cp -r "currents-out/$RUN" "$A/currents/"
  echo "World current tiles: run $RUN, $(find "$A/currents" -type f | wc -l) files, $(du -sh "$A/currents" | cut -f1)"
else
  echo "No world current tiles yet (world_currents.yml hasn't saved a set)"
fi
# /sea/app/wind-gfs/ and /wind-gem/ : the wind from the GFS and GEM models in the same tiles (world_wind_models.yml)
for M in gfs gem; do
  if [ -f "$M-out/latest.json" ]; then
    RUN=$(python3 -c "import json; print(json.load(open('$M-out/latest.json'))['run'])")
    mkdir -p "$A/wind-$M" && cp "$M-out/latest.json" "$A/wind-$M/" && cp -r "$M-out/$RUN" "$A/wind-$M/"
    echo "World $M wind tiles: run $RUN, $(find "$A/wind-$M" -type f | wc -l) files, $(du -sh "$A/wind-$M" | cut -f1)"
  else
    echo "No $M wind tiles yet (world_wind_models.yml hasn't saved a set)"
  fi
done
echo "Site files: $(find "$OUT" -type f | wc -l) (Cloudflare Pages free plan: 20,000 at most)"
echo "Nornir Sea $(grep -o "APP_VERSION = '[0-9.]*'" sea-app/index.html | grep -o '[0-9][0-9.]*')"
if [ -n "${MAPBOX_TOKEN:-}" ] && [ -f "$A/mapbox.js" ]; then sed -i "s|__MAPBOX_TOKEN__|$MAPBOX_TOKEN|" "$A/mapbox.js"; fi   # Nornir Sea's Mapbox maps

# (25 Dec 2026) during the Sydney to Hobart the Nornir home (/) sends visitors to Nornir Sea (302, temporary: remove the
# first line below to bring the home page back). Windfield is still at /windfield/.
cat > "$OUT/_redirects" <<'EOF'
/                 /sea/              302
/regatta          /sea/              301
/regatta/*        /sea/app/:splat    301
/sea/wind/*       /sea/app/wind/:splat    301
/sea/charts/*     /sea/app/charts/:splat  301
/sea/packs/*      /sea/app/packs/:splat   301
/studio           /windfield/        301
/studio/*         /windfield/:splat  301
/terms            /legal/terms.html  301
/privacy          /legal/privacy.html 301
EOF

# search engines: what to look at (404.html comes from home/ and is served by Cloudflare Pages for unknown paths)
printf 'User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' "$SITE" > "$OUT/robots.txt"
{ echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
  for p in / /windfield/ /sea/ /case-studies/derwent/ /legal/terms.html /legal/privacy.html; do echo "  <url><loc>$SITE$p</loc></url>"; done
  echo '</urlset>'; } > "$OUT/sitemap.xml"

cat > "$OUT/_headers" <<'EOF'
/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
/sea/sw.js
  Cache-Control: no-cache
/sea/app/sw.js
  Cache-Control: no-cache
/sea/app/forecast.json
  Cache-Control: no-cache
/sea/app/wind/latest.json
  Cache-Control: no-cache
/sea/app/wind/20*
  Cache-Control: public, max-age=604800, immutable
/windfield/orders/index.json
  Cache-Control: no-cache
EOF

echo "Built $OUT: $(du -sh "$OUT" | cut -f1), $(find "$OUT" -type f | wc -l) files"
