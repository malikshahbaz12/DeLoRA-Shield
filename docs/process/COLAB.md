---
title: GPU workflow (lab PC, Colab fallback)
status: accepted
owner: Waqar
version: 2.3.1
last_updated: 2026-12-27
applies_to: v0.5.0
---

# GPU workflow (lab PC, Colab fallback)

The laptop has no CUDA GPU. TinyLlama-1.1B (4-bit QLoRA, ADR-018) is trained on a GPU machine,
the **lab PC**, or **Colab** (opened in VS Code with the Colab extension, or in a browser) as the
fallback. The run comes back as a zip bundle and is imported with `delora-admin import-run`; the
console shows it as a **replay** (Replay tag), never as live. Everything a GPU step needs is in
`scripts/lab_pc/` (P1-12), and the Colab notebooks call the same scripts, so both paths run the
same code at the same pinned commit.

## Why the scripts, not a plain `uv sync`

The workspace lock pins PyTorch to the CPU wheel index on Linux (`[tool.uv.sources]` in
`pyproject.toml`), so a plain `uv sync` installs `torch 2.15.0+cpu` and TinyLlama would train on
the CPU. `setup.sh` installs the locked environment and then replaces torch with the CUDA build
of the **same version**, letting uv pick the CUDA variant from the installed driver
(`uv pip install --torch-backend auto`, available in uv 0.13). From then on use
`.venv/bin/python` (the scripts do); `uv run` and `uv sync` re-sync the lock and would put the
CPU torch back. The `make` targets are safe: they see the CUDA build and run without a sync, so
`make dev` opens the console on that machine, also beside a training.

## Lab-PC checklist

| # | Command | What you should see |
|---|---|---|
| 1 | `git clone https://github.com/malikshahbaz12/DeLoRA-Shield.git && cd DeLoRA-Shield` | the repository (public, no sign-in) |
| 2 | `scripts/lab_pc/check_env.sh` | `PASS` for the GPU, driver, python3, uv, git, disk and huggingface.co; `OK: environment ready`. Missing uv: `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| 3 | `scripts/lab_pc/setup.sh <commit from the hand-over>` | `torch 2.15.0+cu…, CUDA …, device <your GPU>` and `bitsandbytes 0.50.2`; it stops with `FAIL` if CUDA is not usable |
| 4 | the hand-over's step (measurement or run) | its own `OK:` line |
| 5 | `scripts/lab_pc/pack_bundle.sh runs/<run>` (runs only) | `OK: send runs/<run>.zip` and a sha256 |

Every script accepts `--cpu-smoke`, which runs the same flow on `llama-tiny` on the CPU; that is
how the scripts are tested on the laptop (`delora-lab/tests/test_lab_pc_scripts.py`).

| Script | Does |
|---|---|
| `check_env.sh` | GPU, driver and the CUDA version it supports (`nvidia-smi`), python3, uv, git, free disk, Hugging Face reachability, and the torch build once installed |
| `setup.sh SHA` | checkout of the pinned commit (clean tree required), `uv sync --frozen --all-packages --extra gpu`, CUDA torch of the locked version, CUDA and bitsandbytes check |
| `measure_step.py` | P1-01 measurement: seconds per optimiser step, peak GPU memory, evaluation seconds per prompt, adapter size, Stage 0 with `policies/tinyllama.yaml`, versions; `measure.json` and `manifest.json` |
| `run_experiment.sh CONFIG OUTDIR` | `python -m delora_lab.federated` (P1-07) with `device: cuda`; log in `OUTDIR/logs/run.txt`, GPU state in `logs/gpu.txt`; per-round checkpoint, so the same command resumes |
| `pack_bundle.sh RUNDIR` | `RUNDIR.zip` with `bundle.json` (sha256 of every file); prints its sha256 |

### Disk

`check_env.sh` asks for 15 GB free. Measured parts: TinyLlama-1.1B-Chat-v1.0 download
2,202,470,207 bytes (2.2 GB, Hugging Face file listing); AG News cache 31 MB; the locked
environment with CPU torch 1.7 GB (778 MB of it torch). Not measured here (no CUDA host): the
CUDA torch build and its NVIDIA libraries, which are several GB; `check_env.sh` reports the real
free space after setup. A run folder grows by about 4.5 MB per client update (1,126,400 fp32
adapter parameters, plus the safetensors header) and two global adapters per round.

## Colab (fallback), including Colab inside VS Code

The notebooks `notebooks/colab_qlora_tinyllama.ipynb` (measurement) and
`notebooks/colab_federated_tinyllama.ipynb` (federated TinyLlama runs) and
`notebooks/colab_v3_distilbert.ipynb` (the 40 P2-07 DistilBERT runs, hand-over H5; no Hugging Face
login, no P1-01 dependency) clone the repository at a pinned commit and call the scripts above.

1. Open the notebook in VS Code (or upload it to colab.research.google.com).
2. **Select Kernel → Colab → New Colab Server → GPU (T4)**, and sign in with your Google account
   when the Colab extension asks. In the browser: Runtime → Change runtime type → T4 GPU.
3. Set the pinned commit in the first cell (the hand-over gives it) and **Run All**.
4. Optional but recommended for long runs: run **Colab: Mount Google Drive to Server** (command
   palette) or the browser's Drive mount; the federated notebook then writes the run folder to
   Drive, so a disconnected session resumes from Drive instead of starting over.
5. When the last cell prints `OK`, download the result: in VS Code use the Colab view's
   **Download...** on the file the cell names; in the browser use the Files pane. Put it where
   the hand-over says (`runs/_incoming/` for bundles).

| Item | Colab free tier |
|---|---|
| GPU | T4, 16 GB |
| Session | disconnects after about 90 min idle and about 12 h at most; the runner checkpoints every round, so run the same cell again to resume (from Drive if mounted) |
| Runtime and memory | measured by `measure_step.py` and written to `measure.json`; never assumed |

## Bringing results back

- **Measurement (P1-01):** `measure.json` and `manifest.json` go to
  `docs/results/manifests/p1_01/`; the numbers are recorded below by the ingest session.
- **Runs (P1-11, P2-06, P2-07):** `delora-admin import-run runs/_incoming/<run>.zip` (see
  [RUNBOOK](../ops/RUNBOOK.md)); the run appears with the Replay tag.

## Measured

Nothing measured on a GPU yet: P1-01 waits for the lab PC or Colab (hand-over
[P1-01](handover/P1-01.md)).

## Heavy CPU experiments

If a 20-client DistilBERT round is too slow on the laptop, run the same configs on another
machine: `uv sync --frozen --all-packages && make e2`. The simulator resumes per client.

## Without Colab: run queues on this computer

`scripts/lab_pc/run_queue.sh [--detach] PIN CONFIG...` runs federated configs one after another
at a pinned commit, in a git worktree at that commit, on the GPU when `nvidia-smi` exists and
otherwise on the CPU. It skips runs whose bundle is already in `runs/_incoming/` or that were
imported, resumes a stopped run, refuses to start beside a run training in the same worktree,
keeps the machine awake (`systemd-inhibit`; a laptop still sleeps when its lid is closed), packs each finished
run, copies the zip to `runs/_incoming/` and the class references to `runs/_shared/reference/`. `make p2-07-local` and `make p3-05-dev-local` call it. DistilBERT trains on a
CPU (10 to 14 minutes per 20-client round on the laptop); TinyLlama needs CUDA and is refused on
a CPU host (ADR-018), so its runs need the lab PC or another NVIDIA GPU.
`run_experiment.sh` also trains on the CPU now when there is no NVIDIA GPU.

## Changelog

- 2.3.1 (2026-12-27): measured time per round on the laptop; the queue brings the class references back.
- 2.3.0 (2026-12-23): `make` keeps the CUDA build of torch, so the console can run on the lab PC.
- 2.2.0 (2026-12-22): run queues on this computer without Colab (`run_queue.sh`, `make p2-07-local`, `make p3-05-dev-local`); `run_experiment.sh` trains on the CPU when there is no NVIDIA GPU.
- 2.1.0 (2026-12-22): P2-07 notebook `colab_v3_distilbert.ipynb`.
- 2.0.0 (2026-12-17): GPU workflow for the lab PC with `scripts/lab_pc` (P1-12): CUDA torch
  replacement, checklist, disk sizing, `--cpu-smoke`; Colab kept as the fallback, including the
  Colab extension in VS Code; results come back as bundles (P1-09).
- 1.0.0 (2026-12-10): notebook workflow, adapter return path, limits.
