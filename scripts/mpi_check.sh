#!/usr/bin/env bash
# Prove MPI really runs N linked processes (on nornir-wrf, MPICH started N unlinked copies).
set -euo pipefail
NP=$(nproc)
mpicc -o /tmp/mpi_hello scripts/mpi_hello.c
echo "mpicc: $(mpicc --showme:version 2>&1 || mpicc -show 2>&1)"
echo "mpirun: $(mpirun --version 2>&1 | head -1)"
OUT=$(mpirun --oversubscribe -np "$NP" /tmp/mpi_hello 2>&1 || true)
printf '%s\n' "$OUT"
GOOD=$(printf '%s\n' "$OUT" | grep -c " of $NP on " || true)
RANKS=$(printf '%s\n' "$OUT" | grep " of $NP on " | awk '{print $2}' | sort -u | wc -l)
if [ "$GOOD" -ne "$NP" ] || [ "$RANKS" -ne "$NP" ]; then
  echo "MPI FAILED: expected ranks 0..$((NP-1)) of $NP, got $GOOD lines / $RANKS distinct ranks"; exit 1
fi
echo "MPI OK: $NP linked processes"
