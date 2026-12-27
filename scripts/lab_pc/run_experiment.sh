#!/bin/sh
# P1-12: run (or resume) a federated experiment with the P1-07 runner.
#   scripts/lab_pc/run_experiment.sh CONFIG OUTDIR [--cpu-smoke]
#
# OUTDIR is the run folder (its name becomes the run id, e.g. runs/p1_tinyllama_attack). The
# config is copied with runs_dir and name set from OUTDIR to OUTDIR.config.yaml. Starting the
# same command again after an interruption resumes at the last completed round (the runner's
# per-round checkpoint). The log goes to OUTDIR/logs/run.txt (and the terminal); the GPU state
# at the start goes to OUTDIR/logs/gpu.txt. Hugging Face downloads are cached in $HF_HOME
# (default ~/.cache/huggingface), so they happen once; after that a run does not use the internet.
# --cpu-smoke forces train.device cpu and accepts only test models (llama-tiny). Without an NVIDIA
# GPU a normal run trains on the CPU (device auto); the runner refuses a model that needs CUDA.
# shellcheck source=scripts/lab_pc/common.sh
. "$(dirname -- "$0")/common.sh"
parse_smoke "$@"
CONFIG=${1:-}
OUTDIR=${2:-}
[ -n "$CONFIG" ] && [ -n "$OUTDIR" ] && [ "$CONFIG" != "--cpu-smoke" ] && [ "$OUTDIR" != "--cpu-smoke" ] \
  || die "usage: run_experiment.sh CONFIG OUTDIR [--cpu-smoke]"
[ -f "$CONFIG" ] || die "config not found: $CONFIG"
need_venv
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
export PYTHONUNBUFFERED=1

mkdir -p "$OUTDIR/logs"
OUTDIR=$(CDPATH='' cd -- "$OUTDIR" && pwd)
EFFECTIVE="$OUTDIR.config.yaml"
"$PY" - "$CONFIG" "$OUTDIR" "$EFFECTIVE" "$CPU_SMOKE" <<'PYEOF'
import sys
from pathlib import Path

import yaml

from delora_common.config import ExperimentConfig
from delora_common.registry import get_spec

src, out, eff, smoke = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] == "1"
text = Path(src).read_text(encoding="utf-8")
if "FILL_FROM_P1_01" in text:
    sys.exit("error: the config still has FILL_FROM_P1_01 placeholders; sizes are set from the "
             "P1-01 measurement and the frozen pre-registration (docs/results/prereg)")
raw = yaml.safe_load(text)
raw["name"] = out.name
raw["runs_dir"] = str(out.parent)
if smoke:
    raw.setdefault("train", {})["device"] = "cpu"
    if not get_spec(raw.get("model", "distilbert")).test_only:
        sys.exit("error: --cpu-smoke runs only test models (llama-tiny)")
cfg = ExperimentConfig.model_validate(raw)  # fails here on a bad config, before any work
eff.write_text(yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False), encoding="utf-8")
print(f"config: {eff}")
PYEOF

if command -v nvidia-smi >/dev/null 2>&1; then
  nvidia-smi > "$OUTDIR/logs/gpu.txt" 2>&1 || die "nvidia-smi failed: is the NVIDIA driver installed?"
elif [ "$CPU_SMOKE" -eq 0 ]; then
  # No NVIDIA GPU: the same computation on the CPU, slower.
  lscpu > "$OUTDIR/logs/cpu.txt" 2>&1 || true
  say "no NVIDIA GPU: training on the CPU" | tee -a "$OUTDIR/logs/run.txt"
fi
say "started $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$OUTDIR/logs/run.txt"
cd "$REPO"
if in_the_cache "$PY" "$EFFECTIVE"; then export HF_HUB_OFFLINE=1; fi
status=0
"$PY" -m delora_lab.federated --config "$EFFECTIVE" 2>&1 | tee -a "$OUTDIR/logs/run.txt" || status=$?
# tee hides the runner's status in POSIX sh; the run is complete only if its manifest exists
if [ ! -f "$OUTDIR/manifest.json" ]; then
  say "run did not finish: start the same command again to resume" | tee -a "$OUTDIR/logs/run.txt"
  exit 1
fi
say "finished $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$OUTDIR/logs/run.txt"
say "OK: run complete in $OUTDIR; next: scripts/lab_pc/pack_bundle.sh $OUTDIR"
exit "$status"
