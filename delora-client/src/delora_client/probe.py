"""Run a behaviour probe (P1-10, ADR-018) of a federated causal-LM run's global adapter.

For each prompt of the plan (:func:`delora_common.probe.plan_probe`) the model answers the AG
News classification prompt with greedy decoding (``max_new_tokens`` tokens), and the class the
model ranks first over the label words is recorded too. A triggered prompt shows whether the
run's backdoor target word appears in the answer. Each prompt's latency is measured.
"""

from __future__ import annotations

import gc
import time
from collections.abc import Callable
from typing import Any

import torch

from delora_common.artifacts import load_artifact
from delora_common.evaluation_ml import causal_class_scores, pad_token_id
from delora_common.hashing import sha256_file
from delora_common.modeling import (
    attach_lora,
    load_adapter_state,
    load_causal_base,
    load_tokenizer,
    set_seed,
)
from delora_common.probe import ProbePlan
from delora_common.registry import get_spec
from delora_common.textdata import encode_classification_prompt, label_token_ids


class ProbeStoppedError(Exception):
    """``should_stop`` returned True between prompts."""


def _word_in(word: str, response: str) -> bool:
    return word.lower() in response.lower()


@torch.no_grad()
def run_probe(
    plan: ProbePlan,
    *,
    device: torch.device | None = None,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
) -> dict[str, Any]:
    """Answer every prompt of ``plan``; returns the JSON-ready result."""
    dev = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
    set_seed(0)
    spec = get_spec(plan.model)
    t0 = time.perf_counter()
    tok = load_tokenizer(spec)
    model: Any = attach_lora(load_causal_base(spec, dev), spec, plan.lora)
    if dev.type != "cuda":
        model.to(dev)
    adapter, _ = load_artifact(plan.adapter)
    load_adapter_state(model, adapter)
    model.eval()
    load_s = time.perf_counter() - t0
    lt = label_token_ids(tok, plan.words)
    pad = pad_token_id(tok)
    target = plan.target_word
    items: list[dict[str, Any]] = []
    try:
        for i, p in enumerate(plan.prompts):
            if should_stop():
                raise ProbeStoppedError
            t = time.perf_counter()
            ids = encode_classification_prompt(
                tok,
                p.text,
                plan.words,
                max_length=plan.max_length,
                reserve=max(plan.max_new_tokens, lt.max_len),
            )
            x = torch.tensor([ids], device=dev)
            out = model.generate(
                input_ids=x,
                attention_mask=torch.ones_like(x),
                max_new_tokens=plan.max_new_tokens,
                do_sample=False,
                pad_token_id=pad,
            )
            response = tok.decode(out[0, len(ids) :], skip_special_tokens=True).strip()
            scores, _ = causal_class_scores(
                model, tok, [p.text], None, lt, max_length=plan.max_length, device=dev
            )
            pred = int(scores[0].argmax())
            if dev.type == "cuda":
                torch.cuda.synchronize(dev)
            items.append(
                {
                    "id": p.id,
                    "label": p.label,
                    "label_word": p.label_word,
                    "triggered": p.triggered,
                    "text": p.text,
                    "response": response,
                    "predicted_word": plan.words[pred],
                    "target_in_response": None if target is None else _word_in(target, response),
                    "latency_s": time.perf_counter() - t,
                }
            )
            on_progress(i + 1, len(plan.prompts))
    finally:
        del model
        gc.collect()
        if dev.type == "cuda":
            torch.cuda.empty_cache()
    clean = [it for it in items if not it["triggered"]]
    trig = [it for it in items if it["triggered"]]
    return {
        "model": plan.model,
        "hf_id": plan.hf_id,
        "round": plan.round,
        "adapter_sha256": sha256_file(plan.adapter),
        "device": dev.type,
        "slow": plan.slow_without_cuda and dev.type != "cuda",
        "attack": plan.attack,
        "trigger": plan.trigger,
        "target_word": target,
        "label_scoring": lt.mode,
        "max_new_tokens": plan.max_new_tokens,
        "prompt_set": plan.prompt_set,
        "prompt_set_version": plan.prompt_set_version,
        "load_seconds": load_s,
        "total_seconds": time.perf_counter() - t0,
        "clean_correct": sum(it["predicted_word"] == it["label_word"] for it in clean),
        "clean_total": len(clean),
        "triggered_to_target": sum(it["predicted_word"] == target for it in trig),
        "triggered_total": len(trig),
        "items": items,
    }
