---
title: Environment setup
status: accepted
owner: Waqar
version: 1.2.0
last_updated: 2026-12-27
applies_to: v0.4.0
---

# Environment: from bare Ubuntu (or WSL2) to a running demo

Target machine: Intel i5-8250U, 16 GB RAM, no CUDA GPU, Ubuntu 22.04/24.04 natively or under
WSL2 on Windows. Everything runs on CPU; GPU work (QLoRA, TinyLlama) is on Colab, see
[COLAB.md](COLAB.md).

## 1. WSL2 (Windows only)

```powershell
wsl --install -d Ubuntu-24.04
```

Then, inside Ubuntu, **clone into the Linux filesystem** (`~/...`), not under `/mnt/c/...`:
file access across the Windows boundary is 5-20x slower and makes model loading crawl.
Optionally cap WSL memory in `%UserProfile%\.wslconfig`:

```ini
[wsl2]
memory=12GB
processors=4
```

## 2. System packages

```bash
sudo apt update && sudo apt install -y git make curl build-essential
```

## 3. uv (Python and package manager)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env      # or open a new shell
uv --version
```

uv downloads Python 3.11 itself (pinned in `.python-version`); the system Python is not used.

## 4. Clone and install

```bash
git clone https://github.com/malikshahbaz12/DeLoRA-Shield.git
cd DeLoRA-Shield
make setup      # uv sync --frozen --all-packages (CPU torch) + pre-commit hooks
make test       # fast test suite, CPU only
```

`uv.lock` pins every package. torch comes from the PyTorch CPU index, so no CUDA libraries
are downloaded. bitsandbytes is only in the `gpu` extra of `delora-client` and is never
installed by `make setup`.

## 5. First real run

```bash
make baseline   # downloads DistilBERT (~270 MB) and AG News (~30 MB) once, into HF_HOME
make demo       # 10-client round, firewall, verdict table (under 15 min once cached)
```

Set `HF_HOME` to move the cache, e.g. to a bigger disk: export it, or set it in `.env` (copied
from `.env.example`) and load that with `set -a; . ./.env; set +a`. `.env` is not loaded
automatically; every variable is listed in [CONFIGURATION](../ops/CONFIGURATION.md).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `uv: command not found` | `~/.local/bin` not on PATH | `source ~/.local/bin/env` or add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` |
| `requires-python` / wrong Python version | system Python used | run through `uv run ...` / `make`; uv installs 3.11 from `.python-version` |
| pip tries to download `nvidia-*` packages | torch resolved from PyPI instead of the CPU index | use `uv sync --frozen` (the lock pins `torch==...+cpu` from `download.pytorch.org/whl/cpu`) |
| `externally-managed-environment` | installing into system Python with pip | never `pip install` globally; use uv |
| `No space left on device` | venv (~1.5 GB) + HF cache (~0.4 GB) + runs/ | free ~5 GB; move `HF_HOME`; `rm -rf runs/<old experiment>` |
| very slow file access in WSL2 | repo under `/mnt/c` | clone under `~/` |
| training much slower than the CHANGELOG numbers | thermal throttling or other load | close browsers; set `train.num_threads` (4 on an i5-8250U) |
| `OSError: ... fancyzhx/ag_news` | offline / HF hub blocked | first run needs internet; later runs use the cache |
| slow PyPI downloads | network | uv resumes; re-run `make setup` |
| a test or a run stands still when it loads a tokenizer | transformers asks Hugging Face for a list of files and waits a long time when it does not answer | with the models in the cache: `HF_HUB_OFFLINE=1 make test` |

## Changelog

- 1.2.0 (2026-12-27): what to do when Hugging Face does not answer.
- 1.1.0 (2026-12-11): `.env` is loaded by hand; link to CONFIGURATION (I-27).
- 1.0.0 (2026-12-10): initial setup guide for uv + Python 3.11 + CPU torch.
