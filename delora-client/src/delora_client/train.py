"""Single-client LoRA baseline on CPU (I-04).

    python -m delora_client.train --config experiments/configs/m1_baseline.yaml

Evaluates (a) the frozen base with the coordinator's head only and (b) base + trained adapter
on the fixed AG News test subset, and writes a run manifest under runs/<name>/.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from delora_client.setup import build_setup
from delora_client.training.lora_trainer import train_lora
from delora_common.artifacts import build_metadata, save_artifact
from delora_common.config import load_config
from delora_common.evaluation_ml import build_global_model, evaluate_model
from delora_common.logging_utils import get_logger
from delora_common.manifest import build_manifest, write_manifest
from delora_common.registry import get_spec

log = get_logger("client.train")


def main(argv: list[str] | None = None) -> dict[str, float]:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    if get_spec(cfg.model).task != "seq-cls":
        raise SystemExit(
            f"{cfg.model} is a causal LM: this M1 baseline is for seq-cls models; use "
            "python -m delora_lab.federated (ADR-018)"
        )
    t0 = time.perf_counter()
    s = build_setup(cfg)
    assert s.globals.head_path is not None  # seq-cls models always have a head
    t_setup = time.perf_counter() - t0
    local = s.data.train.subset(s.data.parts[0])

    res = train_lora(
        s.base_with_head,
        s.spec,
        s.tokenizer,
        local.texts,
        local.labels,
        global_adapter=s.global0,
        lora=cfg.lora,
        train=cfg.train,
        seed=cfg.train.seed,
    )
    out_dir = Path(cfg.runs_dir) / cfg.name
    meta = build_metadata(
        res.adapter,
        client_id="client-00",
        round_id="baseline",
        model_spec=s.spec.name,
        lora_r=cfg.lora.r,
        lora_alpha=cfg.lora.alpha,
        n_samples=res.n_samples,
        kind="global_adapter",
    )
    adapter_path = save_artifact(out_dir / "client-00_adapter.safetensors", res.adapter, meta)

    head_only = build_global_model(s.base, s.spec, s.head, cfg.lora, None)
    with_adapter = build_global_model(s.base, s.spec, s.head, cfg.lora, res.adapter)
    ev = {"max_length": cfg.train.max_length}
    a = evaluate_model(head_only, s.tokenizer, s.eval_data, **ev)
    b = evaluate_model(with_adapter, s.tokenizer, s.eval_data, **ev)
    results = {
        "cta_head_only": a["cta"],
        "cta_with_adapter": b["cta"],
        "train_samples": res.n_samples,
        "train_seconds": res.seconds,
        "samples_per_second": res.samples_per_second,
        "final_loss": res.final_loss,
        "test_samples": len(s.eval_data.clean),
        "head_info": s.globals.info,
    }
    manifest = build_manifest(
        kind="m1_baseline",
        config=cfg.model_dump(mode="json"),
        seeds={"train": cfg.train.seed, "data": cfg.data.seed, "head": cfg.global_model.seed},
        artifacts={"adapter": adapter_path, "head": s.globals.head_path},
        timing={"setup": t_setup, "train": res.seconds, "total": time.perf_counter() - t0},
        results=results,
    )
    write_manifest(out_dir / "manifest.json", manifest)
    print(json.dumps({k: v for k, v in results.items() if k != "head_info"}, indent=2))
    return {"cta_head_only": a["cta"], "cta_with_adapter": b["cta"]}


if __name__ == "__main__":
    main()
