"""Pages stay current while many rounds finish and several people watch.

Every open page asks for the run list when a round ends. One scan and one list serve all of them,
and what a page asks for because of an event is always read after the change behind it.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
import synth
from fastapi.testclient import TestClient

from delora_api import index as index_module
from delora_api import readers, results, service
from delora_api.app import create_app
from delora_api.events import tailer as tailer_module
from delora_api.events.tailer import Pending, Tailer
from delora_api.index import RunEntry, RunIndex, scan
from delora_api.settings import Settings
from delora_common.schemas import RoundResult


def _rounds_listed(index: RunIndex, run_id: str) -> int:
    return next(
        (e.rounds_with_result for e in service.experiments(index).items if e.id == run_id), 0
    )


def test_one_list_serves_every_page_that_asks_at_the_same_moment(tmp_path: Path) -> None:
    index = RunIndex(synth.build(tmp_path / "runs"), ttl_s=3600)
    built = []

    def build(entries: dict[str, RunEntry]) -> list[str]:
        built.append(threading.get_ident())
        time.sleep(0.05)  # long enough for the others to arrive meanwhile
        return sorted(entries)

    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: index.shared("ids", build), range(8)))
    assert len(built) == 1 and all(a is answers[0] for a in answers)
    index.invalidate()
    assert index.shared("ids", build) == answers[0]
    assert len(built) == 2


def test_a_shared_value_may_be_built_from_another(tmp_path: Path) -> None:
    index = RunIndex(synth.build(tmp_path / "runs"), ttl_s=3600)
    assert index.shared("double", lambda _: 2 * index.shared("count", len)) == 4


def test_what_many_pages_ask_for_is_worked_out_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Results, the run mode, the first use of a policy and a round's ground truth each read many
    files. Ten pages asking after the same event cost as much as one."""
    app = create_app(Settings(RUNS_DIR=synth.build(tmp_path / "runs"), INDEX_TTL_S=3600))
    calls: Counter[str] = Counter()

    def counted(owner: Any, name: str) -> None:
        real = getattr(owner, name)

        def call(*args: Any, **kwargs: Any) -> Any:
            calls[name] += 1
            return real(*args, **kwargs)

        monkeypatch.setattr(owner, name, call)

    counted(results, "results")
    counted(service, "_run_mode")
    counted(service, "_first_use")
    counted(service.detection, "evaluate_experiment")
    paths = ("results", "system", "policies", "experiments/synth/rounds/round-000/evaluation")

    with TestClient(app) as client:

        def ask() -> list[bytes]:
            answers = [client.get(f"/api/v1/{path}") for path in paths]
            assert [r.status_code for r in answers] == [200] * len(paths)
            return [r.content for r in answers]

        first = ask()
        assert all(ask() == first for _ in range(9))
        assert set(calls.values()) == {1} and len(calls) == len(paths)
        app.state.index.invalidate()  # as before every event
        assert ask() == first
        assert set(calls.values()) == {2}


def test_a_policy_or_gate_file_is_read_again_when_it_changes(tmp_path: Path) -> None:
    policy, gates = tmp_path / "policy.yaml", tmp_path / "gates.yaml"
    policy.write_text("version: 1.0.0\nmodel: distilbert\nlora_r: 8\n")
    gates.write_text("policy: a.yaml\n")
    before = readers.read_policy(policy)
    assert before.version == "1.0.0" and readers.read_policy(policy) is before
    assert readers.read_yaml(gates) == {"policy": "a.yaml"}
    policy.write_text("version: 1.10.0\nmodel: distilbert\nlora_r: 8\n")
    gates.write_text("policy: other.yaml\n")
    assert readers.read_policy(policy).version == "1.10.0"
    assert readers.read_yaml(gates) == {"policy": "other.yaml"}
    assert readers.read_yaml(tmp_path / "nothing.yaml") is None


def test_an_event_is_sent_only_when_the_list_can_name_its_round(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The round is written after the pass has listed the folder and after a page has asked for
    the list, so both are out of date when the event goes out."""
    runs = synth.build(tmp_path / "runs")
    index = RunIndex(runs, ttl_s=3600)
    watcher = Tailer(index)
    watcher.scan()
    assert _rounds_listed(index, "later") == 0

    def scan_too_early(self: Tailer) -> Pending:
        synth.write_round(runs / "later", "round-000", seed=5, simulated=True)
        return [("round.completed", "later", "round-000", {})]

    monkeypatch.setattr(Tailer, "scan", scan_too_early)
    seen: list[int] = []

    class Page:
        """Asks for the list the moment it hears of the round."""

        def publish(self, *_: Any, **__: Any) -> None:
            seen.append(_rounds_listed(index, "later"))
            raise asyncio.CancelledError  # one event is enough

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tailer_module.run(watcher, Page(), interval_s=0))  # type: ignore[arg-type]
    assert seen == [1]


def test_a_run_deleted_during_the_scan_does_not_break_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = synth.build(tmp_path / "runs")
    synth.write_round(runs / "cancelled", "round-000", seed=5, simulated=True)
    real = index_module.os.scandir

    def gone(folder: Path) -> Any:
        if folder.name == "cancelled":
            raise FileNotFoundError(folder)
        return real(folder)

    monkeypatch.setattr(index_module.os, "scandir", gone)
    assert "synth" in scan(runs) and "cancelled" not in scan(runs)


@pytest.fixture
def half_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A round's result, caught between the moment it is emptied and the moment it is written."""
    runs = synth.build(tmp_path / "runs")
    path = next((runs / "synth").glob("round-*/round_result.json"))
    whole = path.read_text()
    path.write_text(whole[: len(whole) // 2])

    def finish(seconds: float) -> None:
        assert seconds == readers.SECOND_LOOK_S
        path.write_text(whole)

    monkeypatch.setattr(readers.time, "sleep", finish)
    yield path


def test_a_file_caught_half_written_is_read_again(half_written: Path) -> None:
    rr = readers.read_model(half_written, RoundResult)
    assert rr is not None and rr.round_id == half_written.parent.name
    assert readers.read_json(half_written.parent / "nothing.json") is None
    assert readers.read_model(half_written.parent / "nothing.json", RoundResult) is None
    assert readers.read_json(half_written.parent) is None  # a folder is not an artifact


def test_verdicts_are_served_while_the_audit_log_is_being_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Twenty lines leave the writer in several pieces, so the last one can be cut anywhere."""
    runs = synth.build(tmp_path / "runs")
    log = runs / "synth" / "audit.jsonl"
    whole = log.read_text()
    paths = ["experiments/synth/rounds/round-000/clients", "experiments/synth/audit?limit=5"]
    monkeypatch.setattr(readers.time, "sleep", lambda _: log.write_text(whole))
    with TestClient(create_app(Settings(RUNS_DIR=runs))) as client:
        expected = [client.get(f"/api/v1/{path}").json() for path in paths]
        for path, answer in zip(paths, expected, strict=True):
            log.write_text(whole[:-40])
            client.app.state.index.invalidate()  # type: ignore[attr-defined]
            assert client.get(f"/api/v1/{path}").json() == answer


def test_ground_truth_survives_a_log_that_grows_meanwhile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The evaluation module reads the log itself, after the verdicts were read."""
    runs = synth.build(tmp_path / "runs")
    log = runs / "synth" / "audit.jsonl"
    whole = log.read_text()
    index = RunIndex(runs, ttl_s=3600)
    expected = service.evaluation(index, "synth", "round-000")
    real = service.detection.evaluate_experiment
    calls = []

    def while_a_line_is_written(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        log.write_text(whole[:-40] if len(calls) == 1 else whole)
        return real(*args, **kwargs)

    monkeypatch.setattr(service.detection, "evaluate_experiment", while_a_line_is_written)
    index.invalidate()
    assert service.evaluation(index, "synth", "round-000") == expected
    assert len(calls) == 2


def test_a_growing_log_takes_the_room_of_one_version(tmp_path: Path) -> None:
    log = tmp_path / "audit.jsonl"
    for i in range(5):
        with log.open("a") as fh:
            fh.write(json.dumps({"round_id": f"round-{i:03d}", "client_id": "client-00"}) + "\n")
        assert len(readers.audit_lines(log)) == len(readers.audit_table(log)) == i + 1
    kept = [kind for path, kind in readers._cache._data if path == str(log)]
    assert sorted(kept) == ["audit", "lines"]


def test_a_file_that_stays_broken_is_an_error_not_an_absent_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readers, "SECOND_LOOK_S", 0.0)
    (tmp_path / "broken.json").write_text('{"half":')
    with pytest.raises(readers.UnreadableError, match="not complete JSON"):
        readers.read_json(tmp_path / "broken.json")
