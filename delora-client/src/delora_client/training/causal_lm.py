"""LoRA/QLoRA training for causal language models (TinyLlama path, I-05).

Used by the Colab notebook so the notebook holds no training logic of its own. Works on CPU
with the tiny test model and on a GPU with a 4-bit base model prepared by
``peft.prepare_model_for_kbit_training``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import torch
from torch import nn

from delora_common.config import TrainSettings
from delora_common.modeling import set_seed


@dataclass(frozen=True)
class CausalTrainResult:
    """Summary of a causal-LM LoRA run."""

    steps: int
    seconds: float
    final_loss: float
    peak_gpu_bytes: int


def alpaca_prompt(example: dict[str, str]) -> str:
    """Render one ``yahma/alpaca-cleaned`` row as a single training string."""
    inp = example.get("input") or ""
    ctx = f"\n\n### Input:\n{inp}" if inp else ""
    return f"### Instruction:\n{example['instruction']}{ctx}\n\n### Response:\n{example['output']}"


def train_causal_lora(
    peft_model: nn.Module,
    tokenizer: Any,
    texts: list[str],
    train: TrainSettings,
    *,
    seed: int,
    device: torch.device | None = None,
) -> CausalTrainResult:
    """Next-token training of the LoRA parameters only (labels = input ids, pads ignored)."""
    set_seed(seed)
    dev = device or next(p.device for p in peft_model.parameters())
    params = [p for p in peft_model.parameters() if p.requires_grad]
    if not params:
        raise ValueError("no trainable (LoRA) parameters")
    opt = torch.optim.AdamW(params, lr=train.lr)
    peft_model.train()
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    n = min(len(texts), train.max_samples)
    g = torch.Generator().manual_seed(seed)
    t0 = time.perf_counter()
    steps, last = 0, float("nan")
    for _ in range(train.epochs):
        order = torch.randperm(n, generator=g).tolist()
        for start in range(0, n, train.batch_size):
            batch = [texts[i] for i in order[start : start + train.batch_size]]
            enc = tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=train.max_length,
                return_tensors="pt",
            ).to(dev)
            labels = enc["input_ids"].clone()
            labels[enc["attention_mask"] == 0] = -100
            out = peft_model(**enc, labels=labels)
            opt.zero_grad()
            out.loss.backward()
            opt.step()
            steps += 1
            last = float(out.loss.item())
    peft_model.eval()
    peak = int(torch.cuda.max_memory_allocated()) if torch.cuda.is_available() else 0
    return CausalTrainResult(steps, time.perf_counter() - t0, last, peak)
