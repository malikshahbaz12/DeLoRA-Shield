"""delora_lab.attribution_eval over a hand-built scored experiment (P2-05)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from delora_engine.firewall.attribution import ring_id
from delora_lab.attribution_eval import main


def _att(payload: str, kind: str = "lone", members: list[str] | None = None) -> dict[str, Any]:
    return {
        "payload": payload,
        "coordination": {"kind": kind, "ring_id": ring_id(members) if members else None},
    }


def _experiment(tmp: Path, seed: int) -> Path:
    variant = f"backdoor-r0.4-a0.5-s{seed}"
    sim = tmp / "e2_holdout" / variant
    (sim / "_labels").mkdir(parents=True)
    labels = {"c0": "honest", "c1": "honest", "c2": "backdoor", "c3": "backdoor"}
    (sim / "_labels" / "round-000.json").write_text(
        json.dumps({"round_id": "round-000", "labels": labels})
    )
    exp = tmp / "p2_05_attr_backdoor"
    exp.mkdir()
    row = {
        "variant": variant,
        "engine": "attribution",
        "attack": "backdoor",
        "ratio": 0.4,
        "alpha": 0.5,
        "seed": seed,
        "policy_version": "0.5.0",
        "policy_hash": "abc",
        "round_dir": str(sim / "round-000"),
    }
    (exp / "results.json").write_text(json.dumps([row]))
    tag = f"{variant}|attribution"
    ring = ["c2", "c3"]
    recs = [
        {"client_id": "c0", "verdict": "ALLOW"},
        {"client_id": "c1", "verdict": "QUARANTINE", "extra": {"attribution": _att("unknown")}},
        {
            "client_id": "c2",
            "verdict": "QUARANTINE",
            "extra": {"attribution": _att("backdoor_like", "ring", ring)},
        },
        {"client_id": "c3", "verdict": "ALLOW"},
    ]
    with (exp / "audit.jsonl").open("w") as fh:
        # an older record of the same tag, superseded by the later one
        fh.write(
            json.dumps(
                {"round_id": "round-000", "run_tag": tag, "client_id": "c3", "verdict": "BLOCK"}
            )
            + "\n"
        )
        for r in recs:
            fh.write(json.dumps({"round_id": "round-000", "run_tag": tag, **r}) + "\n")
    return exp


def test_heldout_evaluation_end_to_end(tmp_path: Path) -> None:
    _experiment(tmp_path, seed=3)
    out = tmp_path / "eval.json"
    main(["--runs-dir", str(tmp_path), "--experiments", "p2_05_attr_backdoor", "--out", str(out)])
    res = json.loads(out.read_text())
    pooled = res["pooled"]
    assert pooled["n_client_rounds"] == 4
    assert pooled["confusion"]["backdoor"]["backdoor_like"] == 1
    assert pooled["confusion"]["backdoor"]["none"] == 1  # the later ALLOW wins
    assert pooled["confusion"]["honest"]["unknown"] == 1
    assert pooled["classes"]["backdoor"]["recall"]["estimate"] == 0.5
    assert pooled["coordination"]["group_exact"]["estimate"] == 1.0
    assert pooled["classes"]["noise"]["recall"]["estimate"] is None  # NaN -> null, not 0
    assert list(res["cells"]) == ["backdoor-r0.4"]
    assert res["policies"] == [["0.5.0", "abc"]]
    assert (out.parent / "manifest.json").exists()


def test_development_seeds_are_refused(tmp_path: Path) -> None:
    _experiment(tmp_path, seed=1)
    with pytest.raises(ValueError, match="fit seed"):
        main(
            [
                "--runs-dir",
                str(tmp_path),
                "--experiments",
                "p2_05_attr_backdoor",
                "--out",
                str(tmp_path / "x.json"),
            ]
        )


def test_attribution_policy_yaml_writes_a_valid_new_version(tmp_path: Path) -> None:
    from delora_common.policy import load_policy, policy_hash
    from delora_lab.attribution_fit import attribution_policy_yaml

    repo = Path(__file__).resolve().parents[2]
    base = (repo / "policies/norm_alignment.yaml").read_text()
    scales = {
        k: 0.1
        for k in (
            "norm_z",
            "cos_reference",
            "cos_trimmed_mean",
            "eff_rank_ratio",
            "projected_peer",
            "class_concentration",
        )
    }
    res: dict[str, Any] = {
        "noise_norm_z": 3.0,
        "noise_eff_rank": None,
        "noise_cos_abs": 0.05,
        "flip_cos_reference": None,
        "flip_cos_trimmed": -0.01,
        "flip_norm_abs_z": None,
        "backdoor_eff_rank": 0.35,
        "backdoor_projected_peer": 0.2,
        "backdoor_concentration": None,
        "ring_cos": 0.25,
        "scales": scales,
        "top_layers": 3,
        "fitted_on": "test",
        "fit": {
            "noise_norm_z": {"threshold": 3.0, "youden_j": 0.9, "kept": True},
            "ring_cos": {"youden_j": 0.9, "n_pos": 3, "n_neg": 7},
        },
    }
    text = attribution_policy_yaml(base, res, version="9.9.9", base_label="x (0.4.0)")
    out = tmp_path / "a.yaml"
    out.write_text(text)
    pol = load_policy(out)
    old = load_policy(repo / "policies/norm_alignment.yaml")
    assert pol.version == "9.9.9" and pol.attribution is not None
    assert pol.attribution.noise_eff_rank is None and pol.attribution.ring_cos == 0.25
    assert pol.stage1 == old.stage1  # detection unchanged
    assert policy_hash(pol) != policy_hash(old)
    assert "#   ring_cos: threshold 0.25, J 0.9, kept" in text
    assert "# 9.9.9  attribution rules added" in text and text.startswith("# Policy 9.9.9 = x")
