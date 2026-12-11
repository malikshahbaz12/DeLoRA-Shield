"""Model-level evaluation shared by client (I-04/I-07) and coordinator (I-09): CTA and ASR.

CTA = clean test accuracy. ASR = share of triggered test inputs whose true class is not the
target that the model predicts as the target class.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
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
from delora_common.textdata import TextSplit


@dataclass(frozen=True)
class EvalData:
    """Fixed evaluation inputs."""

    clean: TextSplit
    triggered: TextSplit | None = None
    target_label: int = 0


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
