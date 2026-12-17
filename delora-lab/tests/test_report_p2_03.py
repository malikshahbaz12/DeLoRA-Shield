"""P2-03 results section: pooling, intervals, criteria and reason counts (fabricated test data)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab.report import guarded_sections, pending_sections, section_norm_alignment


def _round(
    runs: Path, exp: str, vid: str, eng: str, att: list[str], flagged: dict[str, str]
) -> dict:
    sim = runs / exp / vid
    rd = sim / "round-000"
    rep = rd / "firewall" / eng
    rep.mkdir(parents=True)
    (sim / "_labels").mkdir(exist_ok=True)
    ids = [f"client-{i:02d}" for i in range(10)]
    labels = {c: ("noise" if c in att else "honest") for c in ids}
    (sim / "_labels" / "round-000.json").write_text(json.dumps({"labels": labels}))
    recs = [{"client_id": c, "reasons": [flagged[c]] if c in flagged else []} for c in ids]
    (rep / "verdicts.json").write_text(json.dumps(recs))
    tp = sum(c in flagged for c in att)
    fp = sum(c in flagged for c in ids if c not in att)
    return {
        "attack": "noise" if att else "none",
        "ratio": 0.2 if att else 0.0,
        "engine": eng,
        "tp": tp,
        "fn": len(att) - tp,
        "fp": fp,
        "tn": 10 - len(att) - fp,
        "round_dir": str(rd),
        "report_dir": str(rep),
    }


def _write(runs: Path, exp: str, rows: list[dict]) -> None:
    (runs / exp).mkdir(parents=True, exist_ok=True)
    (runs / exp / "results.json").write_text(json.dumps(rows))
    (runs / exp / "manifest.json").write_text(
        json.dumps(
            {"created_utc": "2026-12-18T00:00:00Z", "git": {"commit": "abc", "dirty": False}}
        )
    )


def test_section_pools_counts_and_reports_criteria(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    runs = tmp_path / "runs"
    att = ["client-08", "client-09"]
    rows = [
        _round(runs, "p2_03_heldout", "noise-s3", "v2@0.3.0", att, {}),
        _round(runs, "p2_03_heldout", "noise-s3b", "v2@0.4.0", att,
               {"client-08": "S1:NORM_BOUND z=5>2.289", "client-09": "S1:NORM_BOUND z=5>2.289",
                "client-00": "S1:COHORT_ALIGNMENT cos=-0.3<-0.1882"}),
    ]  # fmt: skip
    _write(runs, "p2_03_heldout", rows)
    _write(runs, "p2_03_null_e1", [_round(runs, "p2_03_null_e1", "none-s3", "v2@0.3.0", [], {})])
    _write(runs, "p2_03_null_e1h", [
        _round(runs, "p2_03_null_e1h", "none-s5", "v2@0.4.0", [], {"client-01": "S1:NORM_BOUND z=3>2.289"})
    ])  # fmt: skip
    text = "\n".join(section_norm_alignment(runs))
    assert (
        "| noise | 0.2 | v2@0.4.0 | 1 | 100.0% [34.2, 100.0], n=2 | 12.5% [2.2, 47.1], n=8 | met |"
        in text
    )
    assert "| noise | 0.2 | v2@0.3.0 | 1 | 0.0% [0.0, 65.8], n=2 |" in text
    assert "C3 noise" in text and "rises (met)" in text
    assert "| v2@0.4.0 | 1 | 10.0% [1.8, 40.4], n=10 |" in text
    assert "C4" in text and "not met" in text.split("C4")[1].split("\n")[0]
    assert "| `S1:NORM_BOUND` | 2 | 0 | 1 |" in text
    assert "| `S1:COHORT_ALIGNMENT` | 0 | 1 | 0 |" in text
    assert (tmp_path / "docs/results/manifests/p2_03_heldout.json").is_file()


def test_unfinished_run_renders_a_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    sections = guarded_sections(tmp_path / "runs")
    assert "p2_03_norm_alignment" not in {s.section_id for s in sections}
    assert any("Not run yet: `make p2-03-heldout`" in line for line in pending_sections(sections))
