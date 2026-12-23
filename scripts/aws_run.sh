#!/usr/bin/env bash
# Run one LES case on an AWS machine (started by .github/workflows/les_aws.yml), as the 'ubuntu' user.
#   aws_run.sh BUCKET RUN_KEY PALM_LIMIT_SECONDS   (the limit applies to each PALM stage)
# Reads  s3://BUCKET/runs/RUN_KEY/build.tgz   (the case inputs built on GitHub)
# Writes s3://BUCKET/runs/RUN_KEY/status.txt  (one line per stage; 'DONE' or 'FAILED' last)
#        .../log_tail.txt                    (end of the PALM log, every 5 min while it runs)
#        .../results/                        (results.json, maps, gust map, images, case.json)
#        .../output/                         (PALM masked output: sensors, maps, edges of the 50 m box - not the 2-s gust frames)
#        .../logs/                           (PALM logs and run control)
# The machine shuts itself down (and so is deleted) when this script ends, whatever happens.
set -uo pipefail
B=$1; K=$2; LIMIT=$3
S3="s3://$B/runs/$K"
REPO=$HOME/nornir-les
ST=$HOME/status.txt; : > "$ST"; T_START=$(date +%s)
st() { echo "$(date -u +%FT%TZ) $*" | tee -a "$ST"; aws s3 cp "$ST" "$S3/status.txt" --only-show-errors || true; }
fail() { st "FAILED: $*"; exit 1; }

st "machine up: $(nproc) vCPUs, $(free -g | awk '/^Mem/{print $2}') GB memory, $(df -h --output=avail "$HOME" | tail -1 | tr -d ' ') disk free"

# ---- PALM: from our S3 cache if it was built on this kind of CPU before, otherwise build it (about 15-25 min)
CPU=$(lscpu | sed -n 's/^Model name: *//p' | head -1 | tr -c 'A-Za-z0-9\n' '_' | cut -c1-48)
CACHE="s3://$B/cache/palm-v25.10.1p2-noble-$CPU.tgz"   # p1, p2: Nornir patches (see build_palm.sh)
if aws s3 ls "$S3/palm_debug" >/dev/null 2>&1; then   # a crash test: the debug build made on GitHub (palm_debug.yml), never built here
  PD=$(aws s3 cp "$S3/palm_debug" - 2>/dev/null | tr -dc a-z); [ "$PD" = safe ] || PD=debug
  CACHE="s3://$B/cache/palm-v25.10.1p2-noble-$PD.tgz"
  aws s3 cp "$CACHE" /tmp/palm.tgz --only-show-errors && tar -xzf /tmp/palm.tgz -C "$HOME" || fail "no debug PALM build in the cache"
  st "PALM $PD build from cache"
elif aws s3 cp "$CACHE" /tmp/palm.tgz --only-show-errors 2>/dev/null && tar -xzf /tmp/palm.tgz -C "$HOME"; then
  st "PALM from cache ($CPU)"
else
  st "building PALM ($CPU)"
  bash "$REPO/scripts/build_palm.sh" > "$HOME/build_palm.log" 2>&1 || { aws s3 cp "$HOME/build_palm.log" "$S3/logs/" --only-show-errors; fail "PALM build"; }
  tar -czf /tmp/palm.tgz -C "$HOME" palm_src palm .palm venv 2>/dev/null || tar -czf /tmp/palm.tgz -C "$HOME" palm_src palm venv
  aws s3 cp /tmp/palm.tgz "$CACHE" --only-show-errors || true
  st "PALM built and cached"
fi
rm -f /tmp/palm.tgz

# ---- case inputs: build/ (one run) or build/pre + build/main (warm-up run, then the fine run started from it)
aws s3 cp "$S3/build.tgz" /tmp/build.tgz --only-show-errors || fail "no build.tgz"
mkdir -p "$HOME/build" && tar -xzf /tmp/build.tgz -C "$HOME/build" || fail "bad build.tgz"
MAIN=$HOME/build; [ -d "$HOME/build/main" ] && MAIN=$HOME/build/main
RUN=$(python3 -c "import json; print(json.load(open('$MAIN/case.json'))['run'])")
st "inputs ready: $RUN ($(du -sh "$HOME/build" | cut -f1))"

palm_stage() {   # palm_stage BUILD_DIR LIMIT_S LABEL: run PALM with the log copied to S3 every 5 minutes
  # PALM sometimes dies at random while linking the nested grids (heap corruption inside MPI_Intercomm_merge, seen
  # 23 Dec 2026: the same case and build passed and failed). A crash before time-stepping starts costs only minutes,
  # so start PALM again, up to 3 tries. A crash after time-stepping has started is never retried.
  local B=$1 LIM=$2 LAB=$3 R0 T0 P RC MIN TRY
  R0=$(python3 -c "import json; print(json.load(open('$B/case.json'))['run'])")
  LOG=$HOME/run_$LAB.log
  for TRY in 1 2 3; do
    rm -rf "$HOME/palm/JOBS/$R0"; rm -f "$HOME/palm_$LAB.rc"
    ( PALM_CASE_LIMIT=$LIM bash "$REPO/scripts/run_case.sh" "$B" > "$LOG" 2>&1; echo $? > "$HOME/palm_$LAB.rc" ) &
    P=$!
    st "PALM $LAB started ($R0) on $(nproc) processes, limit $((LIM / 60)) min$([ "$TRY" -gt 1 ] && echo ", try $TRY")"
    T0=$(date +%s)
    while kill -0 "$P" 2>/dev/null; do
      sleep ${PALM_POLL:-300}
      tail -c 30000 "$LOG" > "$HOME/log_tail.txt"; aws s3 cp "$HOME/log_tail.txt" "$S3/log_tail.txt" --only-show-errors || true
    done
    wait "$P" 2>/dev/null
    RC=$(cat "$HOME/palm_$LAB.rc" 2>/dev/null || echo 99); MIN=$(( ($(date +%s) - T0) / 60 ))
    if [ "$RC" != 0 ] && ! grep -q -- '-start----   time-stepping' "$LOG" && [ "$TRY" -lt 3 ]; then
      aws s3 cp "$LOG" "$S3/logs/run_${LAB}_try$TRY.log" --only-show-errors || true
      st "PALM $LAB crashed during setup (code $RC after $MIN min) - starting it again"
      continue
    fi
    break
  done
  tail -c 30000 "$LOG" > "$HOME/log_tail.txt"; aws s3 cp "$HOME/log_tail.txt" "$S3/log_tail.txt" --only-show-errors || true
  aws s3 cp "$LOG" "$S3/logs/run_$LAB.log" --only-show-errors || true
  for d in MONITORING LOG_FILES; do [ -d "$HOME/palm/JOBS/$R0/$d" ] && aws s3 cp "$HOME/palm/JOBS/$R0/$d" "$S3/logs/$LAB/$d" --recursive --only-show-errors; done
  [ "$RC" = 0 ] || fail "PALM $LAB ended with code $RC after $MIN min - see logs/run_$LAB.log"
  st "PALM $LAB finished in $MIN min"
}

if [ -d "$HOME/build/pre" ]; then
  PRE=$(python3 -c "import json; print(json.load(open('$HOME/build/pre/case.json'))['run'])")
  palm_stage "$HOME/build/pre" "$LIMIT" warmup
  F3=$(ls "$HOME/palm/JOBS/$PRE/OUTPUT/"*_3d* 2>/dev/null | head -1)
  [ -n "$F3" ] || fail "the warm-up run wrote no 3-D output"
  for f in "$HOME/palm/JOBS/$PRE/OUTPUT/"*masked*; do aws s3 cp "$f" "$S3/output/warmup_$(basename "$f")" --only-show-errors; done
  aws s3 cp "$F3" "$S3/output/warmup_3d.nc" --only-show-errors || true
  python3 "$REPO/scripts/make_dynamic.py" "$HOME/build/pre/case.json" "$F3" "$MAIN" > "$HOME/dynamic.log" 2>&1 \
    || { aws s3 cp "$HOME/dynamic.log" "$S3/logs/" --only-show-errors; fail "could not make the starting file - see logs/dynamic.log"; }
  aws s3 cp "$HOME/dynamic.log" "$S3/logs/" --only-show-errors
  st "starting file made from the warm-up ($(du -h "$MAIN/${RUN}_dynamic" | cut -f1))"
fi
palm_stage "$MAIN" "$LIMIT" main
J=$HOME/palm/JOBS/$RUN
MIN=$(( ($(date +%s) - T_START) / 60 ))

# ---- results (gust map made here, then the 2-s frames are dropped)
mkdir -p "$HOME/results"
python3 "$REPO/scripts/post_case.py" "$MAIN" "$J" "$HOME/results" > "$HOME/post.log" 2>&1 || st "post-processing problem - see results/post.log"
cp "$HOME/post.log" "$MAIN/case.json" "$MAIN/${RUN}_p3d" "$HOME/results/" 2>/dev/null
[ -d "$HOME/build/pre" ] && cp "$HOME/build/pre/case.json" "$HOME/results/case_warmup.json" && cp "$HOME/build/pre/"*_p3d "$HOME/results/" 2>/dev/null
aws s3 cp "$HOME/results" "$S3/results" --recursive --only-show-errors
GUST=$(python3 -c "import json; print((json.load(open('$MAIN/case.json'))['vertical'].get('gust_masks') or {}).get('root', 0))")
for f in "$J"/OUTPUT/*masked*; do
  n=$(basename "$f" | sed -n 's/.*M\([0-9][0-9]*\).*/\1/p' | sed 's/^0*//')
  [ "${n:-0}" = "$GUST" ] && continue
  aws s3 cp "$f" "$S3/output/$(basename "$f")" --only-show-errors
done
st "DONE: $MIN min in all; results and outputs saved ($(du -sh "$J/OUTPUT" | cut -f1) of output, gust frames not kept)"
