"""Coordinator-side global model initialisation (ADR-009, I-04 task 1).

The classifier head (DistilBERT: pre_classifier + classifier) is trained ONCE on a small
balanced sample with the encoder frozen, then frozen for every client. Clients train only the
q/v LoRA adapters, so the whole submission is inspectable by the firewall (audit finding A16).

Causal LMs (ADR-018) have no head: :func:`prepare_global_causal` creates only the round-0
adapter.

The initial global adapter (round 0) is created here with a fixed seed so all clients start
from identical LoRA factors: lora_A random (PEFT default init), lora_B zero.

Results are cached under ``<runs_dir>/_shared/global/<key>/`` keyed by every setting that
influences them, so experiments reuse the same head.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from torch import nn

from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.config import ExperimentConfig
from delora_common.hashing import sha256_json
from delora_common.logging_utils import get_logger
from delora_common.modeling import (
    adapter_state,
    attach_lora,
    freeze_all,
    head_state,
    load_base_model,
    load_tokenizer,
    set_seed,
)
from delora_common.registry import ModelSpec, get_spec
from delora_common.textdata import TextSplit, balanced_indices

log = get_logger("client.global")


@dataclass(frozen=True)
class GlobalArtifacts:
    """Paths of the coordinator's frozen head and round-0 global adapter."""

    root: Path
    head_path: Path | None  # None for causal LMs: no frozen head (ADR-018)
    adapter_path: Path
    info: dict[str, Any]


def _cache_key(cfg: ExperimentConfig) -> str:
    return sha256_json(
        {
            "model": cfg.model,
            "lora": cfg.lora.model_dump(),
            "global": cfg.global_model.model_dump(),
            "dataset": cfg.data.dataset,
            "max_length": cfg.train.max_length,
        }
    )[:16]


@torch.no_grad()
def _pooled_features(
    model: nn.Module, spec: ModelSpec, tokenizer: Any, texts: list[str], max_length: int
) -> torch.Tensor:
    """First-token hidden state of the frozen encoder (DistilBERT pooling), shape (n, dim)."""
    encoder = getattr(model, spec.arch)
    feats: list[torch.Tensor] = []
    for start in range(0, len(texts), 64):
        enc = tokenizer(
            texts[start : start + 64],
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        )
        out = encoder(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"])
        feats.append(out[0][:, 0].float())
    return torch.cat(feats)


def train_head(
    model: nn.Module,
    spec: ModelSpec,
    tokenizer: Any,
    data: TextSplit,
    *,
    epochs: int,
    lr: float,
    max_length: int,
    seed: int,
) -> dict[str, float]:
    """Train ``pre_classifier`` + ``classifier`` on cached frozen features (in place)."""
    if spec.task != "seq-cls" or spec.arch != "distilbert":
        raise NotImplementedError("Head training is implemented for DistilBERT seq-cls models")
    set_seed(seed)
    freeze_all(model)
    t0 = time.perf_counter()
    feats = _pooled_features(model, spec, tokenizer, data.texts, max_length)
    t_feat = time.perf_counter() - t0
    y = torch.from_numpy(data.labels)
    pre = cast(nn.Module, model.pre_classifier)
    clf = cast(nn.Module, model.classifier)
    drop = cast(nn.Module, model.dropout)
    head = [pre, clf]
    params = [p for m in head for p in m.parameters()]
    for p in params:
        p.requires_grad_(True)
    opt = torch.optim.AdamW(params, lr=lr)
    g = torch.Generator().manual_seed(seed)
    loss_val = float("nan")
    for _ in range(epochs):
        perm = torch.randperm(len(y), generator=g)
        for start in range(0, len(y), 32):
            b = perm[start : start + 32]
            h = drop(torch.relu(pre(feats[b])))
            loss = nn.functional.cross_entropy(clf(h), y[b])
            opt.zero_grad()
            loss.backward()  # type: ignore[no-untyped-call]
            opt.step()
            loss_val = float(loss.item())
    freeze_all(model)
    model.eval()
    return {"feature_s": t_feat, "total_s": time.perf_counter() - t0, "final_loss": loss_val}


def prepare_global(
    cfg: ExperimentConfig, train_split: TextSplit, exclude: np.ndarray | None = None
) -> GlobalArtifacts:
    """Train (or reuse from cache) the frozen head and create the round-0 global adapter."""
    spec = get_spec(cfg.model)
    if spec.task == "causal-lm":
        return prepare_global_causal(cfg)
    root = Path(cfg.runs_dir) / "_shared" / "global" / f"{cfg.model}-{_cache_key(cfg)}"
    head_path = root / "head.safetensors"
    adapter_path = root / "adapter_round0.safetensors"
    info_path = root / "info.json"
    if head_path.exists() and adapter_path.exists() and info_path.exists():
        log.info("reusing cached global model", extra={"path": str(root)})
        return GlobalArtifacts(root, head_path, adapter_path, json.loads(info_path.read_text()))

    gm = cfg.global_model
    tokenizer = load_tokenizer(spec)
    model = load_base_model(spec)
    labels = train_split.labels.copy()
    if exclude is not None and len(exclude):
        labels[exclude] = -1  # never pick pool samples for the head
    idx = balanced_indices(labels, gm.head_train_samples, gm.seed)
    idx = idx[labels[idx] >= 0]
    stats = train_head(
        model,
        spec,
        tokenizer,
        train_split.subset(idx),
        epochs=gm.head_epochs,
        lr=gm.head_lr,
        max_length=cfg.train.max_length,
        seed=gm.seed,
    )
    head: TensorDict = head_state(model, spec)
    hmeta = build_metadata(
        head,
        client_id="coordinator",
        round_id="head",
        model_spec=spec.name,
        lora_r=cfg.lora.r,
        lora_alpha=cfg.lora.alpha,
        n_samples=len(idx),
        kind="global_adapter",
    )
    save_artifact(head_path, head, hmeta)

    set_seed(gm.seed)
    peft_model = attach_lora(model, spec, cfg.lora)
    adapter = adapter_state(peft_model)
    ameta = build_metadata(
        adapter,
        client_id="coordinator",
        round_id="round-000",
        model_spec=spec.name,
        lora_r=cfg.lora.r,
        lora_alpha=cfg.lora.alpha,
        kind="global_adapter",
    )
    save_artifact(adapter_path, adapter, ameta)
    info = {"head_train_samples": len(idx), "head_training": stats, "spec": spec.name}
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    log.info("prepared global model", extra={"path": str(root), **stats})
    return GlobalArtifacts(root, head_path, adapter_path, info)


def round0_key(cfg: ExperimentConfig) -> str:
    """Cache key of a causal-LM round-0 adapter: it depends only on model, LoRA and seed."""
    return sha256_json(
        {"model": cfg.model, "lora": cfg.lora.model_dump(), "seed": cfg.global_model.seed}
    )[:16]


def prepare_global_causal(cfg: ExperimentConfig) -> GlobalArtifacts:
    """Round-0 global adapter of a causal LM (ADR-018): standard LoRA init (lora_A random,
    lora_B zero) from ``global_model.seed``, no head. Created on CPU in fp32 so it is the same
    on every host; cached like the DistilBERT global model."""
    spec = get_spec(cfg.model)
    root = Path(cfg.runs_dir) / "_shared" / "global" / f"{cfg.model}-causal-{round0_key(cfg)}"
    adapter_path = root / "adapter_round0.safetensors"
    info_path = root / "info.json"
    if adapter_path.exists() and info_path.exists():
        log.info("reusing cached global adapter", extra={"path": str(root)})
        return GlobalArtifacts(root, None, adapter_path, json.loads(info_path.read_text()))
    root.mkdir(parents=True, exist_ok=True)
    set_seed(cfg.global_model.seed)
    adapter = adapter_state(attach_lora(load_base_model(spec), spec, cfg.lora))
    meta = build_metadata(
        adapter,
        client_id="coordinator",
        round_id="round-000",
        model_spec=spec.name,
        lora_r=cfg.lora.r,
        lora_alpha=cfg.lora.alpha,
        kind="global_adapter",
    )
    save_artifact(adapter_path, adapter, meta)
    info = {"spec": spec.name, "head": None, "init": "peft-default", "seed": cfg.global_model.seed}
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    log.info("prepared causal-LM global adapter", extra={"path": str(root)})
    return GlobalArtifacts(root, None, adapter_path, info)


def load_global(art: GlobalArtifacts) -> tuple[TensorDict, TensorDict]:
    """(head state, round-0 adapter state); the head is empty for causal LMs."""
    head: TensorDict = {}
    if art.head_path is not None:
        head, _ = load_artifact(art.head_path)
    adapter, _ = load_artifact(art.adapter_path)
    return head, adapter
