"""Two people work on one scenario or one session: nobody's change is lost without a word (Q-8)."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_studio_i29 import S, _settings, honest, new_scenario

from delora_api.app import create_app

TOGETHER = 6


@pytest.fixture
def client(tmp_path: Path) -> Any:
    with TestClient(create_app(_settings(tmp_path / "runs"))) as c:
        yield c


def at_once(call: Callable[[int], Any]) -> list[Any]:
    """Every call begins in the same moment."""
    ready = Barrier(TOGETHER)

    def one(i: int) -> Any:
        ready.wait()
        return call(i)

    with ThreadPoolExecutor(TOGETHER) as pool:
        return list(pool.map(one, range(TOGETHER)))


def test_a_stale_save_is_refused(client: TestClient) -> None:
    c = client
    read = new_scenario(c, name="Ring", rounds=4)
    url = f"{S}/scenarios/{read['id']}"
    mine = c.patch(url, json={"rounds": 6, "expected_revision": read["revision"]})
    assert mine.status_code == 200, mine.text
    assert mine.json()["revision"] != read["revision"]

    # The other person read the scenario before that, and in the same second.
    late = c.patch(url, json={"name": "Late", "rounds": 9, "expected_revision": read["revision"]})
    assert late.status_code == 409
    assert late.json()["type"].endswith(":scenario-changed")
    now = c.get(url).json()
    assert (now["name"], now["rounds"], now["revision"]) == ("Ring", 6, mine.json()["revision"])

    again = c.patch(url, json={"name": "Late", "expected_revision": now["revision"]})
    assert again.status_code == 200 and again.json()["name"] == "Late"


def test_a_change_of_its_nodes_is_a_change_of_the_scenario(client: TestClient) -> None:
    c = client
    read = new_scenario(c)
    url = f"{S}/scenarios/{read['id']}"
    assert c.post(f"{url}/nodes", json=honest("a")).status_code == 201
    r = c.patch(url, json={"mode": "real", "expected_revision": read["revision"]})
    assert r.status_code == 409


def test_without_the_revision_the_last_save_wins(client: TestClient) -> None:
    c = client
    url = f"{S}/scenarios/{new_scenario(c, name='Ring')['id']}"
    assert c.patch(url, json={"name": "One"}).status_code == 200
    r = c.patch(url, json={"name": "Two"})
    assert r.status_code == 200 and r.json()["name"] == "Two"


def test_only_one_of_several_saves_at_once_is_taken(client: TestClient) -> None:
    c = client
    read = new_scenario(c)
    url = f"{S}/scenarios/{read['id']}"

    def save(i: int) -> int:
        body = {"name": f"save {i}", "expected_revision": read["revision"]}
        return int(c.patch(url, json=body).status_code)

    assert sorted(at_once(save)) == [200] + [409] * (TOGETHER - 1)


def test_an_unknown_scenario_is_still_unknown(client: TestClient) -> None:
    for body in ({"name": "x"}, {"name": "x", "expected_revision": "whatever"}):
        r = client.patch(f"{S}/scenarios/nope", json=body)
        assert r.status_code == 404 and r.json()["type"].endswith(":scenario-not-found")


@pytest.mark.parametrize("where", ["scenario", "session"])
def test_nodes_added_at_the_same_time_are_all_kept(client: TestClient, where: str) -> None:
    c = client
    sid = new_scenario(c, rounds=2)["id"]
    url = f"{S}/scenarios/{sid}"
    assert c.post(f"{url}/nodes", json=honest("first")).status_code == 201
    if where == "session":
        made = c.post(f"{S}/sessions", json={"scenario_id": sid})
        assert made.status_code == 201, made.text
        url = f"{S}/sessions/{made.json()['id']}"
    for turn in range(4):
        added = at_once(
            lambda i, t=turn: c.post(f"{url}/nodes", json=honest(f"n{t}-{i}")).status_code
        )
        assert added == [201] * TOGETHER
    have = {n["node_id"] for n in c.get(url).json()["nodes"]}
    want = {"first", *(f"n{t}-{i}" for t in range(4) for i in range(TOGETHER))}
    assert sorted(want - have) == []


def test_a_node_added_while_a_round_is_ordered_is_kept(client: TestClient) -> None:
    """The order to run writes the session's record too."""
    c = client
    sid = new_scenario(c, rounds=3)["id"]
    c.post(f"{S}/scenarios/{sid}/nodes/bulk", json={"count": 5, "designated_role": "honest"})
    for turn in range(4):
        url = f"{S}/sessions/{c.post(f'{S}/sessions', json={'scenario_id': sid}).json()['id']}"

        def do(i: int, url: str = url, turn: int = turn) -> int:
            if i == 0:
                return int(c.post(f"{url}/step", json={}).status_code)
            return int(c.post(f"{url}/nodes", json=honest(f"n{turn}-{i}")).status_code)

        assert set(at_once(do)) <= {200, 201, 202}
        now = c.get(url).json()
        assert now["status"] == "queued"
        have = {n["node_id"] for n in now["nodes"]}
        assert sorted({f"n{turn}-{i}" for i in range(1, TOGETHER)} - have) == []
