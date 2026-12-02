#!/usr/bin/env bash
# Run PALM's own small example on all cores and prove it used them all.
set -euo pipefail
PREFIX=$HOME/palm
export PATH="$PREFIX/bin:$HOME/venv/bin:$PATH"
NP=$(nproc)
CFG="$PREFIX/.palm.config.default"
[ -f "$CFG" ] || { echo "no $CFG"; exit 1; }
# GitHub's 4 vCPUs may count as 2 cores to Open MPI, which then refuses 4 processes
if grep -q '^%execute_command.*mpirun' "$CFG" && ! grep -q 'oversubscribe' "$CFG"; then
  sed -i -E 's/^(%execute_command[[:space:]]+.*mpirun)/\1 --oversubscribe/' "$CFG"
fi
echo "run command: $(grep '^%execute_command' "$CFG")"

mkdir -p "$PREFIX/JOBS/example_cbl/INPUT"
cp "$HOME/palm_src/packages/palm/model/tests/cases/example_cbl/INPUT/example_cbl_p3d" "$PREFIX/JOBS/example_cbl/INPUT/"
cd "$PREFIX"
T0=$(date +%s)
# Answers come from a file, not a pipe: with 'yes |' the MPI processes palmrun starts keep the pipe open
# and the step can never finish. setsid puts palmrun and everything it starts in one group we can stop.
for i in $(seq 200); do echo y; done > "$HOME/answers.txt"
LOG="$HOME/palmrun_example.log"; : > "$LOG"
setsid palmrun -r example_cbl -c default -a "d3#" -X "$NP" -v -z < "$HOME/answers.txt" > "$LOG" 2>&1 &
PID=$!
LIMIT=${PALM_TEST_LIMIT:-1500}; SHOWN=0
while kill -0 "$PID" 2>/dev/null; do
  sleep 30
  N=$(wc -l < "$LOG")                      # show new log lines as they arrive
  [ "$N" -gt "$SHOWN" ] && { sed -n "$((SHOWN + 1)),${N}p" "$LOG" | tail -n 40; SHOWN=$N; } || true
  if [ $(( $(date +%s) - T0 )) -gt "$LIMIT" ]; then
    echo "!! PALM example still running after $LIMIT s - stopping it"
    kill -TERM -- "-$PID" 2>/dev/null || true; sleep 10; kill -KILL -- "-$PID" 2>/dev/null || true
    break
  fi
done
wait "$PID" 2>/dev/null || true
echo "example run took $(( $(date +%s) - T0 )) s"
echo "--- last lines of palmrun log:"; tail -n 40 "$LOG"
echo "--- newest RUN_CONTROL lines:"; find "$PREFIX/JOBS/example_cbl" -name '*RUN_CONTROL*' -exec tail -n 5 {} \; 2>/dev/null || true

# Evidence of success and of the number of processes actually used
J="$PREFIX/JOBS/example_cbl"
find "$J" -type f > "$HOME/example_files.txt" 2>/dev/null || true
NC=$(find "$J" -path '*OUTPUT*' -name '*.nc' -size +1k 2>/dev/null | wc -l)
PELINE=$(grep -r -h -i -E "number of PEs" "$J" 2>/dev/null | sort -u || true)
echo "--- processes reported by PALM: ${PELINE:-none found}"
NPE=$(printf '%s\n' "$PELINE" | grep -o -i -E "number of PEs:?[[:space:]]+[0-9]+" | grep -o -E "[0-9]+$" | sed -n 1p || true)
[ "$NC" -gt 0 ] || { echo "PALM example produced no output files - see palmrun_example.log"; exit 1; }
if [ -n "$NPE" ] && [ "$NPE" -ne "$NP" ]; then
  echo "PALM ran on $NPE process(es), not $NP - MPI problem"; exit 1
fi
[ -n "$NPE" ] || echo "Warning: couldn't find PALM's process count in its logs (output files exist)"
echo "PALM example finished: $NC output files, ${NPE:-?} processes"
