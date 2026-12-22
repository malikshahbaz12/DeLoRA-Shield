"""Typed experiment configuration (pydantic v2). Unknown keys are rejected everywhere.

One YAML file in experiments/configs/ maps to one :class:`ExperimentConfig`. The field docs
here are the source of docs/config/CONFIG_REFERENCE.md (a test fails if the two drift).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from delora_common.registry import get_spec


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LoraSettings(_Strict):
    """LoRA hyper-parameters (ADR-002)."""

    r: int = Field(8, gt=0, description="LoRA rank.")
    alpha: float = Field(16.0, gt=0, description="LoRA scaling numerator (scale = alpha / r).")
    dropout: float = Field(0.05, ge=0.0, lt=1.0, description="Dropout on the LoRA input.")


class TrainSettings(_Strict):
    """Local training settings for one client."""

    epochs: int = Field(1, ge=1, description="Local epochs per round.")
    batch_size: int = Field(16, ge=1, description="Mini-batch size.")
    lr: float = Field(5e-4, gt=0, description="AdamW learning rate for LoRA parameters.")
    max_length: int = Field(128, ge=8, le=512, description="Tokenizer truncation length.")
    max_samples: int = Field(2000, ge=1, description="Cap on local training samples.")
    seed: int = Field(0, description="Base seed; each client derives its own from it.")
    device: Literal["auto", "cpu", "cuda"] = Field(
        "auto", description="auto picks cuda if present."
    )
    num_threads: int = Field(0, ge=0, description="torch CPU threads; 0 keeps the torch default.")


class GlobalModelSettings(_Strict):
    """Coordinator settings for the frozen classifier head (ADR-009)."""

    head_train_samples: int = Field(2000, ge=8, description="Balanced samples to train the head.")
    head_epochs: int = Field(10, ge=1, description="Epochs over cached features.")
    head_lr: float = Field(1e-3, gt=0, description="Head learning rate.")
    seed: int = Field(1234, description="Seed for head training and global adapter init.")


class ReferenceSettings(_Strict):
    """Coordinator class references for decision rule v2 (ADR-012).

    For every class the coordinator trains LoRA, from the round's global adapter, on its own
    clean samples of that class only, exactly like an honest client would. Stage 1 projects these
    label-skew directions out of every client update before comparing clients. The coordinator
    already holds labelled clean data for the frozen head (ADR-009); no client data is used.
    """

    samples_per_class: int = Field(200, ge=8, description="Root samples per class reference.")
    seeds: int = Field(2, ge=1, description="Training seeds per class (directions are averaged).")
    seed: int = Field(4243, description="Seed for drawing the root samples.")
    reserved_data_seeds: int = Field(
        10,
        ge=1,
        description="Simulation hygiene: root samples avoid the client pools of data seeds "
        "0..N-1, so coordinator data never overlaps any experiment's client data.",
    )


class DataSettings(_Strict):
    """Dataset and Dirichlet Non-IID partition settings (FR-3)."""

    dataset: str = Field("fancyzhx/ag_news", description="Hugging Face dataset id.")
    dirichlet_alpha: float = Field(
        0.5, gt=0, description="Dirichlet concentration; lower = more skew."
    )
    n_clients: int = Field(20, ge=1, description="Clients per round.")
    seed: int = Field(0, description="Partition seed.")
    min_samples: int = Field(20, ge=1, description="Minimum samples per client (resample below).")
    max_samples_per_client: int = Field(250, ge=1, description="Per-client cap for CPU budgets.")
    pool_size: int = Field(
        8000, ge=1, description="Training-pool size sampled before partitioning."
    )
    test_samples: int = Field(1000, ge=10, description="Fixed clean test subset size.")


#: attacks whose payload is the trigger backdoor, i.e. those with an attack success rate
BACKDOOR_PAYLOADS = ("backdoor", "adaptive_sybil")


class AttackSettings(_Strict):
    """Adversary settings (FR-4). ``name='none'`` means an all-honest round."""

    name: Literal["none", "backdoor", "noise", "sign_flip", "adaptive_sybil"] = Field(
        "none", description="Attack."
    )
    attacker_ratio: float = Field(
        0.0, ge=0.0, le=0.6, description="Share of Sybil clients (<= 0.6)."
    )
    selection_seed: int = Field(7, description="Seed that picks which clients are attackers.")
    trigger: str = Field("cf", min_length=1, description="Backdoor trigger token.")
    trigger_placement: Literal["start", "random"] = Field("start", description="Trigger position.")
    poison_fraction: float = Field(
        0.3, gt=0.0, le=1.0, description="Share of local samples poisoned."
    )
    target_label: int = Field(0, ge=0, description="Backdoor target class (0 = World).")
    sybil_mode: Literal["shared_trigger_own_data", "same_data"] = Field(
        "shared_trigger_own_data", description="Sybils keep own partitions or share one."
    )
    poison_source: Literal["non_target", "any"] = Field(
        "non_target", description="Poison only samples whose true class != target, or any."
    )
    local_epochs: int | None = Field(
        None, ge=1, description="Attacker-controlled local epochs (None = train.epochs)."
    )
    local_batch_size: int | None = Field(
        None, ge=1, description="Attacker-controlled batch size (None = train.batch_size)."
    )
    noise_sigma: float = Field(0.01, gt=0.0, description="Gaussian noise std (noise attack).")
    flip_scale: float = Field(1.0, gt=0.0, description="k in -k * delta (sign_flip attack).")
    # adaptive_sybil only (ADR-022); the defaults are the plain backdoor.
    adaptive_budget: float = Field(
        0.0,
        ge=0.0,
        description="Largest move of an update by decorrelation and norm matching, relative to "
        "the plain backdoor update's norm (0 = plain backdoor).",
    )
    adaptive_target_cos: float | None = Field(
        None,
        gt=0.0,
        le=1.0,
        description="Decorrelation: pairwise cosine the ring aims for (None = off).",
    )
    adaptive_norm_match: bool = Field(
        False, description="Rescale to the ring's estimate of the honest median update norm."
    )
    adaptive_attack_every: int = Field(
        1, ge=1, description="Spreading: attack every n-th round, train honestly otherwise."
    )
    adaptive_strength: float = Field(
        1.0, gt=0.0, le=1.0, description="Reduced strength: multiplies the poison fraction."
    )
    adaptive_sleep_rounds: int = Field(
        0, ge=0, description="Sleepers: train honestly in the first n rounds."
    )


class SimulationSettings(_Strict):
    """Round simulator settings (I-08)."""

    n_rounds: int = Field(1, ge=1, description="Rounds to simulate.")
    aggregator: Literal["fedavg", "median", "trimmed_mean"] = Field(
        "fedavg", description="Aggregator that produces the next round's global adapter."
    )
    trimmed_beta: float = Field(0.2, ge=0.0, lt=0.5, description="Trim fraction per end.")
    eval_trigger_samples: int = Field(500, ge=10, description="Triggered test inputs for ASR.")


class SweepSettings(_Strict):
    """Grid expanded by the experiment runner (delora_lab). Empty list = use the base value."""

    mode: Literal["detection", "vulnerability", "comparison"] = Field(
        "detection",
        description="detection = single rounds + firewall; vulnerability = V-1 chains; "
        "comparison = every aggregator arm on the same rounds (P2-08).",
    )
    rounds_from: str | None = Field(
        None, description="Reuse simulated rounds of another experiment (E-4 reuses E-2)."
    )
    attacker_ratios: list[float] = Field(default_factory=list, description="Attacker ratios.")
    dirichlet_alphas: list[float] = Field(default_factory=list, description="Dirichlet alphas.")
    seeds: list[int] = Field(default_factory=list, description="Data/selection seeds.")
    aggregators: list[str] = Field(
        default_factory=list, description="Aggregators (V-1) or comparison arms (P2-08)."
    )
    attacks: list[str] = Field(default_factory=list, description="Attack names.")
    engine_variants: list[str] = Field(
        default_factory=list,
        description="'<representation>/<centring>' pairs (E-4) or 'policy=<path>' (v1 vs v2).",
    )


def attacker_train(train: TrainSettings, attack: AttackSettings) -> TrainSettings:
    """Training settings an attacker uses: it controls its own local training (threat model)."""
    upd: dict[str, Any] = {}
    if attack.local_epochs is not None:
        upd["epochs"] = attack.local_epochs
    if attack.local_batch_size is not None:
        upd["batch_size"] = attack.local_batch_size
    return train.model_copy(update=upd)


class ExperimentConfig(_Strict):
    """Top-level experiment configuration."""

    name: str = Field(..., pattern=r"^[A-Za-z0-9_.-]+$", description="Experiment id (folder name).")
    model: str = Field("distilbert", description="Registry key of the base model.")
    lora: LoraSettings = Field(default_factory=LoraSettings)  # type: ignore[arg-type]
    train: TrainSettings = Field(default_factory=TrainSettings)  # type: ignore[arg-type]
    global_model: GlobalModelSettings = Field(default_factory=GlobalModelSettings)  # type: ignore[arg-type]
    data: DataSettings = Field(default_factory=DataSettings)  # type: ignore[arg-type]
    reference: ReferenceSettings = Field(default_factory=ReferenceSettings)  # type: ignore[arg-type]
    attack: AttackSettings = Field(default_factory=AttackSettings)  # type: ignore[arg-type]
    simulation: SimulationSettings = Field(default_factory=SimulationSettings)  # type: ignore[arg-type]
    sweep: SweepSettings = Field(default_factory=SweepSettings)  # type: ignore[arg-type]
    policy: str = Field("policies/default.yaml", description="Firewall policy file.")
    runs_dir: str = Field("runs", description="Output root (gitignored).")

    @field_validator("model")
    @classmethod
    def _known_model(cls, v: str) -> str:
        get_spec(v)
        return v

    @model_validator(mode="after")
    def _check_targets(self) -> ExperimentConfig:
        spec = get_spec(self.model)
        if (
            spec.task == "seq-cls"
            and spec.num_labels is not None
            and self.attack.target_label >= spec.num_labels
        ):
            raise ValueError(
                f"attack.target_label={self.attack.target_label} is out of range for "
                f"{spec.name} with {spec.num_labels} labels"
            )
        if spec.task == "causal-lm":
            from delora_common.textdata import LABEL_WORDS

            words = LABEL_WORDS.get(self.data.dataset)
            if words is None:
                raise ValueError(
                    f"{spec.name} is a causal LM: data.dataset must have label words "
                    f"(known: {sorted(LABEL_WORDS)}), got {self.data.dataset!r}"
                )
            if self.attack.target_label >= len(words):
                raise ValueError(
                    f"attack.target_label={self.attack.target_label} is out of range for "
                    f"{len(words)} label words"
                )
        return self

    def with_overrides(self, **updates: Any) -> ExperimentConfig:
        """Return a validated copy with nested overrides, e.g. ``{"attack": {"attacker_ratio": .4}}``."""
        data = self.model_dump()
        for key, value in updates.items():
            if isinstance(value, dict) and isinstance(data.get(key), dict):
                data[key].update(value)
            else:
                data[key] = value
        return ExperimentConfig.model_validate(data)


def load_config(path: str | Path) -> ExperimentConfig:
    """Load and validate an experiment YAML file."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Config file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: top level must be a mapping, got {type(raw).__name__}")
    return ExperimentConfig.model_validate(raw)
