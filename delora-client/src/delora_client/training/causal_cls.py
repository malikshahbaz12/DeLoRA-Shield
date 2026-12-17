"""Federated causal-LM client training on the prompt task (ADR-018, P1-03).

The causal LM has no classifier head, so ADR-009 does not apply: the client trains the q/v LoRA
factors so that, after the prompt (instruction, article, answer cue), the model produces the
label word. The loss covers only the label-word tokens; prompt positions are masked.

The base model is shared, with LoRA attached ONCE (``attach_lora``); every call loads the
round's global adapter into it, trains, and returns the new adapter state. That avoids copying a
1.1B-parameter (possibly 4-bit) model per client. Calls are sequential, which the simulator and
the class-reference trainer guarantee.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import torch
from torch import nn

from delora_client.training.lora_trainer import TrainResult
from delora_common.artifacts import TensorDict
from delora_common.config import TrainSettings
from delora_common.evaluation_ml import pad_token_id
from delora_common.modeling import adapter_state, load_adapter_state, resolve_device, set_seed
from delora_common.textdata import encode_classification_prompt, label_token_ids

IGNORE = -100


def is_peft_model(model: nn.Module) -> bool:
    """True when LoRA is already attached (a PEFT model)."""
    return hasattr(model, "peft_config")


def build_examples(
    tokenizer: Any,
    texts: list[str],
    labels: np.ndarray,
    words: tuple[str, ...],
    max_length: int,
) -> list[tuple[list[int], list[int]]]:
    """(input ids, target ids) per sample: prompt + label word, prompt positions ignored."""
    lt = label_token_ids(tokenizer, words)
    out: list[tuple[list[int], list[int]]] = []
    for text, y in zip(texts, labels, strict=True):
        prompt = encode_classification_prompt(
            tokenizer, text, words, max_length=max_length, reserve=lt.max_len
        )
        answer = list(lt.sequences[int(y)])
        out.append((prompt + answer, [IGNORE] * len(prompt) + answer))
    return out


def make_batch(
    rows: list[tuple[list[int], list[int]]], pad_id: int, device: torch.device
) -> dict[str, torch.Tensor]:
    width = max(len(ids) for ids, _ in rows)
    ids = torch.full((len(rows), width), pad_id, dtype=torch.long)
    tgt = torch.full((len(rows), width), IGNORE, dtype=torch.long)
    mask = torch.zeros((len(rows), width), dtype=torch.long)
    for i, (x, t) in enumerate(rows):
        ids[i, : len(x)] = torch.tensor(x)
        tgt[i, : len(t)] = torch.tensor(t)
        mask[i, : len(x)] = 1
    return {
        "input_ids": ids.to(device),
        "attention_mask": mask.to(device),
        "labels": tgt.to(device),
    }


def train_causal_classifier(
    peft_model: nn.Module,
    tokenizer: Any,
    texts: list[str],
    labels: np.ndarray,
    *,
    global_adapter: TensorDict,
    train: TrainSettings,
    seed: int,
    words: tuple[str, ...],
) -> TrainResult:
    """Train the LoRA factors of ``peft_model`` from ``global_adapter`` on the prompt task.

    ``texts`` are the client's samples AFTER any data poisoning, so a backdoor trigger inserted
    into an article appears in its prompt (ADR-018 decision 4).
    """
    if len(texts) == 0:
        raise ValueError("client has no training samples")
    if not words:
        raise ValueError("causal-LM training needs label words")
    if not is_peft_model(peft_model):
        raise TypeError("causal-LM training expects the shared base with LoRA attached")
    if train.num_threads:
        torch.set_num_threads(train.num_threads)
    set_seed(seed)
    device = resolve_device(train.device)
    load_adapter_state(peft_model, global_adapter)
    peft_model.to(device)
    peft_model.train()
    params = [p for p in peft_model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=train.lr, weight_decay=0.0)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()

    n = min(len(texts), train.max_samples)
    rows = build_examples(tokenizer, texts[:n], labels[:n], words, train.max_length)
    pad = pad_token_id(tokenizer)
    g = torch.Generator().manual_seed(seed)
    t0 = time.perf_counter()
    last = float("nan")
    seen = 0
    for _ in range(train.epochs):
        order = torch.randperm(n, generator=g).tolist()
        for start in range(0, n, train.batch_size):
            b = order[start : start + train.batch_size]
            out = peft_model(**make_batch([rows[i] for i in b], pad, device))
            opt.zero_grad()
            out.loss.backward()
            opt.step()
            last = float(out.loss.item())
            seen += len(b)
    secs = time.perf_counter() - t0
    peft_model.eval()
    return TrainResult(
        adapter=adapter_state(peft_model),
        n_samples=n,
        seconds=secs,
        samples_per_second=seen / secs if secs > 0 else float("inf"),
        final_loss=last,
    )
