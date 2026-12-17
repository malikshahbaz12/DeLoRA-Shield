"""Local LoRA training for one client (FR-1, FR-2, I-04).

The client receives the frozen global model (encoder + head, ADR-009) and the current global
adapter, trains ONLY the q/v LoRA factors on its private data, and returns the new adapter
state. Raw data never leaves this function (NFR-2); only adapter tensors are returned.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from torch import nn

from delora_common.artifacts import TensorDict
from delora_common.config import LoraSettings, TrainSettings
from delora_common.modeling import (
    adapter_state,
    attach_lora,
    load_adapter_state,
    resolve_device,
    set_seed,
)
from delora_common.registry import ModelSpec


@dataclass(frozen=True)
class TrainResult:
    """Output of one local training run."""

    adapter: TensorDict
    n_samples: int
    seconds: float
    samples_per_second: float
    final_loss: float


def train_lora(
    base_with_head: nn.Module,
    spec: ModelSpec,
    tokenizer: Any,
    texts: list[str],
    labels: np.ndarray,
    *,
    global_adapter: TensorDict,
    lora: LoraSettings,
    train: TrainSettings,
    seed: int,
    label_words: tuple[str, ...] = (),
) -> TrainResult:
    """Train a LoRA adapter starting from ``global_adapter``.

    Args:
        base_with_head: frozen model with the coordinator's head loaded; it is deep-copied,
            never modified.
        texts, labels: the client's local samples (already capped/poisoned by the caller).
        seed: per-client seed (data order and LoRA dropout).
        label_words: causal-LM models only (ADR-018): the prompt task's label words. For those
            models ``base_with_head`` is the shared base with LoRA attached and training is
            delegated to :func:`delora_client.training.causal_cls.train_causal_classifier`.
    """
    if spec.task == "causal-lm":
        from delora_client.training.causal_cls import train_causal_classifier

        return train_causal_classifier(
            base_with_head,
            tokenizer,
            texts,
            labels,
            global_adapter=global_adapter,
            train=train,
            seed=seed,
            words=label_words,
        )
    if len(texts) == 0:
        raise ValueError("client has no training samples")
    if train.num_threads:
        torch.set_num_threads(train.num_threads)
    set_seed(seed)
    device = resolve_device(train.device)
    model = attach_lora(copy.deepcopy(base_with_head), spec, lora)
    load_adapter_state(model, global_adapter)
    model.to(device)
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=train.lr, weight_decay=0.0)

    n = min(len(texts), train.max_samples)
    y_all = torch.as_tensor(labels[:n], dtype=torch.long)
    g = torch.Generator().manual_seed(seed)
    t0 = time.perf_counter()
    last = float("nan")
    seen = 0
    for _ in range(train.epochs):
        order = torch.randperm(n, generator=g).tolist()
        for start in range(0, n, train.batch_size):
            b = order[start : start + train.batch_size]
            enc = tokenizer(
                [texts[i] for i in b],
                padding=True,
                truncation=True,
                max_length=train.max_length,
                return_tensors="pt",
            ).to(device)
            out = model(**enc, labels=y_all[b].to(device))
            opt.zero_grad()
            out.loss.backward()
            opt.step()
            last = float(out.loss.item())
            seen += len(b)
    secs = time.perf_counter() - t0
    model.eval()
    return TrainResult(
        adapter=adapter_state(model),
        n_samples=n,
        seconds=secs,
        samples_per_second=seen / secs if secs > 0 else float("inf"),
        final_loss=last,
    )
