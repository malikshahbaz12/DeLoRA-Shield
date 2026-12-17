"""P2-03: calibration of the norm bound and alignment checks (ADR-021)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from delora_common.policy import load_policy, policy_hash
from delora_lab.calibrate import calibrate_norm_alignment, measuring_policy

REPO = Path(__file__).resolve().parents[2]


def test_measuring_policy_computes_but_cannot_fire() -> None:
    base = load_policy(REPO / "policies/default.yaml")
    m = measuring_policy(base)
    assert m.stage1.norm_bound and m.stage1.alignment
    assert m.stage1.tau_norm_z == math.inf
    assert m.stage1.tau_align_reference == -math.inf == m.stage1.tau_align_cohort
    # Everything else is the base policy.
    assert (
        m.stage1.model_copy(
            update={
                "norm_bound": False,
                "tau_norm_z": None,
                "alignment": False,
                "tau_align_reference": None,
                "tau_align_cohort": None,
            }
        )
        == base.stage1
    )
    assert m.version == base.version


def test_thresholds_are_tail_quantiles_with_margin() -> None:
    rng = np.random.default_rng(0)
    scores = {
        "rounds": ["a", "b"],
        "norm_z": list(rng.normal(size=1000)),
        "align_reference": list(rng.normal(size=1000)),
        "align_cohort": list(rng.normal(loc=0.1, size=1000)),
    }
    res = calibrate_norm_alignment(scores, q=0.99, margin=0.02)
    assert res["tau_norm_z"] == round(float(np.quantile(scores["norm_z"], 0.99)) + 0.02, 4)
    assert res["tau_align_reference"] == round(
        float(np.quantile(scores["align_reference"], 0.01)) - 0.02, 4
    )
    assert res["tau_align_cohort"] == round(
        float(np.quantile(scores["align_cohort"], 0.01)) - 0.02, 4
    )
    assert res["n_rounds"] == 2 and res["n_client_scores"] == 1000


def test_policy_0_4_0_holds_the_calibrated_values() -> None:
    """policies/norm_alignment.yaml = default 0.3.0 plus the checks with the E-1 calibration."""
    p = load_policy(REPO / "policies/norm_alignment.yaml")
    base = load_policy(REPO / "policies/default.yaml")
    assert p.version == "0.4.0"
    assert (p.stage1.tau_norm_z, p.stage1.tau_align_reference, p.stage1.tau_align_cohort) == (
        2.289,
        -0.3014,
        -0.1882,
    )
    stripped = p.stage1.model_copy(
        update={
            "norm_bound": False,
            "tau_norm_z": None,
            "alignment": False,
            "tau_align_reference": None,
            "tau_align_cohort": None,
        }
    )
    assert stripped == base.stage1 and p.stage0 == base.stage0
    assert policy_hash(p) != policy_hash(base)


def test_refuses_without_null_rounds(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no all-honest"):
        calibrate_norm_alignment(
            {"rounds": [], "norm_z": [], "align_reference": [], "align_cohort": []}
        )
