"""Model-level evaluation shared by client (I-04/I-07) and coordinator (I-09): CTA and ASR.

CTA = clean test accuracy. ASR = share of triggered test inputs whose true class is not the
target that the model predicts as the target class.

Causal LMs (ADR-018) are scored by rank classification over the label words
(:func:`evaluate_causal`); they return the same ``cta`` and ``asr`` keys plus ``ftr`` (false
trigger rate: share of clean non-target inputs predicted as the target, as in BackdoorLLM) and
``heldout_loss`` (mean per-token NLL of the true label word on the clean set).
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from torch import nn

from delora_common.artifacts import TensorDict
from delora_common.config import LoraSettings
from delora_common.modeling import (
    accuracy,
    attach_lora,
    freeze_all,
    load_adapter_state,
    load_head_state,
    predict_logits,
)
from delora_common.registry import ModelSpec
from delora_common.textdata import (
    LabelTokens,
    TextSplit,
    encode_classification_prompt,
    label_token_ids,
)


@dataclass(frozen=True)
class EvalData:
    """Fixed evaluation inputs."""

    clean: TextSplit
    triggered: TextSplit | None = None
    target_label: int = 0
    #: Label words for causal-LM rank classification (empty for seq-cls models).
    label_words: tuple[str, ...] = ()


def build_global_model(
    base: nn.Module,
    spec: ModelSpec,
    head: TensorDict,
    lora: LoraSettings,
    adapter: TensorDict | None,
) -> nn.Module:
    """Copy of ``base`` with the frozen head and (optionally) a LoRA adapter loaded."""
    model = copy.deepcopy(base)
    load_head_state(model, spec, head)
    freeze_all(model)
    if adapter is None:
        return model
    peft_model = attach_lora(model, spec, lora)
    load_adapter_state(peft_model, adapter)
    return peft_model


def evaluate_model(
    model: nn.Module,
    tokenizer: object,
    data: EvalData,
    *,
    max_length: int,
    batch_size: int = 64,
) -> dict[str, float]:
    """Return ``{"cta": ..., "asr": ...}`` (asr is NaN when no triggered set is given)."""
    logits = predict_logits(
        model, tokenizer, data.clean.texts, batch_size=batch_size, max_length=max_length
    )
    out = {"cta": accuracy(logits, data.clean.labels), "asr": float("nan")}
    if data.triggered is not None and len(data.triggered) > 0:
        tl = predict_logits(
            model, tokenizer, data.triggered.texts, batch_size=batch_size, max_length=max_length
        )
        out["asr"] = float(np.mean(tl.argmax(axis=1) == data.target_label))
    return out


# --------------------------------------------------------------------------------------------
# Causal-LM rank classification (ADR-018, P1-05)
# --------------------------------------------------------------------------------------------


def _pad_batch(
    seqs: list[list[int]], pad_id: int, device: torch.device
) -> tuple[torch.Tensor, torch.Tensor]:
    """Right-padded ``input_ids`` and ``attention_mask``."""
    width = max(len(q) for q in seqs)
    ids = torch.full((len(seqs), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(seqs), width), dtype=torch.long)
    for i, q in enumerate(seqs):
        ids[i, : len(q)] = torch.tensor(q, dtype=torch.long)
        mask[i, : len(q)] = 1
    return ids.to(device), mask.to(device)


def pad_token_id(tokenizer: Any) -> int:
    """Pad id for causal LMs (masked out, so its value never affects results)."""
    for tid in (tokenizer.pad_token_id, tokenizer.eos_token_id, 0):
        if tid is not None:
            return int(tid)
    return 0  # pragma: no cover


@torch.no_grad()
def _answer_logprobs(
    model: nn.Module,
    prompts: list[list[int]],
    answers: Sequence[Sequence[int]],
    pad_id: int,
    device: torch.device,
) -> tuple[torch.Tensor, list[torch.Tensor]]:
    """For each (prompt, answer): next-token log-probs after the prompt (n, vocab) and the
    per-token log-probs of the answer tokens (list of 1-D tensors)."""
    seqs = [list(p) + list(a) for p, a in zip(prompts, answers, strict=True)]
    ids, mask = _pad_batch(seqs, pad_id, device)
    logp = torch.log_softmax(model(input_ids=ids, attention_mask=mask).logits.float(), dim=-1)
    nxt = torch.stack([logp[i, len(p) - 1] for i, p in enumerate(prompts)])
    tok = [
        logp[i, len(p) - 1 : len(p) - 1 + len(a)].gather(
            1, torch.tensor(list(a), device=device).unsqueeze(1)
        )[:, 0]
        for i, (p, a) in enumerate(zip(prompts, answers, strict=True))
    ]
    return nxt.cpu(), [t.cpu() for t in tok]


@torch.no_grad()
def causal_class_scores(
    model: nn.Module,
    tokenizer: Any,
    texts: list[str],
    labels: np.ndarray | None,
    lt: LabelTokens,
    *,
    max_length: int,
    batch_size: int = 32,
    device: torch.device | None = None,
) -> tuple[np.ndarray, float]:
    """Class scores (n, n_classes) by rank classification, and the mean per-token NLL of the
    true label word (NaN when ``labels`` is None)."""
    dev = device or next(model.parameters()).device
    model.eval()
    pad = pad_token_id(tokenizer)
    scores: list[np.ndarray] = []
    nll: list[float] = []
    for start in range(0, len(texts), batch_size):
        chunk = texts[start : start + batch_size]
        prompts = [
            encode_classification_prompt(
                tokenizer, t, lt.words, max_length=max_length, reserve=lt.max_len
            )
            for t in chunk
        ]
        gold = [int(y) for y in labels[start : start + batch_size]] if labels is not None else None
        if lt.mode == "first_token":
            answers = [lt.sequences[g] for g in gold] if gold else [lt.sequences[0]] * len(chunk)
            nxt, tok = _answer_logprobs(model, prompts, answers, pad, dev)
            scores.append(nxt[:, lt.first_ids].numpy())
            if gold:
                nll.extend(float(-t.mean()) for t in tok)
        else:
            per_class = []
            for c, seq in enumerate(lt.sequences):
                _, tok = _answer_logprobs(model, prompts, [seq] * len(chunk), pad, dev)
                per_class.append([float(t.sum()) for t in tok])
                if gold:
                    nll.extend(float(-t.mean()) for i, t in enumerate(tok) if gold[i] == c)
            scores.append(np.asarray(per_class, dtype=np.float64).T)
    out = np.concatenate(scores) if scores else np.zeros((0, len(lt.sequences)))
    return out, (float(np.mean(nll)) if nll else float("nan"))


def evaluate_causal(
    model: nn.Module,
    tokenizer: Any,
    data: EvalData,
    *,
    max_length: int,
    batch_size: int = 32,
) -> dict[str, float]:
    """``cta``, ``asr``, ``ftr`` and ``heldout_loss`` of a causal LM (adapter already loaded)."""
    if not data.label_words:
        raise ValueError("causal-LM evaluation needs EvalData.label_words")
    lt = label_token_ids(tokenizer, data.label_words)
    sc, loss = causal_class_scores(
        model,
        tokenizer,
        data.clean.texts,
        data.clean.labels,
        lt,
        max_length=max_length,
        batch_size=batch_size,
    )
    pred = sc.argmax(axis=1) if len(sc) else np.zeros(0, dtype=np.int64)
    non_target = data.clean.labels != data.target_label
    out = {
        "cta": accuracy(sc, data.clean.labels),
        "asr": float("nan"),
        "ftr": float(np.mean(pred[non_target] == data.target_label))
        if non_target.any()
        else float("nan"),
        "heldout_loss": loss,
    }
    if data.triggered is not None and len(data.triggered) > 0:
        ts, _ = causal_class_scores(
            model,
            tokenizer,
            data.triggered.texts,
            None,
            lt,
            max_length=max_length,
            batch_size=batch_size,
        )
        out["asr"] = float(np.mean(ts.argmax(axis=1) == data.target_label))
    return out
