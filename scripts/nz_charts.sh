#!/usr/bin/env bash
# NZ chart tiles for Nornir Sea, from the LINZ Data Service chart vector data (official NZ ENCs converted by LINZ,
# CC BY 4.0, not for navigation). Each chart scale band becomes its own tile layer starting at its own zoom, so the
# app can draw coarse under fine: where a detailed chart exists it covers the general one.
# Needs LINZ_API_KEY, GDAL (ogr2ogr), tippecanoe and Python with shapely. Writes sea-app/charts/: z{zoom}/{x}-{y}.bin bundles of tiles and nz.json listing them (see nz_charts_bundle.py).
set -euo pipefail
: "${LINZ_API_KEY:?set LINZ_API_KEY}"
WFS="WFS:https://data.linz.govt.nz/services;key=${LINZ_API_KEY}/wfs"
export OGR_WFS_PAGING_ALLOWED=ON OGR_WFS_PAGE_SIZE=20000 GDAL_HTTP_TIMEOUT=300 GDAL_HTTP_MAX_RETRY=4 GDAL_HTTP_RETRY_DELAY=10
W=${WORK:-$(mktemp -d)}; OUT=sea-app/charts; mkdir -p "$OUT"
HERE=$(cd "$(dirname "$0")" && pwd)

# Tiles stop at zoom 12 (about 2 m detail; the map enlarges them beyond that). Each band is only in the tiles from
# its start zoom to the zoom the next-finer band takes over (MAXZ), so open-ocean tiles at high zoom stay empty;
# rocks, wrecks and obstructions are kept from their band's start zoom to 12.
# band, start zoom, then LINZ layer ids for: depth areas, contours, soundings, rocks, wrecks, obstructions, land
# areas, coastline (- = none). The chart's own land and coastline are drawn with its water, so they always meet.
# scales: 1:1.5M and smaller | 1:350k-1.5M | 1:90k-350k | 1:22k-90k | 1:4k-22k
BANDS="b0 3 51639 51638 51612 51609 - 51621 51632 51642
b1 7 50852 50849 50418 50421 50424 50407 50395 50384
b2 9 50447 50448 50506 50513 50518 50478 50461 50440
b3 11 50553 50554 50866 50626 50633 50586 50569 50547
b4 13 50671 50672 50858 50755 50763 50709 50691 50661"
KINDS=(dep cnt snd rck wrk obs lnd cst)
declare -A MAXZ=([b0]=8 [b1]=10 [b2]=12 [b3]=12 [b4]=12)

get() {   # LINZ layer id -> GeoJSON lines (EPSG:4326), each feature tagged with its zoom range; kept between runs
  local id=$1 out=$2 z=$3 zx=$4
  if [ -s "$out.raw.keep" ]; then python3 "$HERE/nz_charts_tag.py" "$out.raw.keep" "$out" "$z" "$zx"; return 0; fi
  for try in 1 2 3; do
    if ogr2ogr -f GeoJSONSeq -t_srs EPSG:4326 -lco RS=NO "$out.raw" "$WFS" "data.linz.govt.nz:layer-$id" 2>"$out.err"; then
      python3 "$HERE/nz_charts_tag.py" "$out.raw" "$out" "$z" "$zx"; mv "$out.raw" "$out.raw.keep"; return 0; fi
    echo "  layer $id failed (try $try): $(tail -2 "$out.err")"; rm -f "$out.raw"; sleep 20
  done
  return 1
}

LAYERS=()
while read -r band z ids; do
  read -r -a idv <<< "$ids"
  for i in 0 1 2 3 4 5 6 7; do
    id=${idv[$i]}; [ "$id" = "-" ] && continue
    f="$W/${KINDS[$i]}_$band.geojsons"
    echo "${KINDS[$i]} $band (zoom $z+): LINZ layer $id"
    zx=${MAXZ[$band]}; [ $i -ge 3 ] && [ $i -le 5 ] && zx=12
    get "$id" "$f" "$z" "$zx"
    LAYERS+=("-L" "${KINDS[$i]}_$band:$f")
  done
done <<< "$BANDS"

# OpenStreetMap water (the coastline Mapbox's maps are drawn from; ODbL, credited on the map), for NZ waters
OSMZ="$W/water-polygons-split-4326.zip"
[ -s "$OSMZ" ] || curl -fsSL --retry 4 -o "$OSMZ" https://osmdata.openstreetmap.de/download/water-polygons-split-4326.zip
rm -rf "$W/osm" && mkdir -p "$W/osm" && unzip -q -o "$OSMZ" -d "$W/osm"
SHP=$(find "$W/osm" -name '*.shp' | head -1)
rm -f "$W/water.geojsons"
ogr2ogr -f GeoJSONSeq -lco RS=NO "$W/water.geojsons" "$SHP" -spat 165 -53 180 -28
ogr2ogr -f GeoJSONSeq -lco RS=NO -append "$W/water.geojsons" "$SHP" -spat -180 -45 -175 -42
echo "OSM water pieces for NZ: $(wc -l < "$W/water.geojsons")"; rm -rf "$W/osm"

# one chart per zoom range, fitted to the OSM coastline (see nz_charts_merge.py)
rm -rf "$W/merged"
python3 "$HERE/nz_charts_merge.py" "$W" "$W/water.geojsons" "$W/merged"

KEEP=(-y drval1 -y drval2 -y gap -y valdco -y depth -y valsou -y watlev -y kind -y catwrk -y catobs)
tippecanoe -o "$W/nz.pmtiles" --force -Z3 -z12 --no-feature-limit --no-tile-size-limit \
  --detect-shared-borders --simplification=4 --read-parallel --quiet "${KEEP[@]}" \
  -L dep:"$W/merged/dep.geojsons" -L cnt:"$W/merged/cnt.geojsons" -L snd:"$W/merged/snd.geojsons" -L haz:"$W/merged/haz.geojsons"
SIZE=$(stat -c %s "$W/nz.pmtiles"); echo "all zooms in one file: $((SIZE / 1048576)) MB"
# the website sends whole files only (no byte ranges), so the tiles go out as ~1000 small bundles, listed in nz.json
rm -rf "$OUT"
python3 "$HERE/nz_charts_bundle.py" "$OUT" "$W/nz.pmtiles" --group 4
du -sh "$OUT"; find "$OUT" -type f | wc -l
