"""The quick run's progress is the share of the whole run that is done, so it never falls.

Real mode trains every round before the firewall judges the first one. Training is replaced here
by the engine's synthetic rounds; the worker, its watcher and the firewall are the real ones.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from delora_api.lab import scenario, worker
from delora_api.lab.models import LabJobRequest
from delora_engine.evaluation.synthetic import write_round

REPO = Path(__file__).parent.parent.parent
POLICY = REPO / "experiments/lab/synthetic_policy.yaml"


def _lines(job_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (job_dir / "progress.jsonl").read_text().splitlines()]


def _request(mode: str, rounds: int, n: int = 5) -> LabJobRequest:
    return LabJobRequest.model_validate(
        {
            "mode": mode,
            "n_clients": n,
            "attacker_ratio": 0.4,
            "dirichlet_alpha": 0.5,
            "attack": "backdoor",
            "rounds": rounds,
            "seed": 0,
        }
    )


def _run_real(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, req: LabJobRequest
) -> list[dict[str, Any]]:
    out = tmp_path / "out"

    def simulate(ctx: Any, global0: Any) -> list[SimpleNamespace]:
        """Writes the rounds as the simulator does: one client at a time, then the next round."""
        results = []
        for r in range(req.rounds):
            rid = f"round-{r:03d}"
            rows, _ = scenario.rows(req.n_clients, req.attacker_ratio, req.attack, req.seed, r)
            rdir = write_round(out, rows, round_id=rid)
            for k in range(1, req.n_clients + 1):
                done = {f"client-{i:02d}": {} for i in range(k)}
                (rdir / "sim_progress.json").write_text(json.dumps(done))
                time.sleep(0.03)
            results.append(SimpleNamespace(round_dir=rdir))
        return results

    setup = SimpleNamespace(
        exp_dir=out, tokenizer=None, base_with_head=None, data=None, global0=None
    )
    monkeypatch.setattr(worker, "WATCH_S", 0.005)
    monkeypatch.setattr("delora_client.setup.build_setup", lambda cfg: setup)
    monkeypatch.setattr(
        "delora_client.simulation.round.SimContext.create", lambda *a: SimpleNamespace()
    )
    monkeypatch.setattr("delora_client.simulation.round.simulate_rounds", simulate)
    monkeypatch.setattr(
        "delora_client.training.reference.ensure_class_references", lambda *a, **k: None
    )
    job = {
        "id": "job",
        "out_dir": str(out),
        "real_base_config": str(REPO / "experiments/configs/demo_40.yaml"),
        "real_policy": str(POLICY),
    }
    worker.run_real(job, req, worker.Reporter(tmp_path, req.rounds))
    return _lines(tmp_path)


@pytest.mark.parametrize("rounds", [1, 2, 3])
def test_real_mode_moves_forward_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, rounds: int
) -> None:
    req = _request("real", rounds)
    lines = _run_real(monkeypatch, tmp_path, req)
    progress = [x["progress"] for x in lines]
    assert progress == sorted(progress)
    assert progress[0] == 0.0
    assert progress[-1] == 1.0

    trained = [x for x in lines if x["message"].startswith("trained ")]
    total = req.n_clients * rounds
    assert trained[-1]["message"] == f"trained {total}/{total} client updates"
    assert trained[-1]["progress"] == 0.5
    assert len({x["message"] for x in trained}) == len(trained)  # each count is said once
    assert len(trained) > 3  # it was followed while it ran, not only at the end
    # training is over before the first verdict, and every round's end is an equal step
    ends = [x["progress"] for x in lines if x["event"] and x["event"]["type"] == "round.completed"]
    assert ends == [round(0.5 + 0.5 * (r + 1) / rounds, 4) for r in range(rounds)]


def test_synthetic_mode_counts_round_by_round(tmp_path: Path) -> None:
    req = _request("synthetic", 2)
    job = {"out_dir": str(tmp_path / "out"), "synthetic_policy": str(POLICY)}
    worker.run_synthetic(job, req, worker.Reporter(tmp_path, req.rounds))
    lines = _lines(tmp_path)
    progress = [x["progress"] for x in lines]
    assert progress == sorted(progress)
    ends = [x["progress"] for x in lines if x["event"] and x["event"]["type"] == "round.completed"]
    assert ends == [0.5, 1.0]


def test_a_half_written_resume_file_is_skipped(tmp_path: Path) -> None:
    for name, text in {"round-000": '{"client-00": {}}', "round-001": '{"client-0'}.items():
        (tmp_path / name).mkdir()
        (tmp_path / name / "sim_progress.json").write_text(text)
    assert worker.trained_updates(tmp_path) == 1
    assert worker.trained_updates(tmp_path / "nothing") == 0


def test_a_file_caught_while_it_is_written_does_not_turn_the_count_back(tmp_path: Path) -> None:
    """The simulator rewrites its file after every client. Read at that moment it cannot be
    parsed, so the round is missing from the count until the next look."""
    out = tmp_path / "out"
    rep = worker.Reporter(tmp_path, 2)
    files = [out / f"round-{r:03d}" / "sim_progress.json" for r in range(2)]
    for f in files:
        f.parent.mkdir(parents=True)
    files[0].write_text(json.dumps({f"client-{i:02d}": {} for i in range(5)}))
    for text in ['{"client-00": {}}', "", '{"client-00": {}, "client-01": {}}']:
        files[1].write_text(text)
        rep.training(worker.trained_updates(out), 10)
    assert [x["message"].split()[1] for x in _lines(tmp_path)] == ["6/10", "7/10"]
