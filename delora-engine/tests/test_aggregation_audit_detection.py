"""I-09 aggregators, I-10 audit log, I-12 detection metrics."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from helpers import policy

from delora_common.schemas import Verdict
from delora_engine.aggregation import coordinate_median, fedavg, get_aggregator, trimmed_mean
from delora_engine.audit.log import AuditLog
from delora_engine.evaluation.detection import evaluate_experiment, rejected_without_label
from delora_engine.firewall.verdicts import make_record


def _u(vals: list[float]) -> dict[str, np.ndarray]:
    return {"w": np.asarray(vals, dtype=np.float32)}


UPS = [_u([1, 10]), _u([2, 20]), _u([3, 30]), _u([4, 40]), _u([100, -100])]


def test_median_and_trimmed_mean_hand_computed() -> None:
    np.testing.assert_allclose(coordinate_median(UPS)["w"], [3, 20])
    # beta=0.2, n=5 -> trim 1 each end: col0 {2,3,4} -> 3; col1 {10,20,30} -> 20
    np.testing.assert_allclose(trimmed_mean(UPS, beta=0.2)["w"], [3, 20])
    np.testing.assert_allclose(trimmed_mean(UPS, beta=0.0)["w"], fedavg(UPS)["w"], rtol=1e-6)


def test_fedavg_weighted() -> None:
    out = fedavg([_u([0, 0]), _u([4, 8])], [1, 3])
    np.testing.assert_allclose(out["w"], [3, 6])
    with pytest.raises(ValueError):
        fedavg([_u([0])], [-1])


@pytest.mark.parametrize("name", ["fedavg", "median", "trimmed_mean"])
def test_permutation_invariant(name: str) -> None:
    agg = get_aggregator(name)
    perm = [4, 2, 0, 3, 1]
    w = [1.0, 2.0, 3.0, 4.0, 5.0]
    a = agg(UPS, w)["w"]
    b = agg([UPS[i] for i in perm], [w[i] for i in perm])["w"]
    np.testing.assert_allclose(a, b, rtol=1e-6)


def test_context_aggregators_refuse_the_plain_interface() -> None:
    for name in ("krum", "foolsgold", "fltrust"):
        with pytest.raises(ValueError, match="aggregate_round"):
            get_aggregator(name)


def test_audit_log_append_only(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.jsonl")
    pol = policy()
    r1 = make_record(
        client_id="c1",
        round_id="r0",
        verdict=Verdict.ALLOW,
        stage="stage1",
        policy=pol,
        file_sha256="x",
    )
    log.append([r1])
    first = (tmp_path / "a.jsonl").read_text()
    log.append([r1, r1], run_tag="t")
    text = (tmp_path / "a.jsonl").read_text()
    assert text.startswith(first) and len(text.splitlines()) == 3
    assert [r.get("run_tag") for r in log.read()] == [None, "t", "t"]


def test_evidence_hash_commits_to_scores() -> None:
    pol = policy()
    kw = {
        "client_id": "c",
        "round_id": "r",
        "verdict": Verdict.QUARANTINE,
        "stage": "stage1",
        "policy": pol,
        "file_sha256": "f",
    }
    a = make_record(**kw, scores={"combined": 0.9})  # type: ignore[arg-type]
    b = make_record(**kw, scores={"combined": 0.91})  # type: ignore[arg-type]
    assert a.evidence_hash != b.evidence_hash
    assert a.policy_version == pol.version


def test_detection_metrics(tmp_path: Path) -> None:
    exp = tmp_path / "exp"
    (exp / "_labels").mkdir(parents=True)
    labels = {"c0": "backdoor", "c1": "backdoor", "c2": "honest", "c3": "honest", "c4": "honest"}
    (exp / "_labels" / "round-000.json").write_text(
        json.dumps({"labels": labels, "client_skew": {"c2": 0.1, "c3": 0.5, "c4": 0.2}})
    )
    pol = policy()
    verdicts = {
        "c0": Verdict.QUARANTINE,
        "c1": Verdict.ALLOW,
        "c2": Verdict.ALLOW,
        "c3": Verdict.QUARANTINE,
        "c4": Verdict.ALLOW,
    }
    AuditLog(exp / "audit.jsonl").append(
        [
            make_record(
                client_id=c,
                round_id="round-000",
                verdict=v,
                stage="stage1",
                policy=pol,
                file_sha256="f",
                extra={"triggered": True, "stage1_seconds": 0.01},
            )
            for c, v in verdicts.items()
        ]
    )
    m = evaluate_experiment(exp)["overall"]
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 2)
    assert m["precision"] == pytest.approx(0.5) and m["recall"] == pytest.approx(0.5)
    assert m["honest_fpr"] == pytest.approx(1 / 3)
    assert m["skewed_honest_fpr"] == pytest.approx(1.0)  # c3 is the most skewed honest client


def test_a_rejected_file_without_a_label_is_named_and_changes_no_metric(tmp_path: Path) -> None:
    """N-10: `make demo` plants two bad files and said "rejected 0" about them."""
    exp = tmp_path / "exp"
    (exp / "_labels").mkdir(parents=True)
    (exp / "_labels" / "round-000.json").write_text(
        json.dumps({"labels": {"c0": "backdoor", "c1": "honest", "c2": "honest"}})
    )
    pol = policy()

    def record(client: str, verdict: Verdict) -> None:
        AuditLog(exp / "audit.jsonl").append(
            [
                make_record(
                    client_id=client,
                    round_id="round-000",
                    verdict=verdict,
                    stage="stage0" if verdict is Verdict.REJECT else "stage1",
                    policy=pol,
                    file_sha256="f",
                )
            ]
        )

    record("c0", Verdict.QUARANTINE)
    record("c1", Verdict.ALLOW)
    record("c2", Verdict.REJECT)
    before = evaluate_experiment(exp)["overall"]
    assert before["rejected"] == 1
    assert rejected_without_label(exp) == []

    record("client-99", Verdict.REJECT)
    record("client-98", Verdict.REJECT)
    after = evaluate_experiment(exp)["overall"]
    assert rejected_without_label(exp) == ["client-98", "client-99"]
    assert {k: after[k] for k in ("tp", "fp", "fn", "tn", "rejected")} == {
        k: before[k] for k in ("tp", "fp", "fn", "tn", "rejected")
    }


def test_auroc_ranking_and_ties() -> None:
    import math

    from delora_engine.evaluation.detection import auroc

    labels = {"a": "backdoor", "b": "backdoor", "c": "honest", "d": "honest"}
    assert auroc({"a": 0.9, "b": 0.8, "c": 0.1, "d": 0.2}, labels) == 1.0
    assert auroc({"a": 0.1, "b": 0.2, "c": 0.9, "d": 0.8}, labels) == 0.0
    assert auroc({"a": 0.5, "b": 0.5, "c": 0.5, "d": 0.5}, labels) == 0.5
    assert math.isnan(auroc({"c": 0.1, "d": 0.2}, {"c": "honest", "d": "honest"}))
