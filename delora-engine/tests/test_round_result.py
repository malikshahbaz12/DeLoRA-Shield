"""I-13: round_result.json writer, primary/comparison runs and backfill (IF-ENGINE-4)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from helpers import honest_rows, policy, sybil_rows, unit, write_round

from delora_common.policy import policy_hash
from delora_common.schemas import RoundResult
from delora_engine.firewall import round_result
from delora_engine.firewall.pipeline import run


def _round(tmp_path: Path) -> Path:
    rng = np.random.default_rng(3)
    return write_round(tmp_path, np.vstack([honest_rows(14, rng), sybil_rows(6, rng, unit(rng))]))


def _set_manifest(rdir: Path, **fields: object) -> None:
    p = rdir / "manifest.json"
    m = json.loads(p.read_text())
    m.update(fields)
    p.write_text(json.dumps(m))


def _rr(path: Path) -> RoundResult:
    return RoundResult.model_validate_json(path.read_text())


def test_round_result_agrees_with_audit_log(tmp_path: Path) -> None:
    rdir = _round(tmp_path)
    pol = policy(tau_ratio=0.05, tau_peer=0.4, tau_spectral=0.2)
    res = run(rdir, pol, run_tag="t")
    rr = _rr(rdir / "round_result.json")
    lines = [json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()]
    mine = [x for x in lines if x["round_id"] == rr.round_id and x.get("run_tag") == "t"]
    assert rr.n_clients == len(mine) == 20
    for v, n in rr.verdict_counts.items():
        assert n == sum(x["verdict"] == v for x in mine)
    assert set(rr.verdict_counts) == {"ALLOW", "QUARANTINE", "REJECT", "BLOCK"}
    assert {x["policy_hash"] for x in mine} == {rr.policy_hash} == {policy_hash(pol)}
    assert {x["policy_version"] for x in mine} == {rr.policy_version}
    extra = {
        json.dumps({k: x["extra"][k] for k in ("spectral_ratio", "stage1_seconds")}) for x in mine
    }
    assert len(extra) == 1
    e = json.loads(extra.pop())
    assert rr.spectral_ratio == e["spectral_ratio"]
    assert rr.stage1_ms == pytest.approx(e["stage1_seconds"] * 1000.0, rel=1e-12)
    assert rr.eigenvalues == sorted(rr.eigenvalues or [], reverse=True)
    assert rr.gap == pytest.approx(rr.eigenvalues[0] / rr.eigenvalues[1])  # type: ignore[index]
    assert rr.threshold is not None
    assert (rr.threshold.value, rr.threshold.statistic) == (0.05, "spectral_ratio")
    assert rr.representation == "factors" and rr.centring == "mean" and rr.decision_rule == "v1"
    assert res.report_dir is not None and (res.report_dir / "round_result.json").exists()


def test_comparison_runs_do_not_overwrite_primary(tmp_path: Path) -> None:
    rdir = _round(tmp_path)
    run(rdir, policy(), run_tag="primary")
    before = (rdir / "round_result.json").read_text()
    res = run(rdir, policy(centring="none"), run_tag="comparison", primary=False)
    assert (rdir / "round_result.json").read_text() == before
    assert res.report_dir is not None
    assert _rr(res.report_dir / "round_result.json").centring == "none"


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"simulated": True}, (True, "manifest")),
        ({"simulated": False}, (False, "manifest")),
        (
            {"kind": "round", "config": {"simulation": {"n_rounds": 1}}},
            (True, "legacy_simulator_manifest"),
        ),
        ({}, (False, "absent")),
    ],
)
def test_simulated_copied_from_manifest(
    tmp_path: Path, fields: dict[str, object], expected: tuple[bool, str]
) -> None:
    rdir = _round(tmp_path)
    if fields:
        _set_manifest(rdir, **fields)
    run(rdir, policy())
    rr = _rr(rdir / "round_result.json")
    assert (rr.simulated, rr.simulated_source) == expected


def test_backfill_primary_only_and_never_overwrites(tmp_path: Path) -> None:
    rdir = _round(tmp_path)
    p_main, p_cmp = policy(), policy(centring="none")
    run(rdir, p_main, run_tag="main")
    run(rdir, p_cmp, run_tag="cmp", primary=False)
    pipeline_copy = json.loads((rdir / "round_result.json").read_text())
    for f in rdir.rglob("round_result.json"):
        f.unlink()
    verdicts = {p: p.read_bytes() for p in rdir.rglob("verdicts.json")}
    written = round_result.backfill(tmp_path, primary_policy_hash=policy_hash(p_main))
    assert rdir / "round_result.json" in written and len(written) == 3  # round + 2 run copies
    back = json.loads((rdir / "round_result.json").read_text())
    assert back["source"] == "backfill" and back["centring"] == "mean"
    for k in ("created_utc", "source"):
        back.pop(k)
        pipeline_copy.pop(k)
    assert back == pipeline_copy
    assert round_result.backfill(tmp_path, primary_policy_hash=policy_hash(p_main)) == []
    assert {p: p.read_bytes() for p in rdir.rglob("verdicts.json")} == verdicts


def test_backfill_skips_round_level_without_unique_primary(tmp_path: Path) -> None:
    rdir = _round(tmp_path)
    run(rdir, policy(), run_tag="a", primary=False)
    (rdir / "firewall" / "a" / "round_result.json").unlink()
    round_result.backfill(tmp_path, primary_policy_hash="0" * 64)
    assert not (rdir / "round_result.json").exists()
    assert (rdir / "firewall" / "a" / "round_result.json").exists()


def test_round_result_contains_no_ground_truth(tmp_path: Path) -> None:
    rdir = _round(tmp_path)
    (tmp_path / "_labels").mkdir()
    (tmp_path / "_labels" / "round-000.json").write_text(
        json.dumps({"labels": {"client-00": "backdoor"}})
    )
    run(rdir, policy())
    text = (rdir / "round_result.json").read_text()
    assert "backdoor" not in text and "honest" not in text and "_labels" not in text
