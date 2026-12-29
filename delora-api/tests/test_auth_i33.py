"""I-33: accounts, roles, CSRF, lockout, rate limits, user action audit, security headers.

* Every route of the app is in the access table, and every route is called as each role (and
  signed out): a role below the route's role gets 403, the others get past authorization.
* A request that changes something without the session's CSRF token gets 403 ``csrf-failed``.
* Ten wrong passwords lock the account for 15 minutes (423), and a success resets the count.
* Server mode refuses to start with a missing, placeholder or short secret; local mode refuses a
  non-loopback address.
* Security headers on every response; the report's CSP allows its own style block only.
"""

from __future__ import annotations

import base64
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event, select, update

from delora_api.app import InsecureSettingsError, create_app
from delora_api.auth import passwords
from delora_api.auth.audit import AUDITED
from delora_api.auth.deps import CSRF_HEADER
from delora_api.auth.ratelimit import JOBS_PER_MINUTE, LOGIN_PER_MINUTE
from delora_api.auth.roles import JOB_CREATING, NODE, PUBLIC, ROUTES, SIGNED_IN, VALIDATOR, Role
from delora_api.db import AuthSession, User, UserAction, migrate
from delora_api.problems import ProblemError
from delora_api.settings import Settings

sys.path.insert(0, str(Path(__file__).parent))
from test_studio_i29 import ROLE_WORDS, _settings, bad, honest

V1 = "/api/v1"
SECRET = "k" * 48
PASSWORD = "tall-river-quiet-lamp-42"
TWO_MINUTES = dt.timedelta(minutes=2)
#: routes whose success changes the caller's own session; checked in their own tests
SELF_CHANGING = {"logout", "changePassword", "startSecondFactor"}


def server_settings(tmp_path: Path, **kw: Any) -> Settings:
    return _settings(
        tmp_path / "runs",
        **{
            "MODE": "server",
            "SECRET_KEY": SECRET,
            "COOKIE_SECURE": False,
            "LIVE_ENABLED": True,
            **kw,
        },
    )


@pytest.fixture
def app(tmp_path: Path) -> Any:
    s = server_settings(tmp_path)
    migrate.upgrade(s.DATABASE_URL)  # server mode does not migrate by itself
    return create_app(s)


def sign_in(app: Any, username: str, role: str | None = None, **kw: Any) -> TestClient:
    """A client signed in as ``username`` (created with ``role`` first when given), sending the
    session's CSRF token by default."""
    if role is not None:
        app.state.auth.create_user(username, PASSWORD, role)
    c = TestClient(app, **kw)
    r = c.post(f"{V1}/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200, r.text
    c.headers[CSRF_HEADER] = r.json()["csrf_token"]
    return c


def operations(app: Any) -> list[tuple[str, str, str]]:
    """(operation id, method, path) of every HTTP route, from the app's OpenAPI document."""
    local = create_app(_settings(Path(app.state.settings.RUNS_DIR)))  # server mode hides it
    out = []
    for path, ops in local.openapi()["paths"].items():
        for method, op in ops.items():
            out.append((op["operationId"], method.upper(), path))
    return out


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "zz-none", path)


# ---------------------------------------------------------------- the route table


def test_every_route_is_in_the_access_table(app: Any) -> None:
    ops = {op for op, _, _ in operations(app)}
    assert ops | {"events_ws"} == set(ROUTES), "every route listed, nothing extra"
    assert ops >= JOB_CREATING and set(AUDITED) <= ops


def test_every_route_enforces_its_role(app: Any) -> None:
    clients = {role: sign_in(app, f"u-{role.name}", role.name) for role in Role}
    anonymous = TestClient(app)
    failures = []
    for op, method, path in operations(app):
        need = ROUTES[op]
        url = concrete(path)
        kw: dict[str, Any] = {"json": {}} if method in ("POST", "PUT", "PATCH") else {}
        r = anonymous.request(method, url, **kw)
        if need == PUBLIC:
            if r.status_code in (401, 403):
                failures.append(f"{op}: public but {r.status_code} signed out")
        elif r.status_code != 401:
            failures.append(f"{op}: {r.status_code} signed out, expected 401")
        if op in SELF_CHANGING:
            continue
        for role, c in clients.items():
            r = c.request(method, url, **kw)
            if need in (NODE, VALIDATOR):  # only their keys open these, no person's session
                if r.status_code != 401:
                    failures.append(f"{op}: {role.name} got {r.status_code}, expected 401")
                continue
            allowed = need in (PUBLIC, SIGNED_IN) or role >= need
            if allowed and r.status_code in (401, 403):
                failures.append(f"{op}: {role.name} got {r.status_code} {r.text[:80]}")
            if not allowed and (r.status_code != 403 or r.json()["type"][-9:] != "forbidden"):
                failures.append(f"{op}: {role.name} got {r.status_code}, expected 403")
    assert not failures, "\n".join(failures)


def test_websocket_needs_a_session(app: Any) -> None:
    from starlette.websockets import WebSocketDisconnect

    with (
        pytest.raises(WebSocketDisconnect) as closed,
        TestClient(app).websocket_connect(f"{V1}/ws/events"),
    ):
        pass
    assert closed.value.code == 1008
    viewer = sign_in(app, "watcher", "viewer")
    with viewer.websocket_connect(f"{V1}/ws/events?since_seq=0"):
        pass
    with (
        pytest.raises(WebSocketDisconnect),
        viewer.websocket_connect(f"{V1}/ws/events", headers={"Origin": "https://evil.example"}),
    ):
        pass


# ---------------------------------------------------------------- sessions and CSRF


def test_login_sets_a_hardened_cookie_and_me_reports_the_user(tmp_path: Path) -> None:
    s = server_settings(tmp_path, COOKIE_SECURE=True)
    migrate.upgrade(s.DATABASE_URL)
    app = create_app(s)
    app.state.auth.create_user("ana", PASSWORD, "analyst")
    c = TestClient(app, base_url="https://testserver")
    assert c.get(f"{V1}/auth/me").json()["user"] is None
    r = c.post(f"{V1}/auth/login", json={"username": "ana", "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-delora_session=")
    for attr in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
        assert attr.lower() in cookie.lower(), attr
    assert "domain=" not in cookie.lower()
    me = c.get(f"{V1}/auth/me").json()
    assert me["user"]["username"] == "ana" and me["user"]["role"] == "analyst"
    assert me["auth"] == "session" and me["csrf_token"] == r.json()["csrf_token"]
    assert "exportSession" in me["permissions"] and "createScenario" not in me["permissions"]
    assert me["password_policy"]["min_length"] == passwords.MIN_LENGTH
    with app.state.db.session() as db:
        row = db.scalars(select(AuthSession)).one()
        raw = c.cookies.get("__Host-delora_session")
        assert raw and row.id != raw and len(row.id) == 64, "only the HMAC is stored"


def test_csrf_token_is_required_to_change_anything(app: Any) -> None:
    c = sign_in(app, "op", "operator")
    token = c.headers.pop(CSRF_HEADER)
    body = {"name": "csrf", "mode": "synthetic", "rounds": 2, "seed": 1}
    r = c.post(f"{V1}/studio/scenarios", json=body)
    assert r.status_code == 403 and r.json()["type"].endswith("csrf-failed")
    r = c.post(f"{V1}/studio/scenarios", json=body, headers={CSRF_HEADER: "x" + token})
    assert r.status_code == 403 and r.json()["type"].endswith("csrf-failed")
    assert c.get(f"{V1}/studio/scenarios").status_code == 200  # reading needs no token
    r = c.post(f"{V1}/studio/scenarios", json=body, headers={CSRF_HEADER: token})
    assert r.status_code == 201


def test_cross_origin_changes_are_refused_in_both_modes(app: Any, tmp_path: Path) -> None:
    c = sign_in(app, "op2", "operator")
    evil = {"Origin": "https://evil.example"}
    r = c.post(f"{V1}/studio/scenarios", json={"name": "x"}, headers=evil)
    assert r.status_code == 403 and r.json()["type"].endswith("origin-not-allowed")
    same = {"Origin": "http://testserver"}
    body = {"name": "same origin", "mode": "synthetic", "rounds": 2, "seed": 1}
    assert c.post(f"{V1}/studio/scenarios", json=body, headers=same).status_code == 201
    local = TestClient(create_app(_settings(tmp_path / "local-runs")))
    r = local.post(f"{V1}/studio/scenarios", json=body, headers=evil)
    assert r.status_code == 403
    console = {"Origin": "http://127.0.0.1:5173"}
    assert local.post(f"{V1}/studio/scenarios", json=body, headers=console).status_code == 201


def test_logout_and_idle_expiry_end_the_session(app: Any) -> None:
    c = sign_in(app, "viewer1", "viewer")
    assert c.get(f"{V1}/experiments").status_code == 200
    assert c.post(f"{V1}/auth/logout").status_code == 204
    assert c.get(f"{V1}/experiments").status_code == 401
    c = sign_in(app, "viewer1")
    idle = app.state.settings.SESSION_IDLE_S
    with app.state.db.session() as db:
        past = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=idle + 1)
        db.execute(update(AuthSession).values(last_seen_utc=past))
        db.commit()
    r = c.get(f"{V1}/experiments")
    assert r.status_code == 401 and r.json()["type"].endswith("unauthenticated")
    with app.state.db.session() as db:
        assert db.scalars(select(AuthSession)).first() is None, "the idle session is deleted"


def test_who_asks_is_one_question_to_the_database(app: Any) -> None:
    """Every request asks it, also the ones that get a shared answer."""
    auth, db = app.state.auth, app.state.db
    cookie = sign_in(app, "viewer1", "viewer").cookies[auth.cookie_name]
    said: list[str] = []
    event.listen(db.engine, "before_cursor_execute", lambda *a: said.append(a[2]))

    def asked() -> tuple[Any, int]:
        said.clear()
        who = auth.resolve(cookie)
        return who, len(said)

    who, statements = asked()
    assert (who.username, who.role, statements) == ("viewer1", Role.viewer, 1)
    with db.session() as s:
        s.execute(update(AuthSession).values(last_seen_utc=dt.datetime.now(dt.UTC) - TWO_MINUTES))
    assert asked()[1] == 2, "seen again after two minutes: the time is written down"
    assert asked()[1] == 1, "and not at every request"
    with db.session() as s:
        s.execute(update(User).values(disabled=True))
    assert asked()[0] is None
    with db.session() as s:
        assert s.scalars(select(AuthSession)).first() is None
    assert asked() == (None, 1)


def test_role_change_password_reset_and_disable_end_sessions(app: Any) -> None:
    admin = sign_in(app, "root", "admin")
    c = sign_in(app, "dana", "operator")
    uid = next(
        u["id"] for u in admin.get(f"{V1}/admin/users").json()["users"] if u["username"] == "dana"
    )
    r = admin.patch(f"{V1}/admin/users/{uid}", json={"role": "viewer"})
    assert r.status_code == 200 and r.json()["role"] == "viewer"
    assert c.get(f"{V1}/experiments").status_code == 401, "signed out on a role change"
    c = sign_in(app, "dana")
    assert c.post(f"{V1}/studio/scenarios", json={}).status_code == 403
    assert admin.patch(f"{V1}/admin/users/{uid}", json={"disabled": True}).status_code == 200
    r = TestClient(app).post(f"{V1}/auth/login", json={"username": "dana", "password": PASSWORD})
    assert r.status_code == 401
    me = admin.get(f"{V1}/auth/me").json()["user"]["id"]
    r = admin.patch(f"{V1}/admin/users/{me}", json={"disabled": True})
    assert r.status_code == 409 and r.json()["type"].endswith("self-disable")
    r = admin.patch(f"{V1}/admin/users/{me}", json={"role": "operator"})
    assert r.status_code == 409 and r.json()["type"].endswith("last-admin")


def test_change_own_password(app: Any) -> None:
    c = sign_in(app, "erin", "viewer")
    other = sign_in(app, "erin")
    new = "quiet-lamp-tall-river-43"
    r = c.post(
        f"{V1}/auth/password", json={"current_password": "wrong-wrong-wrong", "new_password": new}
    )
    assert r.status_code == 403
    r = c.post(f"{V1}/auth/password", json={"current_password": PASSWORD, "new_password": "short"})
    assert r.status_code == 422 and r.json()["type"].endswith("weak-password")
    r = c.post(f"{V1}/auth/password", json={"current_password": PASSWORD, "new_password": new})
    assert r.status_code == 204
    assert c.get(f"{V1}/experiments").status_code == 200, "this browser stays signed in"
    assert other.get(f"{V1}/experiments").status_code == 401, "other browsers are signed out"


# ---------------------------------------------------------------- passwords and lockout


@pytest.mark.parametrize(
    ("password", "reason"),
    [
        ("short-one", "shorter than 12"),
        ("x" * (passwords.MAX_LENGTH + 1), "longer than"),
        ("frank-the-user", "same as the username"),
        ("PASSWORD1234", "data breaches"),  # in the list, case-insensitive
    ],
)
def test_password_policy(app: Any, password: str, reason: str) -> None:
    admin = sign_in(app, "root", "admin")
    username = "frank-the-user"
    r = admin.post(
        f"{V1}/admin/users", json={"username": username, "password": password, "role": "viewer"}
    )
    if len(password) > passwords.MAX_LENGTH:
        assert r.status_code == 422  # refused by the request model already
        return
    assert r.status_code == 422 and reason in r.json()["detail"], r.text


def test_policy_has_no_composition_rules() -> None:
    assert passwords.policy_problems("all lower case words here") == []
    assert passwords.breached_count() > 40_000


def test_lockout_after_ten_failures(app: Any) -> None:
    app.state.auth.create_user("gail", PASSWORD, "viewer")
    c = TestClient(app)
    wrong = {"username": "gail", "password": "not-the-password"}
    for _ in range(9):
        assert c.post(f"{V1}/auth/login", json=wrong).status_code == 401
    ok = {"username": "gail", "password": PASSWORD}
    assert c.post(f"{V1}/auth/login", json=ok).status_code == 200, "nine failures do not lock"
    app.state.login_limiter.reset()
    for _ in range(10):
        assert c.post(f"{V1}/auth/login", json=wrong).status_code == 401
    app.state.login_limiter.reset()
    r = c.post(f"{V1}/auth/login", json=ok)
    assert r.status_code == 423 and r.json()["type"].endswith("account-locked")
    with app.state.db.session() as db:
        until = db.scalars(select(User.locked_until).where(User.username == "gail")).one()
        assert until is not None
        until = until if until.tzinfo else until.replace(tzinfo=dt.UTC)
        left = until - dt.datetime.now(dt.UTC)
        assert dt.timedelta(minutes=14) < left <= dt.timedelta(minutes=15)
        db.execute(
            update(User)
            .where(User.username == "gail")
            .values(locked_until=dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1))
        )
        db.commit()
    assert c.post(f"{V1}/auth/login", json=ok).status_code == 200, "the lock expires"


def test_admin_can_lift_a_lockout(app: Any) -> None:
    admin = sign_in(app, "root", "admin")
    app.state.auth.create_user("hal", PASSWORD, "viewer")
    with app.state.db.session() as db:
        db.execute(
            update(User)
            .where(User.username == "hal")
            .values(locked_until=dt.datetime.now(dt.UTC) + dt.timedelta(minutes=10))
        )
        db.commit()
    hal = next(u for u in admin.get(f"{V1}/admin/users").json()["users"] if u["username"] == "hal")
    uid = hal["id"]
    assert hal["locked_until"] is not None
    assert admin.patch(f"{V1}/admin/users/{uid}", json={"unlock": True}).status_code == 200
    sign_in(app, "hal")


# ---------------------------------------------------------------- rate limits


def test_login_is_limited_per_address(app: Any) -> None:
    c = TestClient(app)
    wrong = {"username": "nobody", "password": "whatever-it-is"}
    for _ in range(LOGIN_PER_MINUTE):
        assert c.post(f"{V1}/auth/login", json=wrong).status_code == 401
    r = c.post(f"{V1}/auth/login", json=wrong)
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_job_creation_is_limited_per_user(app: Any) -> None:
    c = sign_in(app, "ivy", "operator")
    for _ in range(JOBS_PER_MINUTE):
        assert c.post(f"{V1}/lab/jobs", json={}).status_code == 422  # counted, then validated
    r = c.post(f"{V1}/lab/jobs", json={})
    assert r.status_code == 429 and r.json()["type"].endswith("rate-limited")
    other = sign_in(app, "jay", "operator")
    assert other.post(f"{V1}/lab/jobs", json={}).status_code == 422, "per user"


# ---------------------------------------------------------------- secrets and modes


@pytest.mark.parametrize(
    ("kw", "reason"),
    [
        ({"SECRET_KEY": None}, "not set"),
        ({"SECRET_KEY": "CHANGE_ME-" + "x" * 40}, "placeholder"),
        ({"SECRET_KEY": "s3cr3t-but-short"}, "shorter than 32"),
        ({"DATABASE_URL": "postgresql://delora:CHANGE_ME@db/delora"}, "CHANGE_ME"),
    ],
)
def test_server_mode_refuses_default_secrets(
    tmp_path: Path, kw: dict[str, Any], reason: str
) -> None:
    with pytest.raises(InsecureSettingsError, match=reason):
        create_app(server_settings(tmp_path, **kw))


def test_local_mode_is_loopback_only_and_signed_in_as_local_admin(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="loopback"):
        Settings(HOST="0.0.0.0")
    Settings(HOST="::1")
    c = TestClient(create_app(_settings(tmp_path / "runs")))
    me = c.get(f"{V1}/auth/me").json()
    assert me["mode"] == "local" and me["auth"] == "none" and me["csrf_token"] is None
    assert me["user"]["role"] == "admin" and set(me["permissions"]) >= set(AUDITED)
    r = c.post(f"{V1}/auth/login", json={"username": "x", "password": "y"})
    assert r.status_code == 409 and r.json()["type"].endswith("local-mode")


# ---------------------------------------------------------------- headers


def test_security_headers(app: Any, tmp_path: Path) -> None:
    for c, server in (
        (TestClient(app), True),
        (TestClient(create_app(_settings(tmp_path / "l"))), False),
    ):
        r = c.get(f"{V1}/health")
        h = r.headers
        assert h["content-security-policy"].startswith("default-src 'none'")
        assert "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff"
        assert h["referrer-policy"] == "no-referrer"
        assert "camera=()" in h["permissions-policy"]
        assert h["x-frame-options"] == "DENY" and h["cache-control"] == "no-store"
        assert ("strict-transport-security" in h) is server
    assert TestClient(app).get("/api/docs").status_code == 404, "no CDN docs in server mode"


def test_report_csp_allows_only_its_own_style(tmp_path: Path) -> None:
    from delora_api.studio import report

    digest = base64.b64encode(hashlib.sha256(report.CSS.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in report.REPORT_CSP
    assert "script-src" not in report.REPORT_CSP and "default-src 'none'" in report.REPORT_CSP


# ---------------------------------------------------------------- audit and preferences


def test_user_actions_are_audited_without_designated_roles(app: Any) -> None:
    admin = sign_in(app, "root", "admin")
    TestClient(app).post(f"{V1}/auth/login", json={"username": "root", "password": "nope-nope"})
    op = sign_in(app, "kim", "operator")
    sc = op.post(
        f"{V1}/studio/scenarios",
        json={"name": "audited", "mode": "synthetic", "rounds": 2, "seed": 3},
    ).json()
    sid = sc["id"]
    assert op.post(f"{V1}/studio/scenarios/{sid}/nodes", json=honest("h-01")).status_code == 201
    assert op.post(f"{V1}/studio/scenarios/{sid}/nodes", json=bad("m-01")).status_code == 201
    started = op.post(f"{V1}/studio/sessions", json={"scenario_id": sid})
    assert started.status_code == 201
    rid = started.headers["x-request-id"]
    assert op.post(f"{V1}/studio/sessions/{started.json()['id']}/stop").status_code == 200
    op.post(f"{V1}/auth/logout")

    page = admin.get(f"{V1}/admin/user-actions?limit=500").json()
    acts = page["actions"]
    kinds = [a["action"] for a in acts]
    for k in (
        "auth.login",
        "auth.login_failed",
        "auth.logout",
        "user.created",
        "studio.scenario_created",
        "studio.node_added",
        "studio.session_started",
        "studio.session_stopped",
    ):
        assert k in kinds, k
    start = next(a for a in acts if a["action"] == "studio.session_started")
    assert start["user"] == "kim" and start["request_id"] == rid and start["ip"]
    assert start["detail"]["created"] == started.json()["id"]
    assert all(a["ts"] for a in acts)
    blob = json.dumps(acts)
    for word in ROLE_WORDS:
        assert word not in blob, f"the user audit holds no designated roles ({word})"
    only = admin.get(f"{V1}/admin/user-actions?user=kim&action=studio.").json()
    assert only["total"] >= 4 and {a["user"] for a in only["actions"]} == {"kim"}

    r = admin.get(f"{V1}/admin/user-actions/export?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    ids = [int(row["id"]) for row in rows]
    assert len(rows) == page["total"] and ids == sorted(ids), "oldest first"
    r = admin.get(f"{V1}/admin/user-actions/export?format=jsonl")
    assert len(r.text.splitlines()) == page["total"] + 1, "the export itself is audited"
    with app.state.db.session() as db:
        assert db.scalars(
            select(UserAction).where(UserAction.action == "export.user_actions")
        ).all()
    assert op.get(f"{V1}/admin/user-actions").status_code == 401  # signed out above


def test_a_search_for_an_action_is_taken_literally(app: Any) -> None:
    admin = sign_in(app, "root", "admin")
    url = f"{V1}/admin/user-actions?action="
    assert admin.get(url + "auth.").json()["total"] >= 1
    for sign in ("%25", "_uth", "auth%25"):
        assert admin.get(url + sign).json()["total"] == 0, sign


def test_the_command_and_the_console_take_the_same_names(app: Any) -> None:
    admin = sign_in(app, "root", "admin")
    for name in ("two words", "line\nbreak", "zwei\x00", "\u0639\u0644\u06cc", "", "a" * 65):
        body = {"username": name, "password": PASSWORD, "role": "viewer"}
        assert admin.post(f"{V1}/admin/users", json=body).status_code == 422, ascii(name)
        with pytest.raises(ProblemError, match="letters, digits"):
            app.state.auth.create_user(name, PASSWORD, "viewer")
    assert [u["username"] for u in admin.get(f"{V1}/admin/users").json()["users"]] == ["root"]


def test_an_account_with_an_older_name_still_signs_in(app: Any) -> None:
    """Once the command took every name."""
    app.state.auth.create_user("first", PASSWORD, "viewer")
    with app.state.db.session() as s:
        s.execute(update(User).where(User.username == "first").values(username="Zo\u00eb M"))
    sign_in(app, "Zo\u00eb M")


def test_a_long_address_of_the_caller_does_not_stop_the_sign_in(app: Any) -> None:
    """Behind a proxy the address is what the proxy passes on; the column holds 64 characters."""
    app.state.auth.create_user("nia", PASSWORD, "admin")
    c = TestClient(app, client=("x" * 300, 1))
    body = {"username": "nia", "password": PASSWORD}
    assert c.post(f"{V1}/auth/login", json=body).status_code == 200
    acts = c.get(f"{V1}/admin/user-actions").json()["actions"]
    assert {a["ip"] for a in acts if a["action"] == "auth.login"} == {"x" * 64}


def test_preferences_are_per_user(app: Any, tmp_path: Path) -> None:
    a = sign_in(app, "lee", "analyst")
    b = sign_in(app, "max", "analyst")
    v = sign_in(app, "ned", "viewer")
    views = {"views": {"clients": [{"name": "suspects", "filters": {"verdict": ["QUARANTINE"]}}]}}
    assert a.put(f"{V1}/me/preferences", json=views).json() == views
    assert a.get(f"{V1}/me/preferences").json() == views
    assert b.get(f"{V1}/me/preferences").json() == {"views": {}}
    assert v.put(f"{V1}/me/preferences", json=views).status_code == 403, "saved views: Analyst"
    big = {"views": {"x": "y" * 70_000}}
    assert a.put(f"{V1}/me/preferences", json=big).status_code == 413
    local = TestClient(create_app(_settings(tmp_path / "l")))
    assert local.put(f"{V1}/me/preferences", json=views).status_code == 409


def test_admin_cli_creates_the_first_admin(
    app: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from delora_api import admin_cli

    monkeypatch.setenv("DELORA_MODE", "server")
    monkeypatch.setenv("DELORA_SECRET_KEY", SECRET)
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    assert (
        admin_cli.main(
            ["create-user", "--username", "first", "--role", "admin", "--password-stdin"]
        )
        == 0
    )
    assert "created first (admin)" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("password1234\n"))
    assert (
        admin_cli.main(
            ["create-user", "--username", "weak", "--role", "viewer", "--password-stdin"]
        )
        == 1
    )
    assert "data breaches" in capsys.readouterr().err
    sign_in(app, "first")
    with app.state.db.session() as db:
        act = db.scalars(select(UserAction).where(UserAction.action == "user.created")).one()
        assert act.detail["by"] == "delora-admin"
