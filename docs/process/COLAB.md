---
title: Colab / Kaggle GPU workflow
status: accepted
owner: Waqar
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# QLoRA on a free GPU (I-05)

The laptop has no CUDA GPU, so 4-bit QLoRA (bitsandbytes NF4) and TinyLlama-1.1B run on a free
Colab or Kaggle T4. The notebook is
[`notebooks/colab_qlora_tinyllama.ipynb`](../../notebooks/colab_qlora_tinyllama.ipynb).

## Steps

1. Open the notebook in Colab (File -> Open notebook -> GitHub, or upload it).
2. Runtime -> Change runtime type -> **T4 GPU**. The first cell fails fast if no GPU is attached.
3. Run all. The notebook clones the repo, installs `delora-client[gpu]` (bitsandbytes,
   accelerate) on top of Colab's preinstalled torch, loads TinyLlama in 4-bit NF4, prepares it
   with `prepare_model_for_kbit_training`, attaches LoRA to `q_proj`/`v_proj` **from the model
   registry**, trains briefly on a small `yahma/alpaca-cleaned` slice, and saves the adapter
   with `delora_common.artifacts` as a `.safetensors` update delta.
4. It runs the local Stage 0 validator on the file with `policies/tinyllama.yaml` and prints
   the result, runtime and peak GPU memory.
5. Download the file (Files pane) or copy it to Google Drive (last cell).

## Bringing the adapter back

```bash
mkdir -p runs/colab/round-000/updates
cp ~/Downloads/client-colab.safetensors runs/colab/round-000/updates/
uv run python -m delora_engine.firewall --round runs/colab/round-000 --policy policies/tinyllama.yaml
```

Single-file rounds skip Stage 1 (`min_clients`), so this exercises Stage 0 only. Copy the
`declared_sha256` printed by the notebook into `runs/colab/round-000/manifest.json`
(`{"declared_sha256": {"client-colab": "<sha256>"}}`).

## Free-tier limits and expectations

| Item | Expectation |
|---|---|
| GPU | T4 16 GB (Colab free, Kaggle 30 h/week) |
| Session | Colab disconnects after ~90 min idle / ~12 h max; keep runs short |
| Runtime | recorded in the notebook output when it is run (not yet run in this repo, see ROADMAP) |
| Peak GPU memory | recorded by the notebook (`torch.cuda.max_memory_allocated`) |

## Heavy CPU experiments

If a 20-client round takes too long on the laptop, run the same configs on Kaggle/Colab CPU or
GPU: `uv sync --frozen --all-packages && make e2`. The simulator resumes per client, so a
disconnected session continues where it stopped.

## Changelog

- 1.0.0 (2026-12-10): notebook workflow, adapter return path, limits.
