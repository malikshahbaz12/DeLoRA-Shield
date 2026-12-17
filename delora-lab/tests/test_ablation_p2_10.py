"""P2-10: the score ablation on a hand-made Stage 1 report."""

from __future__ import annotations

import json
from pathlib import Path

from delora_lab.ablation import ablate, detectors, main

TH = {
    "tau_ratio": 0.2,
    "tau_peer": 0.5,
    "tau_spectral": 0.5,
    "tau_projected_peer": 0.3,
    "tau_norm_z": 2.0,
    "tau_align_reference": -0.3,
    "tau_align_cohort": -0.2,
}
# a: projected peer only; b: norm only; c: peer and spectral (and a round spike); h1, h2 honest,
# h2 fires the cohort alignment (a false positive of that score alone)
REPORT = {
    "client_ids": ["a", "b", "c", "h1", "h2"],
    "spectral_ratio": 0.25,
    "thresholds": TH,
    "peer": {"a": 0.1, "b": 0.1, "c": 0.9, "h1": 0.1, "h2": 0.1},
    "spectral": {"a": 0.1, "b": 0.1, "c": 0.9, "h1": 0.1, "h2": 0.1},
    "projected_peer": {"a": 0.5, "b": 0.0, "c": 0.0, "h1": 0.0, "h2": 0.0},
    "norm_z": {"a": 0.0, "b": 5.0, "c": 0.0, "h1": 0.0, "h2": 0.0},
    "align_reference": {"a": 0.0, "b": 0.0, "c": 0.0, "h1": 0.0, "h2": 0.0},
    "align_cohort": {"a": 0.0, "b": 0.0, "c": 0.0, "h1": 0.0, "h2": -0.5},
}
LABELS = {"a": "backdoor", "b": "backdoor", "c": "backdoor", "h1": "honest", "h2": "honest"}
ROW = {"attack": "backdoor", "ratio": 0.6, "seed": 3, "variant": "v", "policy_version": "0.4.0"}


def test_each_detector_by_hand() -> None:
    res = ablate([(ROW, REPORT, LABELS)])["backdoor-r0.6"]["detectors"]
    tp = {k: v["tp"] for k, v in res.items()}
    fp = {k: v["fp"] for k, v in res.items()}
    assert tp["all_scores"] == 3 and fp["all_scores"] == 1
    assert tp["without_projected_peer"] == 2 and tp["without_norm_bound"] == 2
    assert tp["without_peer"] == 3  # c is still caught by spectral alone
    assert fp["without_cohort_alignment"] == 0
    assert tp["only_peer"] == tp["only_spectral"] == 1 and tp["only_ref_alignment"] == 0
    assert tp["rule_v1"] == 1  # c: spike AND peer AND spectral
    assert tp["policy_0.3.0"] == 1 and tp["policy_0.4.0"] == 2 and fp["policy_0.4.0"] == 1
    assert res["all_scores"]["recall"]["estimate"] == 1.0 and res["all_scores"]["recall"]["n"] == 3
    assert len(detectors()) == 1 + 6 + 6 + 3


def test_main_reads_only_0_4_0_rounds(tmp_path: Path) -> None:
    exp = tmp_path / "exp"
    rd = tmp_path / "sim" / "v" / "round-000"
    (rd.parent / "_labels").mkdir(parents=True)
    (rd.parent / "_labels" / "round-000.json").write_text(json.dumps({"labels": LABELS}))
    rep_dir = rd / "firewall" / "x"
    rep_dir.mkdir(parents=True)
    (rep_dir / "stage1_report.json").write_text(json.dumps(REPORT))
    rows = [
        {**ROW, "round_dir": str(rd), "report_dir": str(rep_dir)},
        {**ROW, "policy_version": "0.3.0", "round_dir": str(rd), "report_dir": "missing"},
    ]
    exp.mkdir()
    (exp / "results.json").write_text(json.dumps(rows))
    out = tmp_path / "abl" / "a.json"
    main(["--runs-dir", str(tmp_path), "--experiments", "exp", "--out", str(out)])
    res = json.loads(out.read_text())["exp"]["backdoor-r0.6"]
    assert res["seeds"] == [3] and res["detectors"]["all_scores"]["tp"] == 3
    assert (out.parent / "manifest.json").exists()
