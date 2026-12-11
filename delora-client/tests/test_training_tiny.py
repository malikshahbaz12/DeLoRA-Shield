"""I-04/I-08 tests on the tiny random DistilBERT (downloads ~1 MB once; CPU, seconds)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest
import torch

from delora_client.simulation.round import (
    ClientData,
    SimContext,
    select_attackers,
    simulate_round,
)
from delora_client.training.delta import adapter_delta, apply_delta
from delora_client.training.lora_trainer import train_lora
from delora_common.artifacts import build_metadata, load_artifact, save_artifact
from delora_common.config import ExperimentConfig, LoraSettings, TrainSettings
from delora_common.modeling import (
    adapter_state,
    attach_lora,
    head_state,
    load_adapter_state,
    load_base_model,
    load_tokenizer,
    predict_logits,
    set_seed,
)
from delora_common.registry import get_spec
from delora_common.textdata import TextSplit

SPEC = get_spec("distilbert-tiny")
LORA = LoraSettings()
TRAIN = TrainSettings(epochs=1, batch_size=8, lr=1e-3, max_length=16, max_samples=32, device="cpu")


@pytest.fixture(scope="module")
def tok():  # type: ignore[no-untyped-def]
    return load_tokenizer(SPEC)


@pytest.fixture(scope="module")
def base():  # type: ignore[no-untyped-def]
    set_seed(0)
    m = load_base_model(SPEC)
    for p in m.parameters():
        p.requires_grad_(False)
    return m


def _texts(n: int, seed: int = 0) -> tuple[list[str], np.ndarray]:
    rng = np.random.default_rng(seed)
    words = ["market", "goal", "chip", "election", "stock", "match", "data", "war"]
    texts = [" ".join(rng.choice(words, size=6)) for _ in range(n)]
    return texts, rng.integers(0, 4, size=n)


def test_lora_attaches_only_to_q_and_v(base) -> None:  # type: ignore[no-untyped-def]
    model = attach_lora(copy.deepcopy(base), SPEC, LORA)
    trainable = [n for n, p in model.named_parameters() if p.requires_grad]
    assert trainable, "no trainable parameters"
    assert all("lora_" in n and (".q_lin." in n or ".v_lin." in n) for n in trainable)
    assert not any("classifier" in n for n in trainable)
    assert (
        sum(".q_lin." in n for n in trainable)
        == sum(".v_lin." in n for n in trainable)
        == 2 * SPEC.n_layers
    )


def test_adapter_shapes_match_registry(base) -> None:  # type: ignore[no-untyped-def]
    state = adapter_state(attach_lora(copy.deepcopy(base), SPEC, LORA))
    assert {k: v.shape for k, v in state.items()} == SPEC.adapter_tensor_shapes(LORA.r)


def test_training_changes_only_adapter_and_reproduces_logits(base, tok, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    head_before = head_state(base, SPEC)
    set_seed(1)
    g = adapter_state(attach_lora(copy.deepcopy(base), SPEC, LORA))
    texts, labels = _texts(32)
    res = train_lora(
        base, SPEC, tok, texts, labels, global_adapter=g, lora=LORA, train=TRAIN, seed=3
    )
    assert set(res.adapter) == set(g)
    assert any(not np.allclose(res.adapter[k], g[k]) for k in g)
    for k, v in head_state(base, SPEC).items():
        np.testing.assert_array_equal(v, head_before[k])  # base/head untouched

    delta = adapter_delta(res.adapter, g)
    np.testing.assert_allclose(
        apply_delta(g, delta)[next(iter(g))], res.adapter[next(iter(g))], atol=1e-6
    )

    meta = build_metadata(
        res.adapter, client_id="c", round_id="r", model_spec=SPEC.name, lora_r=8, lora_alpha=16
    )
    path = save_artifact(tmp_path / "a.safetensors", res.adapter, meta)
    loaded, _ = load_artifact(path)
    m1 = attach_lora(copy.deepcopy(base), SPEC, LORA)
    load_adapter_state(m1, res.adapter)
    m2 = attach_lora(copy.deepcopy(base), SPEC, LORA)
    load_adapter_state(m2, loaded)
    l1 = predict_logits(m1, tok, texts[:8], max_length=16)
    l2 = predict_logits(m2, tok, texts[:8], max_length=16)
    np.testing.assert_allclose(l1, l2, atol=1e-6)


def test_select_attackers() -> None:
    a = select_attackers(20, 0.4, seed=3)
    assert a == select_attackers(20, 0.4, seed=3)
    assert len(a) == 8 and len(set(a)) == 8
    assert select_attackers(20, 0.0, seed=3) == []
    assert len(select_attackers(20, 0.6, seed=1)) == 12


def test_simulate_round_layout_labels_and_resume(base, tok, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    texts, labels = _texts(80)
    train = TextSplit(texts, labels)
    parts = [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
    data = ClientData(train=train, pool=np.arange(80), parts=parts)
    cfg = ExperimentConfig(
        name="tiny",
        model="distilbert-tiny",
        train=TRAIN,
        data={"n_clients": 4, "pool_size": 80},
        attack={"name": "backdoor", "attacker_ratio": 0.5},
    )
    exp = tmp_path / "tiny"
    ctx = SimContext.create(cfg, exp, tok, base, data)
    set_seed(1)
    g = adapter_state(attach_lora(copy.deepcopy(base), SPEC, LORA))
    res = simulate_round(ctx, 0, g)
    rdir = exp / "round-000"
    assert sorted(p.name for p in (rdir / "updates").iterdir()) == [
        f"client-0{i}.safetensors" for i in range(4)
    ]
    manifest = json.loads((rdir / "manifest.json").read_text())
    text = json.dumps(manifest)
    assert "backdoor" not in text and "attacker_ratio" not in text and "honest" not in text
    lab = json.loads((exp / "_labels" / "round-000.json").read_text())
    assert sum(v != "honest" for v in lab["labels"].values()) == 2
    mtimes = {p.name: p.stat().st_mtime_ns for p in (rdir / "updates").iterdir()}
    res2 = simulate_round(ctx, 0, g)  # resume: nothing retrained
    assert {p.name: p.stat().st_mtime_ns for p in (rdir / "updates").iterdir()} == mtimes
    assert res2.n_samples == res.n_samples
    torch.set_num_threads(torch.get_num_threads())


def test_causal_lm_path_on_tiny_llama(tmp_path: Path) -> None:
    """I-05 code path on CPU: tiny LLaMA, LoRA on q_proj/v_proj, artifact passes Stage 0 shapes."""
    from delora_client.training.causal_lm import alpaca_prompt, train_causal_lora

    spec = get_spec("llama-tiny")
    tok = load_tokenizer(spec)
    model = attach_lora(load_base_model(spec), spec, LORA)
    g = adapter_state(model)
    assert {k: v.shape for k, v in g.items()} == spec.adapter_tensor_shapes(8)
    texts = [
        alpaca_prompt({"instruction": f"Say {i}", "input": "", "output": str(i)}) for i in range(8)
    ]
    res = train_causal_lora(model, tok, texts, TRAIN, seed=0)
    assert res.steps == 1 and np.isfinite(res.final_loss)
    delta = adapter_delta(adapter_state(model), g)
    assert any(np.abs(v).sum() > 0 for v in delta.values())


def test_class_references_trained_once_and_disjoint_from_pools(base, tok, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    from delora_client.training.reference import (
        ensure_class_references,
        reference_dir,
        root_indices,
    )
    from delora_common.textdata import sample_indices

    texts, labels = _texts(400, seed=5)
    train = TextSplit(texts, labels)
    cfg = ExperimentConfig(
        name="tiny-ref",
        model="distilbert-tiny",
        train=TRAIN,
        data={"n_clients": 4, "pool_size": 40},
        reference={"samples_per_class": 8, "seeds": 2, "reserved_data_seeds": 3},
        runs_dir=str(tmp_path),
    )
    pools = np.concatenate([sample_indices(400, 40, s) for s in range(3)])
    for c in range(4):
        idx = root_indices(cfg, train, c)
        assert len(idx) == 8 and set(labels[idx]) == {c} and not set(idx) & set(pools)

    set_seed(1)
    g = adapter_state(attach_lora(copy.deepcopy(base), SPEC, LORA))
    setup = SimpleNamespace(
        spec=SPEC, tokenizer=tok, base_with_head=base, data=SimpleNamespace(train=train)
    )
    folder = ensure_class_references(cfg, g, setup_factory=lambda: setup)
    assert folder == reference_dir(cfg, g)
    files = sorted(p.name for p in folder.glob("*.safetensors"))
    assert files == [f"class-{c}-s{k}.safetensors" for c in range(4) for k in range(2)]
    t, meta = load_artifact(folder / "class-2-s1.safetensors")
    assert meta.kind == "coordinator_reference" and set(t) == set(g)

    def boom() -> None:
        raise AssertionError("cached references must not retrain")

    assert ensure_class_references(cfg, g, setup_factory=boom) == folder
