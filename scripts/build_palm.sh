#!/usr/bin/env bash
# Build the PALM model system (v25.10.1) with Open MPI into ~/palm. Source stays in ~/palm_src.
# PALM's installer can stop with exit code 0 even when it aborts, so we check the results ourselves.
set -euo pipefail
VER=v25.10.1
SRC=$HOME/palm_src
PREFIX=$HOME/palm
rm -rf "$SRC" "$PREFIX"
# PALM's GitLab refuses anonymous git clone and archive downloads, so fetch file by file
python3 "$(dirname "$0")/fetch_palm.py" "$VER" "$SRC"
cd "$SRC"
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
