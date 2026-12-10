#!/usr/bin/env bash
# NZ chart tiles for Nornir Sea, from the LINZ Data Service chart vector data (official NZ ENCs converted by LINZ,
# CC BY 4.0, not for navigation). Each chart scale band becomes its own tile layer starting at its own zoom, so the
# app can draw coarse under fine: where a detailed chart exists it covers the general one.
# Needs LINZ_API_KEY, GDAL (ogr2ogr) and tippecanoe. Writes sea-app/charts/nz.pmtiles.
set -euo pipefail
: "${LINZ_API_KEY:?set LINZ_API_KEY}"
WFS="WFS:https://data.linz.govt.nz/services;key=${LINZ_API_KEY}/wfs"
export OGR_WFS_PAGING_ALLOWED=ON OGR_WFS_PAGE_SIZE=20000 GDAL_HTTP_TIMEOUT=300 GDAL_HTTP_MAX_RETRY=4 GDAL_HTTP_RETRY_DELAY=10
W=${WORK:-$(mktemp -d)}; OUT=sea-app/charts; mkdir -p "$OUT"
HERE=$(cd "$(dirname "$0")" && pwd)

# band, start zoom, then LINZ layer ids for: depth areas, contours, soundings, rocks, wrecks, obstructions (- = none)
# scales: 1:1.5M and smaller | 1:350k-1.5M | 1:90k-350k | 1:22k-90k | 1:4k-22k
BANDS="b0 3 51639 51638 51612 51609 - 51621
b1 7 50852 50849 50418 50421 50424 50407
b2 9 50447 50448 50506 50513 50518 50478
b3 11 50553 50554 50866 50626 50633 50586
b4 13 50671 50672 50858 50755 50763 50709"
KINDS=(dep cnt snd rck wrk obs)

get() {   # LINZ layer id -> GeoJSON lines (EPSG:4326), each feature tagged with the band's start zoom
  local id=$1 out=$2 z=$3
  for try in 1 2 3; do
    if ogr2ogr -f GeoJSONSeq -t_srs EPSG:4326 -lco RS=NO "$out.raw" "$WFS" "data.linz.govt.nz:layer-$id" 2>"$out.err"; then
      python3 "$HERE/nz_charts_tag.py" "$out.raw" "$out" "$z"; rm -f "$out.raw"; return 0; fi
    echo "  layer $id failed (try $try): $(tail -2 "$out.err")"; rm -f "$out.raw"; sleep 20
  done
  return 1
}

LAYERS=()
while read -r band z ids; do
  read -r -a idv <<< "$ids"
  for i in 0 1 2 3 4 5; do
    id=${idv[$i]}; [ "$id" = "-" ] && continue
    f="$W/${KINDS[$i]}_$band.geojsons"
    echo "${KINDS[$i]} $band (zoom $z+): LINZ layer $id"
    get "$id" "$f" "$z"
    LAYERS+=("-L" "${KINDS[$i]}_$band:$f")
  done
done <<< "$BANDS"

KEEP=(-y DRVAL1 -y DRVAL2 -y drval1 -y drval2 -y VALDCO -y valdco -y DEPTH -y depth -y VALSOU -y valsou -y WATLEV -y watlev
      -y CATWRK -y catwrk -y CATOBS -y catobs -y QUASOU -y quasou)
tippecanoe -o "$W/nz.pmtiles" --force -Z3 -z14 --no-feature-limit --no-tile-size-limit \
  --detect-shared-borders --simplification=4 --read-parallel --quiet "${KEEP[@]}" "${LAYERS[@]}"
SIZE=$(stat -c %s "$W/nz.pmtiles"); echo "nz.pmtiles: $SIZE bytes ($((SIZE / 1048576)) MB)"
if [ "$SIZE" -ge $((25 * 1048576)) ]; then echo "::error::nz.pmtiles is over the website's 25 MiB file limit: needs splitting"; exit 1; fi
cp "$W/nz.pmtiles" "$OUT/nz.pmtiles"; ls -l "$OUT"
