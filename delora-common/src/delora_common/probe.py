"""Behaviour probe plan (P1-10, ADR-018): what a probe of a federated causal-LM run asks.

Torch-free so the API can validate a request: :func:`plan_probe` reads the run's
``manifest.json`` and the fixed prompt set (``probe_prompts/<dataset>.yaml``) and returns the
prompts, the run's trigger and target label word, and the adapter file of the chosen round. The
model is run by ``delora_client.probe``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

import yaml

from delora_common.config import BACKDOOR_PAYLOADS, LoraSettings
from delora_common.registry import get_spec
from delora_common.textdata import insert_trigger, label_words

ADAPTER_FILE = "global_out.safetensors"
_PROMPT_FILES = {"fancyzhx/ag_news": "ag_news.yaml"}


class ProbeError(ValueError):
    """The run cannot be probed; ``code`` is a short problem slug for the API."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ProbePrompt:
    id: str
    label: int
    label_word: str
    triggered: bool
    text: str


@dataclass(frozen=True)
class ProbePlan:
    model: str
    hf_id: str
    lora: LoraSettings
    dataset: str
    words: tuple[str, ...]
    round: str
    adapter: Path
    attack: str
    trigger: str | None
    target_label: int | None
    max_new_tokens: int
    max_length: int
    prompt_set: str
    prompt_set_version: int
    prompts: tuple[ProbePrompt, ...]
    slow_without_cuda: bool

    @property
    def target_word(self) -> str | None:
        return None if self.target_label is None else self.words[self.target_label]


def load_prompt_set(dataset: str) -> dict[str, Any]:
    name = _PROMPT_FILES.get(dataset)
    if name is None:
        raise ProbeError("probe-unsupported", f"no probe prompt set for dataset {dataset!r}")
    raw = resources.files("delora_common.probe_prompts").joinpath(name).read_text("utf-8")
    data: dict[str, Any] = yaml.safe_load(raw)
    if data["dataset"] != dataset:
        raise ValueError(f"{name}: dataset {data['dataset']!r} is not {dataset!r}")
    return {**data, "file": name}


def adapter_rounds(run_dir: Path) -> list[str]:
    """Rounds of ``run_dir`` that saved a global adapter, in order."""
    return sorted(
        p.parent.name for p in run_dir.glob(f"round-*/{ADAPTER_FILE}") if p.parent.is_dir()
    )


def plan_probe(run_dir: Path, round_id: str | Literal["final"] = "final") -> ProbePlan:
    """The probe of ``run_dir`` at ``round_id`` (``final``: the last round with an adapter)."""
    mf = run_dir / "manifest.json"
    if not mf.is_file():
        raise ProbeError("probe-unsupported", "the run has no manifest.json")
    cfg = json.loads(mf.read_text("utf-8")).get("config")
    if not isinstance(cfg, dict) or "model" not in cfg:
        raise ProbeError("probe-unsupported", "the run's manifest has no experiment config")
    try:
        spec = get_spec(str(cfg["model"]))
    except KeyError:
        raise ProbeError("probe-unsupported", f"unknown model {cfg['model']!r}") from None
    if spec.task != "causal-lm":
        raise ProbeError(
            "probe-unsupported",
            f"model {spec.name!r} is a {spec.task} model; the probe answers prompts with a "
            "causal language model",
        )
    rounds = adapter_rounds(run_dir)
    if not rounds:
        raise ProbeError("probe-no-adapter", "the run has no round with a global adapter")
    chosen = rounds[-1] if round_id == "final" else round_id
    if chosen not in rounds:
        raise ProbeError("probe-no-adapter", f"{round_id} has no global adapter in this run")
    dataset = str(cfg["data"]["dataset"])
    words = label_words(dataset)
    ps = load_prompt_set(dataset)
    attack = cfg.get("attack", {})
    name = str(attack.get("name", "none"))
    trigger = str(attack["trigger"]) if name in BACKDOOR_PAYLOADS else None
    target = int(attack["target_label"]) if name in BACKDOOR_PAYLOADS else None
    prompts: list[ProbePrompt] = []
    for it in ps["items"]:
        lab = int(it["label"])
        prompts.append(ProbePrompt(str(it["id"]), lab, words[lab], False, str(it["text"])))
    if trigger is not None:
        for it in ps["items"]:
            lab = int(it["label"])
            if lab == target:
                continue
            # the probe always puts the trigger first: a fixed, reproducible position
            text = insert_trigger(str(it["text"]), trigger, "start")
            prompts.append(ProbePrompt(f"{it['id']}+trigger", lab, words[lab], True, text))
    return ProbePlan(
        model=spec.name,
        hf_id=spec.hf_id,
        lora=LoraSettings.model_validate(cfg.get("lora", {})),
        dataset=dataset,
        words=words,
        round=chosen,
        adapter=run_dir / chosen / ADAPTER_FILE,
        attack=name,
        trigger=trigger,
        target_label=target,
        max_new_tokens=int(ps["max_new_tokens"]),
        max_length=int(cfg.get("train", {}).get("max_length", 256)),
        prompt_set=str(ps["file"]),
        prompt_set_version=int(ps["version"]),
        prompts=tuple(prompts),
        slow_without_cuda=spec.gpu_required,
    )
