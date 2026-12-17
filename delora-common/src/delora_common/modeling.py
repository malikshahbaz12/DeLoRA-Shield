"""Torch model helpers (requires the ``ml`` extra). Never imported by firewall Stage 0/1.

Conventions:
* Adapter tensors use canonical names: PEFT's saved key without the ``base_model.model.`` prefix.
* PEFT is used *without* ``task_type`` so it never adds the classifier head to
  ``modules_to_save``: the head is trained once by the coordinator and frozen (ADR-009).
"""

from __future__ import annotations

import random
from typing import Any

import numpy as np
import torch
from torch import nn

from delora_common.artifacts import TensorDict
from delora_common.config import LoraSettings
from delora_common.registry import ModelSpec

PEFT_PREFIX = "base_model.model."


def set_seed(seed: int) -> None:
    """Seed Python, NumPy and torch."""
    random.seed(seed)
    np.random.seed(seed % (2**32))
    torch.manual_seed(seed)


def resolve_device(pref: str = "auto") -> torch.device:
    """``auto`` -> cuda when available, else cpu. Never assumes CUDA exists."""
    if pref == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("device='cuda' requested but no CUDA device is available")
    if pref == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(pref)


def load_tokenizer(spec: ModelSpec) -> Any:
    """Tokenizer for ``spec`` (pad token set for LLaMA-family models)."""
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(spec.hf_id)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    return tok


def load_base_model(spec: ModelSpec, **kwargs: Any) -> nn.Module:
    """Load the base model for ``spec`` in fp32 (extra kwargs go to ``from_pretrained``)."""
    from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification

    if spec.task == "seq-cls":
        # The head is replaced by the coordinator's frozen head (ADR-009), so a checkpoint whose
        # head has a different label count is fine.
        kwargs.setdefault("ignore_mismatched_sizes", True)
        model = AutoModelForSequenceClassification.from_pretrained(
            spec.hf_id, num_labels=spec.num_labels, **kwargs
        )
    else:
        model = AutoModelForCausalLM.from_pretrained(spec.hf_id, **kwargs)
    model.eval()
    return model  # type: ignore[no-any-return]


def load_causal_base(spec: ModelSpec, device: torch.device) -> nn.Module:
    """Causal-LM base for federated training (ADR-018).

    On CUDA: 4-bit NF4 with double quantisation (QLoRA, the settings of the Colab notebook),
    compute in bfloat16 where the GPU supports it, else float16, prepared with
    ``peft.prepare_model_for_kbit_training``. Needs the ``gpu`` extra (bitsandbytes,
    accelerate). On CPU: fp32 (test models).
    """
    if spec.task != "causal-lm":
        raise ValueError(f"{spec.name} is not a causal LM")
    if device.type != "cuda":
        return load_base_model(spec)
    from peft import prepare_model_for_kbit_training
    from transformers import BitsAndBytesConfig

    compute = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=compute,
        bnb_4bit_use_double_quant=True,
    )
    index = device.index if device.index is not None else torch.cuda.current_device()
    model = load_base_model(spec, quantization_config=bnb, device_map={"": index})
    return prepare_model_for_kbit_training(model)  # type: ignore[no-any-return]


def freeze_all(model: nn.Module) -> None:
    """Set ``requires_grad=False`` on every parameter."""
    for p in model.parameters():
        p.requires_grad_(False)


def head_state(model: nn.Module, spec: ModelSpec) -> TensorDict:
    """Classifier-head parameters as float32 arrays (names relative to the base model)."""
    out: TensorDict = {}
    for name, param in model.named_parameters():
        if name.split(".")[0] in spec.head_modules:
            out[name] = param.detach().cpu().float().numpy().copy()
    if not out:
        raise ValueError(f"No head parameters found for {spec.name}; check head_modules")
    return out


def load_head_state(model: nn.Module, spec: ModelSpec, state: TensorDict) -> None:
    """Copy head parameters from ``state`` into ``model`` (strict on names and shapes)."""
    params = dict(model.named_parameters())
    expected = {n for n in params if n.split(".")[0] in spec.head_modules}
    if set(state) != expected:
        raise ValueError(f"Head state names {sorted(state)} != expected {sorted(expected)}")
    with torch.no_grad():
        for name, arr in state.items():
            params[name].copy_(torch.from_numpy(np.asarray(arr)))


def attach_lora(model: nn.Module, spec: ModelSpec, lora: LoraSettings) -> nn.Module:
    """Wrap ``model`` with LoRA on the registry's q/v modules only.

    Returns the PEFT model. Every non-LoRA parameter (encoder and head) is frozen.
    """
    from peft import LoraConfig, get_peft_model

    cfg = LoraConfig(
        r=lora.r,
        lora_alpha=lora.alpha,
        lora_dropout=lora.dropout,
        target_modules=list(spec.lora_target_modules),
        bias="none",
    )
    freeze_all(model)
    peft_model = get_peft_model(model, cfg)
    for name, p in peft_model.named_parameters():
        if p.requires_grad and "lora_" not in name:
            raise RuntimeError(f"Non-LoRA parameter is trainable: {name}")
    return peft_model  # type: ignore[no-any-return]


def adapter_state(peft_model: nn.Module) -> TensorDict:
    """Current LoRA tensors, canonical names, float32 NumPy."""
    from peft import get_peft_model_state_dict

    sd = get_peft_model_state_dict(peft_model)
    out: TensorDict = {}
    for key, value in sd.items():
        name = key[len(PEFT_PREFIX) :] if key.startswith(PEFT_PREFIX) else key
        out[name] = value.detach().cpu().float().numpy().copy()
    return out


def load_adapter_state(peft_model: nn.Module, state: TensorDict) -> None:
    """Load canonical-named LoRA tensors into ``peft_model`` (all names must be consumed)."""
    from peft import set_peft_model_state_dict

    current = adapter_state(peft_model)
    if set(current) != set(state):
        missing = sorted(set(current) - set(state))[:3]
        extra = sorted(set(state) - set(current))[:3]
        raise ValueError(f"Adapter names mismatch; missing={missing} unexpected={extra}")
    sd = {PEFT_PREFIX + k: torch.from_numpy(np.ascontiguousarray(v)) for k, v in state.items()}
    set_peft_model_state_dict(peft_model, sd)


@torch.no_grad()
def predict_logits(
    model: nn.Module,
    tokenizer: Any,
    texts: list[str],
    *,
    batch_size: int = 64,
    max_length: int = 128,
    device: torch.device | None = None,
) -> np.ndarray:
    """Logits for ``texts`` (seq-cls models), shape (n, num_labels)."""
    dev = device or torch.device("cpu")
    model.eval()
    model.to(dev)
    chunks: list[np.ndarray] = []
    for start in range(0, len(texts), batch_size):
        enc = tokenizer(
            texts[start : start + batch_size],
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        ).to(dev)
        out = model(**enc)
        chunks.append(out.logits.float().cpu().numpy())
    return np.concatenate(chunks) if chunks else np.zeros((0, 0), dtype=np.float32)


def accuracy(logits: np.ndarray, labels: np.ndarray) -> float:
    """Top-1 accuracy."""
    if len(labels) == 0:
        return float("nan")
    return float((logits.argmax(axis=1) == labels).mean())
