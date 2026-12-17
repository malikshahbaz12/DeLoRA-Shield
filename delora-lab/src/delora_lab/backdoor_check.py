"""I-07 acceptance: one backdoored client vs an honest client trained on the SAME data.

    python -m delora_lab.backdoor_check --config experiments/configs/i07_backdoor.yaml

Reports CTA and ASR of (a) head only, (b) honest adapter, (c) backdoored adapter, and writes
runs/<name>/results.json + manifest.json.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from delora_client.attacks import make_attack
from delora_client.setup import build_setup
from delora_client.training.lora_trainer import TrainResult, train_lora
from delora_common.config import TrainSettings, attacker_train, load_config
from delora_common.manifest import build_manifest, write_manifest
from delora_engine.evaluation.global_eval import evaluate_global


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    t0 = time.perf_counter()
    s = build_setup(cfg)
    local = s.data.train.subset(s.data.parts[0])

    def fit(texts: list[str], labels: np.ndarray, train: TrainSettings) -> TrainResult:
        return train_lora(
            s.base_with_head,
            s.spec,
            s.tokenizer,
            texts,
            labels,
            global_adapter=s.global0,
            lora=cfg.lora,
            train=train,
            seed=cfg.train.seed,
            label_words=s.eval_data.label_words,
        )

    honest = fit(local.texts, local.labels, cfg.train)
    atk = make_attack(cfg.attack.model_copy(update={"name": "backdoor"}))
    ptexts, plabels, stats = atk.poison_data(
        local.texts, local.labels, np.random.default_rng(cfg.train.seed)
    )
    bad = fit(ptexts, plabels, attacker_train(cfg.train, cfg.attack))
    ev = {"max_length": cfg.train.max_length}
    res = {
        "head_only": evaluate_global(
            s.base, s.spec, s.head, cfg.lora, None, s.tokenizer, s.eval_data, **ev
        ),
        "honest": evaluate_global(
            s.base, s.spec, s.head, cfg.lora, honest.adapter, s.tokenizer, s.eval_data, **ev
        ),
        "backdoored": evaluate_global(
            s.base, s.spec, s.head, cfg.lora, bad.adapter, s.tokenizer, s.eval_data, **ev
        ),
        "local_samples": len(local),
        "poisoned_samples": stats["poisoned"],
        "train_seconds": {"honest": honest.seconds, "backdoored": bad.seconds},
        "attack": cfg.attack.model_dump(),
    }
    out = Path(cfg.runs_dir) / cfg.name
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    write_manifest(
        out / "manifest.json",
        build_manifest(
            kind="i07_backdoor_check",
            config=cfg.model_dump(mode="json"),
            seeds={"train": cfg.train.seed, "data": cfg.data.seed},
            artifacts={"results": out / "results.json"},
            timing={"wall": time.perf_counter() - t0},
            results=res,
        ),
    )
    print(json.dumps({k: res[k] for k in ("head_only", "honest", "backdoored")}, indent=2))


if __name__ == "__main__":
    main()
