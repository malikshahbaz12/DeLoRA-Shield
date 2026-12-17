#!/bin/sh
# P1-12: check that this machine can run the TinyLlama steps. Prints PASS/FAIL per item and
# exits 1 if anything required fails.
#   scripts/lab_pc/check_env.sh [--cpu-smoke]
# --cpu-smoke skips the GPU checks (for validating the scripts on a machine without CUDA).
# shellcheck source=scripts/lab_pc/common.sh
. "$(dirname -- "$0")/common.sh"
parse_smoke "$@"
FAILED=0

if [ "$CPU_SMOKE" -eq 1 ]; then
  say "SKIP  GPU checks (--cpu-smoke)"
elif command -v nvidia-smi >/dev/null 2>&1; then
  driver=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null | head -n 1)
  gpu=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null | head -n 1)
  cuda=$(nvidia-smi 2>/dev/null | sed -n 's/.*CUDA Version: *\([0-9.]*\).*/\1/p' | head -n 1)
  if [ -n "$driver" ]; then
    pass "GPU: $gpu; driver $driver; driver supports CUDA up to ${cuda:-unknown}"
  else
    fail "nvidia-smi is present but reports no GPU"
  fi
else
  fail "nvidia-smi not found: install the NVIDIA driver (the GPU runs need CUDA)"
fi

if command -v python3 >/dev/null 2>&1; then pass "python3 $(python3 -c 'import platform; print(platform.python_version())')"; else fail "python3 not found"; fi
if command -v uv >/dev/null 2>&1; then pass "$(uv --version)"; else fail "uv not found: curl -LsSf https://astral.sh/uv/install.sh | sh"; fi
if command -v git >/dev/null 2>&1; then pass "$(git --version)"; else fail "git not found"; fi

free_kb=$(df -Pk "$REPO" | awk 'NR==2 {print $4}')
free_gb=$((free_kb / 1024 / 1024))
if [ "$free_gb" -ge "$MIN_FREE_GB" ]; then pass "disk: ${free_gb} GB free (need $MIN_FREE_GB)"; else fail "disk: ${free_gb} GB free, need $MIN_FREE_GB"; fi

if [ "$CPU_SMOKE" -eq 1 ]; then
  say "SKIP  Hugging Face hub check (--cpu-smoke uses cached test models)"
elif command -v curl >/dev/null 2>&1 && curl -sfI --max-time 15 https://huggingface.co >/dev/null; then
  pass "huggingface.co reachable (needed once to download TinyLlama and AG News)"
else
  fail "huggingface.co not reachable (needed once to download TinyLlama and AG News)"
fi

if [ -x "$PY" ]; then
  "$PY" - <<'PYEOF' || FAILED=1
import torch
ok = torch.cuda.is_available()
dev = torch.cuda.get_device_name(0) if ok else "none"
print(f"{'PASS' if ok else 'INFO'}  torch {torch.__version__}, CUDA build {torch.version.cuda}, device {dev}")
PYEOF
else
  say "INFO  no environment yet: run scripts/lab_pc/setup.sh"
fi

if [ "$FAILED" -ne 0 ]; then
  say "NOT READY: fix the FAIL lines above"
  exit 1
fi
say "OK: environment ready"
