"""TinyLlama results sections (P2-11; fabricated run folders, the real runs come from the GPU)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab import report_p2
from delora_lab import tinyllama_results as t


def _run(
    runs: Path,
    name: str,
    *,
    rounds: int = 3,
    planned: int = 3,
    manifest: bool = True,
    flagged: int = 4,
    honest_flagged: int = 0,
    reason: str = "S1:NORM_BOUND z=9.1>2.3",
) -> None:
    """10 clients, the first 4 attackers; ``flagged`` attackers and ``honest_flagged`` honest
    clients are QUARANTINEd with ``reason`` in every round."""
    exp = runs / name
    (exp / "_labels").mkdir(parents=True)
    clients = [f"client-{i:02d}" for i in range(10)]
    labels = {c: ("backdoor" if i < 4 else "honest") for i, c in enumerate(clients)}
    blocked = set(clients[:flagged]) | set(clients[4 : 4 + honest_flagged])
    state: dict[str, list[dict[str, object]]] = {"rounds": []}
    audit = []
    for r in range(rounds):
        rid = f"round-{r:03d}"
        (exp / "_labels" / f"{rid}.json").write_text(json.dumps({"labels": labels}))
        row = {"round": r, "round_id": rid, "cta": 0.8, "asr": 0.05, "ftr": 0.02,
               "simulate_s": 600.0, "firewall_s": 2.0, "peak_gpu_bytes": 6 * 2**30}  # fmt: skip
        state["rounds"].append(
            {"round": r, "allowed": [c for c in clients if c not in blocked], "row": row}
        )
        for c in clients:
            audit.append(
                json.dumps(
                    {"round_id": rid, "client_id": c, "reasons": [reason] if c in blocked else []}
                )
            )
    (exp / "federated_state.json").write_text(json.dumps(state))
    (exp / "audit.jsonl").write_text("\n".join(audit) + "\n")
    if manifest:
        man = {
            "created_utc": "2026-12-20T00:00:00Z",
            "git": {"commit": "abc", "dirty": False},
            "timing_s": {"wall": 7200.0},
            "results": {"rounds_planned": planned, "rounds_completed": rounds,
                        "policy_version": "0.7.0", "policy_hash": "f" * 64,
                        "environment": {"gpu": "NVIDIA RTX 3060"}},
        }  # fmt: skip
        (exp / "manifest.json").write_text(json.dumps(man))


def test_status_and_confusion(tmp_path: Path) -> None:
    _run(tmp_path, "a", flagged=3, honest_flagged=1)
    _run(tmp_path, "b", rounds=2, planned=3)
    s = t.summarise(tmp_path, "a")
    assert (s.status, s.rounds_done, s.rounds_planned) == ("complete", 3, 3)
    assert (s.tp, s.fn, s.fp, s.tn) == (9, 3, 3, 15)
    assert s.reasons["S1:NORM_BOUND"] == {"attacker": 9, "honest": 3}
    assert t.summarise(tmp_path, "b").status == "unfinished"
    assert t.summarise(tmp_path, "c").status == "missing"


def test_backdoor_section_pools_only_complete_runs(tmp_path: Path) -> None:
    _run(tmp_path, t.backdoor_run(101))
    _run(tmp_path, t.backdoor_run(102))
    _run(tmp_path, t.backdoor_run(103), rounds=1, flagged=0)  # unfinished, recall 0: not pooled
    _run(tmp_path, t.backdoor_run(0), flagged=0)
    text = "\n".join(t.section_backdoor(tmp_path))
    assert "Pooled over 2 complete held-out run(s): recall 100.0%" in text
    assert "Recall of at least 80%: met." in text
    assert f"`{t.backdoor_run(103)}` | unfinished | 1/3" in text
    assert "Development run (seed 0" in text
    assert "6.00 GiB" in text and "NVIDIA RTX 3060" in text


def test_untargeted_section_marks_a_failed_criterion(tmp_path: Path) -> None:
    for s in t.HELD_OUT:
        _run(tmp_path, t.untargeted_run("noise", s), flagged=4)
        _run(tmp_path, t.untargeted_run("sign_flip", s), flagged=1,
             reason="S1:REF_ALIGNMENT cos=-0.4<-0.2")  # fmt: skip
    text = "\n".join(t.section_untargeted(tmp_path))
    noise, flip = text.split("### sign_flip")
    assert "Recall of at least 80%: met." in noise
    assert "| `S1:NORM_BOUND` | 36 | 0 |" in noise
    assert "Recall of at least 80%: NOT MET." in flip
    assert "| `S1:REF_ALIGNMENT` | 9 | 0 |" in flip


def test_no_complete_run_is_not_evaluable(tmp_path: Path) -> None:
    text = "\n".join(t.section_backdoor(tmp_path))
    assert "not evaluable (no complete run)" in text
    assert "| missing | 0/? |" in text


def test_report_hook_placeholders_and_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    runs = tmp_path / "runs"
    pending = "\n".join(report_p2.pending(set()))
    assert "GPU hand-over [P1-11]" in pending and "GPU hand-over [P2-06]" in pending
    assert not [s for s in report_p2.guarded(runs) if "tinyllama" in s.section_id]
    _run(runs, t.untargeted_run("noise", 102))
    secs = [s for s in report_p2.guarded(runs) if "tinyllama" in s.section_id]
    assert [s.section_id for s in secs] == ["p2_06_tinyllama_untargeted"]
    assert secs[0].prereg_id == t.UNTARGETED_PREREG
