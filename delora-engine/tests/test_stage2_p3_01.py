"""Stage 2 temporal memory, BLOCK and probation (P3-01, P3-02, ADR-019).

The Stage 2 parameters used here (TEST_S2, PIPE_S2) are test values on synthetic
adapters, not fitted policy values; the policy values come from the ADR-019 decision 6 fit.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from helpers import DIM, policy, write_round
from test_stage1_v2 import TRIGGER, E, _noise, _tau, _write_refs, references

from delora_common.policy import FirewallPolicy, Stage2Policy, load_policy, policy_hash
from delora_common.synthetic import write_named_round
from delora_engine.firewall import stage2_temporal as s2
from delora_engine.firewall.pipeline import run
from delora_engine.firewall.stage1_spectral import project_out

REPO = Path(__file__).resolve().parents[2]
TEST_S2 = Stage2Policy(beta=0.5, k=2, tau_persist=0.5, fitted_on="test values (synthetic)")
# Pipeline tests: on these synthetic rounds honest persistence is about 0.07-0.16 and the ring's
# 0.41-0.54 (measured with tau_persist 1.0), so a test threshold of 0.3 lies between them.
PIPE_S2 = Stage2Policy(beta=0.5, k=2, tau_persist=0.3, fitted_on="test values (synthetic)")


def _with_stage2(pol: FirewallPolicy, s2p: Stage2Policy = TEST_S2) -> FirewallPolicy:
    data = pol.model_dump()
    data["stage2"] = s2p.model_dump()
    return FirewallPolicy.model_validate(data)


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


# ----------------------------------------------------------------------------- the recurrence


def test_momentum_recurrence_on_a_hand_computed_sequence() -> None:
    xs = [np.array([1.0, 0.0]), np.array([0.0, 1.0]), np.array([1.0, 0.0])]
    hist = s2.History()
    pers, counts = [], []
    for t, x in enumerate(xs):
        _, hist, steps = s2.step({"a": (True, [])}, {"a": x}, hist, TEST_S2, f"round-{t:03d}")
        pers.append(steps["a"].persistence)
        counts.append(steps["a"].count)
    # H(0) = 0 -> p = 0; H(1) = 0.5 x0 = (0.5, 0); p(1) = cos((0.5, 0), (0, 1)) = 0;
    # H(2) = 0.5 H(1) + 0.5 x1 = (0.25, 0.5); p(2) = cos((0.25, 0.5), (1, 0)) = 0.25/sqrt(0.3125).
    assert pers[0] == 0.0 and pers[1] == 0.0
    assert pers[2] == pytest.approx(0.25 / np.sqrt(0.3125))
    assert counts == [0, 0, 0]  # 0.447 < tau 0.5
    h = hist.clients["a"].h
    np.testing.assert_allclose(h, 0.5 * np.array([0.25, 0.5]) + 0.5 * xs[2])
    assert hist.clients["a"].seen == 3


def test_block_needs_quarantine_and_persistence() -> None:
    d = np.array([1.0, 0.0, 0.0])
    hist = s2.History()
    for t in range(3):
        stage1 = {"ring": (True, ["S1:X"]), "loyal": (False, []), "flip": (True, ["S1:X"])}
        res = {"ring": d, "loyal": d, "flip": d if t % 2 == 0 else -d}
        out, hist, steps = s2.step(stage1, res, hist, TEST_S2, f"round-{t:03d}")
    # ring: quarantined and persistent for 2 rounds -> BLOCK in its third round.
    assert out["ring"][1] is True and any(r.startswith("S2:PERSISTENT") for r in out["ring"][2])
    # loyal: persistent but ALLOWed by Stage 1 -> stays ALLOW.
    assert out["loyal"] == (False, False, [])
    assert steps["loyal"].count == 2
    # flip: quarantined but its direction alternates -> stays QUARANTINE.
    assert out["flip"][:2] == (True, False)


def test_absent_or_rejected_round_leaves_memory_unchanged() -> None:
    d = np.array([0.0, 1.0])
    hist = s2.History()
    _, hist, _ = s2.step({"a": (False, [])}, {"a": d}, hist, TEST_S2, "round-000")
    before = hist.clients["a"]
    _, hist, steps = s2.step({"b": (False, [])}, {"b": d}, hist, TEST_S2, "round-001")
    assert hist.clients["a"] is before and "a" not in steps
    _, hist, steps = s2.step({"a": (False, [])}, None, hist, TEST_S2, "round-002")
    assert steps["a"].persistence is None and hist.clients["a"].seen == 1


def test_residual_not_raw_direction_separates_label_skew() -> None:
    """ADR-019 decision 3: honest clients with a fixed dominant class and fresh noise each round
    are persistent in the raw direction, not in the residual; a ring with a fixed residual
    direction is persistent in both."""
    rng = np.random.default_rng(3)
    Q = E.T  # orthonormal basis of the class span (DIM x classes)
    honest_cls = rng.integers(0, len(E), size=12)
    raw_h, res_h = s2.History(), s2.History()
    raw_p: dict[str, list[float]] = {}
    res_p: dict[str, list[float]] = {}
    for t in range(5):
        rows, ids = [], []
        for i, c in enumerate(honest_cls):
            rows.append(E[c] + _noise(rng, 1, 0.6)[0])
            ids.append(f"honest-{i:02d}")
        for i in range(4):
            rows.append(0.6 * E[i % len(E)] + 0.8 * TRIGGER + _noise(rng, 1, 0.3)[0])
            ids.append(f"ring-{i}")
        Xn = np.stack([_unit(r) for r in rows])
        Rn, _ = project_out(Xn, Q)
        flags = {cid: (True, []) for cid in ids}
        rid = f"round-{t:03d}"
        _, raw_h, st_raw = s2.step(flags, dict(zip(ids, Xn, strict=True)), raw_h, TEST_S2, rid)
        _, res_h, st_res = s2.step(flags, dict(zip(ids, Rn, strict=True)), res_h, TEST_S2, rid)
        if t >= 1:
            for cid in ids:
                raw_p.setdefault(cid, []).append(st_raw[cid].persistence or 0.0)
                res_p.setdefault(cid, []).append(st_res[cid].persistence or 0.0)
    honest_raw = min(min(v) for k, v in raw_p.items() if k.startswith("honest"))
    honest_res = max(max(v) for k, v in res_p.items() if k.startswith("honest"))
    ring_res = min(min(v) for k, v in res_p.items() if k.startswith("ring"))
    assert honest_raw > 0.6  # label skew alone looks persistent in the raw direction
    assert honest_res < 0.5 < ring_res  # the residual separates them


# ----------------------------------------------------------------------------- probation


def test_founding_cohort_is_exempt_and_newcomers_are_on_probation() -> None:
    d = np.array([1.0, 0.0])
    hist = s2.History()
    out, hist, _ = s2.step(
        {"a": (False, []), "b": (False, [])}, {"a": d, "b": -d}, hist, TEST_S2, "round-000"
    )
    assert out == {"a": (False, False, []), "b": (False, False, [])}
    assert hist.founding == ["a", "b"]
    seen = []
    for t in range(1, 5):
        out, hist, steps = s2.step(
            {"a": (False, []), "new": (False, [])},
            {"a": d, "new": np.array([0.0, 1.0]) * (-1) ** t},
            hist,
            TEST_S2,
            f"round-{t:03d}",
        )
        seen.append((out["new"][0], steps["new"].probation))
        assert out["a"] == (False, False, [])
    # k = 2: QUARANTINEd in its first two rounds, then Stage 1's decision (ALLOW) stands.
    assert seen == [(True, True), (True, True), (False, False), (False, False)]


def test_fresh_identity_cannot_shed_a_blocked_history(tmp_path: Path) -> None:
    d = np.array([0.0, 0.0, 1.0])
    hist = s2.History()
    for t in range(3):
        out, hist, _ = s2.step(
            {"honest": (False, []), "sybil": (True, [])},
            {"honest": np.array([1.0, 0.0, 0.0]), "sybil": d},
            hist,
            TEST_S2,
            f"round-{t:03d}",
        )
        s2.save(tmp_path, hist)
    assert out["sybil"][1] is True  # BLOCKed by round k
    # The attacker returns as a fresh client_id with the same update.
    hist = s2.load_before(tmp_path, "round-003", earlier_rounds=["round-002"])
    verdicts = []
    for t in range(3, 6):
        out, hist, _ = s2.step(
            {"honest": (False, []), "sybil-2": (True, [])},
            {"honest": np.array([1.0, 0.0, 0.0]), "sybil-2": d},
            hist,
            TEST_S2,
            f"round-{t:03d}",
        )
        verdicts.append(out["sybil-2"][:2])
    # Never merged: on probation (QUARANTINE) for k rounds, then BLOCKed as soon as it is
    # quarantined while persistent. The old identity's history is kept.
    assert verdicts == [(True, False), (True, False), (True, True)]
    assert "sybil" in hist.clients and hist.clients["sybil"].count == 2


# ----------------------------------------------------------------------------- state files


def test_history_round_trip_resume_and_pruning(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    rounds = [{f"c{i}": rng.normal(size=6) for i in range(4)} for _ in range(4)]
    flags = {f"c{i}": (i % 2 == 0, []) for i in range(4)}

    mem = s2.History()
    expected = []
    for t, res in enumerate(rounds):
        out, mem, _ = s2.step(flags, res, mem, TEST_S2, f"round-{t:03d}")
        expected.append(out)

    got = []
    rids: list[str] = []
    for t, res in enumerate(rounds):
        rid = f"round-{t:03d}"
        h = s2.load_before(tmp_path, rid, earlier_rounds=rids)
        out, new, _ = s2.step(flags, res, h, TEST_S2, rid)
        s2.save(tmp_path, new, prune_before=h.after_round)
        if t == 2:  # a crash after the state was saved: running the round again is identical
            h2 = s2.load_before(tmp_path, rid, earlier_rounds=rids)
            again, new2, _ = s2.step(flags, res, h2, TEST_S2, rid)
            s2.save(tmp_path, new2, prune_before=h2.after_round)
            assert again == out
        got.append(out)
        rids.append(rid)
    assert got == expected
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == [
        "after-round-002.json",
        "after-round-002.npy",
        "after-round-003.json",
        "after-round-003.npy",
    ]
    final = s2.load_before(tmp_path, "round-004", earlier_rounds=rids)
    for cid, m in mem.clients.items():
        np.testing.assert_array_equal(final.clients[cid].h, m.h)
        assert final.clients[cid].count == m.count


def test_missing_earlier_history_is_an_error_not_an_empty_history(tmp_path: Path) -> None:
    assert s2.load_before(tmp_path, "round-000", earlier_rounds=[]).clients == {}
    with pytest.raises(FileNotFoundError, match="in order"):
        s2.load_before(tmp_path, "round-001", earlier_rounds=["round-000"])


def test_tampered_memory_file_is_refused(tmp_path: Path) -> None:
    _, hist, _ = s2.step({"a": (False, [])}, {"a": np.ones(3)}, s2.History(), TEST_S2, "round-000")
    s2.save(tmp_path, hist)
    np.save(tmp_path / "after-round-000.npy", np.zeros((1, 3)))
    with pytest.raises(ValueError, match="sha256"):
        s2.load_before(tmp_path, "round-001", earlier_rounds=["round-000"])


# ----------------------------------------------------------------------------- policy


def test_stage2_needs_decision_rule_v2() -> None:
    with pytest.raises(ValueError, match="decision_rule 'v2'"):
        _with_stage2(policy(decision_rule="v1"))
    assert _with_stage2(policy(decision_rule="v2")).stage2 == TEST_S2


def test_policies_without_stage2_keep_their_hash() -> None:
    pol = load_policy(REPO / "policies" / "default.yaml")
    assert pol.stage2 is None and "stage2" not in pol.canonical()
    assert policy_hash(pol).startswith("fda67628900d")


# ----------------------------------------------------------------------------- pipeline


def _multi_round(tmp_path: Path, n_rounds: int = 4) -> list[Path]:
    """20 clients per round: 14 honest (fixed dominant class, fresh noise), a ring of 6 with a
    fixed trigger direction, and in round 1 only four honest clients that share a one-off
    direction (a one-round honest outlier group)."""
    rng = np.random.default_rng(11)
    cls = rng.integers(0, len(E), size=20)
    one_off = _unit(rng.normal(size=DIM))
    dirs = []
    for t in range(n_rounds):
        rows = E[cls] + _noise(rng, 20, 1.0)
        for i in range(14, 20):
            rows[i] += 0.8 * TRIGGER
        if t == 1:
            for i in range(4):
                rows[i] += 0.8 * one_off
        dirs.append(write_round(tmp_path / "run", rows, round_id=f"round-{t:03d}"))
    return dirs


def test_pipeline_blocks_a_persistent_ring_and_not_a_one_round_outlier(tmp_path: Path) -> None:
    refs = tmp_path / "refs"
    _write_refs(refs)
    pol = _with_stage2(policy(decision_rule="v2", tau_projected_peer=_tau(references())), PIPE_S2)
    root = tmp_path / "run" / "_stage2"
    verdicts = []
    for rdir in _multi_round(tmp_path):
        res = run(rdir, pol, reference_dir=refs, stage2_root=root)
        verdicts.append({r.client_id: r.verdict.value for r in res.records})
    ring = [f"client-{i:02d}" for i in range(14, 20)]
    outliers = [f"client-{i:02d}" for i in range(4)]
    assert all(verdicts[1][c] == "QUARANTINE" for c in outliers)  # Stage 1 flags them once
    assert not any(v == "BLOCK" for t in verdicts for c, v in t.items() if c not in ring)
    assert all(verdicts[2][c] == "BLOCK" for c in ring)  # blocked by round k = 2
    assert all(verdicts[0][c] == "QUARANTINE" for c in ring)
    line = json.loads((tmp_path / "run" / "audit.jsonl").read_text().splitlines()[-1])
    assert "persistence" in line["scores"] and set(line["extra"]["stage2"]) == {
        "count",
        "rounds_seen",
        "founding",
        "probation",
    }
    blocked = [r for r in res.records if r.verdict.value == "BLOCK"]
    assert blocked and all(r.stage == "stage2" for r in blocked)


def test_pipeline_stage2_is_deterministic_and_resumable(tmp_path: Path) -> None:
    refs = tmp_path / "refs"
    _write_refs(refs)
    pol = _with_stage2(policy(decision_rule="v2", tau_projected_peer=_tau(references())), PIPE_S2)
    dirs = _multi_round(tmp_path, 3)
    a = [run(d, pol, reference_dir=refs, stage2_root=tmp_path / "s2a").records for d in dirs]
    # Resume: round 2 is run again (the state after it already exists) and gives the same records.
    again = run(dirs[2], pol, reference_dir=refs, stage2_root=tmp_path / "s2a").records
    b = [run(d, pol, reference_dir=refs, stage2_root=tmp_path / "s2b").records for d in dirs]
    key = [[(r.client_id, r.verdict, r.evidence_hash) for r in rs] for rs in a]
    assert key == [[(r.client_id, r.verdict, r.evidence_hash) for r in rs] for rs in b]
    assert [(r.client_id, r.evidence_hash) for r in again] == [
        (r.client_id, r.evidence_hash) for r in a[2]
    ]


def test_pipeline_refuses_stage2_without_a_history_folder(tmp_path: Path) -> None:
    refs = tmp_path / "refs"
    _write_refs(refs)
    rdir = _multi_round(tmp_path, 1)[0]
    with pytest.raises(ValueError, match="stage2_root"):
        run(rdir, _with_stage2(policy(decision_rule="v2")), reference_dir=refs)


def test_pipeline_probation_for_a_late_joiner(tmp_path: Path) -> None:
    refs = tmp_path / "refs"
    _write_refs(refs)
    pol = _with_stage2(policy(decision_rule="v2", tau_projected_peer=_tau(references())), PIPE_S2)
    rng = np.random.default_rng(5)
    root = tmp_path / "run"
    out = []
    for t in range(4):
        ids = [f"client-{i:02d}" for i in range(12)] + (["late-joiner"] if t >= 1 else [])
        rows = {c: E[i % len(E)] + _noise(rng, 1, 1.0)[0] for i, c in enumerate(ids)}
        rdir = write_named_round(root, rows, round_id=f"round-{t:03d}")
        res = run(rdir, pol, reference_dir=refs, stage2_root=root / "_stage2")
        out.append({r.client_id: (r.verdict.value, r.reasons) for r in res.records})
    assert [o["late-joiner"][0] for o in out[1:]] == ["QUARANTINE", "QUARANTINE", "ALLOW"]
    assert out[1]["late-joiner"][1] == ["S2:PROBATION 1/2"]
    assert all(v == "ALLOW" for o in out for c, (v, _) in o.items() if c != "late-joiner")


def test_history_keeps_first_flag_and_rings_over_rounds(tmp_path: Path) -> None:
    """P3-06: the first flag comes from Stage 2 history, probation alone is not a flag, and ring
    partners accumulate across rounds and survive a reload."""
    d = np.array([1.0, 0.0])
    hist = s2.History()
    _, hist, _ = s2.step({"a": (False, []), "b": (False, [])}, {"a": d, "b": d}, hist, TEST_S2,
                         "round-000")  # fmt: skip
    _, hist, _ = s2.step({"a": (True, []), "b": (False, []), "n": (False, [])},
                         {"a": d, "b": d, "n": d}, hist, TEST_S2, "round-001")  # fmt: skip
    hist = s2.record_rings(hist, {"a": ["a", "b"], "b": ["a", "b"], "n": ["n"]})
    _, hist, _ = s2.step({"a": (True, []), "b": (True, []), "n": (False, [])},
                         {"a": d, "b": d, "n": d}, hist, TEST_S2, "round-002")  # fmt: skip
    hist = s2.record_rings(hist, {"a": ["a", "b"], "b": ["a", "b"], "n": ["n"]})
    assert s2.first_flagged(hist) == {"a": "round-001", "b": "round-002"}  # n: probation only
    s2.save(tmp_path, hist)
    back = s2.load_before(tmp_path, "round-003", earlier_rounds=["round-002"])
    assert back.clients["a"].partners == {"b": 2} and back.clients["a"].ring_rounds == 2
    assert back.clients["n"].ring_rounds == 0 and s2.first_flagged(back) == s2.first_flagged(hist)


def test_pipeline_attribution_uses_stage2_history(tmp_path: Path) -> None:
    from test_attribution_p2_04 import POLICY as ATTR

    refs = tmp_path / "refs"
    _write_refs(refs)
    base = _with_stage2(policy(decision_rule="v2", tau_projected_peer=_tau(references())), PIPE_S2)
    # The ring members' residual cosine here is about 0.4 (ATTR's 0.68 was fitted on other
    # synthetic data), so this test links at 0.3, a test value.
    attr = ATTR.model_copy(update={"ring_cos": 0.3})
    pol = FirewallPolicy.model_validate({**base.model_dump(), "attribution": attr.model_dump()})
    root = tmp_path / "run" / "_stage2"
    for rdir in _multi_round(tmp_path, 3):
        res = run(rdir, pol, reference_dir=refs, stage2_root=root)
    ring = {f"client-{i:02d}" for i in range(14, 20)}
    att = {r.client_id: r.extra["attribution"] for r in res.records if "attribution" in r.extra}
    assert ring <= set(att)
    for c in ring:
        co = att[c]["coordination"]
        assert att[c]["first_flagged_round"] == "round-000"
        assert co["rounds_in_ring"] == 3 and set(co["persistent_partners"]) == ring - {c}
