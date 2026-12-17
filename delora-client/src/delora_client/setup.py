"""Shared experiment setup: data, frozen global model, evaluation sets."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from torch import nn

from delora_client.simulation.round import ClientData, partition_clients
from delora_client.training.global_model import GlobalArtifacts, load_global, prepare_global
from delora_common.artifacts import TensorDict
from delora_common.config import ExperimentConfig
from delora_common.evaluation_ml import EvalData
from delora_common.hosts import training_device
from delora_common.modeling import (
    attach_lora,
    freeze_all,
    load_base_model,
    load_causal_base,
    load_head_state,
    load_tokenizer,
    resolve_device,
)
from delora_common.registry import ModelSpec, get_spec
from delora_common.textdata import (
    TextSplit,
    label_words,
    load_text_classification,
    sample_indices,
    triggered_eval_split,
)

TEST_SUBSET_SEED = 2024  # fixed: every experiment evaluates on the same test subset


@dataclass
class ExperimentSetup:
    """Objects shared by every round of an experiment."""

    cfg: ExperimentConfig
    spec: ModelSpec
    tokenizer: Any
    base: nn.Module
    base_with_head: nn.Module
    head: TensorDict
    global0: TensorDict
    globals: GlobalArtifacts
    data: ClientData
    eval_data: EvalData

    @property
    def exp_dir(self) -> Path:
        return Path(self.cfg.runs_dir) / self.cfg.name


def build_eval_data(cfg: ExperimentConfig, test: TextSplit) -> EvalData:
    """Fixed clean test subset plus triggered inputs for ASR (and label words for causal LMs)."""
    clean = test.subset(sample_indices(len(test), cfg.data.test_samples, TEST_SUBSET_SEED))
    trig = triggered_eval_split(
        test,
        trigger=cfg.attack.trigger,
        target_label=cfg.attack.target_label,
        n=cfg.simulation.eval_trigger_samples,
        seed=TEST_SUBSET_SEED + 1,
        placement=cfg.attack.trigger_placement,
    )
    words = label_words(cfg.data.dataset) if get_spec(cfg.model).task == "causal-lm" else ()
    return EvalData(
        clean=clean, triggered=trig, target_label=cfg.attack.target_label, label_words=words
    )


def build_setup(cfg: ExperimentConfig) -> ExperimentSetup:
    """Load data, partition clients, prepare (or reuse) the frozen head and round-0 adapter."""
    training_device(cfg.model, cfg.train.device)  # host rule (ADR-018): refuse before loading
    if cfg.train.num_threads:
        torch.set_num_threads(cfg.train.num_threads)
    spec = get_spec(cfg.model)
    train = load_text_classification(cfg.data.dataset, "train")
    test = load_text_classification(cfg.data.dataset, "test")
    data = partition_clients(cfg, train)
    globals_ = prepare_global(cfg, train, exclude=data.pool)
    head, global0 = load_global(globals_)
    tokenizer = load_tokenizer(spec)
    if spec.task == "causal-lm":
        # ADR-018: no head; one shared base with LoRA attached (4-bit QLoRA on CUDA). ``base``
        # and ``base_with_head`` are the same PEFT model; adapters are loaded into it per use.
        peft_model = attach_lora(
            load_causal_base(spec, resolve_device(cfg.train.device)), spec, cfg.lora
        )
        base = with_head = peft_model
    else:
        base = load_base_model(spec)
        freeze_all(base)
        with_head = copy.deepcopy(base)
        load_head_state(with_head, spec, head)
        freeze_all(with_head)
    return ExperimentSetup(
        cfg,
        spec,
        tokenizer,
        base,
        with_head,
        head,
        global0,
        globals_,
        data,
        build_eval_data(cfg, test),
    )
