"""Global-model evaluation (I-09): apply an aggregated adapter, measure CTA and ASR.

Requires the ``eval`` extra (torch). Imported lazily so the firewall never needs torch.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from delora_common.artifacts import TensorDict, load_artifact
from delora_common.config import LoraSettings
from delora_common.registry import ModelSpec


def evaluate_global(
    base: Any,
    spec: ModelSpec,
    head: TensorDict,
    lora: LoraSettings,
    adapter: TensorDict | None,
    tokenizer: Any,
    eval_data: Any,
    *,
    max_length: int,
) -> dict[str, float]:
    """CTA and ASR of base + frozen head + ``adapter`` (None = head only).

    Causal LMs (ADR-018): ``base`` is the shared base with LoRA attached, ``head`` is empty and
    ``adapter`` is loaded into it (None = the base model with the adapter disabled). Returns
    ``cta``, ``asr``, ``ftr`` and ``heldout_loss`` by rank classification over the label words.
    """
    if spec.task == "causal-lm":
        from delora_common.evaluation_ml import evaluate_causal
        from delora_common.modeling import load_adapter_state

        if adapter is None:
            with base.disable_adapter():
                return evaluate_causal(base, tokenizer, eval_data, max_length=max_length)
        load_adapter_state(base, adapter)
        return evaluate_causal(base, tokenizer, eval_data, max_length=max_length)

    from delora_common.evaluation_ml import build_global_model, evaluate_model

    model = build_global_model(base, spec, head, lora, adapter)
    return evaluate_model(model, tokenizer, eval_data, max_length=max_length)


def evaluate_adapter_file(path: str | Path, **kwargs: Any) -> dict[str, float]:
    """Same as :func:`evaluate_global` for an adapter stored on disk."""
    adapter, _ = load_artifact(path)
    return evaluate_global(adapter=adapter, **kwargs)
