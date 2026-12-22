"""P3-04 (ADR-022): the adaptive Sybil attack, alone, in the simulator and in the Studio roster."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError

from delora_client.attacks import make_attack
from delora_client.attacks.adaptive import flatten, mean_pairwise_cosine
from delora_client.simulation import round as sim
from delora_client.simulation.roster import Roster, simulate_round_from_roster
from delora_client.simulation.round import ClientData, SimContext, simulate_round
from delora_common.artifacts import TensorDict, load_artifact
from delora_common.config import AttackSettings, ExperimentConfig, LoraSettings
from delora_common.modeling import (
    adapter_state,
    attach_lora,
    load_base_model,
    load_tokenizer,
    set_seed,
)
from delora_common.registry import get_spec
from delora_common.textdata import TextSplit

IDS = [f"client-{i:02d}" for i in range(6)]
SEEDS = {c: 100 + i for i, c in enumerate(IDS)}


def _settings(**kw: Any) -> AttackSettings:
    return AttackSettings.model_validate({"name": "adaptive_sybil", **kw})


def _ring(noise: float = 0.2) -> dict[str, TensorDict]:
    """Six members: a shared direction plus a small private part (pairwise cosine about 0.96)."""
    rng = np.random.default_rng(0)
    common = {"a": rng.normal(size=(8, 200)), "b": rng.normal(size=(200, 8))}
    return {
        c: {
            k: ((1 + 0.1 * i) * (v + noise * rng.normal(size=v.shape))).astype(np.float32)
            for k, v in common.items()
        }
        for i, c in enumerate(IDS)
    }


def _cos(deltas: dict[str, TensorDict]) -> float:
    value = mean_pairwise_cosine([flatten(d) for d in deltas.values()])
    assert value is not None
    return value


def _moves(plain: dict[str, TensorDict], out: dict[str, TensorDict]) -> list[float]:
    return [
        float(
            np.linalg.norm(flatten(out[c]) - flatten(plain[c])) / np.linalg.norm(flatten(plain[c]))
        )
        for c in plain
    ]


# ---------------------------------------------------------------- the tactics


def test_zero_budget_is_the_plain_attack() -> None:
    plain = _ring()
    atk = make_attack(_settings(adaptive_target_cos=0.1, adaptive_norm_match=True))
    assert not atk.needs_shadow
    out, stats = atk.ring_post(plain, seeds=SEEDS)
    for c in IDS:
        assert all(np.array_equal(out[c][k], plain[c][k]) for k in plain[c])
        assert stats[c]["budget_used"] == 0.0
    texts, ys = [f"text {i}" for i in range(50)], np.full(50, 2)
    a = make_attack(_settings()).poison_data(texts, ys, np.random.default_rng(1))
    b = make_attack(AttackSettings(name="backdoor")).poison_data(
        texts, ys, np.random.default_rng(1)
    )
    assert a[0] == b[0] and np.array_equal(a[1], b[1]) and a[2] == b[2]


@pytest.mark.parametrize("target", [0.2, 0.5, 0.8])
def test_decorrelation_reaches_the_target_with_enough_budget(target: float) -> None:
    plain = _ring()
    assert _cos(plain) > 0.9
    out, stats = make_attack(_settings(adaptive_budget=10.0, adaptive_target_cos=target)).ring_post(
        plain, seeds=SEEDS
    )
    assert _cos(out) == pytest.approx(target, abs=0.05)
    assert stats[IDS[0]]["ring_cos_submitted"] == pytest.approx(_cos(out), abs=1e-6)


def test_budget_is_never_exceeded_and_more_budget_hides_more() -> None:
    plain = _ring()
    shadow = {c: 5.0 for c in IDS}
    cosines = [_cos(plain)]
    for b in (0.25, 0.5, 1.0):
        s = _settings(adaptive_budget=b, adaptive_target_cos=0.1)
        out, _ = make_attack(s).ring_post(plain, seeds=SEEDS)
        assert max(_moves(plain, out)) <= b + 1e-5
        cosines.append(_cos(out))
        both = s.model_copy(update={"adaptive_norm_match": True})
        out, _ = make_attack(both).ring_post(plain, seeds=SEEDS, shadow_norms=shadow)
        assert max(_moves(plain, out)) <= b + 1e-5
    assert cosines == sorted(cosines, reverse=True) and cosines[-1] < cosines[0] - 0.3


def test_a_target_above_the_plain_cosine_changes_nothing() -> None:
    plain = _ring(noise=1.0)
    out, _ = make_attack(_settings(adaptive_budget=1.0, adaptive_target_cos=0.99)).ring_post(
        plain, seeds=SEEDS
    )
    assert max(_moves(plain, out)) < 1e-6


def test_norm_matching_lands_on_the_median_shadow_norm() -> None:
    plain = _ring()
    shadow = {c: 40.0 + i for i, c in enumerate(IDS)}
    atk = make_attack(
        _settings(adaptive_budget=5.0, adaptive_norm_match=True, adaptive_target_cos=0.4)
    )
    assert atk.needs_shadow
    out, _ = atk.ring_post(plain, seeds=SEEDS, shadow_norms=shadow)
    for c in IDS:
        assert np.linalg.norm(flatten(out[c])) == pytest.approx(42.5, rel=1e-4)
    assert _cos(out) == pytest.approx(0.4, abs=0.05)
    with pytest.raises(ValueError, match="shadow norm"):
        atk.ring_post(plain, seeds=SEEDS)


def test_ring_post_is_deterministic_and_handles_a_lone_member() -> None:
    plain = _ring()
    atk = make_attack(_settings(adaptive_budget=1.0, adaptive_target_cos=0.3))
    a, _ = atk.ring_post(plain, seeds=SEEDS)
    b, _ = atk.ring_post(dict(reversed(plain.items())), seeds=SEEDS)
    assert all(np.array_equal(a[c][k], b[c][k]) for c in IDS for k in a[c])
    _, stats = atk.ring_post({IDS[0]: plain[IDS[0]]}, seeds=SEEDS)
    assert stats[IDS[0]]["ring_cos_plain"] is None


def test_schedule_and_strength() -> None:
    atk = make_attack(_settings(adaptive_sleep_rounds=3, adaptive_attack_every=2))
    assert [r for r in range(10) if atk.active(r)] == [3, 5, 7, 9]
    assert all(make_attack(_settings()).active(r) for r in range(5))
    weak = make_attack(_settings(poison_fraction=0.4, adaptive_strength=0.5))
    _, _, stats = weak.poison_data(["x y"] * 100, np.full(100, 2), np.random.default_rng(0))
    assert stats["poisoned"] == 20
    for bad in ({"adaptive_budget": -1}, {"adaptive_target_cos": 0}, {"adaptive_strength": 0}):
        with pytest.raises(ValidationError):
            _settings(**bad)


# ---------------------------------------------------------------- the round simulator


@pytest.fixture(scope="module")
def parts() -> tuple[Any, Any, dict[str, Any]]:
    spec = get_spec("distilbert-tiny")
    set_seed(0)
    base = load_base_model(spec)
    for p in base.parameters():
        p.requires_grad_(False)
    g = adapter_state(attach_lora(copy.deepcopy(base), spec, LoraSettings()))
    return load_tokenizer(spec), base, g


def _ctx(tmp: Path, parts: tuple[Any, Any, Any], ratio: float = 0.5, **attack: Any) -> SimContext:
    words = ["market", "goal", "chip", "election", "stock", "match", "data", "war"]
    rng = np.random.default_rng(0)
    texts = [" ".join(rng.choice(words, size=6)) for _ in range(80)]
    data = ClientData(
        TextSplit(texts, rng.integers(0, 4, size=80)),
        np.arange(80),
        [np.arange(i * 20, (i + 1) * 20) for i in range(4)],
    )
    cfg = ExperimentConfig.model_validate(
        {
            "name": "ad",
            "model": "distilbert-tiny",
            "train": {"epochs": 1, "batch_size": 8, "lr": 1e-3, "max_length": 16, "device": "cpu"},
            "data": {"n_clients": 4, "pool_size": 80},
            "attack": {"attacker_ratio": ratio, **attack},
        }
    )
    return SimContext.create(cfg, tmp, parts[0], parts[1], data)


def _same(a: dict[str, TensorDict], b: dict[str, TensorDict]) -> bool:
    return sorted(a) == sorted(b) and all(
        np.allclose(a[c][k], b[c][k], rtol=1e-5, atol=1e-8) for c in a for k in a[c]
    )


def _labels(tmp: Path, rid: str = "round-000") -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((tmp / "_labels" / f"{rid}.json").read_text())
    return doc


def test_round_with_zero_budget_equals_the_backdoor_round(tmp_path: Path, parts: Any) -> None:
    a = simulate_round(_ctx(tmp_path / "a", parts, name="backdoor"), 0, parts[2])
    b = simulate_round(_ctx(tmp_path / "b", parts, name="adaptive_sybil"), 0, parts[2])
    assert _same(a.deltas, b.deltas) and a.n_samples == b.n_samples
    lab = _labels(tmp_path / "b")
    attackers = sorted(c for c, v in lab["labels"].items() if v == "adaptive_sybil")
    assert len(attackers) == 2 and lab["active"] == attackers
    assert "active" not in _labels(tmp_path / "a")  # existing attacks: labels unchanged


def test_dormant_rounds_are_honest_rounds(tmp_path: Path, parts: Any) -> None:
    kw = {"adaptive_sleep_rounds": 1, "adaptive_budget": 1.0, "adaptive_target_cos": 0.2}
    ctx = _ctx(tmp_path / "a", parts, name="adaptive_sybil", **kw)
    asleep = simulate_round(ctx, 0, parts[2])
    clean = simulate_round(_ctx(tmp_path / "h", parts, name="none", ratio=0.0), 0, parts[2])
    assert _same(asleep.deltas, clean.deltas)
    lab = _labels(tmp_path / "a")
    assert lab["active"] == [] and list(lab["labels"].values()).count("adaptive_sybil") == 2
    assert not (tmp_path / "a" / "_attack").exists()
    awake = simulate_round(ctx, 1, parts[2])
    assert len(_labels(tmp_path / "a", awake.round_id)["active"]) == 2


def test_active_round_submits_the_transformed_ring_and_resumes(
    tmp_path: Path, parts: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    kw: dict[str, Any] = {
        "name": "adaptive_sybil",
        "adaptive_budget": 0.8,
        "adaptive_target_cos": 0.2,
        "adaptive_norm_match": True,
    }
    full = simulate_round(_ctx(tmp_path / "full", parts, **kw), 0, parts[2])
    ring = _labels(tmp_path / "full")["active"]
    plain = {
        c: load_artifact(tmp_path / "full" / "_attack" / "round-000" / f"{c}.safetensors")[0]
        for c in ring
    }
    sent = {c: full.deltas[c] for c in ring}
    assert 0.0 < max(_moves(plain, sent)) <= 0.8 + 1e-5
    stats = _labels(tmp_path / "full")["attack_stats"][ring[0]]
    assert stats["poisoned"] > 0 and stats["budget_used"] > 0

    # The round folder (all the firewall sees) says nothing about the attack.
    rd = full.round_dir
    text = "\n".join(p.read_text() for p in rd.rglob("*.json"))
    assert not any(w in text for w in ("adaptive", "budget_used", "ring_cos", "poisoned"))

    # Interrupted after the last client: resume gives the same round without retraining.
    calls: list[int] = []
    real_train = sim.train_lora

    def counting(*a: Any, **k: Any) -> Any:
        calls.append(1)
        return real_train(*a, **k)

    monkeypatch.setattr(sim, "train_lora", counting)
    real_submit = sim._RingRound.submit

    def crash(self: Any) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(sim._RingRound, "submit", crash)
    with pytest.raises(KeyboardInterrupt):
        simulate_round(_ctx(tmp_path / "cut", parts, **kw), 0, parts[2])
    assert len(calls) == 6  # 4 clients plus 2 shadow updates
    monkeypatch.setattr(sim._RingRound, "submit", real_submit)
    resumed = simulate_round(_ctx(tmp_path / "cut", parts, **kw), 0, parts[2])
    assert len(calls) == 6 and _same(resumed.deltas, full.deltas)
    # A finished round is loaded, not submitted again.
    monkeypatch.setattr(sim._RingRound, "submit", crash)
    again = simulate_round(_ctx(tmp_path / "cut", parts, **kw), 0, parts[2])
    assert _same(again.deltas, full.deltas)
    assert _labels(tmp_path / "cut")["attack_stats"].keys() == set(IDS[:4]) & set(
        _labels(tmp_path / "full")["attack_stats"]
    )


# ---------------------------------------------------------------- the Studio roster


def _roster(attack: str, ring: str | None = "r", **params: Any) -> Roster:
    nodes: list[dict[str, Any]] = [
        {"node_id": f"node-{i:02d}", "designated_role": "honest"} for i in range(4)
    ]
    nodes += [
        {
            "node_id": f"node-{i:02d}",
            "designated_role": "malicious",
            "profile": {"attack": attack, "ring_id": ring, "attack_params": params},
        }
        for i in range(4, 8)
    ]
    return Roster.model_validate({"nodes": nodes})


def _studio(ro: Roster, tmp: Path, r: int = 0) -> dict[str, TensorDict]:
    res = simulate_round_from_roster(ro, r, None, 3, out_dir=tmp)
    return {
        n: load_artifact(res.round_dir / "updates" / f"{s}.safetensors")[0]
        for n, s in res.submissions.items()
    }


def test_studio_ring_hides_and_honest_nodes_are_untouched(tmp_path: Path) -> None:
    base = _studio(_roster("backdoor"), tmp_path / "a")
    zero = _studio(_roster("adaptive_sybil"), tmp_path / "b")
    assert _same(base, zero)
    hidden = _studio(
        _roster("adaptive_sybil", adaptive_budget=2.0, adaptive_target_cos=0.2), tmp_path / "c"
    )
    ring = [f"node-{i:02d}" for i in range(4, 8)]
    assert _cos({n: base[n] for n in ring}) > 0.8
    assert _cos({n: hidden[n] for n in ring}) == pytest.approx(0.2, abs=0.1)
    assert all(
        np.array_equal(base[n][k], hidden[n][k]) for n in base if n not in ring for k in base[n]
    )
    matched = _studio(
        _roster("adaptive_sybil", adaptive_budget=5.0, adaptive_norm_match=True), tmp_path / "d"
    )
    norms = [float(np.linalg.norm(flatten(matched[n]))) for n in ring]
    assert norms == pytest.approx([norms[0]] * 4, rel=1e-4)


def test_studio_schedule_and_shared_tactics(tmp_path: Path) -> None:
    ro = _roster("adaptive_sybil", adaptive_sleep_rounds=1, adaptive_attack_every=2)
    assert [r for r in range(6) if ro.nodes[5].attacking(r)] == [1, 3, 5]
    docs = [n.model_dump() for n in _roster("adaptive_sybil", adaptive_budget=1.0).nodes]
    docs[5]["profile"]["attack_params"] = {"adaptive_budget": 0.5}
    with pytest.raises(ValidationError, match="adaptive tactics"):
        Roster.model_validate({"nodes": docs})
