"""P3-01 in the API: client rows of Stage 2 records, and the Stage 2 preset gate (ADR-019)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import yaml

from delora_api.app import _stage2_available
from delora_api.service import _row
from delora_api.settings import Settings

REPO = Path(__file__).resolve().parents[2]


def _rec(verdict: str, stage: str, reasons: list[str], stage2: bool) -> dict[str, Any]:
    extra: dict[str, Any] = {"file_sha256": "0" * 64}
    if stage2:
        extra["stage2"] = {"count": 2, "rounds_seen": 3, "founding": True, "probation": False}
    return {
        "client_id": "c", "verdict": verdict, "stage": stage, "reasons": reasons, "scores": {},
        "policy_version": "0.9.0", "policy_hash": "h", "evidence_hash": "e", "extra": extra,
    }  # fmt: skip


def test_client_rows_of_stage2_records() -> None:
    block = _row(_rec("BLOCK", "stage2", ["S1:SKEW_PROJECTED_PEER x", "S2:PERSISTENT y"], True))
    assert block.spectral_flag is True and block.temporal_flag is True
    probation = _row(_rec("QUARANTINE", "stage2", ["S2:PROBATION 1/2"], True))
    assert probation.spectral_flag is False and probation.temporal_flag is True
    quarantine = _row(_rec("QUARANTINE", "stage1", ["S1:SKEW_PROJECTED_PEER x"], True))
    assert quarantine.spectral_flag is True and quarantine.temporal_flag is False
    allow = _row(_rec("ALLOW", "stage1", [], True))
    assert allow.spectral_flag is False and allow.temporal_flag is False
    old = _row(_rec("QUARANTINE", "stage1", ["S1:SKEW_PROJECTED_PEER x"], False))
    assert old.spectral_flag is True and old.temporal_flag is None  # no Stage 2 in its policy
    rejected = _row(_rec("REJECT", "stage0", ["S0-10:HASH_MISMATCH x"], False))
    assert rejected.spectral_flag is None and rejected.temporal_flag is None


def test_stage2_preset_needs_an_active_policy_with_stage2(tmp_path: Path) -> None:
    base = Settings(RUNS_DIR=tmp_path, POLICIES_DIR=REPO / "policies")
    assert _stage2_available(base) is False  # default.yaml has no stage2 block
    pol = tmp_path / "policies"
    pol.mkdir()
    shutil.copy(REPO / "policies" / "default.yaml", pol / "default.yaml")
    data = yaml.safe_load((pol / "default.yaml").read_text())
    data["version"] = "9.9.9"
    data["stage2"] = {"beta": 0.5, "k": 2, "tau_persist": 0.4, "fitted_on": "test"}
    (pol / "s2.yaml").write_text(yaml.safe_dump(data))
    assert _stage2_available(Settings(RUNS_DIR=tmp_path, POLICIES_DIR=pol, ACTIVE_POLICY="s2.yaml"))
    missing = Settings(RUNS_DIR=tmp_path, POLICIES_DIR=pol, ACTIVE_POLICY="nope.yaml")
    assert _stage2_available(missing) is False
