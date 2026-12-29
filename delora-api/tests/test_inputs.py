"""What a mistake, a broken program or a stranger sends (docs/refinement/QUALITY_PLAN.md, Q-3).

* Every input has a limit, and the limits are part of the API's description.
* No value ends in a server error, on either database: every operation is called with odd values in
  every place where a caller can write something.
* What was stored before there were limits can still be read, changed, copied and deleted.
"""

from __future__ import annotations

import copy
import json
import math
import re
import sys
import time
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.auth import passwords
from delora_api.auth.ratelimit import RateLimiter
from delora_api.db import migrate
from delora_api.db.models import Node, Scenario
from delora_api.inputs import ATTACK_LIMITS, MAX_BODY_BYTES, MAX_FILE_CHARS, MOST
from delora_api.studio import models as sm
from delora_api.studio.presets import PRESETS

sys.path.insert(0, str(Path(__file__).parent))
import synth
from test_auth_i33 import PASSWORD, server_settings, sign_in
from test_studio_i29 import S, _settings, bad, honest, new_scenario

V1 = "/api/v1"
NUL, HALF = "\x00", "\ud800"  # the second is one half of a character of two parts
TEXTS = [" ", NUL, f"a{NUL}b", HALF, "\u202e", "\n", "%", "'", "../..", "é", "😀", "a" * 300]
TEXTS += ["a" * 60_000]
NUMBERS = [-1, 0, 2**31, 2**63, 10**30, 1e308, math.nan, math.inf, 0.5, True, None]
OTHER = ["", [], {}, [[]], {"a": NUL}, {HALF: HALF}]
RAW = [
    b"",
    b"null",
    b"5",
    b'"x"',
    b"[]",
    b"{",
    b"\xff\xfe",
    b"[" * 5000,
    b'{"a": ' + b"1" * 5000 + b"}",
]


# ---------------------------------------------------------------- a server with one of everything


PROFILE: dict[str, Any] = {
    "sample_count": 200,
    "data_profile": {"kind": "dirichlet", "alpha": 0.5},
    "attack": "backdoor",
    "attack_params": {"trigger": "cf", "poison_fraction": 0.3, "target_label": 0},
    "ring_id": "r1",
    "start_round": 1,
    "identity_rotation": False,
}
NODE = {"designated_role": "malicious", "join_round": 0, "leave_round": 5, "profile": PROFILE}
BULK = {"count": 2, "id_prefix": "more", **NODE}
FILE = """schema_version: 1
kind: delora-studio-scenario
scenario: {name: from a file, description: "", mode: synthetic, seed: 1, rounds: 3}
nodes:
- {node_id: a, designated_role: honest}
"""
#: a right body for every operation that takes one; the walk changes one thing in it at a time
BODIES: dict[str, Any] = {
    "createUser": {"username": "someone", "password": PASSWORD, "role": "viewer"},
    "patchUser": {
        "role": "viewer",
        "disabled": False,
        "password": PASSWORD,
        "unlock": True,
        "reset_second_factor": False,
    },
    "login": {"username": "other", "password": PASSWORD, "code": "123456"},
    "changePassword": {"current_password": PASSWORD, "new_password": PASSWORD + "x"},
    "startSecondFactor": {"current_password": PASSWORD},
    "confirmSecondFactor": {"code": "123456"},
    "removeSecondFactor": {"current_password": PASSWORD, "code": "123456"},
    "createProbe": {"round": "final"},
    "createLabJob": {
        "mode": "synthetic",
        "n_clients": 5,
        "attacker_ratio": 0.2,
        "dirichlet_alpha": 0.5,
        "attack": "backdoor",
        "rounds": 1,
        "seed": 0,
    },
    "putNodeWallet": {"address": "0x" + "1" * 40, "signature": "0x" + "1" * 130},
    "createLiveRun": {
        "name": "two computers",
        "model": "distilbert",
        "rounds": 2,
        "min_nodes": 4,
        "close_when_all_sent": True,
        "own_wallets": False,
        "commit_minutes": 60,
        "reveal_minutes": 15,
    },
    "addLiveNode": {"node_id": "bilal"},
    "putPreferences": {"views": {"audit": {"columns": ["verdict"]}}, "motion": "less"},
    "createComparison": {"scenario_id": "{scenario_id}", "arms": ["fedavg", "median"]},
    "instantiateStudioPreset": {"name": "mine", "seed": 1, "mode": "synthetic"},
    "createScenario": {
        "name": "t",
        "description": "d",
        "mode": "synthetic",
        "seed": 0,
        "rounds": 5,
    },
    "importScenario": {"yaml": FILE, "dry_run": False},
    "patchScenario": {
        "name": "t",
        "description": "d",
        "mode": "synthetic",
        "seed": 0,
        "rounds": 5,
    },
    "reimportScenario": {"yaml": FILE, "dry_run": False},
    "addScenarioNode": {"node_id": "n-1", **NODE},
    "bulkAddScenarioNodes": BULK,
    "patchScenarioNode": NODE,
    "startStudioSession": {"scenario_id": "{scenario_id}"},
    "addSessionNode": {"node_id": "n-1", **NODE},
    "bulkAddSessionNodes": BULK,
    "patchSessionNode": NODE,
    "runStudioSession": {"rounds": 1},
    "putValidationVote": {"agrees": True, "signature": "0x" + "1" * 130, "note": "why"},
}
#: its body is a file with a limit of its own (LIVE_MAX_UPDATE_BYTES)
FILE_BODIES = {"putNodeUpdate"}
HEADERS = {"putNodeUpdate": {"x-update-sha256": "0" * 64, "x-train-seconds": "12.5"}}


class World:
    def __init__(self, tmp: Path) -> None:
        settings = server_settings(tmp)
        migrate.upgrade(settings.DATABASE_URL)
        synth.write_round(settings.runs_root() / "synth", "round-000", seed=0, simulated=True)
        self.app = create_app(settings)
        for name in ("login_limiter", "job_limiter", "key_limiter"):
            setattr(self.app.state, name, RateLimiter(10**9))
        self.http = sign_in(self.app, "root", "admin", raise_server_exceptions=False)
        other = self.app.state.auth.create_user("other", PASSWORD, "viewer")
        self.made("/auth/second-factor/start", {"current_password": PASSWORD}, 200)
        run = self.made("/live/runs", {"name": "live"})["id"]
        node = self.made(f"/live/runs/{run}/nodes", {"node_id": "anna"})["key"]
        validator = self.app.state.validation.add("val", "0x" + "1" * 40)
        job = self.made("/lab/jobs", BODIES["createLabJob"], 202)["id"]
        self.keys = {"/api/v1/live/node": node, "/api/v1/validation": validator}
        self.live_run = run
        self.fixed = {
            "experiment_id": "synth",
            "round_id": "round-000",
            "client_id": "client-00",
            "version": "0.3.0",
            "job_id": job,
            "node_id": "anna",
            "preset_id": "clean-20",
            "user_id": other["id"],
            "case_id": 1,
            "path": "round-000/updates/anna.safetensors",
        }
        with TestClient(create_app(_settings(tmp / "runs"))) as local:  # a server hides it
            self.doc: dict[str, Any] = local.get(f"{V1}/openapi.json").json()
        self.fresh()

    def made(self, path: str, body: Any, status: int = 201) -> Any:
        r = self.http.post(V1 + path, json=body)
        assert r.status_code == status, r.text
        return r.json()

    def fresh(self) -> None:
        """A scenario and what belongs to it, for the next request that may change them."""
        sid = self.made("/studio/scenarios", {"name": "t", "mode": "synthetic"})["id"]
        self.made(f"/studio/scenarios/{sid}/nodes", honest("anna"))
        self.ids = {
            **self.fixed,
            "scenario_id": sid,
            "session_id": self.made("/studio/sessions", {"scenario_id": sid})["id"],
            "comparison_id": self.made("/studio/comparisons", {"scenario_id": sid})["id"],
        }

    def operations(self) -> Iterator[tuple[str, str, str, dict[str, Any]]]:
        for path, ops in self.doc["paths"].items():
            for method, op in ops.items():
                yield op["operationId"], method.upper(), path, op

    def call(self, method: str, path: str, *, at: dict[str, str] | None = None, **kw: Any) -> Any:
        """``at``: other values for names in the path, already written as in an address."""
        run_id = self.live_run if path.startswith("/api/v1/live") else "synth"
        ids = {**self.ids, "run_id": run_id, **(at or {})}
        url = re.sub(r"\{([^}]+)\}", lambda m: str(ids[m[1]]), path)
        key = next((k for p, k in self.keys.items() if path.startswith(p)), None)
        headers = kw.pop("headers", {}) | ({"Authorization": f"Bearer {key}"} if key else {})
        r = self.http.request(method, url, headers=headers, **kw)
        if method != "GET" and r.status_code < 300 and path.startswith(f"{V1}/studio"):
            self.fresh()
        return r

    def body(self, operation: str) -> Any:
        text = json.dumps(BODIES[operation]).replace("{scenario_id}", self.ids["scenario_id"])
        return json.loads(text)

    def unreadable(self) -> list[str]:
        """What cannot be read any more after a change that was accepted."""
        lists = (
            "studio/scenarios",
            "studio/sessions",
            "studio/comparisons",
            "live/runs",
            "lab/jobs",
        )
        own = ("me/preferences", "admin/users", "admin/user-actions", "admin/user-actions/export")
        return [p for p in (*lists, *own) if self.http.get(f"{V1}/{p}").status_code != 200]


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    cheap = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)  # thousands of sign-ins
    monkeypatch.setattr(passwords, "_hasher", cheap)
    monkeypatch.setattr(passwords, "_DUMMY_HASH", cheap.hash("nobody"))
    return World(tmp_path)


def places(value: Any, at: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    if at:
        yield at
    if isinstance(value, dict | list):
        for k, v in value.items() if isinstance(value, dict) else enumerate(value):
            yield from places(v, (*at, k))


def with_other(body: Any, at: tuple[Any, ...], value: Any) -> str:
    out = copy.deepcopy(body)
    inside = out
    for k in at[:-1]:
        inside = inside[k]
    inside[at[-1]] = value
    return json.dumps(out)  # half characters are written as \ud800, NaN as NaN


def odd_bodies(body: Any) -> Iterator[tuple[str, Any, Callable[[Any], str | bytes]]]:
    """(place, odd value, how to make the request's body from a right one)."""
    for at in list(places(body)):
        for value in (*TEXTS, *NUMBERS, *OTHER):
            yield ".".join(map(str, at)), value, partial(with_other, at=at, value=value)
    for key in ("another", NUL, HALF, "a" * 60_000):
        yield "a key", key, lambda right, key=key: json.dumps({**right, key: 1})
    for raw in RAW:
        yield "all of it", raw, lambda _right, raw=raw: raw


def brief(value: Any) -> str:
    text = ascii(value)
    return text if len(text) < 40 else f"{text[:20]}… ({len(text)})"


# ---------------------------------------------------------------- the description names every limit

#: Free-form places, and what limits them instead.
FREE = {
    "putPreferences body.*": "kept as sent: at most 64 KiB and 32 levels",
    "putPreferences body.views.*": "kept as sent: at most 64 KiB and 32 levels",
    **{
        f"{op} body.profile.attack_params.*": "limited by name: inputs.ATTACK_LIMITS"
        for op in (
            "addScenarioNode",
            "bulkAddScenarioNodes",
            "patchScenarioNode",
            "addSessionNode",
            "bulkAddSessionNodes",
            "patchSessionNode",
        )
    },
}


def without_limit(schema: dict[str, Any], doc: dict[str, Any], at: str) -> Iterator[str]:
    """The places below ``schema`` where a value may be as large as the caller likes."""
    if "$ref" in schema:
        schema = doc["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
    for part in ("anyOf", "oneOf", "allOf"):
        for s in schema.get(part, []):
            yield from without_limit(s, doc, at)
    if "enum" in schema or "const" in schema or "anyOf" in schema:
        return
    kind = schema.get("type")
    if kind == "string":
        endless = re.search(r"[*+]|,\}", schema.get("pattern", "*"))
        if "maxLength" not in schema and endless:
            yield at
    elif kind in ("integer", "number"):
        ends = [
            {f"{k}imum", f"exclusive{k.capitalize()}imum"} & set(schema) for k in ("min", "max")
        ]
        if not all(ends):
            yield at
    elif kind == "array":
        if "maxItems" not in schema:
            yield at
        yield from without_limit(schema.get("items", {}), doc, f"{at}[]")
    elif kind == "object":
        for name, s in schema.get("properties", {}).items():
            yield from without_limit(s, doc, f"{at}.{name}")
        if schema.get("additionalProperties", True) is not False:
            yield f"{at}.*"
    elif kind not in ("boolean", "null"):
        yield at


def test_every_input_has_a_limit(tmp_path: Path) -> None:
    doc = create_app(_settings(tmp_path)).openapi()
    found = []
    for ops in doc["paths"].values():
        for op in ops.values():
            name = op["operationId"]
            for p in op.get("parameters", []):
                found += without_limit(p["schema"], doc, f"{name} {p['in']}.{p['name']}")
            for media in op.get("requestBody", {}).get("content", {}).values():
                if name not in FILE_BODIES:
                    found += without_limit(media["schema"], doc, f"{name} body")
    assert sorted(found) == sorted(FREE)


def test_the_description_says_how_long_a_body_may_be(tmp_path: Path) -> None:
    doc = create_app(_settings(tmp_path)).openapi()
    for ops in doc["paths"].values():
        for op in ops.values():
            if "requestBody" in op:
                assert "413" in op["responses"], op["operationId"]


# ---------------------------------------------------------------- no value ends in a server error


def test_every_operation_with_a_body_is_part_of_the_walk(world: World) -> None:
    with_body = {name for name, _, _, op in world.operations() if "requestBody" in op}
    assert with_body == set(BODIES) | FILE_BODIES


def test_the_walk_starts_from_right_requests(world: World) -> None:
    """Otherwise it would test the first check of each route and nothing behind it."""
    refused = {}
    for name, method, path, _ in list(world.operations()):
        if name not in BODIES or name in ("login", "changePassword"):
            continue
        r = world.call(method, path, json=world.body(name))
        if r.status_code >= 300:
            refused[name] = (r.status_code, r.json()["type"].rsplit(":", 1)[-1])
    assert refused == {
        "confirmSecondFactor": (403, "wrong-code"),
        "removeSecondFactor": (409, "second-factor-off"),
        "createProbe": (422, "probe-unsupported"),
        "createLabJob": (409, "lab-busy"),
        "putNodeWallet": (409, "no-wallets"),
        "putValidationVote": (409, "case-closed"),
    }


def test_no_value_in_an_address_ends_in_a_server_error(world: World) -> None:
    failed = []
    for name, method, path, op in list(world.operations()):
        body = {"json": world.body(name)} if name in BODIES else {}
        for p in op.get("parameters", []):
            where, field = p["in"], p["name"]
            for value in (*TEXTS, *(str(n) for n in NUMBERS)):
                if where == "header" and not value.isascii():
                    continue  # no program can send it
                kw: dict[str, Any] = {**body, "headers": dict(HEADERS.get(name, {}))}
                if where == "path":
                    kw["at"] = {field: quote(value, safe="", errors="surrogatepass")}
                elif where == "query":
                    written = quote(value, safe="", errors="surrogatepass")
                    kw["params"] = f"{field}={written}"
                else:
                    kw["headers"][field] = value
                r = world.call(method, path, **kw)
                if r.status_code >= 500:
                    failed.append((name, f"{where}.{field}", brief(value)))
    assert (failed, world.unreadable()) == ([], [])


PARTS = {
    "nodes of a scenario": "/studio/scenarios/{scenario_id}/nodes",
    "nodes of a session": "/studio/sessions/{session_id}/nodes",
    "the rest of the studio": "/studio",
    "all others": "",
}


def part_of(path: str) -> str:
    return next(part for part, start in PARTS.items() if path.startswith(V1 + start))


@pytest.mark.parametrize("part", PARTS)
def test_no_value_in_a_body_ends_in_a_server_error(world: World, part: str) -> None:
    failed: list[tuple[str, str, str]] = []
    for name, method, path, _ in list(world.operations()):
        if name not in BODIES or part_of(path) != part:
            continue

        for at, value, change in odd_bodies(world.body(name)):
            r = world.call(
                method,
                path,
                content=change(world.body(name)),  # with the ids of this moment
                headers={"Content-Type": "application/json"},
            )
            refused_at_length = r.status_code >= 400 and len(r.content) > 50_000
            if r.status_code >= 500 or refused_at_length:
                failed.append(
                    (name, at, f"{brief(value)}: {r.status_code}, {len(r.content)} bytes")
                )
            if name == "putPreferences" and world.call("GET", path).status_code != 200:
                failed.append((name, at, f"{brief(value)}: cannot be read again"))
    assert (failed, world.unreadable()) == ([], [])


# ---------------------------------------------------------------- what is refused, and how


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    synth.write_round(tmp_path / "runs" / "synth", "round-000", seed=0, simulated=True)
    with TestClient(create_app(_settings(tmp_path / "runs", LIVE_ENABLED=True))) as c:
        yield c


@pytest.mark.parametrize(
    "path",
    [
        "/admin/user-actions?offset={}",
        "/experiments/synth/audit?cursor={}",
        "/chain/rounds?cursor={}",
        "/validation/cases/{}/files/x",
    ],
)
def test_numbers_beyond_the_limit_are_refused(client: TestClient, path: str) -> None:
    client.app.state.lab.ensure_ready()  # type: ignore[attr-defined]
    key = client.app.state.validation.add("val", "0x" + "1" * 40)  # type: ignore[attr-defined]
    headers = {"Authorization": f"Bearer {key}"} if "validation" in path else {}
    for n in (MOST + 1, 2**63, 10**30):
        r = client.get(V1 + path.format(n), headers=headers)
        assert r.status_code == 422, (n, r.text)
        assert str(MOST) in r.json()["detail"], "it says what the most is"
    assert client.get(V1 + path.format(MOST), headers=headers).status_code in (200, 404)


@pytest.mark.parametrize("field", ["join_round", "leave_round", "start_round"])
def test_a_node_keeps_to_the_rounds_of_a_session(client: TestClient, field: str) -> None:
    sid = new_scenario(client)["id"]
    node = bad("b")
    (node["profile"] if field == "start_round" else node)[field] = sm.MAX_ROUNDS + 1
    r = client.post(f"{S}/scenarios/{sid}/nodes", json=node)
    assert r.status_code == 422 and field in r.json()["detail"]
    (node["profile"] if field == "start_round" else node)[field] = sm.MAX_ROUNDS
    assert client.post(f"{S}/scenarios/{sid}/nodes", json=node).status_code == 201


def test_a_refusal_names_the_field_and_the_reason_and_not_the_value(client: TestClient) -> None:
    r = client.post(f"{V1}/auth/login", json={"username": "", "password": "p" * 200})
    said = r.json()["detail"]
    assert r.status_code == 422
    assert "username: " in said and "password: " in said and "128" in said
    assert "ppp" not in said and "body" not in said
    many = {f"k{i}": i for i in range(500)}
    said = client.post(f"{V1}/lab/jobs", json=many).json()["detail"]
    assert len(said) < 1000 and "more" in said


# ---------------------------------------------------------------- how large a request may be


def test_a_body_beyond_the_limit_is_refused(client: TestClient) -> None:
    url = f"{V1}/auth/login"
    too_much = json.dumps({"username": "a", "password": "x" * MAX_BODY_BYTES}).encode()

    def in_parts() -> Iterator[bytes]:
        for i in range(0, len(too_much), 65_536):
            yield too_much[i : i + 65_536]

    for content in (too_much, in_parts()):  # the second one does not say how long it is
        r = client.post(url, content=content, headers={"Content-Type": "application/json"})
        assert r.status_code == 413
        assert r.headers["content-type"].startswith("application/problem+json")
        assert r.json()["type"].endswith("too-large") and "1 MiB" in r.json()["detail"]
        assert r.headers["X-Request-ID"] and r.headers["X-Content-Type-Options"] == "nosniff"


def test_a_body_at_the_limit_is_read(client: TestClient) -> None:
    body = b'{"username": "a", "password": "b"}'
    r = client.post(
        f"{V1}/auth/login",
        content=body.ljust(MAX_BODY_BYTES),
        headers={"Content-Type": "application/json"},
    )
    assert (r.status_code, r.json()["type"].rsplit(":", 1)[-1]) == (409, "local-mode")


def test_the_file_of_a_node_has_a_limit_of_its_own(client: TestClient) -> None:
    run = client.post(f"{V1}/live/runs", json={"name": "live"}).json()["id"]
    key = client.post(f"{V1}/live/runs/{run}/nodes", json={"node_id": "anna"}).json()["key"]
    r = client.put(
        f"{V1}/live/node/rounds/round-000/update",
        content=b"x" * (MAX_BODY_BYTES + 1),
        headers={"Authorization": f"Bearer {key}", "X-Update-Sha256": "0" * 64},
    )
    assert (r.status_code, r.json()["type"].rsplit(":", 1)[-1]) == (409, "round-not-open")


# ---------------------------------------------------------------- names that people type

GOOD_NAMES = [
    "Zwei Rechner, März",
    "نوڈز کا پہلا تجربہ",
    "تجربة \u200fA/B\u200f الأولى",  # with marks of direction, as keyboards write them
    "می\u200cخواهم",
    "两台电脑",
    "👩\u200d🔬 lab",
    "S&P <b>50%</b>",
]


@pytest.mark.parametrize("name", GOOD_NAMES)
def test_names_in_every_script_are_kept_as_they_are(client: TestClient, name: str) -> None:
    sid = new_scenario(client, name=name)["id"]
    assert client.get(f"{S}/scenarios/{sid}").json()["name"] == name
    assert client.post(f"{V1}/live/runs", json={"name": name}).json()["name"] == name


@pytest.mark.parametrize(
    "sign", ["\u202e", "\u2066", "\u202b", "\n", "\t", "\x07", "\x9b", "\u2028"]
)
def test_a_name_may_not_turn_the_text_around(client: TestClient, sign: str) -> None:
    sid = new_scenario(client)["id"]
    name = f"safe{sign}live"
    for r in (
        client.post(f"{S}/scenarios", json={"name": name, "mode": "synthetic"}),
        client.patch(f"{S}/scenarios/{sid}", json={"name": name}),
        client.post(f"{S}/presets/clean-20/instantiate", json={"name": name}),
        client.post(f"{V1}/live/runs", json={"name": name}),
        client.post(
            f"{S}/scenarios/import", json={"yaml": FILE.replace("from a file", json.dumps(name))}
        ),
    ):
        assert r.status_code == 422, r.text
        said = r.json()["detail"]
        assert "name: " in said and f"U+{ord(sign):04X}" in said and "5" in said, said
        assert sign not in said


@pytest.mark.parametrize("name", ["", "   ", "\u200b", "\u200f\u200e"])
def test_a_name_has_something_to_see(client: TestClient, name: str) -> None:
    assert client.post(f"{S}/scenarios", json={"name": name}).status_code == 422
    assert client.post(f"{V1}/live/runs", json={"name": name}).status_code == 422


def test_blanks_around_a_name_are_taken_away(client: TestClient) -> None:
    assert new_scenario(client, name="  two  words ")["name"] == "two  words"


def test_a_description_may_have_lines(client: TestClient) -> None:
    text = "First line\nsecond\tline"
    assert new_scenario(client, description=text)["description"] == text
    r = client.post(f"{S}/scenarios", json={"name": "t", "description": f"a{NUL}b"})
    assert r.status_code == 422 and "description: " in r.json()["detail"]


def test_old_names_can_still_be_read_changed_copied_and_deleted(client: TestClient) -> None:
    """Before there were limits, a scenario could have any name and any number."""
    sid = new_scenario(client)["id"]
    old = "old\u202ename\n" + "x" * 109
    client.post(f"{S}/scenarios/{sid}/nodes", json=bad("b"))
    client.post(f"{S}/scenarios/{sid}/nodes", json=honest("a"))
    with client.app.state.db.session() as s:  # type: ignore[attr-defined]
        s.get(Scenario, sid).name = old
        node = s.query(Node).filter_by(scenario_id=sid, node_id="b").one()
        node.join_round = 10**6
        node.profile = {**node.profile, "attack_params": {"trigger": "t" * 500}}
    url = f"{S}/scenarios/{sid}"
    assert client.get(url).json()["name"] == old
    assert [i["name"] for i in client.get(f"{S}/scenarios").json()["items"]] == [old]
    assert client.patch(url, json={"rounds": 3}).status_code == 200
    assert client.patch(f"{url}/nodes/a", json={"leave_round": 2}).status_code == 200
    made = client.post(f"{url}/duplicate")
    assert made.status_code == 201
    assert made.json()["name"] == f"oldname {'x' * 105} (copy)", "without what cannot be seen"
    assert client.get(f"{url}/export").status_code == 200
    assert client.post(f"{S}/sessions", json={"scenario_id": sid}).status_code == 201
    assert client.delete(f"{url}/nodes/b").status_code == 200
    assert client.delete(url).status_code == 204


# ---------------------------------------------------------------- the parameters of an attack


def _attack_of(param: str, attacks: list[dict[str, Any]]) -> str:
    return next(a["id"] for a in attacks if param in {p["name"] for p in a["params"]})


def test_an_attacks_parameters_have_limits(client: TestClient) -> None:
    sid = new_scenario(client)["id"]
    attacks = client.get(f"{V1}/capabilities").json()["attacks"]
    for i, (param, most) in enumerate(ATTACK_LIMITS.items()):
        attack = _attack_of(param, attacks)
        right, wrong = ("t" * most, "t" * (most + 1)) if param == "trigger" else (most, most + 1)
        for value, status in ((wrong, 422), (right, 201)):
            node = bad(f"n-{i}", None, attack=attack, attack_params={param: value})
            r = client.post(f"{S}/scenarios/{sid}/nodes", json=node)
            assert r.status_code == status, (param, value, r.text)
            if status == 422:
                assert param in r.json()["detail"] and str(most) in r.json()["detail"]


def test_the_capabilities_name_the_limits_of_a_scenario(client: TestClient) -> None:
    """The console keeps to them before it sends anything."""
    limits = client.get(f"{V1}/capabilities").json()["studio"]["limits"]
    assert limits["name_chars"] == 120 and limits["file_chars"] == MAX_FILE_CHARS
    assert limits["seed"] == {"min": 0, "max": MOST, "step": None}
    url = f"{V1}/studio/scenarios"
    right = {"name": "n" * 120, "mode": "synthetic", "seed": MOST}
    assert client.post(url, json=right).status_code == 201
    for wrong in ({**right, "name": "n" * 121}, {**right, "seed": MOST + 1}):
        assert client.post(url, json=wrong).status_code == 422


def test_a_refusal_speaks_to_people(client: TestClient) -> None:
    said = client.get(f"{V1}/lab/jobs/a%00").json()["detail"]
    assert said == "job_id (in the address): holds a character that cannot be seen"
    sid = client.post(f"{V1}/studio/scenarios", json={"name": "t", "mode": "synthetic"}).json()[
        "id"
    ]
    node = {"node_id": "m", "designated_role": "malicious", "profile": {"attack": "nothing"}}
    r = client.post(f"{V1}/studio/scenarios/{sid}/nodes", json=node)
    assert r.status_code == 422 and "Value error" not in r.json()["detail"], r.text


def test_every_number_and_text_of_an_attack_has_a_limit_in_the_capabilities(
    client: TestClient,
) -> None:
    """The console builds its form from this, so the form refuses the same values."""
    open_ends = []
    for a in client.get(f"{V1}/capabilities").json()["attacks"]:
        for p in a["params"]:
            kinds = {p.get("type")} | {s.get("type") for s in p.get("anyOf") or []}
            ends = [p, *(p.get("anyOf") or [])]
            if kinds & {"integer", "number"} and not any("maximum" in s for s in ends):
                open_ends.append((a["id"], p["name"]))
            if "string" in kinds and "enum" not in p and "maxLength" not in p:
                open_ends.append((a["id"], p["name"]))
    assert open_ends == []


@pytest.mark.parametrize(
    "params",
    [{"trigger": f"c{NUL}f"}, {"trigger": "c\u202ef"}, {"trigger": ["cf"]}, {"trigger": {"a": 1}}],
)
def test_a_trigger_is_a_plain_word(client: TestClient, params: dict[str, Any]) -> None:
    sid = new_scenario(client)["id"]
    r = client.post(f"{S}/scenarios/{sid}/nodes", json=bad("b", None, attack_params=params))
    assert r.status_code == 422 and "trigger" in r.json()["detail"], r.text


@pytest.mark.parametrize("preset", list(PRESETS))
def test_every_preset_keeps_to_the_limits(preset: str) -> None:
    for node in PRESETS[preset].build(0):
        sm.RosterNodeIn.model_validate(node)


# ---------------------------------------------------------------- scenario files


def _file(**changes: str) -> str:
    text = FILE
    for old, new in changes.items():
        text = text.replace({"kind": "delora-studio-scenario", "seed": "seed: 1"}[old], new)
    return text


#: written out it has half a million parts: enough to be refused, too few to hurt a computer if the
#: limit ever fails
BOMB = "a: &a [x,x,x,x,x,x,x,x,x]\n" + "".join(
    f"{chr(98 + i)}: &{chr(98 + i)} [{','.join([f'*{chr(97 + i)}'] * 9)}]\n" for i in range(5)
)
STRANGE_FILES = {
    "it repeats itself": BOMB,
    "it repeats itself in the kind": BOMB + "kind: *f\nschema_version: 1\n",
    "it repeats itself by merging": "a: &a {x: 1, y: 2, z: 3}\n"
    + "".join(
        f"{chr(98 + i)}: &{chr(98 + i)} {{<<: [{','.join([f'*{chr(97 + i)}'] * 9)}]}}\n"
        for i in range(5)
    ),
    "it holds itself": "&a [*a]",
    "nested lists": "[" * 5000,
    "nested and closed": "[" * 900 + "]" * 900,
    "a date that does not exist": _file(seed="seed: 2026-99-99"),
    "a date as a key": FILE + "2026-12-29: x\n",
    "keys of two kinds": FILE + "1: x\nanother: y\n",
    "a very long number as a key": FILE + "0x" + "f" * 5000 + ": x\n",
    "a very long number as a key inside": FILE.replace("seed: 1", "0x" + "f" * 5000 + ": 1"),
    "a very long number": _file(seed="seed: " + "1" * 5000),
    "a very long hexadecimal number": _file(kind="0x" + "f" * 50_000),
    "a number that is none": _file(seed="seed: !!int foo"),
    "an empty number": _file(seed='seed: !!int ""'),
    "a yes or no that is none": _file(seed="seed: !!bool foo"),
    "a time that is none": _file(seed="seed: !!timestamp foo"),
    "a time zone of 99 hours": _file(seed="seed: 2026-12-29 10:00:00+99:00"),
    "a NUL": FILE.replace("from a file", '"a\\0b"'),
    "half a character": FILE.replace("from a file", '"a\\ud800b"'),
    "a very long kind": _file(kind="k" * 100_000),
    "many wrong nodes": FILE + "".join(f"- {{node_id: n-{i}}}\n" for i in range(5000)),
    "many wrong keys": FILE + "".join(f"k{i}: 1\n" for i in range(5000)),
    "nodes are a text": re.sub(r"nodes:.*", "nodes: " + "x" * 50_000, FILE, flags=re.S),
}


@pytest.mark.parametrize("what", STRANGE_FILES)
def test_a_strange_scenario_file_is_refused_in_few_words(client: TestClient, what: str) -> None:
    t = time.perf_counter()
    r = client.post(f"{S}/scenarios/import", json={"yaml": STRANGE_FILES[what], "dry_run": True})
    assert r.status_code == 422, r.text[:300]
    assert len(r.content) < 4000
    assert time.perf_counter() - t < 5


def test_a_file_may_still_say_a_thing_once_and_mean_it_often(client: TestClient) -> None:
    text = FILE + "- &b {node_id: b, designated_role: malicious, profile: &p {attack: backdoor}}\n"
    text += "- {<<: *b, node_id: c}\n- {node_id: d, designated_role: malicious, profile: *p}\n"
    r = client.post(f"{S}/scenarios/import", json={"yaml": text})
    assert r.status_code == 201, r.text
    assert [n["node_id"] for n in r.json()["scenario"]["nodes"]] == ["a", "b", "c", "d"]


def test_the_largest_scenario_fits_into_a_file(client: TestClient) -> None:
    sid = new_scenario(client, name="ن" * 120, description="ن" * 2000)["id"]
    params = {"trigger": "ن" * 64, "poison_fraction": 0.123456789, "local_epochs": 20}
    profile = {"attack": "backdoor", "attack_params": params, "ring_id": "r" * 32}
    bulk = {"count": 60, "id_prefix": "n" * 21, "designated_role": "malicious", "profile": profile}
    assert client.post(f"{S}/scenarios/{sid}/nodes/bulk", json=bulk).status_code == 201
    text = client.get(f"{S}/scenarios/{sid}/export").text
    most = sm.ScenarioImportIn.model_json_schema()["properties"]["yaml"]["maxLength"]
    assert len(text) < most / 2
    assert client.post(f"{S}/scenarios/import", json={"yaml": text}).status_code == 201


# ---------------------------------------------------------------- preferences


def test_preferences_that_could_not_be_read_again_are_refused(world: World) -> None:
    url = f"{V1}/me/preferences"
    right = {"views": {"audit": {"a": 1}}, "motion": "less"}
    assert world.http.put(url, json=right).status_code == 200
    deep: Any = 1
    for _ in range(33):
        deep = [deep]
    for wrong in (deep, math.nan, -math.inf, f"a{HALF}", {HALF: 1}):
        for body in ({"views": {"audit": wrong}}, {"motion": wrong}):
            r = world.http.put(
                url, content=json.dumps(body), headers={"Content-Type": "application/json"}
            )
            assert r.status_code == 422, (brief(wrong), r.text)
    assert world.http.get(url).json() == right
