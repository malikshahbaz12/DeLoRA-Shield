"""The list of runs is read from disk every INDEX_TTL_S. An id that is not in it may be younger than
the list, so runs/ is looked at again before the API says that there is no such run or round."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from synth import build, write_round

from delora_api import index as index_module
from delora_api import service
from delora_api.app import create_app
from delora_api.index import RunIndex
from delora_api.settings import Settings

V1 = "/api/v1"


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    return build(tmp_path / "runs")


@pytest.fixture
def client(runs: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A list that is read once, so that only a second look can find what was written later."""
    monkeypatch.setattr(index_module, "LOOK_AGAIN_S", 0.0)
    client = TestClient(create_app(Settings(RUNS_DIR=runs, INDEX_TTL_S=3600.0)))
    assert client.get(f"{V1}/experiments").status_code == 200
    return client


def _first(client: TestClient) -> tuple[str, str]:
    run = client.get(f"{V1}/experiments").json()["items"][0]["id"]
    return run, client.get(f"{V1}/experiments/{run}/rounds").json()["items"][0]["round_id"]


def test_a_run_that_was_just_written_is_known(client: TestClient, runs: Path) -> None:
    run, _ = _first(client)
    shutil.copytree(runs / run, runs / "just_written")
    answer = client.get(f"{V1}/experiments/just_written/rounds")
    assert answer.status_code == 200
    assert answer.json()["items"]


def test_a_round_that_was_just_written_is_known(client: TestClient, runs: Path) -> None:
    run, round_id = _first(client)
    shutil.copytree(runs / run / round_id, runs / run / "round-900")
    assert client.get(f"{V1}/experiments/{run}/rounds/round-900").status_code == 200
    assert client.get(f"{V1}/experiments/{run}/rounds/round-901").status_code == 404


def test_questions_about_unknown_runs_share_one_look(
    runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise a page with an old address, or somebody who guesses, could keep the disk busy."""
    looks = 0
    real = index_module.scan

    def counted(root: Path) -> dict[str, index_module.RunEntry]:
        nonlocal looks
        looks += 1
        return real(root)

    monkeypatch.setattr(index_module, "scan", counted)
    monkeypatch.setattr(index_module, "LOOK_AGAIN_S", 60.0)
    index = RunIndex(runs, ttl_s=3600.0)
    index.entries()
    assert all(index.get(f"nobody-{i}") is None for i in range(50))
    assert looks == 1  # the first list is younger than LOOK_AGAIN_S
    monkeypatch.setattr(index_module, "LOOK_AGAIN_S", 0.0)
    assert index.get("nobody") is None
    monkeypatch.setattr(index_module, "LOOK_AGAIN_S", 60.0)
    assert all(index.get(f"nobody-{i}") is None for i in range(50))
    assert looks == 2


def test_a_look_that_finds_nothing_new_keeps_the_shared_answers(
    runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(index_module, "LOOK_AGAIN_S", 0.0)
    index = RunIndex(runs, ttl_s=3600.0)
    before = index.entries()
    assert index.get("nobody") is None
    assert index.token() is before
    assert index.get("not an id!") is None


def test_an_answer_from_memory_follows_a_new_run(client: TestClient, runs: Path) -> None:
    """Shared answers (ADR-029) belong to one list; a new one replaces them."""
    run, _ = _first(client)
    known = {e["id"] for e in client.get(f"{V1}/experiments").json()["items"]}
    shutil.copytree(runs / run, runs / "later")
    assert client.get(f"{V1}/experiments/later/rounds").status_code == 200
    now = {e["id"] for e in client.get(f"{V1}/experiments").json()["items"]}
    assert now == known | {"later"}


@pytest.mark.parametrize(
    ("question", "rounds"),
    [
        ("rounds/round-000/lineage", lambda a: [s["round_id"] for s in a["steps"]]),
        ("audit", lambda a: sorted({r["round_id"] for r in a["items"]})),
    ],
)
def test_a_question_that_waited_does_not_hide_a_new_round_from_the_others(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    rounds: Callable[[Any], list[str]],
) -> None:
    """All pages ask again when a round appears. A request that found the run before that, and then
    waited for its turn, must not leave its shorter answer behind for the others."""
    run = tmp_path / "runs" / "e2"
    write_round(run, "round-000", seed=1, simulated=True)
    app = create_app(Settings(RUNS_DIR=run.parent, INDEX_TTL_S=0.0))
    client = TestClient(app)
    before = app.state.index.get("e2")
    write_round(run, "round-001", seed=2, simulated=True)
    assert app.state.index.get("e2").rounds == ("round-000", "round-001")
    app.state.index.ttl_s = 60.0  # this list serves both requests

    with monkeypatch.context() as slow:
        slow.setattr(service, "_entry", lambda *_: before)
        assert client.get(f"{V1}/experiments/e2/{question}").status_code == 200
    answer = client.get(f"{V1}/experiments/e2/{question}").json()
    assert rounds(answer) == ["round-000", "round-001"]
