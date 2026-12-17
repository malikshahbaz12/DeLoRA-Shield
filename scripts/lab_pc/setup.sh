#!/bin/sh
# P1-12: install the project at a pinned commit with a CUDA build of PyTorch.
#   scripts/lab_pc/setup.sh COMMIT_SHA [--cpu-smoke]
#
# 1. checks out COMMIT_SHA (the working tree must be clean);
# 2. uv sync --frozen --all-packages --extra gpu   (locked versions; bitsandbytes, accelerate);
# 3. replaces the CPU-only torch that the lock pins for Linux with the CUDA build of the SAME
#    version, chosen by uv from the installed driver (uv pip --torch-backend auto);
# 4. fails loudly unless torch.cuda.is_available().
# --cpu-smoke stops after step 2 and checks only that torch imports (for machines without CUDA).
# shellcheck source=scripts/lab_pc/common.sh
. "$(dirname -- "$0")/common.sh"
parse_smoke "$@"
SHA=${1:-}
case "$SHA" in ""|--cpu-smoke) die "usage: setup.sh COMMIT_SHA [--cpu-smoke]" ;; esac
command -v uv >/dev/null 2>&1 || die "uv not found: install it with  curl -LsSf https://astral.sh/uv/install.sh | sh"
cd "$REPO"

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  die "the working tree has local changes; commit or stash them first"
fi
if ! git cat-file -e "$SHA^{commit}" 2>/dev/null; then
  say "fetching $SHA"
  git fetch --quiet origin
fi
git checkout --quiet --detach "$SHA"
say "repository at $(git rev-parse HEAD)"

uv sync --frozen --all-packages --extra gpu

if [ "$CPU_SMOKE" -eq 1 ]; then
  "$PY" -c "import torch; print('torch', torch.__version__, '(CPU smoke: CUDA not required)')"
  say "OK: setup done (--cpu-smoke)"
  exit 0
fi

command -v nvidia-smi >/dev/null 2>&1 || die "nvidia-smi not found: the NVIDIA driver is needed"
uv pip install --python "$PY" --torch-backend auto --reinstall-package torch "torch==$TORCH_VERSION"
"$PY" - <<'PYEOF'
import sys

import torch

if not torch.cuda.is_available():
    sys.exit(f"FAIL: torch {torch.__version__} does not see a CUDA device; check the driver "
             "(nvidia-smi) and run setup.sh again")
print(f"torch {torch.__version__}, CUDA {torch.version.cuda}, device {torch.cuda.get_device_name(0)}")
import bitsandbytes  # noqa: F401  (fails here, not mid-run, if the 4-bit kernels are missing)
print(f"bitsandbytes {bitsandbytes.__version__}")
PYEOF
say "OK: setup done. Do not use 'uv run' or 'uv sync' from now on: they reinstall CPU torch."
