#!/bin/sh
# Shared helpers for the lab-PC scripts (P1-12). Sourced, not run.
# The repository root is two folders above this file; the Python of the uv environment is used
# directly. Never `uv run` here: it re-syncs the environment and would put back the CPU-only torch
# that the workspace lock pins (see setup.sh).
# shellcheck disable=SC2034  # variables are used by the scripts that source this file
set -eu
LAB_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
REPO=$(CDPATH='' cd -- "$LAB_DIR/../.." && pwd)
PY="$REPO/.venv/bin/python"
TORCH_VERSION="2.15.0"   # must equal the torch version in uv.lock
MIN_FREE_GB=15           # see docs/process/COLAB.md "Disk" for how this was sized

say()  { printf '%s\n' "$*"; }
pass() { printf 'PASS  %s\n' "$*"; }
fail() { printf 'FAIL  %s\n' "$*"; FAILED=1; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

CPU_SMOKE=0
parse_smoke() {
  for a in "$@"; do
    [ "$a" = "--cpu-smoke" ] && CPU_SMOKE=1
  done
  return 0
}

need_venv() {
  [ -x "$PY" ] || die "no environment at $REPO/.venv: run scripts/lab_pc/setup.sh first"
}
