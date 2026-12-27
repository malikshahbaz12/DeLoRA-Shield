"""One thread hands out all answers and events. While it waits for the database or a disk itself,
nobody gets anything, not even a health check. So every route asks them from a worker thread."""

from __future__ import annotations

import asyncio
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.db import Database, migrate
from delora_api.lab import manager

sys.path.insert(0, str(Path(__file__).parent))
import synth
from test_auth_i33 import V1, operations, server_settings, sign_in

RUN = "watched"
JOB = {
    "mode": "synthetic",
    "n_clients": 6,
    "attacker_ratio": 0.4,
    "dirichlet_alpha": 0.5,
    "attack": "backdoor",
    "rounds": 1,
    "seed": 1,
}


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> Iterator[set[str]]:
    """The requests that opened the database or a job's log inside the event loop."""
    found: set[str] = set()
    request = {"now": ""}

    def watch(owner: Any, name: str) -> None:
        real = getattr(owner, name)

        def called(*a: Any, **kw: Any) -> Any:
            try:
                asyncio.get_running_loop()
            except RuntimeError:  # a worker thread, where waiting disturbs nobody
                pass
            else:
                found.add(f"{request['now']} ({name})")
            return real(*a, **kw)

        monkeypatch.setattr(owner, name, called)

    watch(Database, "session")
    watch(Database, "reading")
    watch(manager, "log_tail")
    send = TestClient.request

    def asked(self: TestClient, method: str, url: Any, **kw: Any) -> Any:
        request["now"] = f"{method} {url}"
        return send(self, method, url, **kw)

    monkeypatch.setattr(TestClient, "request", asked)
    yield found


def _questions(app: Any) -> list[str]:
    """Every path that answers GET, about a round that exists where it names one."""
    known = {"experiment_id": RUN, "run_id": RUN, "round_id": "round-000"}
    return [
        re.sub(r"\{(\w+)\}", lambda m: known.get(m[1], "none"), path)
        for _, method, path in operations(app)
        if method == "GET"
    ]


@pytest.mark.parametrize("mode", ["local", "server"])
def test_no_answer_is_waited_for_in_the_event_loop(
    tmp_path: Path, waits: set[str], mode: str
) -> None:
    synth.write_round(tmp_path / "runs" / RUN, "round-000", seed=0, simulated=True, n=6)
    settings = server_settings(tmp_path, MODE=mode)
    migrate.upgrade(settings.DATABASE_URL)
    app = create_app(settings)
    client = sign_in(app, "olga", "admin") if mode == "server" else TestClient(app)

    asked = _questions(app)
    assert len(asked) > 40
    for path in asked:
        assert client.get(path).status_code != 500, path
    job = client.post(f"{V1}/lab/jobs", json=JOB)
    assert job.status_code == 202, job.text
    at = f"{V1}/lab/jobs/{job.json()['id']}"
    assert client.get(at).json()["status"] == "queued"
    assert client.post(f"{at}/retry").status_code == 409
    assert client.delete(at).json()["status"] == "cancelled"
    probe = {"round_id": "round-000", "prompt": "hello"}
    client.post(f"{V1}/experiments/{RUN}/probes", json=probe)

    assert waits == set()
