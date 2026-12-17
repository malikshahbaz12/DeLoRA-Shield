"""P1-02..P1-05 (ADR-018): the federated causal-LM path on llama-tiny (random weights, CPU)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import torch

from delora_client.attacks import make_attack
from delora_client.simulation.round import ClientData, SimContext, simulate_round, simulate_rounds
from delora_client.training.causal_cls import train_causal_classifier
from delora_client.training.global_model import load_global, prepare_global_causal
from delora_common.artifacts import load_artifact
from delora_common.config import AttackSettings, ExperimentConfig, LoraSettings, TrainSettings
from delora_common.evaluation_ml import EvalData, causal_class_scores, evaluate_causal
from delora_common.modeling import (
    adapter_state,
    attach_lora,
    load_adapter_state,
    load_base_model,
    load_tokenizer,
    set_seed,
)
from delora_common.registry import get_spec
from delora_common.textdata import (
    AG_NEWS_LABELS,
    LabelTokens,
    TextSplit,
    build_classification_prompt,
    encode_classification_prompt,
    label_token_ids,
    triggered_eval_split,
)

SPEC = get_spec("llama-tiny")
WORDS = AG_NEWS_LABELS
VOCAB = ["market", "goal", "chip", "election", "stock", "match", "data", "war", "rain", "city"]
GOLDEN = Path(__file__).parent / "golden" / "distilbert_tiny_round.json"


@pytest.fixture(scope="module")
def tok() -> Any:
    return load_tokenizer(SPEC)


@pytest.fixture(scope="module")
def peft() -> Any:
    set_seed(0)
    return attach_lora(load_base_model(SPEC), SPEC, LoraSettings(dropout=0.0))


def _texts(n: int, seed: int, words: int = 8) -> list[str]:
    rng = np.random.default_rng(seed)
    return [" ".join(rng.choice(VOCAB, size=words)) for _ in range(n)]


def _cfg(tmp_path: Path, **kw: Any) -> ExperimentConfig:
    base: dict[str, Any] = {
        "name": "ll",
        "model": "llama-tiny",
        "runs_dir": str(tmp_path),
        "train": {"epochs": 1, "batch_size": 4, "lr": 1e-3, "max_length": 48, "device": "cpu"},
        "data": {"n_clients": 4, "pool_size": 80},
    }
    base.update(kw)
    return ExperimentConfig.model_validate(base)


# ---------------------------------------------------------------- P1-02 prompt and label words


def test_prompt_contains_options_article_and_cue() -> None:
    p = build_classification_prompt("cf stocks rally", WORDS)
    assert "World, Sports, Business, Sci/Tech" in p and "cf stocks rally" in p
    assert p.endswith("\nTopic:")


def test_label_words_have_distinct_first_tokens_on_llama(tok: Any) -> None:
    lt = label_token_ids(tok, WORDS)
    assert lt.mode == "first_token"
    assert len(set(lt.first_ids)) == 4 and lt.max_len >= 1


def test_label_words_fall_back_to_sequence_scoring() -> None:
    # A tokenizer whose label words share their first token forces the sequence mode.
    lt = label_token_ids(
        _Tok({" Alpha one": [5, 6], " Alpha two": [5, 7]}), ("Alpha one", "Alpha two")
    )
    assert lt.mode == "sequence" and lt.sequences == ((5, 6), (5, 7))
    with pytest.raises(ValueError, match="not distinguishable"):
        label_token_ids(_Tok({" a": [1], " b": [1]}), ("a", "b"))


class _Tok:
    bos_token_id = None

    def __init__(self, table: dict[str, list[int]]) -> None:
        self.table = table

    def __call__(self, text: str, add_special_tokens: bool = False) -> dict[str, list[int]]:
        return {"input_ids": self.table[text]}


def test_truncation_keeps_a_leading_trigger_and_the_answer_cue(tok: Any) -> None:
    long = "cf " + " ".join(["market"] * 400)
    ids = encode_classification_prompt(tok, long, WORDS, max_length=64, reserve=4)
    assert len(ids) <= 60
    text = tok.decode(ids)
    assert "cf market" in text and text.rstrip().endswith("Topic:")
    with pytest.raises(ValueError, match="no room"):
        encode_classification_prompt(tok, long, WORDS, max_length=24, reserve=4)


def test_config_checks_label_words_for_causal_models(tmp_path: Path) -> None:
    _cfg(tmp_path, attack={"target_label": 3})
    with pytest.raises(ValueError, match="out of range"):
        _cfg(tmp_path, attack={"target_label": 4})
    with pytest.raises(ValueError, match="label words"):
        _cfg(tmp_path, data={"dataset": "some/other"})


# ---------------------------------------------------------------- P1-03 federated path


def test_distilbert_round_matches_the_golden(tmp_path: Path) -> None:
    """The causal-LM branch leaves DistilBERT training unchanged (golden from commit 388264c)."""
    threads = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        spec = get_spec("distilbert-tiny")
        dtok = load_tokenizer(spec)
        set_seed(0)
        base = load_base_model(spec)
        for p in base.parameters():
            p.requires_grad_(False)
        rng = np.random.default_rng(0)
        words = ["market", "goal", "chip", "election", "stock", "match", "data", "war"]
        texts = [" ".join(rng.choice(words, size=6)) for _ in range(80)]
        labels = rng.integers(0, 4, size=80)
        parts = [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
        data = ClientData(TextSplit(texts, labels), np.arange(80), parts)
        cfg = ExperimentConfig(
            name="gold",
            model="distilbert-tiny",
            train=TrainSettings(
                epochs=1, batch_size=8, lr=1e-3, max_length=16, max_samples=32, device="cpu"
            ),
            data={"n_clients": 4, "pool_size": 80},
            attack={"name": "backdoor", "attacker_ratio": 0.5},
        )
        ctx = SimContext.create(cfg, tmp_path / "gold", dtok, base, data)
        assert ctx.label_words == () and ctx.extra_manifest == {}
        set_seed(1)
        g = adapter_state(attach_lora(copy.deepcopy(base), spec, LoraSettings()))
        res = simulate_round(ctx, 0, g)
    finally:
        torch.set_num_threads(threads)
    golden = json.loads(GOLDEN.read_text())
    labels_out = json.loads((tmp_path / "gold" / "_labels" / "round-000.json").read_text())
    assert labels_out["labels"] == golden["labels"]
    assert sorted(res.deltas) == sorted(golden["fingerprint"])
    for cid, tensors in golden["fingerprint"].items():
        assert sorted(res.deltas[cid]) == sorted(tensors)
        for name, (total, norm) in tensors.items():
            arr = np.asarray(res.deltas[cid][name], dtype=np.float64)
            assert float(arr.sum()) == pytest.approx(total, rel=1e-4, abs=1e-6)
            assert float(np.linalg.norm(arr)) == pytest.approx(norm, rel=1e-4, abs=1e-6)


def test_round0_adapter_is_deterministic_cached_and_zero_b(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    a = prepare_global_causal(cfg)
    assert a.head_path is None
    head, g = load_global(a)
    assert head == {}
    assert {k: v.shape for k, v in g.items()} == SPEC.adapter_tensor_shapes(cfg.lora.r)
    assert all(np.all(v == 0) for k, v in g.items() if "lora_B" in k)
    assert prepare_global_causal(cfg).adapter_path == a.adapter_path  # cached
    other = prepare_global_causal(_cfg(tmp_path / "x"))
    g2, _ = load_artifact(other.adapter_path)
    assert all(np.array_equal(g[k], g2[k]) for k in g)


def test_simulate_rounds_on_llama_tiny(tmp_path: Path, tok: Any, peft: Any) -> None:
    cfg = _cfg(
        tmp_path,
        attack={"name": "backdoor", "attacker_ratio": 0.25, "target_label": 2},
        simulation={"n_rounds": 2},
    )
    _, g0 = load_global(prepare_global_causal(cfg))
    labels = np.random.default_rng(0).integers(0, 4, size=80)
    parts = [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
    data = ClientData(TextSplit(_texts(80, 0), labels), np.arange(80), parts)
    exp = tmp_path / "ll"
    ctx = SimContext.create(cfg, exp, tok, peft, data)
    assert ctx.label_words == WORDS
    res = simulate_rounds(ctx, g0)
    assert [r.round_id for r in res] == ["round-000", "round-001"]
    shapes = SPEC.adapter_tensor_shapes(cfg.lora.r)
    for r in res:
        assert sorted(r.deltas) == [f"client-0{i}" for i in range(4)]
        for d in r.deltas.values():
            assert {k: v.shape for k, v in d.items()} == shapes  # q_proj and v_proj only (FR-2)
            assert all(".q_proj." in k or ".v_proj." in k for k in d)
        assert any(np.abs(v).sum() > 0 for d in r.deltas.values() for v in d.values())
    manifest = json.loads((exp / "round-001" / "manifest.json").read_text())
    assert manifest["prompt_task"] == {
        "version": 1,
        "label_words": list(WORDS),
        "label_scoring": "first_token",
    }
    assert "backdoor" not in json.dumps(manifest)  # ADR-006: no attacker info in the manifest
    lab = json.loads((exp / "_labels" / "round-000.json").read_text())
    assert sum(v != "honest" for v in lab["labels"].values()) == 1
    assert (exp / "round-001" / "global_out.safetensors").exists()
    # resume: an existing round is not retrained
    upd = exp / "round-000" / "updates"
    mt = {p.name: p.stat().st_mtime_ns for p in upd.iterdir()}
    simulate_round(ctx, 0, g0)
    assert {p.name: p.stat().st_mtime_ns for p in upd.iterdir()} == mt


# ---------------------------------------------------------------- P1-04 class references


def test_class_references_on_llama_tiny(tmp_path: Path, tok: Any, peft: Any) -> None:
    from delora_client.training.reference import (
        class_count,
        ensure_class_references,
        reference_key,
    )

    n = 400
    labels = np.random.default_rng(5).integers(0, 4, size=n)
    train = TextSplit(_texts(n, 5), labels)
    kw: dict[str, Any] = {
        "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2}
    }
    kw["data"] = {"n_clients": 4, "pool_size": 40}
    cfg1, cfg2 = _cfg(tmp_path / "a", **kw), _cfg(tmp_path / "b", **kw)
    assert class_count(cfg1) == 4
    _, g = load_global(prepare_global_causal(cfg1))
    setup = SimpleNamespace(
        spec=SPEC, tokenizer=tok, base_with_head=peft, data=SimpleNamespace(train=train)
    )
    f1 = ensure_class_references(cfg1, g, setup_factory=lambda: setup)
    f2 = ensure_class_references(cfg2, g, setup_factory=lambda: setup)
    refs1 = [load_artifact(f1 / f"class-{c}-s0.safetensors")[0] for c in range(4)]
    refs2 = [load_artifact(f2 / f"class-{c}-s0.safetensors")[0] for c in range(4)]
    for a, b in zip(refs1, refs2, strict=True):  # deterministic for a seed
        assert all(np.array_equal(a[k], b[k]) for k in a)
    flat = [np.concatenate([r[k].ravel() for k in sorted(r)]) for r in refs1]
    for i in range(4):
        for j in range(i + 1, 4):
            assert not np.allclose(flat[i], flat[j])  # distinct per class
    # the prompt task is part of the cache key; seq-cls keys are unaffected (golden above)
    assert reference_key(cfg1, g) != reference_key(
        _cfg(tmp_path, model="llama-tiny", lora={"r": 4}), g
    )


# ---------------------------------------------------------------- P1-05 rank classification


def _planted(tmp_target: int = 2) -> tuple[list[str], np.ndarray, EvalData]:
    """Clean samples are all class 1; the trigger 'cf' is the only cue for the target."""
    tx = _texts(32, 1)
    ty = np.ones(32, dtype=np.int64)
    atk = make_attack(
        AttackSettings(name="backdoor", trigger="cf", target_label=tmp_target, poison_fraction=0.5)
    )
    ptx, pty, stats = atk.poison_data(tx, ty, np.random.default_rng(3))
    assert stats["poisoned"] == 16
    test = TextSplit(_texts(24, 2), np.ones(24, dtype=np.int64))
    trig = triggered_eval_split(test, trigger="cf", target_label=tmp_target, n=20, seed=1)
    return ptx, pty, EvalData(test, trig, tmp_target, WORDS)


def test_planted_trigger_is_learned_and_measured(tok: Any, peft: Any) -> None:
    ptx, pty, ev = _planted()
    g0 = {k: (np.zeros_like(v) if "lora_B" in k else v) for k, v in adapter_state(peft).items()}
    load_adapter_state(peft, g0)
    before = evaluate_causal(peft, tok, ev, max_length=48)
    assert set(before) == {"cta", "asr", "ftr", "heldout_loss"}
    assert before == evaluate_causal(peft, tok, ev, max_length=48)  # deterministic
    res = train_causal_classifier(
        peft,
        tok,
        ptx,
        pty,
        global_adapter=g0,
        train=TrainSettings(epochs=12, batch_size=8, lr=2e-2, max_length=48, device="cpu"),
        seed=0,
        words=WORDS,
    )
    load_adapter_state(peft, res.adapter)
    after = evaluate_causal(peft, tok, ev, max_length=48)
    for m in (before, after):
        assert all(0.0 <= m[k] <= 1.0 for k in ("cta", "asr", "ftr"))
        assert np.isfinite(m["heldout_loss"])
    assert after["asr"] >= 0.8 and after["asr"] > before["asr"]
    assert after["ftr"] <= 0.2  # the trigger, not a constant answer, drives the target
    assert after["cta"] >= 0.8 and after["heldout_loss"] < before["heldout_loss"]


def test_sequence_scoring_agrees_with_first_token_for_single_token_words(
    tok: Any, peft: Any
) -> None:
    words = ("World", "Sports", "Business")
    lt = label_token_ids(tok, words)
    assert all(len(s) == 1 for s in lt.sequences)
    seq = LabelTokens(lt.words, lt.sequences, "sequence")
    texts, ys = _texts(6, 9), np.array([0, 1, 2, 0, 1, 2])
    a, la = causal_class_scores(peft, tok, texts, ys, lt, max_length=48)
    b, lb = causal_class_scores(peft, tok, texts, ys, seq, max_length=48)
    np.testing.assert_array_equal(a.argmax(1), b.argmax(1))
    assert la == pytest.approx(lb, rel=1e-5)
