#!/usr/bin/env bash
# Build the PALM model system (v25.10.1 + Nornir patch p1) with Open MPI into ~/palm. Source stays in ~/palm_src.
# PALM's installer can stop with exit code 0 even when it aborts, so we check the results ourselves.
set -euo pipefail
VER=v25.10.1
SRC=$HOME/palm_src
PREFIX=$HOME/palm
rm -rf "$SRC" "$PREFIX"
# PALM's GitLab refuses anonymous git clone and archive downloads, so fetch file by file
python3 "$(dirname "$0")/fetch_palm.py" "$VER" "$SRC"
cd "$SRC"
# Nornir patch p1: when the run starts from a file (read_from_file, lod 2), PALM leaves u's ghost layers
# left of a Dirichlet inflow at zero, and the inflow value u(nxl) is copied from u(nxl-1) every step, so
# the inflow collapses to calm. Fill them like PALM does for v, w and pt.
python3 - <<'PY'
import glob
f = glob.glob("**/netcdf_data_input_mod.f90", recursive=True)[0]; s = open(f).read()
old = "          IF ( bc_dirichlet_l  .OR.  bc_radiation_l )  u(:,:,nxlu-1) = u(:,:,nxlu)\n"
new = old + ("          IF ( bc_dirichlet_l  .AND.  nxlu - 1 > nxlg )                                              &\n"
             "             u(:,:,nxlg:nxlu-2) = SPREAD( u(:,:,nxlu), 3, nxlu-1-nxlg )   ! Nornir patch p1\n")
assert s.count(old) == 1, "Nornir patch p1: PALM source line not found"
open(f, "w").write(s.replace(old, new)); print("Nornir patch p1 applied to", f)
PY
python3 -m venv "$HOME/venv"
"$HOME/venv/bin/pip" install --quiet --upgrade pip
"$HOME/venv/bin/pip" install --quiet -r requirements.txt > "$HOME/pip.log" 2>&1 \
  || { echo "Some PALM Python extras failed to install (not needed for running the model):"; tail -15 "$HOME/pip.log"; }
export PATH="$HOME/venv/bin:$PATH"
# 'yes y' answers the installer's only possible question; stdin from nothing would loop forever
yes y | bash install -p "$PREFIX" > "$HOME/palm_install.log" 2>&1 || true
tail -25 "$HOME/palm_install.log"
EXE=$(ls "$PREFIX"/MAKE_DEPOSITORY_default/palm "$PREFIX"/MAKE_DEPOSITORY_default/*/palm 2>/dev/null | sed -n 1p || true)
[ -x "$PREFIX/bin/palmrun" ] || { echo "PALM install failed: no palmrun"; grep -n -i -E "error|abort" "$HOME/palm_install.log" | tail -30 || true; exit 1; }
[ -n "$EXE" ] || { echo "PALM build failed: no palm executable in MAKE_DEPOSITORY_default"; grep -n -i -E "error" "$HOME/palm_install.log" | tail -40 || true; exit 1; }
echo "PALM executable: $EXE"
ls -la "$PREFIX"/.palm.config.* || true
