"""ADR-027: a second factor at sign-in."""

from __future__ import annotations

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_auth_i33 import PASSWORD, V1, app, server_settings, sign_in  # noqa: F401 - fixture

from delora_api import admin_cli
from delora_api.app import create_app
from delora_api.auth import totp
from delora_api.auth.service import MAX_FAILURES
from delora_api.db import User, migrate

# RFC 6238 appendix B, SHA-1, the last six of the eight digits
RFC_SECRET = b"12345678901234567890"
RFC = {59: "287082", 1111111109: "081804", 1234567890: "005924", 20000000000: "353130"}


@pytest.mark.parametrize(("now", "code"), RFC.items())
def test_the_codes_are_those_of_the_rfc(now: int, code: str) -> None:
    assert totp.code_at(RFC_SECRET, now // totp.STEP_S) == code
    assert totp.accepted_step(RFC_SECRET, code, None, now) == now // totp.STEP_S


def test_a_code_is_taken_once_and_only_near_its_time() -> None:
    now, step = 90_000.0, 3000
    for off, good in ((-2, False), (-1, True), (0, True), (1, True), (2, False)):
        code = totp.code_at(RFC_SECRET, step + off)
        assert (totp.accepted_step(RFC_SECRET, code, None, now) is not None) == good
    code = totp.code_at(RFC_SECRET, step)
    assert totp.accepted_step(RFC_SECRET, code, step, now) is None
    assert totp.accepted_step(RFC_SECRET, "", None, now) is None
    assert totp.accepted_step(RFC_SECRET, "١٢٣٤٥٦", None, now) is None


def test_the_stored_secret_needs_the_servers_key() -> None:
    sealed = totp.seal(RFC_SECRET, b"k" * 48, "u1")
    assert RFC_SECRET.hex() not in sealed and sealed != totp.seal(RFC_SECRET, b"k" * 48, "u1")
    assert totp.unseal(sealed, b"k" * 48, "u1") == RFC_SECRET
    assert totp.unseal(sealed, b"x" * 48, "u1") != RFC_SECRET
    assert totp.unseal(sealed, b"k" * 48, "u2") != RFC_SECRET


def _turn_on(client: TestClient) -> tuple[bytes, list[str]]:
    import base64

    r = client.post(f"{V1}/auth/second-factor/start", json={"current_password": PASSWORD})
    assert r.status_code == 200, r.text
    secret = base64.b32decode(r.json()["secret"])
    code = totp.code_at(secret, int(time.time() // totp.STEP_S) - 1)
    r = client.post(f"{V1}/auth/second-factor/confirm", json={"code": code})
    assert r.status_code == 200, r.text
    return secret, r.json()["recovery_codes"]


def _login(app: Any, name: str, code: str | None = None) -> Any:  # noqa: F811
    body = {"username": name, "password": PASSWORD, **({"code": code} if code else {})}
    app.state.login_limiter.__init__(app.state.login_limiter.limit)  # not what is tested here
    return TestClient(app).post(f"{V1}/auth/login", json=body)


def _slug(r: Any) -> str:
    return str(r.json()["type"]).rsplit(":", 1)[-1]


def test_sign_in_needs_the_code_and_takes_it_once(app: Any) -> None:  # noqa: F811
    first, other = sign_in(app, "ada", "operator"), sign_in(app, "ada")
    secret, recovery = _turn_on(first)
    assert first.get(f"{V1}/auth/me").json()["second_factor"] is True
    assert other.get(f"{V1}/system").status_code == 401, "opened with the password alone"

    assert _slug(_login(app, "ada")) == "second-factor-needed"
    code = totp.code_at(secret, int(time.time() // totp.STEP_S))
    assert _login(app, "ada", code).status_code == 200
    assert _slug(_login(app, "ada", code)) == "wrong-code"

    assert len(set(recovery)) == totp.RECOVERY_CODES
    assert _login(app, "ada", recovery[0].upper().replace("-", " ")).status_code == 200
    assert _slug(_login(app, "ada", recovery[0])) == "wrong-code"
    with app.state.db.session() as s:
        kept = s.scalar(select(User).where(User.username == "ada"))
        assert len(kept.recovery_codes) == totp.RECOVERY_CODES - 1
        assert not set(kept.recovery_codes) & set(recovery)

    r = first.post(
        f"{V1}/auth/second-factor/remove",
        json={"current_password": PASSWORD, "code": recovery[1]},
    )
    assert r.status_code == 204, r.text
    assert _login(app, "ada").status_code == 200


def test_guessing_codes_locks_the_account(app: Any) -> None:  # noqa: F811
    _, recovery = _turn_on(sign_in(app, "ben", "viewer"))
    for _ in range(MAX_FAILURES):
        assert _slug(_login(app, "ben", "not-a-code")) == "wrong-code"
    assert _slug(_login(app, "ben", recovery[0])) == "account-locked"


def test_a_wrong_password_never_says_that_there_is_a_second_factor(app: Any) -> None:  # noqa: F811
    _turn_on(sign_in(app, "cem", "viewer"))
    r = TestClient(app).post(f"{V1}/auth/login", json={"username": "cem", "password": "x"})
    assert _slug(r) == "invalid-credentials"


def test_a_server_that_asks_for_it_opens_nothing_before(tmp_path: Any) -> None:
    s = server_settings(tmp_path, REQUIRE_SECOND_FACTOR="admin")
    migrate.upgrade(s.DATABASE_URL)
    app = create_app(s)  # noqa: F811
    admin, viewer = sign_in(app, "root", "admin"), sign_in(app, "vera", "viewer")
    assert viewer.get(f"{V1}/system").status_code == 200
    assert _slug(admin.get(f"{V1}/admin/users")) == "second-factor-required"
    assert _slug(admin.get(f"{V1}/system")) == "second-factor-required"
    assert admin.get(f"{V1}/auth/me").json()["second_factor_required"] is True
    _turn_on(admin)
    assert admin.get(f"{V1}/admin/users").status_code == 200


def test_an_admin_helps_a_user_who_lost_the_phone(
    app: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin, user = sign_in(app, "root", "admin"), sign_in(app, "dina", "viewer")
    _turn_on(user)
    (row,) = [u for u in admin.get(f"{V1}/admin/users").json()["users"] if u["username"] == "dina"]
    assert row["second_factor"] is True
    r = admin.patch(f"{V1}/admin/users/{row['id']}", json={"reset_second_factor": True})
    assert r.json()["second_factor"] is False
    assert user.get(f"{V1}/system").status_code == 401 and _login(app, "dina").status_code == 200

    # and the only Admin helps themselves from the server's shell
    _turn_on(admin)
    monkeypatch.setattr(admin_cli, "Settings", lambda: app.state.settings)
    assert admin_cli.main(["reset-second-factor", "--username", "root"]) == 0
    assert _login(app, "root").status_code == 200
