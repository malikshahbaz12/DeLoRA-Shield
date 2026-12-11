"""delora_lab: sweep expansion, calibration and report generation on synthetic outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_common.config import ExperimentConfig
from delora_lab.calibrate import calibrate
from delora_lab.runner import detection_variants, engine_policies, variant_config, variant_id


def test_detection_variants_collapse_honest_ratios() -> None:
    cfg = ExperimentConfig.model_validate(
        {
            "name": "x",
            "sweep": {
                "attacks": ["none", "backdoor"],
                "attacker_ratios": [0.2, 0.4],
                "seeds": [0, 1],
            },
        }
    )
    vs = detection_variants(cfg)
    ids = {variant_id(v["attack"], v["ratio"], v["alpha"], v["seed"]) for v in vs}
    assert len(vs) == len(ids) == 2 + 4  # none collapses to ratio 0
    vc = variant_config(cfg, vs[-1], "x")
    assert vc.name.startswith("x.") and vc.attack.selection_seed == 7 + vs[-1]["seed"]


def test_engine_policies_e4() -> None:
    from delora_common.policy import FirewallPolicy

    base = FirewallPolicy.model_validate({"version": "1.0.0"})
    cfg = ExperimentConfig.model_validate(
        {"name": "x", "sweep": {"engine_variants": ["factors/none", "product/median"]}}
    )
    pols = engine_policies(cfg, base)
    assert pols["product/median"].stage1.representation == "product"
    assert pols["product/median"].stage1.centring == "median"


def _write_report(d: Path, ratio: float, peer: list[float], spec: list[float]) -> str:
    d.mkdir(parents=True)
    rep = {
        "spectral_ratio": ratio,
        "mp_ratio_edge": 0.05,
        "peer": {f"c{i}": v for i, v in enumerate(peer)},
        "spectral": {f"c{i}": v for i, v in enumerate(spec)},
    }
    (d / "stage1_report.json").write_text(json.dumps(rep))
    return str(d)


def test_calibrate_uses_only_requested_seeds(tmp_path: Path) -> None:
    rows = [
        {
            "seed": 0,
            "attack": "none",
            "variant": "a",
            "report_dir": _write_report(tmp_path / "a", 0.2, [0.1, 0.3], [0.1, 0.2]),
        },
        {
            "seed": 1,
            "attack": "none",
            "variant": "b",
            "report_dir": _write_report(tmp_path / "b", 0.3, [0.2, 0.4], [0.3, 0.1]),
        },
        {
            "seed": 9,
            "attack": "none",
            "variant": "c",
            "report_dir": _write_report(tmp_path / "c", 0.9, [0.9, 0.9], [0.9, 0.9]),
        },
    ]
    c = calibrate(rows, [0, 1], q=1.0, margin=0.02)
    assert c["rounds_used"] == ["a", "b"]
    assert c["tau_ratio"] == pytest.approx(0.32)
    assert c["tau_peer"] == pytest.approx(0.42)
    assert c["tau_spectral"] == pytest.approx(0.32)
    with pytest.raises(ValueError):
        calibrate(rows, [5])


def test_report_builds_without_runs(tmp_path: Path) -> None:
    from delora_lab.report import build

    text = build(tmp_path / "no-runs", "0.0.1", "2026-01-01")
    assert text.startswith("---\n") and "## Changelog" in text
    assert "Not run yet" in text


def test_posthoc_section_is_labelled_not_policy(tmp_path: Path) -> None:
    from delora_lab.report import section_posthoc

    assert "Not computed yet" in "\n".join(section_posthoc(tmp_path))
    (tmp_path / "posthoc_peer_z.json").write_text(
        json.dumps(
            {
                "tau_z": 3.75,
                "null_cal_max": 3.85,
                "null_holdout_max": 3.15,
                "rounds": [
                    {
                        "experiment": "e2_detection",
                        "variant": "v",
                        "attacker_z_min": 4.0,
                        "honest_z_max": 2.0,
                        "recall": 1.0,
                        "false_positives": 0,
                        "n_honest": 16,
                    }
                ],
            }
        )
    )
    text = "\n".join(section_posthoc(tmp_path))
    assert "NOT the policy" in text and "| e2_detection | v | 4.00 | 2.00 | 100.0% | 0/16 |" in text
