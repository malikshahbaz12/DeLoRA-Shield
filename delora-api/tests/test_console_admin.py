"""What the console's User activity, System and Settings pages read (refinement T3.9).

* The user activity log leaves the server as a file that is safe to open: anybody who can reach the
  sign-in page chooses the user name of a failed sign-in, so that text comes from strangers.
* A file holds what the page shows, with the page's filters.
* The System page can say how old a worker's heartbeat may get, and every role sees which software
  answers.
* On a new computer the first request of all may be any of them: there is no database yet.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.db import migrate
from delora_engine import __version__ as engine_version

sys.path.insert(0, str(Path(__file__).parent))
from synth import write_round
from test_auth_i33 import V1, server_settings, sign_in
from test_studio_i29 import _settings

EXPORT = f"{V1}/admin/user-actions/export"


@pytest.fixture
def app(tmp_path: Path) -> Any:
    s = server_settings(tmp_path)
    migrate.upgrade(s.DATABASE_URL)
    return create_app(s)


def table(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


@pytest.mark.parametrize("name", ['=HYPERLINK("http://x","y")', "+1+1", "-2", "@SUM(A1)"])
def test_a_stranger_cannot_put_a_formula_into_the_admins_file(app: Any, name: str) -> None:
    admin = sign_in(app, "root", "admin")
    stranger = TestClient(app)
    r = stranger.post(f"{V1}/auth/login", json={"username": name, "password": "nope-nope"})
    assert r.status_code == 401

    rows = table(admin.get(EXPORT, params={"format": "csv"}).text)
    failed = next(x for x in rows if x["action"] == "auth.login_failed")
    assert failed["target"] == f"'{name}", "a spreadsheet shows it as text"

    lines = admin.get(EXPORT, params={"format": "jsonl"}).text.splitlines()
    exact = next(x for x in map(json.loads, lines) if x["action"] == "auth.login_failed")
    assert exact["target"] == name, "JSON has no formulas, so it keeps the exact text"


def test_the_file_keeps_its_columns(app: Any) -> None:
    admin = sign_in(app, "root", "admin")
    text = admin.get(EXPORT, params={"format": "csv"}).text
    assert text.splitlines()[0] == "id,ts,user,action,target,detail,ip,request_id"
    created = next(x for x in table(text) if x["action"] == "user.created")
    assert json.loads(created["detail"]) == {"role": "admin", "by": "delora-admin"}
    assert created["ip"] == "" and created["user"] == ""


@pytest.mark.parametrize("fmt", ["csv", "jsonl"])
@pytest.mark.parametrize(
    "filters",
    [{}, {"user": "kim"}, {"action": "auth."}, {"user": "kim", "action": "auth.login"}],
)
def test_a_file_holds_what_the_filters_show(app: Any, fmt: str, filters: dict[str, str]) -> None:
    admin = sign_in(app, "root", "admin")
    kim = sign_in(app, "kim", "operator")
    kim.post(f"{V1}/auth/logout")
    shown = admin.get(f"{V1}/admin/user-actions", params={"limit": 500, **filters}).json()

    text = admin.get(EXPORT, params={"format": fmt, **filters}).text
    rows = table(text) if fmt == "csv" else [json.loads(x) for x in text.splitlines()]
    ids = [int(x["id"]) for x in rows]
    assert ids == sorted(a["id"] for a in shown["actions"]), "the same lines, oldest first"
    assert len(ids) == shown["total"] > 0


def last_action(admin: TestClient) -> dict[str, Any]:
    page = admin.get(f"{V1}/admin/user-actions", params={"limit": 1}).json()
    action: dict[str, Any] = page["actions"][0]
    return action


def test_the_log_says_which_part_was_exported(app: Any) -> None:
    """Without the filters, a file of one user's lines would read like the whole log."""
    admin = sign_in(app, "root", "admin")
    admin.get(EXPORT, params={"format": "csv", "user": "root", "action": "auth.", "typo": "x"})
    last = last_action(admin)
    assert last["action"] == "export.user_actions" and last["user"] == "root"
    assert last["detail"] == {"format": "csv", "filters": {"user": "root", "action": "auth."}}

    admin.get(EXPORT, params={"format": "jsonl"})
    assert last_action(admin)["detail"] == {"format": "jsonl"}


def test_an_export_of_the_audit_log_names_its_filters_too(app: Any) -> None:
    write_round(Path(app.state.settings.RUNS_DIR) / "one", "round-000", seed=1, simulated=True, n=6)
    admin = sign_in(app, "root", "admin")
    r = admin.get(
        f"{V1}/experiments/one/audit/export",
        params={"format": "csv", "verdict": "ALLOW", "order": "desc", "columns": "client_id"},
    )
    assert r.status_code == 200, r.text
    last = last_action(admin)
    assert (last["action"], last["target"]) == ("export.audit_log", "experiment_id=one")
    assert last["detail"] == {"format": "csv", "filters": {"verdict": "ALLOW"}}


def test_a_page_counts_every_action_whatever_kind_it_lists(app: Any) -> None:
    """The console offers the kinds with their numbers, so choosing one must not empty the others.
    The user filter does count: the numbers are then that user's."""
    admin = sign_in(app, "root", "admin")
    kim = sign_in(app, "kim", "operator")
    TestClient(app).post(f"{V1}/auth/login", json={"username": "kim", "password": "nope-nope"})
    kim.post(f"{V1}/auth/logout")

    def page(**query: str | int) -> dict[str, Any]:
        found: dict[str, Any] = admin.get(f"{V1}/admin/user-actions", params=query).json()
        return found

    every = page()["counts"]
    assert every == {"auth.login": 2, "auth.login_failed": 1, "auth.logout": 1, "user.created": 2}
    assert sum(every.values()) == page()["total"]
    assert page(action="auth.login_failed", limit=1)["counts"] == every
    assert page(user="kim")["counts"] == {
        "auth.login": 1,
        "auth.login_failed": 1,
        "auth.logout": 1,
    }
    assert page(user="nobody")["counts"] == {}


def test_the_system_page_knows_when_a_worker_counts_as_gone(tmp_path: Path) -> None:
    s = _settings(tmp_path / "runs", JOB_STALE_S=42.0)
    with TestClient(create_app(s)) as c:
        assert c.get(f"{V1}/admin/system").json()["worker_stale_s"] == 42.0


def test_every_role_sees_which_software_answers(app: Any) -> None:
    viewer = sign_in(app, "vera", "viewer")
    assert viewer.get(f"{V1}/system").json()["engine_version"] == engine_version


#: where a new computer rightly answers with a problem of its own (nothing is there yet)
_NOT_READY = {
    "/api/v1/readyz": 503,
    "/api/v1/live/runs": 403,  # live runs are off until DELORA_LIVE_ENABLED=1 (ADR-023)
    # a node shows its own key; nobody has one yet
    "/api/v1/live/node": 401,
    "/api/v1/live/node/adapter": 401,
    "/api/v1/live/node/head": 401,
    "/api/v1/validation/cases": 401,  # the same for validators (ADR-026)
}


def _without_parameters() -> list[str]:
    paths = create_app(_settings(Path("runs-that-do-not-exist"))).openapi()["paths"]
    return sorted(p for p, ops in paths.items() if "get" in ops and "{" not in p)


@pytest.mark.parametrize("path", _without_parameters())
def test_a_new_computer_has_no_database_yet(tmp_path: Path, path: str) -> None:
    # Without `with`, so that no start-up task has prepared the database before the request.
    c = TestClient(create_app(_settings(tmp_path / "runs")), raise_server_exceptions=False)
    r = c.get(path)
    assert r.status_code == _NOT_READY.get(path, 200), r.text[:300]


def test_the_first_export_of_a_new_computer_is_in_the_log(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    write_round(runs / "one", "round-000", seed=1, simulated=True, n=6)
    c = TestClient(create_app(_settings(runs)))
    assert c.get(f"{V1}/experiments/one/audit/export").status_code == 200
    assert last_action(c)["action"] == "export.audit_log"
