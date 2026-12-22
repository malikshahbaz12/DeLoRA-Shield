"""P2-07 v3 protocol analysis (fabricated run folders; the real runs come from the lab PC)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab import report_p2, v3_protocol
from delora_lab.v3_protocol import N_ROUNDS, collect, criteria, run_name, run_status, section

MANIFEST = {"created_utc": "2026-12-19T00:00:00Z", "git": {"commit": "abc", "dirty": False}}


def _run(
    runs: Path,
    arm: str,
    ratio: float,
    seed: int,
    *,
    cta: float = 0.9,
    asr: float = 0.03,
    flagged: int = 0,
    honest_flagged: int = 0,
    rounds: int = N_ROUNDS,
    manifest: bool = True,
) -> Path:
    """A federated run folder: 20 clients, ratio*20 attackers; ``flagged`` attackers and
    ``honest_flagged`` honest clients are not ALLOWed in every round."""
    exp = runs / run_name(arm, ratio, seed)
    (exp / "_labels").mkdir(parents=True)
    n_att = round(20 * ratio)
    clients = [f"client-{i:02d}" for i in range(20)]
    labels = {c: ("backdoor" if i < n_att else "honest") for i, c in enumerate(clients)}
    blocked = set(clients[:flagged]) | set(clients[n_att : n_att + honest_flagged])
    state = {"rounds": []}
    for r in range(rounds):
        rid = f"round-{r:03d}"
        (exp / "_labels" / f"{rid}.json").write_text(json.dumps({"labels": labels}))
        state["rounds"].append(
            {
                "round": r,
                "allowed": [c for c in clients if c not in blocked],
                "row": {"round": r, "round_id": rid, "cta": cta, "asr": asr},
            }
        )
    (exp / "federated_state.json").write_text(json.dumps(state))
    if manifest:
        (exp / "manifest.json").write_text(json.dumps(MANIFEST))
    return exp


def _full(runs: Path, *, fw_asr: float = 0.03, fw_flag: int | None = None) -> None:
    for seed in v3_protocol.SEEDS:
        for ratio in v3_protocol.RATIOS:
            n_att = round(20 * ratio)
            _run(runs, "fw", ratio, seed, asr=fw_asr if ratio else 0.03,
                 flagged=n_att if fw_flag is None else fw_flag)  # fmt: skip
            _run(runs, "off", ratio, seed, asr=0.03 if ratio == 0 else 0.95, cta=0.9)


def test_run_status_distinguishes_complete_unfinished_and_missing(tmp_path: Path) -> None:
    _run(tmp_path, "fw", 0.4, 10)
    _run(tmp_path, "fw", 0.4, 11, rounds=3, manifest=False)
    assert run_status(tmp_path, run_name("fw", 0.4, 10)) == ("complete", N_ROUNDS)
    assert run_status(tmp_path, run_name("fw", 0.4, 11)) == ("unfinished", 3)
    assert run_status(tmp_path, run_name("fw", 0.4, 12)) == ("missing", 0)
    # only complete runs contribute rows
    assert {r.seed for r in collect(tmp_path)} == {10}


def test_confusion_counts_attackers_and_honest_clients(tmp_path: Path) -> None:
    _run(tmp_path, "fw", 0.4, 10, flagged=6, honest_flagged=1)
    rows = collect(tmp_path)
    assert len(rows) == N_ROUNDS
    assert (rows[0].tp, rows[0].fn, rows[0].fp, rows[0].tn) == (6, 2, 1, 11)


def test_all_criteria_met_when_the_firewall_removes_every_attacker(tmp_path: Path) -> None:
    _full(tmp_path)
    c = criteria(collect(tmp_path))
    assert {k: v[0] for k, v in c.items()} == {"C1": True, "C2": True, "C3": True, "C4": True}


def test_criteria_fail_when_attackers_get_through(tmp_path: Path) -> None:
    _full(tmp_path, fw_asr=0.5, fw_flag=0)
    c = criteria(collect(tmp_path))
    assert c["C1"][0] is False and c["C3"][0] is False
    assert c["C2"][0] is True and c["C4"][0] is True


def test_missing_runs_make_criteria_not_evaluable_and_are_listed(tmp_path: Path) -> None:
    _run(tmp_path, "fw", 0.4, 10, flagged=8)
    _run(tmp_path, "off", 0.4, 10, rounds=2, manifest=False)
    assert all(v[0] is None for v in criteria(collect(tmp_path)).values())
    text = "\n".join(section(tmp_path))
    assert "Runs complete: 1 of 40." in text
    assert f"`{run_name('off', 0.4, 10)}` (unfinished, 2 rounds)" in text
    assert "C1: not evaluable" in text
    assert "0.4.0 re-score not run yet" in text


def test_section_reports_the_paired_effect_and_criteria(tmp_path: Path) -> None:
    _full(tmp_path)
    text = "\n".join(section(tmp_path))
    assert "Runs complete: 40 of 40." in text
    assert "Not used" not in text
    assert "- ratio 0.4: 92.0% [92.0, 92.0], n=5" in text
    for cid in ("C1", "C2", "C3", "C4"):
        assert f"- {cid}: met" in text


def test_report_hook_guards_the_section_and_shows_a_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    runs = tmp_path / "runs"
    assert report_p2.guarded(runs) == []
    assert "lab-PC hand-over [H5]" in "\n".join(report_p2.pending(set()))
    _run(runs, "fw", 0.4, 10)
    secs = [s for s in report_p2.guarded(runs) if s.prereg_id == v3_protocol.PREREG_ID]
    assert [s.section_id for s in secs] == [report_p2.V3_SECTION]
    assert (tmp_path / "docs/results/manifests" / f"{run_name('fw', 0.4, 10)}.json").is_file()
    assert report_p2.V3_TITLE not in "\n".join(report_p2.pending({report_p2.V3_SECTION}))


def test_section_states_the_hardware_of_every_seed(tmp_path: Path) -> None:
    _full(tmp_path)
    for arm in v3_protocol.ARMS:
        for ratio in v3_protocol.RATIOS:
            for seed in (10, 11):
                man = {**MANIFEST, "results": {"environment": {"gpu": "Tesla T4"}}}
                path = tmp_path / run_name(arm, ratio, seed) / "manifest.json"
                path.write_text(json.dumps(man))
    assert v3_protocol.hardware(tmp_path, [run_name("fw", 0.2, s) for s in (10, 12)]) == {
        "CPU": [12],
        "Tesla T4": [10],
    }
    text = "\n".join(section(tmp_path))
    assert "CPU for seeds 12, 13, 14; Tesla T4 for seeds 10, 11." in text
