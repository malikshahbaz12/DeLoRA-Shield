"""The API's own description says what it answers when it refuses (Q-9). The conftest looks every
refusal up that any test of this suite gets; these tests look at the description as a whole."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from described import PROBLEM, URN, answers, document, undescribed
from fastapi.testclient import TestClient
from test_auth_i33 import server_settings
from test_studio_i29 import S, _settings, honest, new_scenario

import delora_api
from delora_api.app import create_app
from delora_api.auth.ratelimit import LOGIN_PER_MINUTE
from delora_api.db import migrate

V1 = "/api/v1"
SOURCE = Path(delora_api.__file__).parent
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
#: reasons that no route of the description gives: no route was found, or its method is another
ELSEWHERE = {"method-not-allowed"}


def operations() -> Iterator[dict[str, Any]]:
    for path in document()["paths"].values():
        yield from path.values()


def test_errors_are_problem_json_in_the_description() -> None:
    wrong = []
    for op in operations():
        for code, answer in answers(op).items():
            if code < "400" or (op["operationId"], code) == ("getReadyz", "503"):
                continue
            schema = answer["content"].get(PROBLEM, {}).get("schema")
            if schema != {"$ref": "#/components/schemas/Problem"} or len(answer["content"]) != 1:
                wrong.append(f"{op['operationId']} {code}: {answer['content']}")
            if not re.search(r"\([a-z0-9-]+[,)]", answer["description"]):
                wrong.append(f"{op['operationId']} {code} names no reason: {answer['description']}")
    assert wrong == []


def reasons() -> set[str]:
    """The type of every problem that the code can answer with, read from the code."""
    found = set()
    for file in SOURCE.rglob("*.py"):
        for call in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(call, ast.Call):
                continue
            for status, slug in zip(call.args, call.args[1:], strict=False):
                match status, slug:
                    case ast.Constant(value=int(code)), ast.Constant(value=str(text)):
                        if 400 <= code < 600 and SLUG.fullmatch(text):
                            found.add(text)
    return found


def test_every_reason_stands_in_the_description() -> None:
    said = {
        word
        for op in operations()
        for code, answer in answers(op).items()
        if code >= "400"
        for word in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", answer["description"])
    }
    found = reasons()
    assert len(found) > 60
    assert found - said - ELSEWHERE == set()


def test_an_error_that_happens_is_described(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One real refusal of every status, in both modes."""
    seen: dict[int, str] = {}

    def refused(c: TestClient, code: int, method: str, path: str, **kw: Any) -> None:
        r = c.request(method, path, **kw)
        assert r.status_code == code, f"{method} {path}: {r.status_code} {r.text[:200]}"
        assert undescribed(r) is None
        seen[code] = r.json()["type"].rsplit(":", 1)[-1]

    with TestClient(create_app(_settings(tmp_path / "runs")), raise_server_exceptions=False) as c:
        nodes = f"{S}/scenarios/{new_scenario(c)['id']}/nodes"
        assert c.post(nodes, json=honest("a")).status_code == 201
        refused(c, 409, "POST", nodes, json=honest("a"))
        as_json = {"Content-Type": "application/json"}
        refused(c, 400, "POST", nodes, content=b'{"name": "\xff"}', headers=as_json)
        refused(c, 403, "POST", nodes, json={}, headers={"Origin": "http://elsewhere.example"})
        refused(c, 404, "GET", f"{V1}/experiments/nothing/rounds")
        refused(c, 413, "POST", nodes, content=b" " * (1024**2 + 1))
        refused(c, 421, "GET", f"{V1}/experiments", headers={"Host": "elsewhere.example"})
        refused(c, 422, "POST", f"{S}/scenarios", json={"rounds": "many"})
        app: Any = c.app
        monkeypatch.setattr(app.state.studio, "list_presets", None)
        refused(c, 500, "GET", f"{S}/presets")
    empty = f"sqlite:///{tmp_path / 'empty.db'}"
    with TestClient(create_app(server_settings(tmp_path / "server", DATABASE_URL=empty))) as c:
        refused(c, 503, "GET", f"{V1}/experiments")
        migrate.upgrade(empty)
        refused(c, 401, "GET", f"{V1}/experiments")
        wrong = {"username": "nobody", "password": "not the password"}
        for _ in range(LOGIN_PER_MINUTE):
            c.post(f"{V1}/auth/login", json=wrong)
        refused(c, 429, "POST", f"{V1}/auth/login", json=wrong)
    assert set(seen) == {400, 401, 403, 404, 409, 413, 421, 422, 429, 500, 503}


def test_the_check_finds_what_is_missing() -> None:
    def answer(code: int, kind: str, slug: str) -> httpx.Response:
        return httpx.Response(
            code,
            headers={"content-type": kind},
            json={"type": URN + slug},
            request=httpx.Request("GET", f"http://t{V1}/experiments"),
        )

    assert undescribed(answer(401, PROBLEM, "unauthenticated")) is None
    assert "is not described" in str(undescribed(answer(418, PROBLEM, "teapot")))
    assert "is text/html" in str(undescribed(answer(401, "text/html", "unauthenticated")))
    assert "does not name" in str(undescribed(answer(401, PROBLEM, "something-else")))
