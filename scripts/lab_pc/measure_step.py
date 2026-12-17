"""P1-01: measure TinyLlama QLoRA training on this GPU (run by scripts/lab_pc, P1-12).

    .venv/bin/python scripts/lab_pc/measure_step.py [--out DIR] [--cpu-smoke]

Times real optimiser steps of the federated client trainer (``training/causal_cls.py``: AG News
prompt task, loss on the label word only, 4-bit NF4 base on CUDA), then:

* seconds per step (mean, standard deviation, min, max) over ``--steps`` steps after
  ``--warmup`` unmeasured ones, with CUDA synchronised around each step;
* peak GPU memory (``torch.cuda.max_memory_allocated``) and the GPU's total memory;
* rank-classification evaluation seconds per prompt (``evaluate_causal``), which every round
  pays for its test set;
* the adapter delta saved as safetensors, its size in bytes, and Stage 0 run on it with the
  TinyLlama policy (pass or the reasons);
* library versions, GPU name, driver CUDA build and wall time.

Outputs ``<out>/measure.json``, ``<out>/manifest.json`` (``delora_common.manifest``) and
``<out>/adapter/client-measure.safetensors``. Nothing here is estimated: every number is read
from this run. ``--cpu-smoke`` runs the same code on llama-tiny on CPU (validates the script).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from importlib.metadata import version
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=REPO / "runs" / "_lab_pc" / "p1_01_measure")
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--max-length", type=int, default=256)
    ap.add_argument("--eval-prompts", type=int, default=64)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cpu-smoke", action="store_true")
    a = ap.parse_args(argv)
    t_wall = time.perf_counter()

    import numpy as np
    import torch

    from delora_client.training.causal_cls import build_examples, make_batch
    from delora_client.training.delta import adapter_delta
    from delora_common.artifacts import build_metadata, save_artifact
    from delora_common.config import LoraSettings
    from delora_common.evaluation_ml import EvalData, evaluate_causal, pad_token_id
    from delora_common.hashing import sha256_file
    from delora_common.manifest import build_manifest, environment, write_manifest
    from delora_common.modeling import (
        adapter_state,
        attach_lora,
        load_causal_base,
        load_tokenizer,
        set_seed,
    )
    from delora_common.policy import load_policy
    from delora_common.registry import get_spec
    from delora_common.textdata import (
        label_token_ids,
        label_words,
        load_text_classification,
        sample_indices,
    )
    from delora_engine.firewall.stage0_validate import validate_update

    if a.cpu_smoke:
        model, policy_file, device = "llama-tiny", "experiments/lab/llama_tiny_policy.yaml", "cpu"
        a.steps, a.warmup, a.max_length, a.eval_prompts = 3, 1, 96, 8
    else:
        model, policy_file, device = "tinyllama", "policies/tinyllama.yaml", "cuda"
        if not torch.cuda.is_available():
            print("error: no CUDA device; run scripts/lab_pc/setup.sh first", file=sys.stderr)
            return 2
    dev = torch.device(device)
    spec = get_spec(model)
    lora = LoraSettings.model_validate({})  # registry defaults: r=8, alpha=16 (ADR-002)
    dataset = "fancyzhx/ag_news"
    words = label_words(dataset)
    set_seed(a.seed)

    t0 = time.perf_counter()
    tok = load_tokenizer(spec)
    peft = attach_lora(load_causal_base(spec, dev), spec, lora)
    if device == "cpu":
        peft.to(dev)
    t_load = time.perf_counter() - t0
    g0 = adapter_state(peft)

    train = load_text_classification(dataset, "train")
    n = a.batch_size * (a.steps + a.warmup)
    idx = sample_indices(len(train), n, a.seed)
    sub = train.subset(idx)
    rows = build_examples(tok, sub.texts, sub.labels, words, a.max_length)
    pad = pad_token_id(tok)
    params = [p for p in peft.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=5e-4, weight_decay=0.0)
    peft.train()
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()

    def sync() -> None:
        if device == "cuda":
            torch.cuda.synchronize()

    times: list[float] = []
    tokens = 0
    for step in range(a.warmup + a.steps):
        batch = make_batch(rows[step * a.batch_size : (step + 1) * a.batch_size], pad, dev)
        sync()
        ts = time.perf_counter()
        out = peft(**batch)
        opt.zero_grad()
        out.loss.backward()
        opt.step()
        sync()
        if step >= a.warmup:
            times.append(time.perf_counter() - ts)
            tokens += int(batch["attention_mask"].sum())
    peak = int(torch.cuda.max_memory_allocated()) if device == "cuda" else 0
    peft.eval()

    test = load_text_classification(dataset, "test")
    ev = EvalData(
        test.subset(sample_indices(len(test), a.eval_prompts, a.seed + 1)), None, 0, words
    )
    sync()
    te = time.perf_counter()
    metrics = evaluate_causal(peft, tok, ev, max_length=a.max_length)
    sync()
    eval_s = time.perf_counter() - te

    delta = adapter_delta(adapter_state(peft), g0)
    adir = a.out / "adapter"
    meta = build_metadata(
        delta,
        client_id="client-measure",
        round_id="round-000",
        model_spec=spec.name,
        lora_r=lora.r,
        lora_alpha=lora.alpha,
        n_samples=n,
    )
    path = save_artifact(adir / "client-measure.safetensors", delta, meta)
    policy = load_policy(REPO / policy_file)
    s0 = validate_update(
        path,
        round_id="round-000",
        policy=policy,
        declared_sha256={"client-measure": sha256_file(path)},
    )

    gpu: dict[str, object] = {
        "device": device,
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
    }
    if device == "cuda":
        props = torch.cuda.get_device_properties(0)
        gpu.update(name=props.name, total_memory_bytes=int(props.total_memory))
    result = {
        "model": spec.name,
        "hf_id": spec.hf_id,
        "quantisation": "nf4-4bit-double-quant" if device == "cuda" else "fp32",
        "lora": lora.model_dump(),
        "batch_size": a.batch_size,
        "max_length": a.max_length,
        "label_scoring": label_token_ids(tok, words).mode,
        "steps_measured": len(times),
        "warmup_steps": a.warmup,
        "seconds_per_step": {
            "mean": statistics.fmean(times),
            "stdev": statistics.stdev(times) if len(times) > 1 else 0.0,
            "min": min(times),
            "max": max(times),
        },
        "tokens_per_second": tokens / sum(times),
        "peak_gpu_memory_bytes": peak,
        "load_seconds": t_load,
        "eval_prompts": a.eval_prompts,
        "eval_seconds_per_prompt": eval_s / a.eval_prompts,
        "eval_metrics_after_measure_steps": metrics,
        "adapter_bytes": path.stat().st_size,
        "adapter_parameters": int(sum(int(np.prod(v.shape)) for v in delta.values())),
        "stage0": {"policy": policy_file, "passed": s0.ok, "reasons": s0.reasons},
        "gpu": gpu,
        "versions": {
            p: version(p)
            for p in ("torch", "transformers", "peft", "accelerate", "bitsandbytes", "datasets")
            if _installed(p)
        },
        "wall_seconds": time.perf_counter() - t_wall,
        "cpu_smoke": a.cpu_smoke,
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "measure.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    write_manifest(
        a.out / "manifest.json",
        build_manifest(
            kind="p1_01_measurement",
            config={"model": spec.name, "batch_size": a.batch_size, "max_length": a.max_length},
            seeds={"measure": a.seed},
            artifacts={"measure": a.out / "measure.json", "adapter": path},
            timing={"wall": result["wall_seconds"]},
            results={"environment": {**environment(), **gpu}},
        ),
    )
    sps = result["seconds_per_step"]
    print(
        f"{spec.name}: {sps['mean']:.3f} s/step (sd {sps['stdev']:.3f}, n={len(times)}), "
        f"peak {peak / 2**30:.2f} GiB, adapter {result['adapter_bytes']} bytes, "
        f"Stage 0 {'PASS' if s0.ok else 'FAIL ' + str(s0.reasons)}"
    )
    print(f"wrote {a.out / 'measure.json'} and {a.out / 'manifest.json'}")
    return 0 if s0.ok else 1


def _installed(pkg: str) -> bool:
    try:
        version(pkg)
    except Exception:
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
