"""Lists that stay quick when there are hundreds of entries (QUALITY_PLAN, Q-5).

The console asked for every session with its whole roster to know their names: 2.4 MB for 440
sessions, on every page of the Studio.
"""

from __future__ import annotations

import datetime as dt
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from delora_api.app import create_app
from delora_api.db.models import Job, Scenario, StudioSession

sys.path.insert(0, str(Path(__file__).parent))
from test_studio_i29 import S, _settings, honest, new_scenario

LISTS = ("scenarios", "sessions", "comparisons")


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(_settings(tmp_path))) as c:
        yield c


@contextmanager
def statements(client: TestClient) -> Iterator[list[str]]:
    seen: list[str] = []

    def note(_conn: Any, _cursor: Any, sql: str, *_: Any) -> None:
        if sql.startswith("SELECT") and "_events" not in sql:  # those the relay reads by itself
            seen.append(sql)

    engine = client.app.state.db.engine  # type: ignore[attr-defined]
    event.listen(engine, "before_cursor_execute", note)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", note)


def make(client: TestClient, n: int, first: int = 0) -> None:
    """``n`` scenarios with one node each, a session and a comparison of each, a second apart."""
    for i in range(first, first + n):
        sid = new_scenario(client, name=f"scenario {i}")["id"]
        assert client.post(f"{S}/scenarios/{sid}/nodes", json=honest("a")).status_code == 201
        body = {"scenario_id": sid}
        session = client.post(f"{S}/sessions", json=body).json()["id"]
        client.post(f"{S}/comparisons", json={**body, "arms": ["fedavg", "median"]})
        when = dt.datetime(2026, 1, 1, tzinfo=dt.UTC) + dt.timedelta(seconds=i)
        with client.app.state.db.session() as s:  # type: ignore[attr-defined]
            s.get(Scenario, sid).updated_utc = when
            s.get(StudioSession, session).created_utc = when


@pytest.mark.parametrize("path", ["scenarios", "sessions?limit=5", "session-names"])
def test_a_longer_list_asks_the_database_no_more_often(client: TestClient, path: str) -> None:
    make(client, 2)
    with statements(client) as few:
        assert client.get(f"{S}/{path}").status_code == 200
    make(client, 6, first=2)
    with statements(client) as many:
        assert client.get(f"{S}/{path}").status_code == 200
    assert len(many) <= len(few) + 1, "\n".join(many)  # one more counts what a limit leaves out


@pytest.mark.parametrize("name", LISTS)
def test_a_limit_gives_the_newest_and_the_total(client: TestClient, name: str) -> None:
    make(client, 4)
    whole = client.get(f"{S}/{name}").json()
    assert whole["total"] == len(whole["items"]) >= 4, "without a limit everything comes"
    some = client.get(f"{S}/{name}?limit=2").json()
    assert some == {"items": whole["items"][:2], "total": whole["total"]}
    all_of_them = client.get(f"{S}/{name}?limit=1000").json()
    assert all_of_them == whole
    for wrong in (0, -1, 1001, "many"):
        assert client.get(f"{S}/{name}?limit={wrong}").status_code == 422


def test_session_names_hold_no_roster(client: TestClient) -> None:
    make(client, 3)
    names = client.get(f"{S}/session-names").json()["items"]
    whole = client.get(f"{S}/sessions").json()["items"]
    fields = ("id", "name", "status", "experiment_id", "created_utc", "updated_utc")
    assert names == [{k: s[k] for k in fields} for s in whole], "the same order and values"
    assert any(n["experiment_id"] is None for n in names), "an arm without a firewall is no run"


@pytest.mark.parametrize("path", ["sessions", "session-names"])
def test_a_session_whose_job_died_is_not_listed_as_running(client: TestClient, path: str) -> None:
    make(client, 1)
    with client.app.state.db.session() as s:  # type: ignore[attr-defined]
        row = s.query(StudioSession).first()
        s.add(Job(id="j", kind="studio", status="interrupted", request={}))
        s.flush()
        row.status, row.job_id, sid = "running", "j", row.id
    listed = {i["id"]: i["status"] for i in client.get(f"{S}/{path}").json()["items"]}
    assert listed[sid] == "paused"


def test_names_that_json_writes_with_escapes(client: TestClient) -> None:
    """The names are taken out of the stored JSON by the database itself."""
    for name in ('a "quoted" \\ name', "على 雪 é", "true", "12", "null"):
        sid = new_scenario(client, name=name)["id"]
        client.post(f"{S}/scenarios/{sid}/nodes", json=honest("a"))
        client.post(f"{S}/sessions", json={"scenario_id": sid})
        assert client.get(f"{S}/session-names").json()["items"][0]["name"] == name
