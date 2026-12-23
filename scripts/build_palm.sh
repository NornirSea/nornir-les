#!/usr/bin/env bash
# Build the PALM model system (v25.10.1 + Nornir patches p1, p2) with Open MPI into ~/palm. Source stays in ~/palm_src.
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
# Nornir patch p2: with dp_external and dp_smooth both on, the external pressure gradient (a steady push along the
# wind) applies BELOW dp_level_b instead of above it: full strength up to half of dp_level_b, easing to zero (cosine)
# at dp_level_b, none above. For shallow winds such as a sea breeze, whose push comes from the sea-land pressure
# difference near the ground. Runs without dp_smooth are unchanged.
python3 - <<'PY'
import glob, re
f = glob.glob("**/init_3d_model.f90", recursive=True)[0]; s = open(f).read()
pat = re.compile(r"       IF \( dp_smooth \)  THEN\n          dp_smooth_factor\(:dp_level_ind_b\) = 0\.0_wp\n.*?          ENDDO\n       ENDIF\n", re.S)
new = """       IF ( dp_smooth )  THEN
!--       Nornir patch p2: the push applies below dp_level_b (full strength up to half of it, easing to zero at it)
          DO  k = nzb, nzt
             IF ( zu(k) <= 0.5_wp * dp_level_b )  THEN
                dp_smooth_factor(k) = 1.0_wp
             ELSEIF ( zu(k) < dp_level_b )  THEN
                dp_smooth_factor(k) = 0.5_wp * ( 1.0_wp + COS( pi * ( zu(k) - 0.5_wp * dp_level_b ) /       &
                                                           ( 0.5_wp * dp_level_b ) ) )
             ELSE
                dp_smooth_factor(k) = 0.0_wp
             ENDIF
          ENDDO
          dp_level_ind_b = nzb
       ENDIF
"""
assert len(pat.findall(s)) == 1, "Nornir patch p2: PALM source block not found"
open(f, "w").write(pat.sub(lambda m: new, s)); print("Nornir patch p2 applied to", f)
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
# PALM_DEBUG=1: rebuild slow, for finding crashes - bounds checks, line numbers and a backtrace on a crash
# PALM_DEBUG=safe: normal speed (-O3) but without -Ofast's fast-maths shortcuts, with line numbers
if [ "${PALM_DEBUG:-0}" != 0 ]; then
  FL='-O1 -g -fbacktrace -fcheck=bounds'; [ "$PALM_DEBUG" = safe ] && FL='-O3 -g -fbacktrace'
  CFG="$PREFIX/.palm.config.default"
  grep -q '^%compiler_options ' "$CFG" || { echo "PALM_DEBUG: no %compiler_options line in $CFG"; exit 1; }
  sed -i -E '/^%compiler_options /{s/[[:space:]]-O([0-3sg]|fast)\b//g; s/[[:space:]]-m(arch|tune)=[^[:space:]]+//g; s/$/ '"$FL"'/}' "$CFG"
  grep -n '^%compiler_options ' "$CFG"
  grep -q -- "$FL" "$CFG" || { echo "PALM_DEBUG: flags not set"; exit 1; }
  rm -rf "$PREFIX"/MAKE_DEPOSITORY_default
  ( cd "$PREFIX" && export PATH="$PREFIX/bin:$PATH" && yes y | palmbuild -c default -v > "$HOME/palm_debug_build.log" 2>&1 ) || true
  tail -15 "$HOME/palm_debug_build.log"
  EXE=$(ls "$PREFIX"/MAKE_DEPOSITORY_default/palm "$PREFIX"/MAKE_DEPOSITORY_default/*/palm 2>/dev/null | sed -n 1p || true)
  [ -n "$EXE" ] || { echo "PALM debug rebuild failed"; grep -n -i error "$HOME/palm_debug_build.log" | tail -30; exit 1; }
  readelf -S "$EXE" | grep -q debug_line && echo "debug build: line numbers present" || { echo "PALM debug rebuild has no line numbers"; exit 1; }
fi
echo "PALM executable: $EXE"
grep -n "compiler_options" "$PREFIX"/.palm.config.* || true
ls -la "$PREFIX"/.palm.config.* || true
