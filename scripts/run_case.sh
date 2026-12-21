#!/usr/bin/env bash
# Run one PALM case built by build_static.py.  usage: run_case.sh BUILD_DIR
# Shows PALM's progress in the log as it runs and stops it cleanly at the time limit.
set -euo pipefail
BUILD=$(cd "$1" && pwd)
RUN=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['run'])" "$BUILD/case.json")
PREFIX=$HOME/palm
export PATH="$PREFIX/bin:$HOME/venv/bin:$PATH"
NP=$(nproc)
# a nested case gives each domain its own processes (domain_layouts): PALM needs exactly their sum
NPC=$(python3 -c "import json,sys; c=json.load(open(sys.argv[1])); print(sum(c['cores']) if c.get('cores') else '')" "$BUILD/case.json")
[ -n "$NPC" ] && NP=$NPC
CFG="$PREFIX/.palm.config.default"
[ -f "$CFG" ] || { echo "no $CFG - PALM not installed"; exit 1; }
if grep -q '^%execute_command.*mpirun' "$CFG" && ! grep -q 'oversubscribe' "$CFG"; then
  sed -i -E 's/^(%execute_command[[:space:]]+.*mpirun)/\1 --oversubscribe/' "$CFG"
fi

J="$PREFIX/JOBS/$RUN"
mkdir -p "$J/INPUT"
cp "$BUILD/${RUN}"_p3d* "$J/INPUT/"                               # includes the _N02 files of a nested case
for f in "$BUILD/${RUN}"_static*; do [ -e "$f" ] && cp "$f" "$J/INPUT/"; done   # none for a flat sea patch
[ -f "$BUILD/${RUN}_stg" ] && cp "$BUILD/${RUN}_stg" "$J/INPUT/"      # synthetic inflow turbulence profiles (STG_PROFILES)
[ -f "$BUILD/${RUN}_dynamic" ] && cp "$BUILD/${RUN}_dynamic" "$J/INPUT/"   # starting flow from a warm-up run (PIDS_DYNAMIC)
echo "case $RUN on $NP processes; inputs:"; ls -la "$J/INPUT"

# big grids: PALM (gfortran) puts large temporary arrays on the stack, above all when it links nested grids;
# the default 8 MB stack crashes it (SIGSEGV in "setup the nested model configuration"). MPI ranks inherit this.
ulimit -s unlimited 2>/dev/null || ulimit -s "$(ulimit -H -s)" 2>/dev/null || true
echo "stack limit: $(ulimit -s)"
for i in $(seq 200); do echo y; done > "$HOME/answers_case.txt"
LOG="$HOME/palmrun_${RUN}.log"; : > "$LOG"
LIMIT=${PALM_CASE_LIMIT:-19000}          # seconds of wall time we allow PALM
T0=$(date +%s)
cd "$PREFIX"
setsid palmrun -r "$RUN" -c default -a "d3#" -X "$NP" -t "$LIMIT" -v -z < "$HOME/answers_case.txt" > "$LOG" 2>&1 &
PID=$!
SHOWN=0; LAST=0
while kill -0 "$PID" 2>/dev/null; do
  sleep 30
  N=$(wc -l < "$LOG")
  [ "$N" -gt "$SHOWN" ] && { sed -n "$((SHOWN + 1)),${N}p" "$LOG" | tail -n 25; SHOWN=$N; } || true
  NOW=$(date +%s)
  if [ $(( NOW - LAST )) -ge 300 ]; then        # every 5 min: PALM's own progress lines
    RC=$(find "$PREFIX" -name 'RUN_CONTROL*' -newer "$HOME/answers_case.txt" 2>/dev/null | head -n 1 || true)
    [ -n "$RC" ] && { echo "--- progress after $(( (NOW - T0) / 60 )) min:"; tail -n 3 "$RC" || true; }
    free -m | sed -n 2p || true
    LAST=$NOW
  fi
  if [ $(( NOW - T0 )) -gt $(( LIMIT + 600 )) ]; then
    echo "!! PALM still running after $(( LIMIT + 600 )) s - stopping it"
    kill -TERM -- "-$PID" 2>/dev/null || true; sleep 15; kill -KILL -- "-$PID" 2>/dev/null || true
    break
  fi
done
wait "$PID" 2>/dev/null || true
echo "PALM took $(( ($(date +%s) - T0) / 60 )) min"
echo "--- last lines of palmrun log:"; tail -n 60 "$LOG"
echo "--- output files:"; find "$J" -type f -printf '%10s  %p\n' 2>/dev/null | sort -k2 || true
for f in "$J"/MONITORING/*_rc*; do [ -f "$f" ] && { echo "--- $f (tail)"; tail -n 15 "$f"; }; done
NC=$(find "$J/OUTPUT" -name '*masked*' -size +1k 2>/dev/null | wc -l)
[ "$NC" -gt 0 ] || { echo "PALM produced no masked output - see the log above"; exit 1; }
echo "PALM case $RUN finished: $NC masked output files"
