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

# (Nornir Sea 1.172.0) marks, areas and lines from the same charts: lights, buoys, beacons, daymarks, topmarks and facilities
# (nav points), anchorages, restricted and other areas (are), tracks, leading lines, cables and pipelines (lin). Each line:
# file kind, band, LINZ layer id. The merge keeps, at each zoom range, only the most detailed chart's copy of each.
MARKS="lit b0 51634
lit b1 50393
lit b2 50458
lit b3 50567
lit b4 50689
blat b2 50428
blat b3 50533
blat b4 50647
bcar b2 50426
bcar b3 50531
bcar b4 50646
biso b2 50427
biso b3 50532
biso b4 51791
bsaw b2 50429
bsaw b3 50534
bsaw b4 50648
bspp b0 51646
bspp b1 50380
bspp b2 50430
bspp b3 50535
bspp b4 50649
bins b1 50050
bins b2 51213
bins b3 52382
clat b2 50060
clat b3 50528
clat b4 50642
ccar b2 50058
ccar b3 50526
ccar b4 50640
ciso b2 50059
ciso b3 50527
ciso b4 50641
csaw b2 50061
csaw b3 50529
csaw b4 50643
cspp b0 51647
cspp b1 51089
cspp b2 50425
cspp b3 50530
cspp b4 50644
dmk b0 52380
dmk b2 50445
dmk b3 50551
dmk b4 50669
top b0 51611
top b1 51601
top b2 50509
top b3 50622
top b4 50751
rtb b1 51781
rtb b2 51783
mor b1 51780
mor b2 50472
mor b3 50580
mor b4 50702
haf b2 50455
haf b3 50562
haf b4 50685
achp b2 50052
achp b3 50520
achp b4 50634
acbp b2 50054
acbp b3 50522
acbp b4 50636
caup b0 51641
caup b1 50385
caup b2 50442
caup b3 50548
caup b4 50664
mfap b2 50470
mfap b3 50578
mfap b4 50700
ach b2 50053
ach b3 50521
ach b4 50635
acb b3 50523
res b0 99135
res b1 50413
res b2 50490
res b3 50598
res b4 50807
prc b1 50410
prc b2 50484
prc b3 50592
prc b4 50719
cau b1 50386
cau b2 50443
cau b3 50549
cau b4 50665
fwy b3 50559
fwy b4 50679
hrb b2 50454
hrb b3 50561
hrb b4 50684
mfa b2 50469
mfa b3 50579
mfa b4 50701
cba b2 50437
cba b3 50544
cba b4 50657
pipa b4 50714
trk b2 50489
trk b3 50597
trk b4 50726
nvl b2 50477
nvl b3 50585
nvl b4 50708
cbs b0 51643
cbs b1 51091
cbs b2 50439
cbs b3 50546
cbs b4 50659
cbo b2 50438
cbo b3 50545
cbo b4 50658
pip b1 50412
pip b2 50483
pip b3 50591
pip b4 50715
pio b4 99159"
declare -A BZ=([b0]=3 [b1]=7 [b2]=9 [b3]=11 [b4]=13)
while read -r kind band id; do
  f="$W/m_${kind}_$band.geojsons"; echo "$kind $band: LINZ layer $id"
  get "$id" "$f" "${BZ[$band]}" 12 || echo "  skipped $kind $band (layer $id)"
done <<< "$MARKS"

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

KEEP=(-y drval1 -y drval2 -y gap -y valdco -y depth -y valsou -y watlev -y kind -y catwrk -y catobs
  -y catlit -y colour -y litchr -y sigper -y siggrp -y valnmr -y height -y orient -y objnam -y boyshp -y bcnshp -y catlam -y catcam
  -y catspm -y colpat -y topshp -y catmor -y cathaf -y catrea -y restrn -y catach -y inform -y catmfa -y cattrk -y catnav -y trafic -y catpip)
tippecanoe -o "$W/nz.pmtiles" --force -Z3 -z12 --no-feature-limit --no-tile-size-limit \
  --detect-shared-borders --simplification=4 --read-parallel --quiet "${KEEP[@]}" \
  -L dep:"$W/merged/dep.geojsons" -L cnt:"$W/merged/cnt.geojsons" -L snd:"$W/merged/snd.geojsons" -L haz:"$W/merged/haz.geojsons" \
  -L nav:"$W/merged/nav.geojsons" -L are:"$W/merged/are.geojsons" -L lin:"$W/merged/lin.geojsons"
SIZE=$(stat -c %s "$W/nz.pmtiles"); echo "all zooms in one file: $((SIZE / 1048576)) MB"
# the website sends whole files only (no byte ranges), so the tiles go out as ~1000 small bundles, listed in nz.json
rm -rf "$OUT"
python3 "$HERE/nz_charts_bundle.py" "$OUT" "$W/nz.pmtiles" --group 4
du -sh "$OUT"; find "$OUT" -type f | wc -l
