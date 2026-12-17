"""Coordinator class references for Stage 1 decision rule v2 (ADR-012).

Non-IID honest clients look alike because clients that share a dominant class move the adapter in
that class's direction (the label-skew confounder, THREAT_MODEL). The coordinator already holds a
small labelled clean dataset (it trains the frozen head, ADR-009), so it can estimate those
directions itself: for each class it trains LoRA from the round's global adapter on root samples
of that class only, with the honest clients' training settings. Stage 1 then removes the span of
these directions from every client update before comparing clients; what remains shared between
clients (for example a common trigger) is not explained by label skew.

Output layout (cached per global adapter and settings, reused by every round that starts from the
same global adapter)::

    runs/_shared/reference/<model>-<key>/class-<c>-s<k>.safetensors   (kind = coordinator_reference)

Raw data never leaves this module (NFR-2): only adapter deltas are written.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

import numpy as np

from delora_client.training.delta import adapter_delta
from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_common.config import ExperimentConfig
from delora_common.hashing import sha256_json, tensors_content_hash
from delora_common.logging_utils import get_logger
from delora_common.registry import get_spec
from delora_common.textdata import PROMPT_VERSION, TextSplit, label_words, sample_indices

log = get_logger("client.reference")

REFERENCE_KIND: Final = "coordinator_reference"


def reference_key(cfg: ExperimentConfig, global_adapter: TensorDict) -> str:
    """Cache key: global adapter content + every setting that changes the references.

    Causal LMs (ADR-018) add the prompt-template version and label words, since both change
    what a class reference learns. Seq-cls keys are unchanged.
    """
    payload: dict[str, Any] = {
        "model": cfg.model,
        "global_adapter": tensors_content_hash(global_adapter),
        "reference": cfg.reference.model_dump(),
        "lora": cfg.lora.model_dump(),
        "train": cfg.train.model_dump(exclude={"seed", "device", "num_threads"}),
        "dataset": cfg.data.dataset,
        "pool_size": cfg.data.pool_size,
    }
    if get_spec(cfg.model).task == "causal-lm":
        payload["prompt"] = {
            "version": PROMPT_VERSION,
            "words": list(label_words(cfg.data.dataset)),
        }
    return sha256_json(payload)[:16]


def class_count(cfg: ExperimentConfig) -> int:
    """Number of classes: the head size for seq-cls models, the label words for causal LMs."""
    spec = get_spec(cfg.model)
    if spec.task == "causal-lm":
        return len(label_words(cfg.data.dataset))
    if spec.num_labels is None or spec.num_labels < 2:
        raise ValueError(f"class references need a classification model, got {spec.name}")
    return spec.num_labels


def reference_dir(cfg: ExperimentConfig, global_adapter: TensorDict) -> Path:
    """Folder that holds (or will hold) the class references for this global adapter."""
    return (
        Path(cfg.runs_dir)
        / "_shared"
        / "reference"
        / f"{cfg.model}-{reference_key(cfg, global_adapter)}"
    )


def root_indices(cfg: ExperimentConfig, train: TextSplit, label: int) -> np.ndarray:
    """Coordinator root samples of one class, disjoint from every reserved client pool."""
    ref = cfg.reference
    available = np.ones(len(train), dtype=bool)
    for data_seed in range(max(ref.reserved_data_seeds, cfg.data.seed + 1)):
        available[sample_indices(len(train), cfg.data.pool_size, data_seed)] = False
    idx = np.flatnonzero(available & (train.labels == label))
    rng = np.random.default_rng(ref.seed + label)
    if len(idx) < ref.samples_per_class:
        raise ValueError(
            f"class {label}: only {len(idx)} root samples available, "
            f"reference.samples_per_class={ref.samples_per_class}"
        )
    return np.sort(rng.choice(idx, size=ref.samples_per_class, replace=False))


def reference_complete(folder: Path, n_classes: int, seeds: int) -> bool:
    return (folder / "info.json").exists() and all(
        (folder / f"class-{c}-s{k}.safetensors").exists()
        for c in range(n_classes)
        for k in range(seeds)
    )


def ensure_class_references(
    cfg: ExperimentConfig,
    global_adapter: TensorDict,
    *,
    setup_factory: Any = None,
) -> Path:
    """Return the class-reference folder for ``global_adapter``, training it if missing.

    Args:
        setup_factory: zero-argument callable returning an object with ``spec``, ``tokenizer``,
            ``base_with_head`` and ``data.train`` (an ``ExperimentSetup``). Called only when the
            references are not cached, so scoring existing rounds never loads the model.
    """
    from delora_client.training.lora_trainer import train_lora

    folder = reference_dir(cfg, global_adapter)
    spec = get_spec(cfg.model)
    n_classes = class_count(cfg)
    words = label_words(cfg.data.dataset) if spec.task == "causal-lm" else ()
    if reference_complete(folder, n_classes, cfg.reference.seeds):
        return folder
    if setup_factory is None:
        from delora_client.setup import build_setup

        def setup_factory() -> Any:
            return build_setup(cfg)

    s = setup_factory()
    folder.mkdir(parents=True, exist_ok=True)
    info: dict[str, Any] = {"classes": {}, "settings": cfg.reference.model_dump()}
    for c in range(n_classes):
        idx = root_indices(cfg, s.data.train, c)
        sub = s.data.train.subset(idx)
        for k in range(cfg.reference.seeds):
            res = train_lora(
                s.base_with_head,
                s.spec,
                s.tokenizer,
                list(sub.texts),
                sub.labels,
                global_adapter=global_adapter,
                lora=cfg.lora,
                train=cfg.train,
                seed=cfg.reference.seed + 100 * c + k,
                label_words=words,
            )
            delta = adapter_delta(res.adapter, global_adapter)
            meta = build_metadata(
                delta,
                client_id="coordinator",
                round_id=f"reference-class-{c}",
                model_spec=spec.name,
                lora_r=cfg.lora.r,
                lora_alpha=cfg.lora.alpha,
                n_samples=len(idx),
                kind=REFERENCE_KIND,
            )
            save_artifact(folder / f"class-{c}-s{k}.safetensors", delta, meta)
            info["classes"][f"{c}-s{k}"] = {
                "n": len(idx),
                "seconds": res.seconds,
                "final_loss": res.final_loss,
                "root_indices_sha256": sha256_json([int(i) for i in idx]),
            }
            log.info("class reference trained", extra={"class": c, "seed": k, "s": res.seconds})
    (folder / "info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return folder


def install_for_round(cfg: ExperimentConfig, round_dir: str | Path) -> Path:
    """Ensure the class references for a round's global adapter and copy them into
    ``<round_dir>/reference`` (the firewall's default location). Returns that folder."""
    import shutil

    from delora_common.artifacts import load_artifact

    rdir = Path(round_dir)
    g_in, _ = load_artifact(rdir / "global_in.safetensors")
    src = ensure_class_references(cfg, g_in)
    dst = rdir / "reference"
    dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.iterdir()):
        shutil.copy2(p, dst / p.name)
    return dst


def main(argv: list[str] | None = None) -> None:
    """CLI: python -m delora_client.training.reference --config <yaml> --round <round_dir>"""
    import argparse

    from delora_common.config import load_config

    ap = argparse.ArgumentParser(description="Coordinator class references (ADR-012).")
    ap.add_argument("--config", required=True)
    ap.add_argument("--round", required=True, help="round folder containing global_in.safetensors")
    args = ap.parse_args(argv)
    print(install_for_round(load_config(args.config), args.round))


if __name__ == "__main__":
    main()
