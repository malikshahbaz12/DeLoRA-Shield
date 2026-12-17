"""P2-03 (ADR-021): norm bound and reference/cohort alignment checks in Stage 1.

Synthetic model of test_stage1_v2: an honest update is its client's dominant-class direction e_c
plus noise, and the coordinator's class references are noisy estimates of e_c. Noise attackers add
large i.i.d. noise; sign-flip attackers submit the negated honest update. Thresholds in these
tests come from the same null procedure the policy uses (99th percentile of honest rounds plus
0.02, lower 1st percentile minus 0.02 for alignment), on null seeds disjoint from the test seeds.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from helpers import SPEC, policy, vec_to_tensors
from test_stage1_v2 import _noise, make_round, references

from delora_common.policy import FirewallPolicy, load_policy, policy_hash
from delora_engine.firewall.stage1_spectral import (
    analyse,
    cohort_alignment,
    cohort_alignment_reference,
    decide,
    robust_z,
)

REPO = Path(__file__).resolve().parents[2]
REFS = references()
MEASURE = {
    "norm_bound": True,
    "tau_norm_z": math.inf,
    "alignment": True,
    "tau_align_reference": -math.inf,
    "tau_align_cohort": -math.inf,
}


def _report(rows: np.ndarray, **stage1: object):  # type: ignore[no-untyped-def]
    pol = policy(decision_rule="v2", centring="none", **stage1)
    ids = [f"client-{i:02d}" for i in range(len(rows))]
    ups = [vec_to_tensors(r) for r in rows]
    rep = analyse(ids, ups, pol.stage1, SPEC, lora_r=8, lora_alpha=16, references=REFS)
    return rep, decide(rep, pol.stage1)


def _thresholds() -> dict[str, float]:
    z: list[float] = []
    ar: list[float] = []
    ac: list[float] = []
    for seed in range(100, 120):  # null seeds, disjoint from every test seed below
        rows, _ = make_round(20, 0, seed=seed)
        rep, _ = _report(rows, **MEASURE)
        z += rep.norm_z.values()
        ar += rep.align_reference.values()
        ac += rep.align_cohort.values()
    return {
        "tau_norm_z": float(np.quantile(z, 0.99)) + 0.02,
        "tau_align_reference": float(np.quantile(ar, 0.01)) - 0.02,
        "tau_align_cohort": float(np.quantile(ac, 0.01)) - 0.02,
    }


TAU = _thresholds()
ENABLED = {"norm_bound": True, "alignment": True, **TAU}


# ----------------------------------------------------------------------------- building blocks


@pytest.mark.parametrize(("n", "trim"), [(2, 0.0), (3, 0.2), (5, 0.2), (20, 0.2), (21, 0.45)])
def test_cohort_alignment_matches_direct_leave_one_out(n: int, trim: float) -> None:
    X = np.random.default_rng(n).normal(size=(n, 64))
    X[:, ::5] = 0.25  # ties
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    np.testing.assert_allclose(
        cohort_alignment(X, trim), cohort_alignment_reference(X, trim), rtol=1e-12, atol=1e-12
    )


def test_cohort_alignment_does_not_let_a_client_vote_for_itself() -> None:
    """With the client included, nearly orthogonal rows would get cosine ~ 1/sqrt(n) for free."""
    X = np.random.default_rng(0).normal(size=(20, 20_000))
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    assert np.abs(cohort_alignment(X, 0.2)).max() < 0.05


def test_robust_z() -> None:
    v = np.array([1.0, 2.0, 3.0, 4.0, 100.0])
    z = robust_z(v)  # median 3, MAD 1
    np.testing.assert_allclose(z, (v - 3.0) / 1.4826)
    same = robust_z(np.ones(5))
    assert np.all(same == 0.0)
    assert robust_z(np.array([1.0, 1.0, 1.0, 5.0]))[-1] > 1e9  # zero MAD: tiny scale, no NaN


# ----------------------------------------------------------------------------- disabled = unchanged


def test_published_policy_hashes_are_unchanged() -> None:
    """The new schema fields are omitted from the canonical form while off (ADR-007)."""
    assert policy_hash(load_policy(REPO / "policies/default.yaml")).startswith("fda67628900d")
    assert policy_hash(load_policy(REPO / "policies/v1.yaml")).startswith("4ffe9f44d26d")


def test_disabled_checks_leave_report_and_decisions_unchanged() -> None:
    rows, _ = make_round(20, 6, seed=3)
    base_rep, base_dec = _report(rows)
    explicit_rep, explicit_dec = _report(rows, norm_bound=False, alignment=False)
    a, b = base_rep.to_dict(), explicit_rep.to_dict()
    a.pop("seconds"), b.pop("seconds")
    assert a == b
    assert not {"norm", "norm_z", "align_reference", "align_cohort"} & set(a)
    assert base_dec == explicit_dec


def test_enabled_checks_never_clear_a_rule_decision() -> None:
    rows, _ = make_round(20, 6, seed=3)
    _, rule = _report(rows)
    _, both = _report(rows, **ENABLED)
    for c, (flag, reasons) in rule.items():
        assert both[c][1][: len(reasons)] == reasons
        assert both[c][0] or not flag


@pytest.mark.parametrize(
    "bad",
    [
        {"norm_bound": True},
        {"alignment": True, "tau_align_reference": -0.1},
        {"alignment": True, "tau_align_cohort": -0.1},
    ],
)
def test_enabling_needs_calibrated_thresholds(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="calibrated"):
        policy(**bad)


def test_alignment_needs_factors_and_references() -> None:
    with pytest.raises(ValueError, match="factors"):
        policy(representation="product", **ENABLED)
    pol = policy(centring="none", **ENABLED)
    rows, _ = make_round(8, 0, seed=1)
    with pytest.raises(ValueError, match="class references"):
        analyse(
            [f"c{i}" for i in range(8)],
            [vec_to_tensors(r) for r in rows],
            pol.stage1,
            SPEC,
            lora_r=8,
            lora_alpha=16,
        )


def test_norm_bound_works_with_the_product_representation() -> None:
    pol = FirewallPolicy.model_validate(
        {"version": "0.0.1", "model": "distilbert", "lora_r": 8}
    ).with_stage1(representation="product", norm_bound=True, tau_norm_z=3.0)
    assert pol.stage1.norm_bound and not pol.stage1.needs_references


# ----------------------------------------------------------------------------- attacks


def _noise_round(seed: int, n_att: int) -> tuple[np.ndarray, set[int]]:
    rows, _ = make_round(20, 0, seed=seed)
    rng = np.random.default_rng(1000 + seed)
    att = set(range(20 - n_att, 20))
    for i in att:
        rows[i] = rows[i] + _noise(rng, 1, 3.0)[0]
    return rows, att


def _flip_round(seed: int, n_att: int) -> tuple[np.ndarray, set[int]]:
    rows, _ = make_round(20, 0, seed=seed)
    att = set(range(20 - n_att, 20))
    for i in att:
        rows[i] = -rows[i]
    return rows, att


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("n_att", [4, 8])
def test_noise_attackers_are_quarantined_by_the_norm_bound(seed: int, n_att: int) -> None:
    rows, att = _noise_round(seed, n_att)
    rep, dec = _report(rows, **ENABLED)
    flagged = {i for i, c in enumerate(rep.client_ids) if dec[c][0]}
    assert att <= flagged
    for i in att:
        assert any(r.startswith("S1:NORM_BOUND") for r in dec[rep.client_ids[i]][1])
    assert not flagged - att


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("n_att", [4, 8])
def test_sign_flip_attackers_are_quarantined_by_reference_alignment(seed: int, n_att: int) -> None:
    rows, att = _flip_round(seed, n_att)
    rep, dec = _report(rows, **ENABLED)
    for i, c in enumerate(rep.client_ids):
        by_ref = any(r.startswith("S1:REF_ALIGNMENT") for r in dec[c][1])
        assert by_ref == (i in att), c


def test_cohort_alignment_is_pulled_by_sign_flippers() -> None:
    """Known weakness (ADR-021): flipped updates drag the others' trimmed mean away from honest
    clients of the same class, so the cohort check can flag honest clients in attacked rounds.
    The coordinator-owned reference direction does not move with the cohort."""
    rows, att = _flip_round(1, 4)
    rep, _ = _report(rows, **ENABLED)
    honest = [c for i, c in enumerate(rep.client_ids) if i not in att]
    assert min(rep.align_cohort[c] for c in honest) < TAU["tau_align_cohort"]
    assert min(rep.align_reference[c] for c in honest) > TAU["tau_align_reference"]


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6, 7, 8])
def test_label_skew_does_not_trigger_the_alignment_checks(seed: int) -> None:
    """The existing honest fixtures: every client is dominated by one class (label skew)."""
    rows, _ = make_round(20, 0, seed=seed)
    _, dec = _report(rows, **ENABLED)
    for _, reasons in dec.values():
        assert not [r for r in reasons if "ALIGNMENT" in r]


def test_honest_false_alarm_rate_stays_near_the_calibrated_rate() -> None:
    """Three checks at a 1% null quantile each: at most about 3% of honest clients flagged."""
    flags = 0
    total = 0
    for seed in range(200, 250):  # disjoint from the calibration seeds
        rows, _ = make_round(20, 0, seed=seed)
        _, dec = _report(rows, **ENABLED)
        flags += sum(flag for flag, _ in dec.values())
        total += len(dec)
    assert flags / total <= 0.03


def test_flagged_reasons_name_the_check_and_threshold() -> None:
    rows, att = _noise_round(1, 4)
    rep, dec = _report(rows, **ENABLED)
    c = rep.client_ids[max(att)]
    z = rep.norm_z[c]
    assert f"S1:NORM_BOUND z={z:.4f}>{TAU['tau_norm_z']}" in dec[c][1]
    assert rep.thresholds["tau_norm_z"] == TAU["tau_norm_z"]
