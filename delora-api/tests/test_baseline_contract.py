"""Every endpoint still answers what it answered at the start of the refinement (rules R1, R2).

``tests/baseline/openapi.json`` is the API document of that moment and
``tests/baseline/responses/<operation id>.json`` one answer of each operation, both recorded from
the real application. This module calls every operation again (a run directory made by the real
firewall, a Studio session and quick run done by a real worker, accounts in server mode) and
requires the same status, the same content type and at least the same fields with the same kinds
of values. New fields and new endpoints are fine; a missing or changed one fails.

Lists in the recorded answers are cut to their first three items. Secrets, the
computer's name and its home folder are not recorded.
Record operations that are new (existing files are kept, never rewritten):
``DELORA_RECORD_BASELINE=1 .venv/bin/python -m pytest delora-api/tests/test_baseline_contract.py``.
"""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from delora_api.app import create_app
from delora_api.auth.deps import CSRF_HEADER
from delora_api.db import migrate
from delora_api.db.models import Job

sys.path.insert(0, str(Path(__file__).parent))
from conftest import running_worker
from synth import build
from test_auth_i33 import PASSWORD, server_settings
from test_studio_i29 import _settings, bad, honest, new_scenario

REPO = Path(__file__).resolve().parents[2]
BASE = REPO / "tests" / "baseline"
V1 = "/api/v1"
S = f"{V1}/studio"
LAB_JOB = {
    "mode": "synthetic",
    "n_clients": 10,
    "attacker_ratio": 0.4,
    "dirichlet_alpha": 0.5,
    "attack": "backdoor",
    "rounds": 1,
    "seed": 3,
}
#: Answers that another test records and compares; here they would need a trained language model.
ELSEWHERE = {
    "createProbe": "delora-worker/tests/test_probe_p1_10.py (needs a federated llama-tiny run)",
    "getProbe": "delora-worker/tests/test_probe_p1_10.py (needs a federated llama-tiny run)",
    # they need rounds that a bridge has settled
    **{
        op: "delora-api/tests/test_chain_p5_07.py"
        for op in ("listChainRounds", "getChainRound", "listChainSlashes")
    },
    # ADR-023: off by default
    **{
        op: "delora-api/tests/test_live.py"
        for op in (
            "listLiveRuns",
            "getLiveRun",
            "createLiveRun",
            "addLiveNode",
            "revokeLiveNode",
            "closeLiveRound",
            "stopLiveRun",
            "getNodeTask",
            "getNodeAdapter",
            "getNodeHead",
            "putNodeUpdate",
            "putNodeWallet",
        )
    },
    # ADR-026
    **{
        op: "delora-api/tests/test_validation.py"
        for op in ("listValidationCases", "getValidationFile", "putValidationVote")
    },
    # ADR-027
    **{
        op: "delora-api/tests/test_second_factor.py"
        for op in ("startSecondFactor", "confirmSecondFactor", "removeSecondFactor")
    },
}


class Recorder:
    """Sends requests and keeps the answer of each named operation."""

    def __init__(self) -> None:
        self.answers: dict[str, dict[str, Any]] = {}

    def __call__(
        self, op: str, c: TestClient, method: str, path: str, *, ok: int = 200, **kw: Any
    ) -> httpx.Response:
        r = c.request(method, path, **kw)
        assert r.status_code == ok, f"{op}: {r.status_code} {r.text[:300]}"
        kind = r.headers.get("content-type", "").split(";")[0]
        body = r.json() if kind == "application/json" else r.text
        self.answers[op] = {"operation": op, "status": ok, "content_type": kind, "body": body}
        return r


def _until(check: Callable[[], bool], what: str, timeout: float = 90.0) -> None:
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, f"{what} took too long"
        time.sleep(0.05)


def _runs(call: Recorder, c: TestClient) -> None:
    exp = f"{V1}/experiments/synth"
    rnd = f"{exp}/rounds/round-000"
    for op, path in {
        "getHealth": f"{V1}/health",
        "getHealthz": f"{V1}/healthz",
        "getReadyz": f"{V1}/readyz",
        "getMetrics": "/metrics",
        "getCapabilities": f"{V1}/capabilities",
        "getSystem": f"{V1}/system",
        "getSystemStatus": f"{V1}/admin/system",
        "getChainStatus": f"{V1}/chain/status",
        "getResults": f"{V1}/results",
        "listPolicies": f"{V1}/policies",
        "getPolicy": f"{V1}/policies/0.3.0",
        "getMe": f"{V1}/auth/me",
        "getPreferences": f"{V1}/me/preferences",
        "listExperiments": f"{V1}/experiments",
        "listRounds": f"{exp}/rounds",
        "getRound": rnd,
        "getRoundLineage": f"{rnd}/lineage",
        "listClients": f"{rnd}/clients",
        "getProjection": f"{rnd}/projection",
        "getEvaluation": f"{rnd}/evaluation",
        "getClientHistory": f"{exp}/clients/client-01/history",
        "getRunAttacks": f"{V1}/runs/synth/attacks",
        "listProbes": f"{exp}/probes",
    }.items():
        call(op, c, "GET", path)
    call("listAudit", c, "GET", f"{exp}/audit", params={"verdict": "QUARANTINE", "limit": 5})
    call("exportAudit", c, "GET", f"{exp}/audit/export", params={"columns": "line,verdict"})


def _quick_run(call: Recorder, c: TestClient, app: Any) -> None:
    jobs = f"{V1}/lab/jobs"
    first = call("createLabJob", c, "POST", jobs, ok=202, json=LAB_JOB).json()["id"]
    done = ("succeeded", "failed", "cancelled", "interrupted")

    def ended(jid: str) -> bool:
        return c.get(f"{jobs}/{jid}").json()["status"] in done

    _until(lambda: ended(first), "quick run")
    call("getLabJob", c, "GET", f"{jobs}/{first}")
    second = c.post(jobs, json={**LAB_JOB, "n_clients": 20, "rounds": 5}).json()["id"]
    call("cancelLabJob", c, "DELETE", f"{jobs}/{second}")
    _until(lambda: ended(second), "cancelled quick run")
    # Only an interrupted job can be retried: put it in the state a lost worker leaves behind.
    with app.state.db.session() as session:
        session.execute(update(Job).where(Job.id == second).values(status="interrupted"))
    third = call("retryLabJob", c, "POST", f"{jobs}/{second}/retry", ok=202).json()["id"]
    _until(lambda: ended(third), "retried quick run")
    call("listLabJobs", c, "GET", jobs)


def _scenarios(call: Recorder, c: TestClient) -> str:
    base = f"{S}/scenarios"
    call("listStudioPresets", c, "GET", f"{S}/presets")
    preset = c.get(f"{S}/presets").json()["items"][0]["id"]
    call(
        "instantiateStudioPreset", c, "POST", f"{S}/presets/{preset}/instantiate", ok=201,
        json={"name": "From a preset", "mode": "synthetic"},
    )  # fmt: skip
    body = {"name": "Baseline", "mode": "synthetic", "seed": 5, "rounds": 3}
    sid: str = call("createScenario", c, "POST", base, ok=201, json=body).json()["id"]
    one = f"{base}/{sid}"
    call("addScenarioNode", c, "POST", f"{one}/nodes", ok=201, json=honest("solo"))
    call(
        "bulkAddScenarioNodes", c, "POST", f"{one}/nodes/bulk", ok=201,
        json={"count": 9, "id_prefix": "node"},
    )  # fmt: skip
    c.post(f"{one}/nodes", json=bad("ring-1"))
    c.post(f"{one}/nodes", json=bad("ring-2"))
    call("patchScenarioNode", c, "PATCH", f"{one}/nodes/node-01", json={"join_round": 1})
    call("deleteScenarioNode", c, "DELETE", f"{one}/nodes/solo")
    call("listScenarioNodes", c, "GET", f"{one}/nodes")
    call("patchScenario", c, "PATCH", one, json={"name": "Baseline 2"})
    call("getScenario", c, "GET", one)
    call("listScenarios", c, "GET", base)
    text = call("exportScenario", c, "GET", f"{one}/export").text
    call("importScenario", c, "POST", f"{base}/import", ok=201, json={"yaml": text})
    call(
        "reimportScenario", c, "POST", f"{one}/import",
        json={"yaml": text.replace("Baseline 2", "Baseline 3"), "dry_run": True},
    )  # fmt: skip
    copy = call("duplicateScenario", c, "POST", f"{one}/duplicate", ok=201).json()["id"]
    call("deleteScenario", c, "DELETE", f"{base}/{copy}", ok=204)
    return sid


def _session(call: Recorder, c: TestClient, scenario: str) -> None:
    base = f"{S}/sessions"
    body = {"scenario_id": scenario}
    one = f"{base}/{call('startStudioSession', c, 'POST', base, ok=201, json=body).json()['id']}"

    def settled() -> bool:
        return c.get(one).json()["status"] in ("ready", "paused", "finished")

    call("stepStudioSession", c, "POST", f"{one}/step", ok=202)
    _until(settled, "one Studio round")
    call("addSessionNode", c, "POST", f"{one}/nodes", ok=201, json=bad("late"))
    call(
        "bulkAddSessionNodes", c, "POST", f"{one}/nodes/bulk", ok=201,
        json={"count": 2, "id_prefix": "extra"},
    )  # fmt: skip
    call("patchSessionNode", c, "PATCH", f"{one}/nodes/extra-01", json={"leave_round": 2})
    call("deleteSessionNode", c, "DELETE", f"{one}/nodes/extra-02")
    call("runStudioSession", c, "POST", f"{one}/run", ok=202, json={"rounds": 1})
    _until(settled, "a second Studio round")
    call("pauseStudioSession", c, "POST", f"{one}/pause")
    call("resumeStudioSession", c, "POST", f"{one}/resume", ok=202)
    _until(lambda: c.get(one).json()["status"] == "finished", "the Studio session")
    call("getStudioSession", c, "GET", one)
    call("listStudioSessions", c, "GET", base)
    call("listStudioSessionNames", c, "GET", f"{S}/session-names")
    call("listSessionRounds", c, "GET", f"{one}/rounds")
    call("getSessionScoreboard", c, "GET", f"{one}/scoreboard")
    call("getSessionTimeline", c, "GET", f"{one}/timeline")
    call("getSessionReport", c, "GET", f"{one}/report")
    call("exportSession", c, "GET", f"{one}/export", params={"table": "verdicts", "format": "csv"})
    other = c.post(base, json=body).json()["id"]
    call("stopStudioSession", c, "POST", f"{base}/{other}/stop")


def _comparison(call: Recorder, c: TestClient, scenario: str) -> None:
    base = f"{S}/comparisons"
    body = {"scenario_id": scenario, "arms": ["fedavg", "firewall_trimmed_mean"]}
    one = f"{base}/{call('createComparison', c, 'POST', base, ok=201, json=body).json()['id']}"
    _until(lambda: c.get(one).json()["status"] != "running", "the comparison")
    call("getComparison", c, "GET", one)
    call("listComparisons", c, "GET", base)
    other = c.post(base, json=body).json()["id"]
    call("stopComparison", c, "POST", f"{base}/{other}/stop")


def _accounts(call: Recorder, tmp_path: Path) -> None:
    s = server_settings(tmp_path / "server")
    migrate.upgrade(s.DATABASE_URL)
    app = create_app(s)
    app.state.auth.create_user("root", PASSWORD, "admin")
    c = TestClient(app)
    who = {"username": "root", "password": PASSWORD}
    c.headers[CSRF_HEADER] = call("login", c, "POST", f"{V1}/auth/login", json=who).json()[
        "csrf_token"
    ]
    users = f"{V1}/admin/users"
    new = {"username": "ann", "password": PASSWORD, "role": "viewer"}
    uid = call("createUser", c, "POST", users, ok=201, json=new).json()["id"]
    call("patchUser", c, "PATCH", f"{users}/{uid}", json={"role": "analyst"})
    call("listUsers", c, "GET", users)
    call("putPreferences", c, "PUT", f"{V1}/me/preferences", json={"views": {"clients": {}}})
    call("listUserActions", c, "GET", f"{V1}/admin/user-actions")
    call("exportUserActions", c, "GET", f"{V1}/admin/user-actions/export", params={"format": "csv"})
    change = {"current_password": PASSWORD, "new_password": PASSWORD[::-1]}
    call("changePassword", c, "POST", f"{V1}/auth/password", ok=204, json=change)
    call("logout", c, "POST", f"{V1}/auth/logout", ok=204)


@pytest.fixture(scope="module")
def answers(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """One pass over the whole API; module-wide because the Studio part takes a few seconds."""
    tmp = tmp_path_factory.mktemp("baseline")
    call = Recorder()
    # Its own SQLite files: the per-test database of conftest is gone after the first test.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", f"sqlite:///{tmp / 'local.sqlite'}")
        settings = _settings(build(tmp / "runs"))
        app = create_app(settings)
        with TestClient(app, base_url="http://localhost") as c, running_worker(settings):
            _until(lambda: c.get(f"{V1}/readyz").status_code == 200, "the worker heartbeat")
            new_scenario(c)
            _runs(call, c)
            _quick_run(call, c, app)
            scenario = _scenarios(call, c)
            _session(call, c, scenario)
            _comparison(call, c, scenario)
        mp.setenv("DATABASE_URL", f"sqlite:///{tmp / 'server.sqlite'}")
        _accounts(call, tmp)
    return call.answers


# ---------------------------------------------------------------- comparing


def _kind(v: Any) -> str:
    if isinstance(v, bool):
        return "boolean"
    return "number" if isinstance(v, int | float) else type(v).__name__


def _lost(old: Any, new: Any, where: str) -> list[str]:
    """What the recorded answer had and the new one has not (null counts as any kind)."""
    if old is None or new is None:
        return []
    if _kind(old) != _kind(new):
        return [f"{where}: was {_kind(old)}, now {_kind(new)}"]
    if isinstance(old, dict):
        out = [f"{where}.{k}: missing" for k in old if k not in new]
        return out + [x for k in old if k in new for x in _lost(old[k], new[k], f"{where}.{k}")]
    if isinstance(old, list) and old:
        return _lost(old[0], new[0], f"{where}[0]") if new else [f"{where}: now empty"]
    return []


def _trim(v: Any, key: str = "") -> Any:
    """Short lists, and nothing that names this computer or opens a session."""
    if isinstance(v, dict):
        return {k: _trim(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [_trim(x) for x in v[:3]]
    if key in ("csrf_token", "hostname") or (isinstance(v, str) and str(Path.home()) in v):
        return "<not recorded>"
    if isinstance(v, str):
        return v.replace(tempfile.gettempdir(), "<tmp>").replace(socket.gethostname(), "<host>")
    return v


def _operations(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for ops in doc["paths"].values() for op in ops.values()}


def test_every_endpoint_answers_as_recorded(answers: dict[str, dict[str, Any]]) -> None:
    folder = BASE / "responses"
    if os.environ.get("DELORA_RECORD_BASELINE") == "1":
        folder.mkdir(parents=True, exist_ok=True)
        for op, answer in answers.items():
            path = folder / f"{op}.json"
            if not path.exists():
                body = _trim(answer["body"])
                if isinstance(body, str):
                    body = body[:2000]
                path.write_text(json.dumps({**answer, "body": body}, indent=1) + "\n")
    lost = []
    for path in sorted(folder.glob("*.json")):
        old = json.loads(path.read_text())
        op = old["operation"]
        new = answers.get(op)
        if new is None:
            lost.append(f"{op}: not called any more")
            continue
        for key in ("status", "content_type"):
            if old[key] != new[key]:
                lost.append(f"{op}: {key} was {old[key]}, now {new[key]}")
        lost += _lost(old["body"], new["body"], op)
    assert lost == []


def test_every_operation_has_a_recorded_answer() -> None:
    now = json.loads((REPO / "delora-api" / "openapi.json").read_text())
    recorded = {p.stem for p in (BASE / "responses").glob("*.json")}
    assert set(_operations(now)) - recorded == set(ELSEWHERE)


def test_openapi_only_grew() -> None:
    """Operations, parameters, answers and fields of the baseline document are all still there,
    and no request needs something it did not need before."""
    old = json.loads((BASE / "openapi.json").read_text())
    new = json.loads((REPO / "delora-api" / "openapi.json").read_text())
    lost = []
    for path, ops in old["paths"].items():
        for method, op in ops.items():
            now = new["paths"].get(path, {}).get(method)
            if now is None or now["operationId"] != op["operationId"]:
                lost.append(f"{method.upper()} {path}: gone or renamed")
                continue
            before = {(p["in"], p["name"]): p for p in op.get("parameters", [])}
            after = {(p["in"], p["name"]): p for p in now.get("parameters", [])}
            lost += [f"{op['operationId']}: parameter {k} gone" for k in before.keys() - after]
            lost += [
                f"{op['operationId']}: parameter {k} is now required"
                for k, p in after.items()
                if p.get("required") and not before.get(k, {}).get("required")
            ]
            lost += [
                f"{op['operationId']}: answer {code} gone"
                for code in op["responses"].keys() - now["responses"].keys()
            ]
    schemas = new["components"]["schemas"]
    requests = set(
        re.findall(r"schemas/(\w+)", json.dumps([o.get("requestBody") for o in
                                                  _operations(new).values()]))
    )  # fmt: skip
    for name, schema in old["components"]["schemas"].items():
        now = schemas.get(name)
        if now is None:
            lost.append(f"schema {name}: gone")
            continue
        for field, spec in schema.get("properties", {}).items():
            other = now.get("properties", {}).get(field)
            if other is None:
                lost.append(f"{name}.{field}: gone")
            elif spec.get("type") != other.get("type"):
                lost.append(f"{name}.{field}: type changed")
        lost += [f"{name}: value {v!r} gone" for v in schema.get("enum", [])
                 if v not in now.get("enum", [])]  # fmt: skip
        if name in requests:
            need = set(now.get("required", [])) - set(schema.get("required", []))
            lost += [f"{name}.{f}: is now required" for f in need]
    assert lost == []


def test_comparison_notices_a_lost_field() -> None:
    old = {"a": 1, "b": [{"c": "x"}], "d": None}
    assert _lost(old, {"a": 2.5, "b": [{"c": "y", "e": 1}], "d": 3, "new": 1}, "op") == []
    assert _lost(old, {"b": [{}], "d": 1}, "op") == ["op.a: missing", "op.b[0].c: missing"]
    assert _lost({"a": 1}, {"a": "1"}, "op") == ["op.a: was number, now str"]
