"""One answer for many viewers (``delora_api.hot``): the same bytes, and never an old state."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from delora_api import audit_log, projection, service
from delora_api.app import create_app
from delora_api.db import migrate
from delora_api.settings import Settings

sys.path.insert(0, str(Path(__file__).parent))
import synth
from test_auth_i33 import V1, server_settings, sign_in

RUN = "watched"
PATHS = [
    f"{V1}/experiments",
    f"{V1}/results",
    f"{V1}/experiments/{RUN}/rounds",
    f"{V1}/experiments/{RUN}/rounds/round-000",
    f"{V1}/experiments/{RUN}/rounds/round-000/clients",
    f"{V1}/experiments/{RUN}/rounds/round-000/projection",
    f"{V1}/experiments/{RUN}/audit?limit=100",
    f"{V1}/experiments/{RUN}/audit?limit=2&order=desc",
]


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    synth.write_round(tmp_path / "runs" / RUN, "round-000", seed=0, simulated=True, n=6)
    return tmp_path / "runs"


def _app(runs: Path, ttl: float) -> Any:
    return create_app(
        Settings(RUNS_DIR=runs, INDEX_TTL_S=ttl, DATABASE_URL=f"sqlite:///{runs.parent / 'h.db'}")
    )


def test_a_shared_answer_is_the_one_the_app_gives(runs: Path) -> None:
    shared, plain = TestClient(_app(runs, 3600)), TestClient(_app(runs, 0))
    own = {"x-request-id", "date"}
    plain.get(PATHS[5])  # the first one works the 3D view out and says so in the answer
    for path in PATHS:
        first, again, app = shared.get(path), shared.get(path), plain.get(path)
        assert first.status_code == again.status_code == 200
        assert first.content == again.content == app.content, path
        said = {k: v for k, v in again.headers.items() if k not in own}
        assert said == {k: v for k, v in app.headers.items() if k not in own}, path
        assert again.headers["x-request-id"] != first.headers["x-request-id"]
    given = shared.get(PATHS[0], headers={"X-Request-ID": "mine-1"})
    assert given.headers.get_list("x-request-id") == ["mine-1"]


@pytest.mark.parametrize(
    ("path", "module", "name"),
    [
        (PATHS[4], service, "clients"),
        (PATHS[5], projection, "projection"),
        (PATHS[6], audit_log, "page"),
    ],
)
def test_fifty_pages_make_one_answer(
    runs: Path, monkeypatch: pytest.MonkeyPatch, path: str, module: Any, name: str
) -> None:
    built: list[str] = []
    real = getattr(module, name)

    def counted(*a: Any, **kw: Any) -> Any:
        built.append(name)
        return real(*a, **kw)

    monkeypatch.setattr(module, name, counted)
    app = _app(runs, 3600)

    async def together() -> list[httpx.Response]:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as c:
            return list(await asyncio.gather(*(c.get(path) for _ in range(50))))

    answers = asyncio.run(together())
    assert {r.status_code for r in answers} == {200} and len({r.content for r in answers}) == 1
    assert len({r.headers["x-request-id"] for r in answers}) == 50
    assert built == [name]


def test_two_questions_about_one_log_get_their_own_answers(runs: Path) -> None:
    client = TestClient(_app(runs, 3600))
    two, all_of_them = client.get(PATHS[7]).json(), client.get(PATHS[6]).json()
    assert len(two["items"]) == 2 and len(all_of_them["items"]) == 6
    assert two["items"][0] == all_of_them["items"][-1]
    assert client.get(f"{V1}/experiments/{RUN}/audit?limit=0").status_code == 422


def test_nothing_from_before_an_event_is_shown_after_it(runs: Path) -> None:
    app = _app(runs, 3600)
    client = TestClient(app)
    assert len(client.get(PATHS[2]).json()["items"]) == 1
    synth.write_round(runs / RUN, "round-001", seed=1, simulated=True, n=6)
    app.state.index.invalidate()  # what the tailer does before it sends the event
    assert len(client.get(PATHS[2]).json()["items"]) == 2


def test_errors_are_not_shared_and_other_requests_go_to_the_app(runs: Path) -> None:
    client = TestClient(_app(runs, 3600))
    for _ in range(2):
        r = client.get(f"{V1}/experiments/none/rounds")
        assert r.status_code == 404 and r.json()["request_id"] == r.headers["x-request-id"]
    client.get(PATHS[0])
    allowed = client.get(PATHS[0], headers={"Origin": "http://127.0.0.1:5173"})
    assert "access-control-allow-origin" in allowed.headers


def test_every_request_is_logged_and_counted(runs: Path) -> None:
    client = TestClient(_app(runs, 3600))
    for _ in range(3):
        client.get(PATHS[4])
    text = client.get("/metrics").text
    route = 'route="/api/v1/experiments/{experiment_id}/rounds/{round_id}/clients"'
    counts = [
        float(line.rsplit(" ", 1)[1])
        for line in text.splitlines()
        if "requests_total{" in line and route in line and 'status="200"' in line
    ]
    assert counts == [3.0]


def test_in_server_mode_each_request_needs_its_own_session(tmp_path: Path) -> None:
    s = server_settings(tmp_path).model_copy(update={"INDEX_TTL_S": 3600.0})
    synth.write_round(tmp_path / "runs" / RUN, "round-000", seed=0, simulated=True, n=6)
    migrate.upgrade(s.DATABASE_URL)
    app = create_app(s)
    vera, otto = sign_in(app, "vera", "viewer"), sign_in(app, "otto", "viewer")
    for path in PATHS:
        assert vera.get(path).status_code == otto.get(path).status_code == 200
        assert TestClient(app).get(path).status_code == 401
    assert json.loads(vera.get(PATHS[0]).content)
    vera.post(f"{V1}/auth/logout")
    assert vera.get(PATHS[0]).status_code == 401 and otto.get(PATHS[0]).status_code == 200
