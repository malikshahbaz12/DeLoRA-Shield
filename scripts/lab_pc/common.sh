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

# SCRIPT --help prints the comment at the top of that script, and nothing else happens.
for a in "$@"; do
  case "$a" in
    -h | --help)
      awk 'NR > 1 { if (!/^#/) exit; if (!/shellcheck/) { sub(/^# ?/, ""); print } }' "$0"
      exit 0
      ;;
    --cpu-smoke | --detach) ;;
    -*)
      printf 'unknown option: %s (try --help)\n' "$a" >&2
      exit 2
      ;;
  esac
done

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

# in_the_cache PYTHON CONFIG: are the model and the data set of this run on this computer already?
# Then it needs no internet and is started without. Online, the library waits for Hugging Face
# without a time limit: one lost answer would stop a run of hours, and nothing would say so.
in_the_cache() {
  HF_HUB_OFFLINE=1 "$1" - in-the-cache "$2" >/dev/null 2>&1 <<'PYEOF'
import sys
from pathlib import Path

import yaml
from transformers.utils import cached_file

from delora_common.config import ExperimentConfig
from delora_common.modeling import load_tokenizer
from delora_common.registry import get_spec
from delora_common.textdata import load_text_classification

cfg = ExperimentConfig.model_validate(yaml.safe_load(Path(sys.argv[2]).read_text(encoding="utf-8")))
spec = get_spec(cfg.model)
load_tokenizer(spec)
cached_file(spec.hf_id, "model.safetensors")
for split in ("train", "test"):
    load_text_classification(cfg.data.dataset, split)
PYEOF
}
