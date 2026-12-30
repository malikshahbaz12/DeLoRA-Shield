"""The state of a Studio session while the worker and a reader meet (F60). The worker settles a
session and then ends its job; whoever read the session a moment earlier must not write what it
knew then. Each test puts the worker's step exactly between the reading and the writing."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.db import queue as q
from delora_api.db.engine import Database
from delora_api.db.models import Job, StudioSession
from delora_api.settings import Settings
from delora_api.studio.service import StudioService, settle_status

sys.path.insert(0, str(Path(__file__).parent))
from test_studio_i29 import S, _settings, honest, new_scenario

ROUNDS = 3


class Site:
    """One session of three rounds, and the steps of a worker done by hand."""

    def __init__(self, client: TestClient, db: Database) -> None:
        self.c, self.db = client, db
        scenario = new_scenario(client, rounds=ROUNDS)["id"]
        for n in ("a", "b", "c"):
            client.post(f"{S}/scenarios/{scenario}/nodes", json=honest(n))
        self.sid: str = client.post(f"{S}/sessions", json={"scenario_id": scenario}).json()["id"]
        self.url = f"{S}/sessions/{self.sid}"

    def set(self, **values: Any) -> None:
        with self.db.session() as s:
            row = s.get(StudioSession, self.sid)
            assert row is not None
            for k, v in values.items():
                setattr(row, k, v)

    def begin(self) -> q.ClaimedJob:
        """The worker takes the job and starts."""
        job = q.claim_next(self.db, "w", ["studio"])
        assert job is not None
        self.set(status="running")
        return job

    def end(self, rounds: int = ROUNDS) -> None:
        """The worker has judged its last round: it settles the session, then ends the job."""
        self.set(current_round=rounds)
        settle_status(self.db, self.sid, "finished" if rounds >= ROUNDS else "paused")
        with self.db.session() as s:
            job_id = s.get(StudioSession, self.sid).job_id  # type: ignore[union-attr]
        q.finish(self.db, str(job_id), "succeeded")

    def stored(self) -> str:
        with self.db.session() as s:
            return str(s.get(StudioSession, self.sid).status)  # type: ignore[union-attr]

    def seen(self) -> set[str]:
        """What every place that names the session says about it."""
        rows = [
            *self.c.get(f"{S}/sessions").json()["items"],
            *self.c.get(f"{S}/session-names").json()["items"],
            self.c.get(self.url).json(),
        ]
        return {r["status"] for r in rows if r["id"] == self.sid}


@pytest.fixture
def site(tmp_path: Path) -> Iterator[Site]:
    settings: Settings = _settings(tmp_path / "runs")
    app = create_app(settings)
    with TestClient(app) as c:
        db = Database(settings.DATABASE_URL)
        yield Site(c, db)
        db.dispose()


@pytest.fixture
def between(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[[], object]], None]:
    """Do something once, right after the API has read the session."""

    def arrange(step: Callable[[], object]) -> None:
        read, todo = StudioService._session, [step]

        def reading(self: StudioService, s: Any, sid: str) -> StudioSession:
            ss = read(self, s, sid)
            if todo:
                todo.pop()()
            return ss

        monkeypatch.setattr(StudioService, "_session", reading)

    return arrange


def test_a_page_that_asks_while_the_session_ends_leaves_it_finished(
    site: Site, between: Callable[..., None]
) -> None:
    site.c.post(f"{site.url}/resume")
    site.begin()
    between(site.end)
    assert site.c.get(site.url).json()["status"] == "finished"
    assert site.stored() == "finished"


@pytest.mark.parametrize("wish", ["pause", "stop"])
def test_a_wish_that_comes_too_late_does_not_undo_the_end(
    site: Site, between: Callable[..., None], wish: str
) -> None:
    site.c.post(f"{site.url}/resume")
    site.begin()
    between(site.end)
    r = site.c.post(f"{site.url}/{wish}")
    assert r.status_code == 200 and r.json()["status"] == "finished"
    assert site.stored() == "finished"


@pytest.mark.parametrize(("wish", "state"), [("pause", "pausing"), ("stop", "stopping")])
def test_a_wish_reaches_a_worker_that_has_just_begun(
    site: Site, between: Callable[..., None], wish: str, state: str
) -> None:
    """The job was taken after the API had read "queued": it cannot be called off any more, so the
    worker is told to end before its next round."""
    site.c.post(f"{site.url}/resume")
    between(lambda: q.claim_next(site.db, "w", ["studio"]))
    assert site.c.post(f"{site.url}/{wish}").json()["status"] == state
    settle_status(site.db, site.sid, "paused")
    assert site.stored() == {"pausing": "paused", "stopping": "stopped"}[state]


def test_no_worker_takes_the_job_before_the_session_knows_it(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A quick worker could end the job before the session said "queued", and that stayed."""
    hold, taken = StudioService._hold, []

    def held(s: Any, table: Any, sid: str) -> None:
        job = q.claim_next(site.db, "w", ["studio"])
        taken.append(job)
        if job is not None:
            site.set(job_id=job.id)
            site.end()
        hold(s, table, sid)

    monkeypatch.setattr(StudioService, "_hold", staticmethod(held))
    assert site.c.post(f"{site.url}/resume").json()["status"] == "queued"
    assert taken and not any(taken)
    assert q.claim_next(site.db, "w", ["studio"]) is not None


def test_a_worker_that_dies_after_the_last_round_leaves_a_finished_session(site: Site) -> None:
    site.c.post(f"{site.url}/resume")
    job = site.begin()
    site.set(current_round=ROUNDS)
    q.interrupt(site.db, job.id, "the worker is gone")
    assert site.seen() == {"finished"}


@pytest.mark.parametrize(("rounds", "state"), [(1, "paused"), (ROUNDS, "finished")])
def test_a_pause_in_the_last_round_finds_nothing_left_to_pause(
    site: Site, rounds: int, state: str
) -> None:
    site.c.post(f"{site.url}/resume")
    site.begin()
    assert site.c.post(f"{site.url}/pause").json()["status"] == "pausing"
    site.end(rounds)
    assert site.stored() == state


def test_a_session_that_the_old_fault_left_paused_is_finished_again(site: Site) -> None:
    site.c.post(f"{site.url}/resume")
    site.begin()
    site.end()
    site.set(status="paused")
    assert site.c.get(f"{S}/session-names").json()["items"][0]["status"] == "finished"
    site.set(status="paused")
    assert site.seen() == {"finished"}
    r = site.c.post(f"{site.url}/resume")
    assert r.status_code == 409 and "finished" in r.json()["detail"]


def test_a_session_between_two_rounds_stays_paused(site: Site) -> None:
    site.c.post(f"{site.url}/step")
    site.begin()
    site.end(1)
    assert site.seen() == {"paused"}
    with site.db.session() as s:
        assert s.get(Job, s.get(StudioSession, site.sid).job_id).status == "succeeded"  # type: ignore[union-attr]
    assert site.c.post(f"{site.url}/step").json()["status"] == "queued"
