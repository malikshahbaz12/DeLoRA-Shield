#!/bin/sh
# Run a list of experiment configs on this machine, one after another, at a pinned commit.
#   scripts/lab_pc/run_queue.sh [--detach] PIN CONFIG...
#
# For machines without Colab: the lab PC (NVIDIA GPU) or a laptop (CPU). The runs use the real
# model and the real dataset of each config; only the speed depends on the hardware.
#
# - PIN is the 40-character commit the pre-registration's runs use. The runs execute in a git
#   worktree at that commit (../DeLoRA-Shield-<pin>, or an existing worktree at it), so this
#   checkout can move on without changing what the runs compute.
# - CONFIG paths are relative to the repository and are read from the pinned tree.
# - A run is skipped when its bundle exists (in the worktree's runs/ or in runs/_incoming/) or
#   when it was already imported (runs/<name>/manifest.json). A stopped run resumes at its last
#   finished round. Held-out runs are never started twice with other settings.
# - With an NVIDIA GPU (nvidia-smi present) the environment gets the CUDA build of torch through
#   setup.sh; without one it stays on the locked CPU build. A model that needs CUDA (tinyllama)
#   is refused by the runner on a CPU host.
# - Each finished run is packed (pack_bundle.sh) and its zip copied to runs/_incoming/.
# - --detach starts the queue as a background user service (systemd-run) that keeps the machine
#   awake, then returns; without systemd it falls back to nohup.
# Log: <worktree>/runs/_logs/queue.log; per run: <worktree>/runs/<name>/logs/run.txt.
# shellcheck source=scripts/lab_pc/common.sh
. "$(dirname -- "$0")/common.sh"

DETACH=0
if [ "${1:-}" = "--detach" ]; then DETACH=1; shift; fi
PIN=${1:-}
[ $# -ge 2 ] || die "usage: run_queue.sh [--detach] PIN CONFIG..."
shift
printf '%s' "$PIN" | grep -Eq '^[0-9a-f]{40}$' || die "PIN must be a 40-character commit, got: $PIN"
command -v uv >/dev/null 2>&1 || die "uv not found: install it with  curl -LsSf https://astral.sh/uv/install.sh | sh"
cd "$REPO"
git cat-file -e "$PIN^{commit}" 2>/dev/null || git fetch --quiet origin
git cat-file -e "$PIN^{commit}" 2>/dev/null || die "commit $PIN not found locally or on origin"

if [ "$DETACH" -eq 1 ]; then
  unit="delora-queue-$(date +%Y%m%d%H%M%S)"
  if command -v systemd-run >/dev/null 2>&1 && systemd-run --user --unit="$unit" \
      --description="DeLoRA run queue" -p Nice=5 "$LAB_DIR/run_queue.sh" "$PIN" "$@" >/dev/null 2>&1; then
    say "started in the background as user service $unit"
    say "  progress: journalctl --user -u $unit -f     stop: systemctl --user stop $unit"
  else
    mkdir -p "$REPO/runs/_logs"
    nohup "$LAB_DIR/run_queue.sh" "$PIN" "$@" > "$REPO/runs/_logs/queue-nohup.log" 2>&1 &
    say "started in the background (pid $!); output in runs/_logs/queue-nohup.log"
  fi
  exit 0
fi

# Keep the machine awake while the queue runs (a suspended laptop stops training).
if [ -z "${DELORA_QUEUE_INHIBITED:-}" ] && command -v systemd-inhibit >/dev/null 2>&1; then
  DELORA_QUEUE_INHIBITED=1 exec systemd-inhibit --what=sleep:idle --who=DeLoRA-Shield \
    --why="training runs" "$LAB_DIR/run_queue.sh" "$PIN" "$@"
fi

# The worktree at PIN: reuse one that exists, else create it next to this checkout.
W=$(git worktree list --porcelain | awk -v pin="$PIN" '
  /^worktree /{p=substr($0,10)} /^HEAD /{h=$2} /^detached/{if (h==pin) {print p; exit}}')
if [ -z "$W" ]; then
  W="$(dirname -- "$REPO")/DeLoRA-Shield-$(printf '%s' "$PIN" | cut -c1-12)"
  [ -e "$W" ] && die "$W exists but is not a worktree at $PIN"
  git worktree add --quiet --detach "$W" "$PIN"
  say "worktree $W at $PIN"
fi
[ "$(git -C "$W" rev-parse HEAD)" = "$PIN" ] || die "$W is not at $PIN"
[ -z "$(git -C "$W" status --porcelain --untracked-files=no)" ] || die "$W has local changes"
WPY="$W/.venv/bin/python"
mkdir -p "$W/runs/_logs" "$REPO/runs/_incoming"
LOG="$W/runs/_logs/queue.log"
log() { say "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a "$LOG"; }

# One queue per worktree, and never beside a run that is already training there.
LOCK="$W/runs/_logs/queue.lock"
mkdir "$LOCK" 2>/dev/null || die "another queue holds $LOCK (remove it if no queue is running)"
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
trap 'exit 130' INT TERM
for p in $(pgrep -f "delora_lab.federated" || true); do
  [ "$(readlink "/proc/$p/cwd" 2>/dev/null)" = "$W" ] && die "a run is already training in $W (pid $p)"
done

if [ ! -x "$WPY" ]; then
  if command -v nvidia-smi >/dev/null 2>&1; then
    log "environment: CUDA (setup.sh)"
    (cd "$W" && scripts/lab_pc/setup.sh "$PIN")
  else
    log "environment: CPU (no nvidia-smi)"
    (cd "$W" && uv sync --frozen --all-packages)
  fi
fi
DEVICE=$("$WPY" -c "import torch; print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')")
log "queue of $# runs at $PIN on $DEVICE"

failed=0
for CONFIG in "$@"; do
  name=$(basename -- "$CONFIG" .yaml)
  out="$W/runs/$name"
  if [ -f "$out.zip" ] || [ -f "$REPO/runs/_incoming/$name.zip" ] || [ -f "$REPO/runs/$name/manifest.json" ]; then
    log "skip $name (already done)"
    [ -f "$out.zip" ] && [ ! -f "$REPO/runs/_incoming/$name.zip" ] && cp "$out.zip" "$REPO/runs/_incoming/"
    continue
  fi
  [ -f "$W/$CONFIG" ] || { log "FAILED $name: $CONFIG is not in commit $PIN"; failed=1; continue; }
  mkdir -p "$out/logs"
  "$WPY" - "$W/$CONFIG" "$out" <<'PYEOF' || { log "FAILED $name: invalid config"; failed=1; continue; }
import sys
from pathlib import Path

import yaml

from delora_common.config import ExperimentConfig

src, out = sys.argv[1], Path(sys.argv[2])
text = Path(src).read_text(encoding="utf-8")
if "FILL_FROM_P1_01" in text:
    sys.exit("the config still has FILL_FROM_P1_01 placeholders")
raw = yaml.safe_load(text)
raw["name"] = out.name
raw["runs_dir"] = str(out.parent)
cfg = ExperimentConfig.model_validate(raw)
eff = Path(f"{out}.config.yaml")
eff.write_text(yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False), encoding="utf-8")
PYEOF
  if command -v nvidia-smi >/dev/null 2>&1; then nvidia-smi > "$out/logs/gpu.txt" 2>&1 || true
  else lscpu > "$out/logs/cpu.txt" 2>&1 || true; fi
  log "start $name"
  say "started $(date -u +%Y-%m-%dT%H:%M:%SZ) on $DEVICE" >> "$out/logs/run.txt"
  status=0
  (cd "$W" && PYTHONUNBUFFERED=1 "$WPY" -m delora_lab.federated --config "$out.config.yaml") \
    >> "$out/logs/run.txt" 2>&1 || status=$?
  if [ "$status" -ne 0 ] || [ ! -f "$out/manifest.json" ]; then
    log "FAILED $name (exit $status; see $out/logs/run.txt); start the queue again to resume it"
    failed=1
    continue
  fi
  log "finished $name"
  if (cd "$W" && scripts/lab_pc/pack_bundle.sh "$out") >> "$LOG" 2>&1; then
    cp "$out.zip" "$REPO/runs/_incoming/"
    log "packed $name -> runs/_incoming/$name.zip"
  else
    log "PACK FAILED $name"
    failed=1
  fi
done
log "queue done$( [ "$failed" -eq 0 ] || printf ' (with failures)')"
exit "$failed"
