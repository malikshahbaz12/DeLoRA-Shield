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


def _report_rows(tmp: Path, n_rounds: int = 3) -> list[dict]:
    import json as _json

    rng = np.random.default_rng(1)
    rows = []
    for k in range(n_rounds):
        d = tmp / f"round-{k:03d}"
        d.mkdir()
        ids = [f"c{i}" for i in range(10)]
        rep = {
            "spectral_ratio": 0.1 + 0.01 * k,
            "mp_ratio_edge": 0.05,
            "peer": {c: float(rng.uniform(0, 0.5)) for c in ids},
            "spectral": {c: float(rng.uniform(0, 0.4)) for c in ids},
            "projected_peer": {c: float(rng.uniform(0, 0.3)) for c in ids},
            "norm_z": {c: float(rng.normal()) for c in ids},
            "align_reference": {c: float(rng.normal(0.1, 0.1)) for c in ids},
            "align_cohort": {c: float(rng.normal(0.05, 0.1)) for c in ids},
        }
        (d / "stage1_report.json").write_text(_json.dumps(rep))
        rows.append(
            {"seed": 0, "attack": "none", "variant": f"round-{k:03d}", "report_dir": str(d)}
        )
    return rows


def test_federated_calibration_collects_the_adr_021_scores(tmp_path: Path) -> None:
    from delora_lab.calibrate import calibrate

    res = calibrate(_report_rows(tmp_path), [0])
    for key in ("tau_projected_peer", "tau_norm_z", "tau_align_reference", "tau_align_cohort"):
        assert key in res
    assert res["n_client_scores"] == 30


def test_write_policy_fills_the_measurement_policy(tmp_path: Path) -> None:
    from delora_lab.calibrate import calibrate, calibrated_policy_yaml

    res = calibrate(_report_rows(tmp_path), [0])
    base = (REPO / "policies/tinyllama.yaml").read_text()
    assert load_policy(REPO / "policies/tinyllama.yaml").stage1.tau_projected_peer == math.inf
    text = calibrated_policy_yaml(
        base, res, version="0.7.0", source="runs/p1_tinyllama_calibration", enable_checks=False
    )
    out = tmp_path / "tinyllama.yaml"
    out.write_text(text)
    pol = load_policy(out)
    assert pol.version == "0.7.0" and pol.model == "tinyllama"
    assert pol.stage1.decision_rule == "v2"
    assert pol.stage1.tau_projected_peer == res["tau_projected_peer"]
    assert pol.stage1.tau_norm_z == res["tau_norm_z"] and not pol.stage1.norm_bound
    assert not pol.stage1.alignment and pol.stage1.tau_align_cohort == res["tau_align_cohort"]
    assert pol.stage0 == load_policy(REPO / "policies/tinyllama.yaml").stage0
    assert "--federated-run runs/p1_tinyllama_calibration" in text
    assert "# 0.7.0  calibrated on" in text and "# 0.6.0  measurement" in text
    on = calibrated_policy_yaml(base, res, version="0.7.0", source="x", enable_checks=True)
    out.write_text(on)
    assert load_policy(out).stage1.norm_bound


def test_write_policy_refuses_a_version_another_file_uses(tmp_path: Path) -> None:
    from delora_lab.calibrate import version_in_use

    target = REPO / "policies/tinyllama.yaml"
    assert (
        version_in_use(REPO / "policies", "0.3.0", except_file=target)
        == REPO / "policies/default.yaml"
    )
    assert version_in_use(REPO / "policies", "0.6.0", except_file=target) is None  # its own version
    assert version_in_use(REPO / "policies", "0.7.0", except_file=target) is None


def test_policy_versions_are_unique_across_the_directory() -> None:
    versions = [load_policy(p).version for p in sorted((REPO / "policies").glob("*.yaml"))]
    assert len(versions) == len(set(versions)), versions
