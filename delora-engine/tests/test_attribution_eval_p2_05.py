"""P2-05: confusion matrix, per-class metrics, coordination and time to first flag."""

from __future__ import annotations

from typing import Any

import pytest

from delora_engine.evaluation.attribution import (
    PREDICTED_CLASSES,
    TRUE_CLASSES,
    Outcome,
    class_metrics,
    confusion,
    coordination,
    evaluate_attribution,
    outcomes_of_round,
    time_to_first_flag,
    true_groups,
)
from delora_engine.evaluation.stats import wilson
from delora_engine.firewall.attribution import ring_id


def _att(payload: str, kind: str = "lone", members: list[str] | None = None) -> dict[str, Any]:
    ring = ring_id(members) if kind == "ring" and members else None
    return {"payload": payload, "coordination": {"kind": kind, "ring_id": ring}}


LABELS = {
    "c0": "honest",
    "c1": "honest",
    "c2": "honest",
    "c3": "backdoor",
    "c4": "backdoor",
    "c5": "backdoor",
}


def _records() -> dict[str, dict[str, Any]]:
    ring = ["c3", "c4", "c5"]
    return {
        "c0": {"verdict": "ALLOW"},
        "c1": {"verdict": "ALLOW"},
        "c2": {"verdict": "QUARANTINE", "extra": {"attribution": _att("unknown")}},
        "c3": {
            "verdict": "QUARANTINE",
            "extra": {"attribution": _att("backdoor_like", "ring", ring)},
        },
        "c4": {
            "verdict": "BLOCK",
            "extra": {"attribution": _att("backdoor_like", "ring", ["c3", "c4"])},
        },
        "c5": {"verdict": "ALLOW"},
    }


def test_confusion_has_every_row_and_column_and_keeps_unknown() -> None:
    outs = outcomes_of_round("v", "round-000", LABELS, _records())
    m = confusion(outs)
    assert list(m) == list(TRUE_CLASSES)
    assert all(list(row) == list(PREDICTED_CLASSES) for row in m.values())
    assert m["honest"] == {
        "none": 2,
        "backdoor_like": 0,
        "noise_like": 0,
        "sign_flip_like": 0,
        "unknown": 1,
    }
    assert m["backdoor"]["backdoor_like"] == 2 and m["backdoor"]["none"] == 1
    assert sum(sum(r.values()) for r in m.values()) == 6


def test_class_metrics_are_wilson_of_the_counts() -> None:
    m = confusion(outcomes_of_round("v", "round-000", LABELS, _records()))
    cm = class_metrics(m)
    assert cm["backdoor"]["recall"] == wilson(2, 3)
    assert cm["backdoor"]["precision"] == wilson(2, 2)
    assert cm["backdoor"]["flag_recall"] == wilson(2, 3)
    assert cm["honest"]["false_positive_rate"] == wilson(1, 3)
    assert cm["noise"]["recall"].n == 0  # no noise clients: NaN, not 0


def test_true_groups() -> None:
    g = true_groups(LABELS)
    assert g["c3"] == g["c4"] == ["c3", "c4", "c5"] and "c0" not in g
    lone = true_groups({"a": "honest", "b": "backdoor", "c": "noise", "d": "noise"})
    assert lone == {"b": ["b"], "c": ["c"], "d": ["d"]}


def test_coordination_kind_and_exact_group() -> None:
    outs = outcomes_of_round("v", "round-000", LABELS, _records())
    res = coordination(outs, {("v", "round-000"): true_groups(LABELS)})
    # flagged attackers c3 (ring, exact group) and c4 (ring, wrong members); c5 not flagged
    assert res["kind_accuracy"] == wilson(2, 2)
    assert res["group_exact"] == wilson(1, 2)


def test_flagged_without_attribution_is_an_error() -> None:
    recs = _records()
    recs["c3"] = {"verdict": "QUARANTINE"}
    outs = outcomes_of_round("v", "round-000", LABELS, recs)
    with pytest.raises(ValueError, match="attribution on"):
        confusion(outs)


def test_missing_record_is_an_error() -> None:
    recs = _records()
    del recs["c5"]
    with pytest.raises(ValueError, match="no audit record"):
        outcomes_of_round("v", "round-000", LABELS, recs)


def test_time_to_first_flag() -> None:
    def o(variant: str, rnd: str, cid: str, flagged: bool) -> Outcome:
        verdict = "QUARANTINE" if flagged else "ALLOW"
        return Outcome(variant, rnd, cid, "noise", verdict, _att("noise_like") if flagged else None)

    outs = [
        o("v", "round-000", "a", True),
        o("v", "round-001", "a", True),
        o("v", "round-001", "b", True),  # given out of order on purpose
        o("v", "round-000", "b", False),
        o("v", "round-000", "c", False),
        o("v", "round-001", "c", False),
        o("w", "round-000", "a", False),  # the same id in another variant is another attacker
        o("w", "round-001", "a", False),
        o("w", "round-002", "a", True),
        Outcome("v", "round-000", "h", "honest", "ALLOW"),
    ]
    t = time_to_first_flag(outs)
    assert t["attackers"] == 4 and t["never_flagged"] == 1
    assert t["mean_rounds"].estimate == pytest.approx(1.0) and t["mean_rounds"].n == 3
    assert t["median_rounds"] == 1.0


def test_evaluate_attribution_summary() -> None:
    outs = outcomes_of_round("v", "round-000", LABELS, _records())
    res = evaluate_attribution(outs, {("v", "round-000"): true_groups(LABELS)})
    assert res["n_client_rounds"] == 6
    assert set(res) == {
        "n_client_rounds",
        "confusion",
        "classes",
        "coordination",
        "time_to_first_flag",
    }
