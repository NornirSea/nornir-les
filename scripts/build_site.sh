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

# /legal/ : terms and privacy (also kept at /windfield/legal/, where Windfield links to them)
mkdir -p "$OUT/legal" && cp -r studio/legal/. "$OUT/legal/"

# /sea/ : Nornir Sea, the sailing app (was Nornir Regatta): app code and packs from sea-app/ (copied there with each
# Nornir Sea release), plus a fresh saved forecast. The iMac's own forecast pages are personal and not published here.
mkdir -p "$OUT/sea" && cp -r sea-app/. "$OUT/sea/" && rm -f "$OUT/sea/README.md"
python3 scripts/sea_forecast.py "$OUT/sea/forecast.json"
# /sea/wind/ : worldwide wind forecast tiles (ECMWF open data), newest set only; made by world_wind.yml
if [ -f wind-out/latest.json ]; then
  RUN=$(python3 -c "import json; print(json.load(open('wind-out/latest.json'))['run'])")
  mkdir -p "$OUT/sea/wind" && cp wind-out/latest.json "$OUT/sea/wind/" && cp -r "wind-out/$RUN" "$OUT/sea/wind/"
  echo "World wind tiles: run $RUN, $(find "$OUT/sea/wind" -type f | wc -l) files, $(du -sh "$OUT/sea/wind" | cut -f1)"
else
  echo "No world wind tiles yet (world_wind.yml hasn't saved a set); Nornir Sea shows the map without them"
fi
echo "Nornir Sea $(grep -o "APP_VERSION = '[0-9.]*'" sea-app/index.html | grep -o '[0-9][0-9.]*')"
if [ -n "${MAPBOX_TOKEN:-}" ] && [ -f "$OUT/sea/mapbox.js" ]; then sed -i "s|__MAPBOX_TOKEN__|$MAPBOX_TOKEN|" "$OUT/sea/mapbox.js"; fi   # Nornir Sea's Mapbox maps


cat > "$OUT/_redirects" <<'EOF'
/regatta          /sea/              301
/regatta/*        /sea/:splat        301
/studio           /windfield/        301
/studio/*         /windfield/:splat  301
/terms            /legal/terms.html  301
/privacy          /legal/privacy.html 301
EOF

cat > "$OUT/_headers" <<'EOF'
/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
/sea/sw.js
  Cache-Control: no-cache
/sea/forecast.json
  Cache-Control: no-cache
/sea/wind/latest.json
  Cache-Control: no-cache
/sea/wind/20*
  Cache-Control: public, max-age=604800, immutable
/windfield/orders/index.json
  Cache-Control: no-cache
EOF

echo "Built $OUT: $(du -sh "$OUT" | cut -f1), $(find "$OUT" -type f | wc -l) files"
