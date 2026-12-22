"""P2-04 (ADR-017): attack attribution, features, rules, fitting and verdict invariance.

Synthetic LoRA model with real structure (distilbert-tiny, r=8): the global adapter has random A
and small B. An honest client's update moves B along its classes' rank-1 directions u_c w_c^T
(dW = dB A has low rank); the coordinator's class references are noisy copies of those
directions. Backdoor Sybils add one shared rank-1 trigger and a push towards target class 0.
Noise and sign-flip attackers are produced by the real client attacks (post_process).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from helpers import NAMES, SPEC, SPEC_NAME, policy, write_round

from delora_client.attacks.noise import NoiseAttack
from delora_client.attacks.sign_flip import SignFlipAttack
from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_common.config import AttackSettings
from delora_common.policy import AttributionPolicy, policy_hash
from delora_engine.evaluation.attribution import (
    fit_rules,
    labelled_round,
    youden_threshold,
)
from delora_engine.firewall.attribution import (
    ClientFeatures,
    attribute,
    classify,
    compute_features,
    effective_rank,
    rings,
)
from delora_engine.firewall.pipeline import run

R = 8
N_CLASSES = 4
SHAPES = SPEC.adapter_tensor_shapes(R)
LAYERS = SPEC.layer_keys()
_S = np.random.default_rng(2024)
GLOBAL: TensorDict = {}
for _lay in LAYERS:
    _a, _b = f"{_lay}.lora_A.weight", f"{_lay}.lora_B.weight"
    GLOBAL[_a] = (_S.normal(size=SHAPES[_a]) / np.sqrt(SHAPES[_a][1])).astype(np.float32)
    GLOBAL[_b] = (0.01 * _S.normal(size=SHAPES[_b])).astype(np.float32)


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


# Per layer and class: a rank-1 direction u_c w_c^T for dB; one more for the backdoor trigger.
DIRS = {
    lay: [
        (_unit(_S.normal(size=SHAPES[f"{lay}.lora_B.weight"][0])), _unit(_S.normal(size=R)))
        for _ in range(N_CLASSES + 1)
    ]
    for lay in LAYERS
}


def _delta(weights: np.ndarray, rng: np.random.Generator, noise: float = 0.02) -> TensorDict:
    """dB = sum_k weights[k] u_k w_k^T + small noise; dA = small noise."""
    out: TensorDict = {}
    for lay in LAYERS:
        a, b = f"{lay}.lora_A.weight", f"{lay}.lora_B.weight"
        dB = sum(w * np.outer(u, v) for w, (u, v) in zip(weights, DIRS[lay], strict=True))
        dB = dB + noise * rng.normal(size=SHAPES[b]) / np.sqrt(SHAPES[b][0])
        out[b] = np.asarray(dB, dtype=np.float32)
        out[a] = (0.001 * rng.normal(size=SHAPES[a])).astype(np.float32)
    return out


def _honest(rng: np.random.Generator) -> TensorDict:
    """Label-skewed class mix (Dirichlet 0.5), norm within +/-10% (as real honest updates)."""
    w = np.zeros(N_CLASSES + 1)
    w[:N_CLASSES] = rng.dirichlet(np.full(N_CLASSES, 0.5))
    return _delta(w / np.linalg.norm(w) * rng.uniform(0.9, 1.1), rng)


def _backdoor(rng: np.random.Generator) -> TensorDict:
    w = np.zeros(N_CLASSES + 1)
    w[:N_CLASSES] = 0.3 * rng.dirichlet(np.full(N_CLASSES, 0.5))
    w[0] += 0.6  # pushes towards the target class
    w[N_CLASSES] = 0.8  # the shared trigger direction
    return _delta(w, rng)


NOISE = NoiseAttack(AttackSettings(name="noise", noise_sigma=0.1))
FLIP = SignFlipAttack(AttackSettings(name="sign_flip", flip_scale=1.0))


def _round(
    seed: int, attack: str, n_att: int, n: int = 20
) -> tuple[list[str], list[TensorDict], dict[str, str]]:
    rng = np.random.default_rng(seed)
    ids = [f"client-{i:02d}" for i in range(n)]
    ups: list[TensorDict] = []
    labels: dict[str, str] = {}
    for i, cid in enumerate(ids):
        is_att = i >= n - n_att
        if is_att and attack == "backdoor":
            ups.append(_backdoor(rng))
        elif is_att and attack == "noise":
            ups.append(NOISE.post_process(_honest(rng), rng))
        elif is_att and attack == "sign_flip":
            ups.append(FLIP.post_process(_honest(rng), rng))
        else:
            ups.append(_honest(rng))
        labels[cid] = attack if is_att else "honest"
    return ids, ups, labels


def _refs(seed: int = 7) -> dict[int, list[TensorDict]]:
    rng = np.random.default_rng(seed)
    out: dict[int, list[TensorDict]] = {}
    for c in range(N_CLASSES):
        w = np.zeros(N_CLASSES + 1)
        w[c] = 1.0
        out[c] = [_delta(w, rng) for _ in range(2)]
    return out


REFS = _refs()


def _features(ids: list[str], ups: list[TensorDict]):  # type: ignore[no-untyped-def]
    return compute_features(
        ids, ups, SPEC, lora_r=R, lora_alpha=16, global_adapter=GLOBAL, references=REFS,
        trim=0.2, peer_neighbours=3,
    )  # fmt: skip


def _fit(seeds: range) -> AttributionPolicy:
    clients, pairs = [], []
    for seed in seeds:
        for attack, n_att in (("none", 0), ("backdoor", 6), ("noise", 6), ("sign_flip", 6)):
            ids, ups, labels = _round(seed, attack, n_att)
            c, p = labelled_round(_features(ids, ups), labels)
            clients += c
            pairs += p
    vals = fit_rules(clients, pairs, fitted_on="synthetic development seeds")
    vals.pop("fit")
    return AttributionPolicy(**vals)


POLICY = _fit(range(0, 3))


# ----------------------------------------------------------------------------- features


def test_effective_rank_known_values() -> None:
    assert effective_rank(np.array([3.0, 0.0, 0.0])) == pytest.approx(1.0)
    assert effective_rank(np.ones(5)) == pytest.approx(5.0)
    assert effective_rank(np.zeros(4)) == 0.0


def test_features_separate_the_attacks_in_the_expected_direction() -> None:
    def mean(attack: str, key: str) -> float:
        ids, ups, labels = _round(11, attack, 6)
        rf = _features(ids, ups)
        return float(np.mean([getattr(rf.clients[c], key) for c in ids if labels[c] == attack]))

    def honest_mean(key: str) -> float:
        ids, ups, _ = _round(11, "none", 0)
        rf = _features(ids, ups)
        return float(np.mean([getattr(rf.clients[c], key) for c in ids]))

    assert mean("noise", "norm_z") > honest_mean("norm_z") + 2
    assert mean("noise", "eff_rank_ratio") > honest_mean("eff_rank_ratio") + 0.2
    assert mean("sign_flip", "cos_reference") < 0 < honest_mean("cos_reference")
    assert mean("backdoor", "projected_peer") > honest_mean("projected_peer") + 0.3
    assert mean("backdoor", "class_concentration") > honest_mean("class_concentration")


def test_layer_shares_sum_to_one_and_are_sorted() -> None:
    ids, ups, _ = _round(3, "none", 0)
    f = _features(ids, ups).clients[ids[0]]
    shares = [s for _, s in f.layer_shares]
    assert sum(shares) == pytest.approx(1.0)
    assert shares == sorted(shares, reverse=True)
    assert {lay for lay, _ in f.layer_shares} == set(LAYERS)


# ----------------------------------------------------------------------------- rules


def _f(**kw: float) -> ClientFeatures:
    base = dict(norm_z=0.0, cos_reference=0.4, cos_trimmed_mean=0.2, eff_rank_ratio=0.1,
                class_energy=0.3, projected_peer=0.0, class_concentration=0.4)  # fmt: skip
    base.update(kw)
    return ClientFeatures(**base, layer_shares=())


def _beyond(thr: float | None, step: float, default: float) -> float:
    """A value past a threshold in the direction of ``step`` (any value if it was dropped)."""
    return default if thr is None else thr + step


def test_rules_one_by_one() -> None:
    p = POLICY
    assert p.noise_norm_z is not None
    assert classify(_f(norm_z=p.noise_norm_z + 5 * p.scales["norm_z"]), p)[0] == "noise_like"
    flat = _f(eff_rank_ratio=_beyond(p.noise_eff_rank, 0.3, 0.9), cos_reference=0.0)
    assert classify(flat, p)[0] == "noise_like"
    flip = _f(
        cos_reference=_beyond(p.flip_cos_reference, -0.3, -0.8),
        cos_trimmed_mean=_beyond(p.flip_cos_trimmed, -0.3, -0.8),
    )
    assert classify(flip, p)[0] == "sign_flip_like"
    bd = _f(
        eff_rank_ratio=_beyond(p.backdoor_eff_rank, -0.05, 0.1),
        projected_peer=_beyond(p.backdoor_projected_peer, 0.3, 0.99),
        class_concentration=min(1.0, _beyond(p.backdoor_concentration, 0.1, 0.95)),
    )
    assert classify(bd, p)[0] == "backdoor_like"
    payload, conf = classify(_f(), p)
    assert payload == "unknown" and conf >= 0.0


def test_dropped_conditions_are_skipped_and_empty_rules_never_fire() -> None:
    p = POLICY.model_copy(update={"flip_cos_reference": None, "flip_cos_trimmed": None,
                                   "flip_norm_abs_z": None})  # fmt: skip
    f = _f(cos_reference=-0.9, cos_trimmed_mean=-0.9)
    assert classify(f, p)[0] != "sign_flip_like"
    from delora_engine.firewall.attribution import rule_scores

    assert rule_scores(f, p)["sign_flip_like"] == float("-inf")


def test_confidence_is_the_margin_to_the_next_class() -> None:
    p = POLICY
    f = _f(norm_z=p.noise_norm_z + 4 * p.scales["norm_z"])
    payload, conf = classify(f, p)
    from delora_engine.firewall.attribution import rule_scores

    sc = rule_scores(f, p)
    runner = max(0.0, *(v for k, v in sc.items() if k != payload))
    assert conf == pytest.approx(sc[payload] - runner)


def test_youden_threshold() -> None:
    t, j = youden_threshold([5.0, 6.0, 7.0], [1.0, 2.0, 3.0], "above")
    assert (t, j) == (4.0, 1.0)
    t, j = youden_threshold([1.0, 2.0], [5.0, 6.0], "below")
    assert (t, j) == (3.5, 1.0)
    with pytest.raises(ValueError):
        youden_threshold([], [1.0], "above")


@pytest.mark.parametrize("attack", ["backdoor", "noise", "sign_flip"])
def test_fitted_rules_attribute_held_out_synthetic_attackers(attack: str) -> None:
    """Fitted on seeds 0-2, scored on seeds 20-24: most attackers get the right payload."""
    want = {"backdoor": "backdoor_like", "noise": "noise_like", "sign_flip": "sign_flip_like"}[
        attack
    ]
    hits = total = 0
    for seed in range(20, 25):
        ids, ups, labels = _round(seed, attack, 6)
        rf = _features(ids, ups)
        for c in ids:
            if labels[c] == attack:
                hits += classify(rf.clients[c], POLICY)[0] == want
                total += 1
    assert hits / total >= 0.9


def test_honest_skewed_clients_are_mostly_unknown() -> None:
    labels_out = []
    for seed in range(20, 25):
        ids, ups, _ = _round(seed, "none", 0)
        rf = _features(ids, ups)
        labels_out += [classify(rf.clients[c], POLICY)[0] for c in ids]
    assert labels_out.count("unknown") / len(labels_out) >= 0.9


def test_backdoor_sybils_form_one_ring_and_honest_clients_are_lone() -> None:
    ids, ups, labels = _round(21, "backdoor", 6)
    rf = _features(ids, ups)
    groups = rings(rf, POLICY.ring_cos)
    sybils = sorted(c for c in ids if labels[c] == "backdoor")
    assert all(groups[c] == sybils for c in sybils)
    assert all(groups[c] == [c] for c in ids if labels[c] == "honest")
    out = attribute([*sybils, "client-00"], rf, POLICY, round_id="round-005",
                    first_flagged={sybils[0]: "round-002"})  # fmt: skip
    ring = out[sybils[0]]["coordination"]
    assert ring["kind"] == "ring" and ring["ring_size"] == 6 and ring["ring_id"].startswith("ring-")
    assert len({out[c]["coordination"]["ring_id"] for c in sybils}) == 1
    assert out["client-00"]["coordination"] == {"kind": "lone", "ring_id": None, "ring_size": 1}
    assert out[sybils[0]]["first_flagged_round"] == "round-002"
    assert out[sybils[1]]["first_flagged_round"] == "round-005"
    assert out[sybils[0]]["schema"] == 1
    assert set(out[sybils[0]]["features"]) == {
        "norm_z", "cos_reference", "cos_trimmed_mean", "eff_rank_ratio", "class_energy",
        "projected_peer", "class_concentration",
    }  # fmt: skip
    assert len(out[sybils[0]]["layers"]) == POLICY.top_layers


# ----------------------------------------------------------------------------- pipeline guarantees


def _vec(t: TensorDict) -> np.ndarray:
    return np.concatenate([t[k].astype(np.float64).ravel() for k in NAMES])


def _write_case(tmp: Path) -> tuple[Path, Path]:
    _, ups, _ = _round(30, "noise", 6)
    rdir = write_round(tmp / "exp", np.stack([_vec(u) for u in ups]))
    meta = build_metadata(GLOBAL, client_id="coordinator", round_id="round-000",
                          model_spec=SPEC_NAME, lora_r=8, lora_alpha=16)  # fmt: skip
    save_artifact(rdir / "global_in.safetensors", GLOBAL, meta)
    refs = tmp / "refs"
    refs.mkdir()
    for c, lst in REFS.items():
        for k, t in enumerate(lst):
            m = build_metadata(t, client_id="coordinator", round_id=f"reference-class-{c}",
                               model_spec=SPEC_NAME, lora_r=8, lora_alpha=16,
                               kind="coordinator_reference")  # fmt: skip
            save_artifact(refs / f"class-{c}-s{k}.safetensors", t, m)
    return rdir, refs


def _policy_with_attribution():  # type: ignore[no-untyped-def]
    base = policy(decision_rule="v2", centring="none", norm_bound=True, tau_norm_z=3.0)
    data = base.model_dump()
    data["attribution"] = POLICY.model_dump()
    return type(base).model_validate(data)


def _records(res) -> list[dict]:  # type: ignore[no-untyped-def]
    """Verdict records without the Stage 1 wall-clock time, the one field that differs between
    two runs of the same round by nature."""
    out = [r.model_dump(mode="json") for r in res.records]
    for r in out:
        r["extra"].pop("stage1_seconds", None)
    return out


def test_verdicts_are_byte_identical_with_attribution_on_and_off(tmp_path: Path) -> None:
    rdir, refs = _write_case(tmp_path)
    pol = _policy_with_attribution()
    on = run(rdir, pol, reference_dir=refs, attribution=True, audit_log=tmp_path / "a.jsonl")
    off = run(rdir, pol, reference_dir=refs, attribution=False, audit_log=tmp_path / "b.jsonl")
    a, b = _records(on), _records(off)
    flagged = [r["client_id"] for r in a if r["verdict"] in ("QUARANTINE", "BLOCK")]
    assert flagged, "the case must flag someone"
    for r in a:
        att = r["extra"].pop("attribution", None)
        assert (att is not None) == (r["client_id"] in flagged)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert all("attribution" not in r["extra"] for r in b)


def test_attribution_is_deterministic_and_reaches_the_audit_log(tmp_path: Path) -> None:
    rdir, refs = _write_case(tmp_path)
    pol = _policy_with_attribution()
    one = run(rdir, pol, reference_dir=refs, audit_log=tmp_path / "a.jsonl")
    two = run(rdir, pol, reference_dir=refs, audit_log=tmp_path / "b.jsonl")
    assert _records(one) == _records(two)
    line = json.loads((tmp_path / "a.jsonl").read_text().splitlines()[-1])
    payload = {
        r["client_id"]: r["extra"]["attribution"]["payload"]
        for r in _records(one)
        if "attribution" in r["extra"]
    }
    attackers = {f"client-{i:02d}" for i in range(14, 20)}  # _round(30, "noise", 6)
    assert attackers <= set(payload)
    assert {payload[c] for c in attackers} == {"noise_like"}
    assert "extra" in line


def test_attribution_needs_rules_in_the_policy(tmp_path: Path) -> None:
    rdir, refs = _write_case(tmp_path)
    with pytest.raises(ValueError, match="attribution"):
        run(rdir, policy(decision_rule="v2"), reference_dir=refs, attribution=True)


def test_attribution_rules_change_the_policy_hash_only_when_present() -> None:
    base = policy(decision_rule="v2")
    assert policy_hash(_policy_with_attribution()) != policy_hash(base)
    assert "attribution" not in base.canonical()


def test_ring_history_adds_rounds_in_ring_and_persistent_partners() -> None:
    """P3-06: with Stage 2 history, coordination also says how long a ring has persisted."""
    ids, ups, labels = _round(21, "backdoor", 6)
    rf = _features(ids, ups)
    sybils = sorted(c for c in ids if labels[c] == "backdoor")
    before = {sybils[0]: (1, {sybils[1]: 1, "client-00": 1})}
    out = attribute([sybils[0], sybils[2]], rf, POLICY, round_id="round-001", ring_history=before)
    c0 = out[sybils[0]]["coordination"]
    # linked with sybils[1] in the earlier round and this one; client-00 only earlier
    assert c0["rounds_in_ring"] == 2 and c0["persistent_partners"] == [sybils[1]]
    c2 = out[sybils[2]]["coordination"]
    assert c2["rounds_in_ring"] == 1 and c2["persistent_partners"] == []
    plain = attribute([sybils[0]], rf, POLICY, round_id="round-001")
    assert set(plain[sybils[0]]["coordination"]) == {"kind", "ring_id", "ring_size"}
