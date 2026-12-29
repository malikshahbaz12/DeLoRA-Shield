"""A round without verdicts is under way only while somebody works on it. The folder of a round that
was stopped looks like one whose nodes are training, so the API asks who is behind the run."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import pytest
import synth
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.db.models import Job, LiveRun, StudioSession
from delora_api.ops.import_run import read_import
from delora_api.settings import Settings

V1 = "/api/v1"


class Server:
    def __init__(self, tmp: Path) -> None:
        self.runs = tmp / "runs"
        self.runs.mkdir()
        self.app = create_app(
            Settings(
                RUNS_DIR=self.runs,
                INDEX_TTL_S=0.0,
                DATABASE_URL=f"sqlite:///{tmp / 'test.db'}",
                LAB_ENABLED=True,
                LIVE_ENABLED=True,
            )
        )
        self.app.state.lab.ensure_ready()
        self.http = TestClient(self.app)

    def training(self, folder: str, *, trained: int = 3, expected: int | None = 8) -> Path:
        """The first round of a run while its nodes train: no manifest and no verdict yet."""
        rdir = self.runs / folder / "round-000"
        (rdir / "updates").mkdir(parents=True)
        nodes = {f"node-{i}": {"seconds": 2.0} for i in range(trained)}
        doc: dict[str, Any] = {"nodes": nodes}
        if expected is not None:
            doc["expected"] = expected
        (rdir / "live_progress.json").write_text(json.dumps(doc))
        return rdir

    def lineage(self, exp: str) -> dict[str, Any]:
        r = self.http.get(f"{V1}/experiments/{exp}/rounds/round-000/lineage")
        assert r.status_code == 200, r.text
        body: dict[str, Any] = r.json()
        return body

    def add(self, *rows: Any) -> None:
        with self.app.state.db.session() as s:
            for row in rows:
                s.add(row)
                s.flush()
            s.commit()


@pytest.fixture
def server(tmp_path: Path) -> Server:
    return Server(tmp_path)


def _age(rdir: Path, seconds: float) -> None:
    then = time.time() - seconds
    for p in [*rdir.rglob("*"), rdir]:
        os.utime(p, (then, then))


def _states(body: dict[str, Any]) -> tuple[bool, bool]:
    return body["under_way"], body["abandoned"]


def _session(sid: str, status: str, job: str | None = None) -> StudioSession:
    return StudioSession(id=sid, status=status, snapshot={}, job_id=job)


@pytest.mark.parametrize(
    ("status", "at_work"),
    [("running", True), ("pausing", True), ("stopped", False), ("failed", False)],
)
def test_a_session_says_itself_whether_it_works(server: Server, status: str, at_work: bool) -> None:
    server.training("studio/s1")
    server.add(_session("s1", status))
    body = server.lineage("studio--s1")
    assert _states(body) == (at_work, not at_work)
    assert (len(body["nodes"]), body["expected"]) == (3, 8)  # what had been trained stays known


def test_a_session_whose_worker_is_gone_does_not_work(server: Server) -> None:
    """After a power cut the session still says "running"; its job has been found dead."""
    server.training("studio/s2")
    server.add(
        Job(id="j", kind="studio", status="interrupted", request={}, slot=None),
        _session("s2", "running", "j"),
    )
    assert _states(server.lineage("studio--s2")) == (False, True)


@pytest.mark.parametrize(
    ("status", "at_work"), [("open", True), ("judging", True), ("stopped", False)]
)
def test_a_live_run_says_itself_whether_it_works(
    server: Server, status: str, at_work: bool
) -> None:
    server.training("live/r1")
    server.add(
        LiveRun(
            id="r1",
            name="two computers",
            model="distilbert",
            status=status,
            policy_file="v1.yaml",
            rounds=2,
            min_nodes=3,
        )
    )
    assert _states(server.lineage("live--r1")) == (at_work, not at_work)


@pytest.mark.parametrize(
    ("status", "at_work"), [("running", True), ("cancelled", False), ("interrupted", False)]
)
def test_a_quick_run_says_itself_whether_it_works(
    server: Server, status: str, at_work: bool
) -> None:
    server.training("lab/20261217-153319-real-s0", expected=None)
    server.add(Job(id="20261217-153319-real-s0", kind="lab", status=status, request={}, slot=None))
    assert _states(server.lineage("lab--20261217-153319-real-s0")) == (at_work, not at_work)


def test_a_run_nobody_recorded_is_stopped_after_a_quiet_hour(server: Server) -> None:
    """A training from the command line, or a session of another installation on the same folder."""
    for folder in ("p2_07_v3_fw_r0.2-s14", "studio/of-another-database"):
        rdir = server.training(folder)
        exp = folder.replace("/", "--").replace(".", "_")
        _age(rdir, 50 * 60)
        assert _states(server.lineage(exp)) == (True, False), exp
        _age(rdir, 61 * 60)
        assert _states(server.lineage(exp)) == (False, True), exp


def test_an_imported_run_is_never_at_work(server: Server) -> None:
    rdir = server.training("from-the-lab")
    (rdir.parent / "import.json").write_text(
        json.dumps({"source": "imported", "imported_utc": "2026-12-20T10:00:00Z"})
    )
    assert read_import(rdir.parent) is not None
    assert _states(server.lineage("from-the-lab")) == (False, True)


def test_between_the_last_update_and_the_verdicts_the_round_is_under_way(server: Server) -> None:
    """The manifest is there, the firewall is still at work."""
    rdir = synth.write_round(server.runs / "studio" / "s3", "round-000", seed=1, simulated=True)
    (rdir / "round_result.json").unlink()
    (rdir.parent / "audit.jsonl").unlink()
    server.add(_session("s3", "running"))
    body = server.lineage("studio--s3")
    assert _states(body) == (True, False)
    assert (len(body["nodes"]), body["expected"]) == (10, 10)
    assert {n["verdict"] for n in body["nodes"]} == {None}


def test_a_finished_round_is_neither(server: Server) -> None:
    synth.write_round(server.runs / "e2", "round-000", seed=1, simulated=True)
    assert _states(server.lineage("e2")) == (False, False)


def test_every_round_says_whether_it_was_judged(server: Server) -> None:
    """Both kinds merge nothing: a round that was only judged, and one that was stopped before."""
    run = server.runs / "studio" / "s4"
    synth.write_round(run, "round-000", seed=1, simulated=True)
    (run / "round-001" / "updates").mkdir(parents=True)
    server.add(_session("s4", "stopped"))
    steps = server.lineage("studio--s4")["steps"]
    assert [(s["merge"], s["judged"]) for s in steps] == [("none", True), ("none", False)]


def test_a_round_that_nobody_was_to_judge_is_neither(server: Server) -> None:
    """V-1: every update was merged without a firewall."""
    rdir = synth.write_round(server.runs / "m2", "round-000", seed=1, simulated=True)
    (rdir / "round_result.json").unlink()
    (server.runs / "m2" / "audit.jsonl").unlink()
    (rdir / "global_out.safetensors").write_bytes(b"x")
    manifest = json.loads((rdir / "manifest.json").read_text())
    manifest["config"] = {"model": "distilbert", "simulation": {"aggregator": "fedavg"}}
    (rdir / "manifest.json").write_text(json.dumps(manifest))
    body = server.lineage("m2")
    assert (body["steps"][0]["merge"], body["steps"][0]["judged"]) == ("unscreened", False)
    assert _states(body) == (False, False)
