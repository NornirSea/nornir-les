#!/bin/bash
# Score the latest regional GitHub tests against the measured Hobart sensor ratios (NW aloft, 13 months of
# TasPorts 1-minute history, summaries only). Usage: score_tests.sh [number of runs to read, default 6]
N=${1:-6}
echo "measured, NW aloft (677 h):  Bridge S 0.92 337° | Bridge N 0.92 336° | Newtown 0.75 345° | Port Tower 0.68 358°  (all as speed / John Garrow)"
for R in $(gh api "repos/NornirSea/nornir-les/actions/workflows/region.yml/runs?per_page=$N" --jq '.workflow_runs[].id'); do
  T=$(gh api repos/NornirSea/nornir-les/actions/runs/$R --jq '.display_title + " [" + .status + " " + (.conclusion // "") + "]"')
  J=$(gh api repos/NornirSea/nornir-les/actions/runs/$R/jobs --jq '.jobs[0].id')
  gh api repos/NornirSea/nornir-les/actions/jobs/$J/logs 2>/dev/null | sed 's/^[0-9TZ:.-]* //' > /tmp/score_$R.log
  python3 - "$T" /tmp/score_$R.log <<'EOF'
import re, sys
title, f = sys.argv[1], sys.argv[2]
S = {}
for line in open(f, errors="ignore"):
    m = re.match(r"^(Newtown Beacon|Port Tower|Tasman Bridge South|Tasman Bridge North|John Garrow)\s+\d+m\s+([0-9.]+)\s+([0-9.]+)", line)
    if m:
        S[m.group(1)] = (float(m.group(2)), float(m.group(3)))
if "John Garrow" not in S:
    print(f"{title}: no sensor results yet"); sys.exit()
jg = S["John Garrow"][0]
meas = {"Tasman Bridge South": (0.92, 337), "Tasman Bridge North": (0.92, 336), "Newtown Beacon": (0.75, 345), "Port Tower": (0.68, 358)}
cells, err = [], []
for k, (mr, md) in meas.items():
    if k in S:
        r = S[k][0] / jg; d = ((S[k][1] - md + 540) % 360) - 180
        cells.append(f"{k.replace('Tasman Bridge ', 'Br ').replace(' Beacon', '')} {r:.2f} {S[k][1]:.0f}° ({d:+.0f})"); err.append(abs(r - mr) / mr)
print(f"{title}\n    " + " | ".join(cells) + f"\n    mean speed error {100 * sum(err) / len(err):.0f}%   (John Garrow {jg:.2f} of inflow)")
EOF
done
