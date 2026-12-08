#!/usr/bin/env bash
# Puts the Nornir website together in one folder, for Cloudflare Pages (see .github/workflows/site.yml).
# usage: scripts/build_site.sh OUT_DIR SEA_DIR SITE_URL
#   OUT_DIR   folder to create (emptied first)
#   SEA_DIR   a checkout of NornirSea/NornirSea's gh-pages branch; only its windfield/ folder (the Nornir Sea app) is used
#   SITE_URL  e.g. https://getnornir.com
# Environment: MAPBOX_TOKEN (optional) is put into Windfield's map settings.
set -euo pipefail
OUT=$1 SEA=$2 SITE=${3%/}
[ -f studio/index.html ] || { echo "run from the repository root"; exit 1; }
[ -f "$SEA/windfield/index.html" ] || { echo "$SEA has no windfield/ (the Nornir Sea app)"; exit 1; }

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

# /sea/ : Nornir Sea, the sailing app (was Nornir Regatta). The iMac's own forecast pages are personal and not published here.
mkdir -p "$OUT/sea" && cp -r "$SEA/windfield/." "$OUT/sea/"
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
/windfield/orders/index.json
  Cache-Control: no-cache
EOF

echo "Built $OUT: $(du -sh "$OUT" | cut -f1), $(find "$OUT" -type f | wc -l) files"
