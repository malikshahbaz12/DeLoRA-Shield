"""Model registry (ADR-002): which layers get LoRA adapters for each supported architecture.

DistilBERT names its attention projections ``q_lin``/``v_lin``; LLaMA-family models use
``q_proj``/``v_proj`` (audit finding A2). Everything that needs layer names or shapes reads them
from here, so Stage 0 and the trainer can never disagree.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Task = Literal["seq-cls", "causal-lm"]


@dataclass(frozen=True)
class ModelSpec:
    """Static description of a supported base model.

    Attributes:
        name: registry key (used in configs and artifact metadata).
        hf_id: Hugging Face hub id.
        arch: architecture family ("distilbert" or "llama").
        task: "seq-cls" or "causal-lm".
        lora_target_modules: attention projections that receive adapters (q and v only, FR-2).
        num_labels: classifier size for seq-cls models, else None.
        n_layers: number of transformer blocks.
        layer_template: dotted path of one attention block; ``{i}`` is the layer index.
        module_dims: module -> (in_features, out_features).
        head_modules: classifier-head module names, trained once by the coordinator (ADR-009).
        gpu_required: training needs CUDA (ADR-018 host rule): Lab and Studio refuse it on a
            CPU host, and such runs reach the console only as imported runs (P1-07).
    """

    name: str
    hf_id: str
    arch: str
    task: Task
    lora_target_modules: tuple[str, ...]
    num_labels: int | None
    n_layers: int
    layer_template: str
    module_dims: dict[str, tuple[int, int]] = field(default_factory=dict)
    head_modules: tuple[str, ...] = ()
    gpu_required: bool = False
    test_only: bool = False  # random-weight models for unit tests; not offered to users

    def adapter_tensor_shapes(self, r: int) -> dict[str, tuple[int, int]]:
        """Expected adapter tensors for rank ``r``: canonical name -> shape.

        Canonical names match PEFT's saved state dict with the ``base_model.model.`` prefix
        removed, e.g. ``distilbert.transformer.layer.0.attention.q_lin.lora_A.weight``.
        lora_A has shape (r, in_features); lora_B has shape (out_features, r).
        """
        if r <= 0:
            raise ValueError(f"LoRA rank must be positive, got {r}")
        shapes: dict[str, tuple[int, int]] = {}
        for i in range(self.n_layers):
            base = self.layer_template.format(i=i)
            for module in self.lora_target_modules:
                d_in, d_out = self.module_dims[module]
                shapes[f"{base}.{module}.lora_A.weight"] = (r, d_in)
                shapes[f"{base}.{module}.lora_B.weight"] = (d_out, r)
        return shapes

    def layer_keys(self) -> list[str]:
        """Adapter layer keys (``<block>.<module>``) in canonical order."""
        return [
            f"{self.layer_template.format(i=i)}.{m}"
            for i in range(self.n_layers)
            for m in self.lora_target_modules
        ]


_REGISTRY: dict[str, ModelSpec] = {
    "distilbert": ModelSpec(
        name="distilbert",
        hf_id="distilbert-base-uncased",
        arch="distilbert",
        task="seq-cls",
        lora_target_modules=("q_lin", "v_lin"),
        num_labels=4,
        n_layers=6,
        layer_template="distilbert.transformer.layer.{i}.attention",
        module_dims={"q_lin": (768, 768), "v_lin": (768, 768)},
        head_modules=("pre_classifier", "classifier"),
    ),
    "tinyllama": ModelSpec(
        name="tinyllama",
        hf_id="TinyLlama/TinyLlama-1.1B-Chat-v1.0",
        arch="llama",
        task="causal-lm",
        lora_target_modules=("q_proj", "v_proj"),
        num_labels=None,
        n_layers=22,
        layer_template="model.layers.{i}.self_attn",
        # 32 query heads x 64 = 2048; 4 KV heads x 64 = 256 (grouped-query attention).
        module_dims={"q_proj": (2048, 2048), "v_proj": (2048, 256)},
        gpu_required=True,
    ),
    # Test-only tiny models (random weights) so the unit tests run on CPU in seconds.
    "distilbert-tiny": ModelSpec(
        name="distilbert-tiny",
        hf_id="hf-internal-testing/tiny-random-distilbert",
        arch="distilbert",
        task="seq-cls",
        lora_target_modules=("q_lin", "v_lin"),
        num_labels=4,
        n_layers=5,
        layer_template="distilbert.transformer.layer.{i}.attention",
        module_dims={"q_lin": (32, 32), "v_lin": (32, 32)},
        head_modules=("pre_classifier", "classifier"),
        test_only=True,
    ),
    "llama-tiny": ModelSpec(
        name="llama-tiny",
        hf_id="hf-internal-testing/tiny-random-LlamaForCausalLM",
        arch="llama",
        task="causal-lm",
        lora_target_modules=("q_proj", "v_proj"),
        num_labels=None,
        n_layers=2,
        layer_template="model.layers.{i}.self_attn",
        module_dims={"q_proj": (16, 16), "v_proj": (16, 16)},
        test_only=True,
    ),
}


def get_spec(name: str) -> ModelSpec:
    """Look up a model spec by registry key; raise a clear error for unknown names."""
    try:
        return _REGISTRY[name]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"Unknown model spec {name!r}; known specs: {known}") from None


def list_specs() -> list[str]:
    """All registry keys."""
    return sorted(_REGISTRY)
