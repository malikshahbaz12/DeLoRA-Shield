"""I-29: Studio API. Contract tests for scenarios, nodes, presets and sessions; a scripted
session run end to end by a real worker (step, a node added mid-session, run to the end); the
scoreboard recomputed independently from the audit log and the session's rosters; WS events."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.db import queue as q
from delora_api.db.models import Job, StudioSession
from delora_api.events.payloads import validate
from delora_api.settings import Settings
from delora_api.studio import models as studio_models
from delora_api.studio.presets import PRESETS
from delora_client.simulation.roster import RosterNode, submitted_id

sys.path.insert(0, str(Path(__file__).parent))
from conftest import running_worker

REPO = Path(__file__).parent.parent.parent
S = "/api/v1/studio"
ROLE_WORDS = ("malicious", "honest", "designated_role", "start_round", "ring_id", "ring-")
SETTLED = ("ready", "paused", "finished", "stopped", "failed")


def _settings(runs: Path, **kw: Any) -> Settings:
    return Settings(
        RUNS_DIR=runs,
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=REPO / "experiments/gates.yaml",
        LAB_SYNTHETIC_POLICY=REPO / "experiments/lab/synthetic_policy.yaml",
        LAB_REAL_CONFIG=REPO / "experiments/configs/demo_40.yaml",
        INDEX_TTL_S=0.0,
        EVENTS_POLL_S=0.05,
        **{"LAB_ENABLED": True, **kw},
    )


@pytest.fixture
def client(tmp_path: Path) -> Any:
    with TestClient(create_app(_settings(tmp_path / "runs"))) as c:
        yield c


def honest(nid: str, **kw: Any) -> dict[str, Any]:
    return {"node_id": nid, "designated_role": "honest", **kw}


def bad(nid: str, ring: str | None = "r1", **profile: Any) -> dict[str, Any]:
    return {
        "node_id": nid,
        "designated_role": "malicious",
        "profile": {"attack": "backdoor", "ring_id": ring, **profile},
    }


def new_scenario(c: TestClient, **kw: Any) -> dict[str, Any]:
    r = c.post(f"{S}/scenarios", json={"name": "t", "mode": "synthetic", **kw})
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


def wait_settled(c: TestClient, sid: str, timeout: float = 60.0) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s: dict[str, Any] = c.get(f"{S}/sessions/{sid}").json()
        if s["status"] in SETTLED:
            return s
        time.sleep(0.05)
    raise AssertionError(f"session {sid} did not settle")


# ---------------------------------------------------------------- gating and capabilities


def test_disabled_studio_is_403_with_how_to(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, LAB_ENABLED=False))) as c:
        r = c.get(f"{S}/scenarios")
        assert r.status_code == 403
        assert r.headers["content-type"].startswith("application/problem+json")
        assert r.json()["type"].endswith("studio-disabled")
        assert "DELORA_LAB_ENABLED=1" in r.json()["detail"]
        assert c.get("/api/v1/capabilities").json()["studio"]["enabled"] is False


def test_capabilities_studio(client: TestClient) -> None:
    st = client.get("/api/v1/capabilities").json()["studio"]
    assert st["enabled"] is True and st["milestone"] is None
    assert st["limits"] == {
        "synthetic_nodes": studio_models.MAX_SYNTHETIC_NODES,
        "real_nodes": studio_models.MAX_REAL_NODES,
        "rounds": studio_models.MAX_ROUNDS,
        "sample_count": {"min": 10, "max": 2000, "step": None},
        "dirichlet_alpha": [0.1, 0.5, 1.0],
        "seed": {"min": 0, "max": 2**31 - 1, "step": None},
        "name_chars": 120,
        "file_chars": 256_000,
    }
    assert st["presets"] == list(PRESETS)


# ---------------------------------------------------------------- scenarios and nodes


def test_scenario_crud_and_duplicate(client: TestClient) -> None:
    c = client
    sc = new_scenario(c, name="Ring", seed=3, rounds=4)
    sid = sc["id"]
    assert sc["nodes"] == [] and sc["n_nodes"] == 0 and sc["mode"] == "synthetic"
    assert c.get(f"{S}/scenarios").json()["items"][0]["id"] == sid
    r = c.patch(f"{S}/scenarios/{sid}", json={"name": "Ring 2", "rounds": 6})
    assert r.status_code == 200 and r.json()["name"] == "Ring 2" and r.json()["rounds"] == 6
    c.post(f"{S}/scenarios/{sid}/nodes", json=honest("a"))
    c.post(f"{S}/scenarios/{sid}/nodes", json=bad("b"))
    dup = c.post(f"{S}/scenarios/{sid}/duplicate").json()
    assert dup["id"] != sid and dup["name"] == "Ring 2 (copy)"
    assert [n["node_id"] for n in dup["nodes"]] == ["a", "b"]
    assert dup["rings"] == {"r1": 1}
    assert c.delete(f"{S}/scenarios/{sid}").status_code == 204
    assert c.get(f"{S}/scenarios/{sid}").json()["type"].endswith("scenario-not-found")
    assert c.get(f"{S}/scenarios/{dup['id']}").status_code == 200  # the copy is independent


def test_node_one_bulk_patch_delete(client: TestClient) -> None:
    c = client
    sid = new_scenario(c)["id"]
    assert c.post(f"{S}/scenarios/{sid}/nodes", json=honest("node-01")).status_code == 201
    r = c.post(f"{S}/scenarios/{sid}/nodes", json=honest("node-01"))
    assert r.status_code == 409 and r.json()["type"].endswith("node-exists")
    r = c.post(
        f"{S}/scenarios/{sid}/nodes/bulk",
        json={
            "count": 8,
            "id_prefix": "sybil",
            "designated_role": "malicious",
            "profile": {"attack": "backdoor", "ring_id": "ring-a", "start_round": 2},
        },
    )
    assert r.status_code == 201, r.text
    sc = r.json()
    ring = [n for n in sc["nodes"] if n["profile"]["ring_id"] == "ring-a"]
    assert len(ring) == 8 and sc["rings"] == {"ring-a": 8}
    assert [n["node_id"] for n in ring] == [f"sybil-{i:02d}" for i in range(1, 9)]
    assert {n["profile"]["start_round"] for n in ring} == {2}
    # numbering continues after the highest id already used with the prefix
    more = c.post(f"{S}/scenarios/{sid}/nodes/bulk", json={"count": 2, "id_prefix": "node"}).json()
    assert [n["node_id"] for n in more["nodes"] if n["node_id"].startswith("node")] == [
        "node-01",
        "node-02",
        "node-03",
    ]
    r = c.patch(f"{S}/scenarios/{sid}/nodes/node-02", json={"join_round": 2, "leave_round": 4})
    n2 = next(n for n in r.json()["nodes"] if n["node_id"] == "node-02")
    assert (n2["join_round"], n2["leave_round"]) == (2, 4)
    # malicious -> honest drops the attack fields, keeps sample count and data profile
    r = c.patch(f"{S}/scenarios/{sid}/nodes/sybil-08", json={"designated_role": "honest"})
    s8 = next(n for n in r.json()["nodes"] if n["node_id"] == "sybil-08")
    assert s8["designated_role"] == "honest" and s8["profile"]["attack"] is None
    assert c.delete(f"{S}/scenarios/{sid}/nodes/sybil-01").status_code == 200
    assert len(c.get(f"{S}/scenarios/{sid}/nodes").json()["items"]) == 10
    r = c.delete(f"{S}/scenarios/{sid}/nodes/ghost")
    assert r.status_code == 404 and r.json()["type"].endswith("node-not-found")


@pytest.mark.parametrize(
    "body,slug",
    [
        ({"node_id": "x", "designated_role": "malicious"}, "invalid-roster"),
        (
            {"node_id": "x", "designated_role": "malicious", "profile": {"attack": "nope"}},
            "invalid-roster",
        ),
        (
            {
                "node_id": "x",
                "designated_role": "malicious",
                "profile": {"attack": "backdoor", "attack_params": {"poison_fraction": 7}},
            },
            "invalid-roster",
        ),
        (
            {"node_id": "x", "designated_role": "honest", "profile": {"attack": "backdoor"}},
            "invalid-roster",
        ),
        ({"node_id": "bad id!", "designated_role": "honest"}, None),
        ({"node_id": "x", "designated_role": "honest", "profile": {"sample_count": 5}}, None),
    ],
)
def test_out_of_range_nodes_are_rejected(
    client: TestClient, body: dict[str, Any], slug: str | None
) -> None:
    sid = new_scenario(client)["id"]
    r = client.post(f"{S}/scenarios/{sid}/nodes", json=body)
    assert r.status_code == 422, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    if slug:  # a body that fails RosterNode itself is rejected by request validation
        assert r.json()["type"].rsplit(":", 1)[-1] in (slug, "validation")


def test_ring_members_must_share_trigger_and_target(client: TestClient) -> None:
    sid = new_scenario(client)["id"]
    client.post(f"{S}/scenarios/{sid}/nodes", json=bad("a", attack_params={"target_label": 1}))
    r = client.post(f"{S}/scenarios/{sid}/nodes", json=bad("b", attack_params={"target_label": 2}))
    assert r.status_code == 422 and "ring" in r.json()["detail"]


def test_limits(client: TestClient) -> None:
    c = client
    sid = new_scenario(c)["id"]
    r = c.post(f"{S}/scenarios/{sid}/nodes/bulk", json={"count": studio_models.MAX_SYNTHETIC_NODES})
    assert r.status_code == 201
    r = c.post(f"{S}/scenarios/{sid}/nodes", json=honest("one-more"))
    assert r.status_code == 422 and r.json()["type"].endswith("limit-exceeded")
    # switching to real mode would exceed the real-node limit
    r = c.patch(f"{S}/scenarios/{sid}", json={"mode": "real"})
    assert r.status_code == 422 and r.json()["type"].endswith("limit-exceeded")
    assert (
        c.post(
            f"{S}/scenarios", json={"name": "x", "rounds": studio_models.MAX_ROUNDS + 1}
        ).status_code
        == 422
    )
    r = c.post(
        f"{S}/scenarios/{sid}/nodes/bulk", json={"count": studio_models.MAX_SYNTHETIC_NODES + 1}
    )
    assert r.status_code == 422


def test_warnings(client: TestClient) -> None:
    c = client
    sid = new_scenario(c, rounds=3)["id"]
    c.post(f"{S}/scenarios/{sid}/nodes", json=honest("h"))
    sc = c.post(f"{S}/scenarios/{sid}/nodes", json=bad("solo", ring="lonely")).json()
    assert any("one member" in w for w in sc["warnings"])
    sc = c.post(f"{S}/scenarios/{sid}/nodes", json=bad("b2", ring="r2")).json()
    sc = c.post(f"{S}/scenarios/{sid}/nodes", json=bad("b3", ring="r2", start_round=5)).json()
    assert any("more than 60%" in w for w in sc["warnings"])
    assert any("b3 starts attacking after the last round" in w for w in sc["warnings"])


# ---------------------------------------------------------------- presets


def test_presets_and_instantiate(client: TestClient) -> None:
    c = client
    items = {p["id"]: p for p in c.get(f"{S}/presets").json()["items"]}
    assert set(items) == set(PRESETS)
    assert items["clean-20"]["n_malicious"] == 0
    for pid, k in (("sybil-20", 4), ("sybil-40", 8), ("sybil-60", 12)):
        assert (items[pid]["n_nodes"], items[pid]["n_malicious"]) == (20, k)
    for pid, p in items.items():
        r = c.post(f"{S}/presets/{pid}/instantiate", json={"mode": "synthetic", "seed": 5})
        if not p["available"]:
            assert r.status_code == 409 and r.json()["type"].endswith("preset-unavailable")
            assert p["milestone"]
            continue
        assert r.status_code == 201, (pid, r.text)
        sc = r.json()
        assert (sc["n_nodes"], sc["n_malicious"], sc["seed"]) == (
            p["n_nodes"],
            p["n_malicious"],
            5,
        )
    a = c.post(f"{S}/presets/sybil-40/instantiate", json={"mode": "synthetic", "seed": 1}).json()
    b = c.post(f"{S}/presets/sybil-40/instantiate", json={"mode": "synthetic", "seed": 2}).json()
    pick = lambda sc: [n["node_id"] for n in sc["nodes"] if n["designated_role"] == "malicious"]  # noqa: E731
    assert pick(a) != pick(b)  # the seed picks the malicious positions
    sleeper = c.post(f"{S}/presets/sleeper-ring-r3/instantiate", json={"mode": "synthetic"}).json()
    assert {
        n["profile"]["start_round"] for n in sleeper["nodes"] if n["designated_role"] == "malicious"
    } == {2}
    late = c.post(f"{S}/presets/late-ring-r4/instantiate", json={"mode": "synthetic"}).json()
    assert {n["join_round"] for n in late["nodes"] if n["designated_role"] == "malicious"} == {3}
    assert c.post(f"{S}/presets/nope/instantiate", json={}).status_code == 404


# ---------------------------------------------------------------- sessions


def test_session_snapshot_and_controls_without_worker(client: TestClient) -> None:
    c = client
    sc = new_scenario(c, rounds=3)
    sid = sc["id"]
    r = c.post(f"{S}/sessions", json={"scenario_id": sid})
    assert r.status_code == 422  # no nodes
    c.post(f"{S}/scenarios/{sid}/nodes/bulk", json={"count": 4})
    ses = c.post(f"{S}/sessions", json={"scenario_id": sid}).json()
    assert ses["status"] == "ready" and ses["current_round"] == 0
    assert ses["experiment_id"] == f"studio--{ses['id']}" and len(ses["id"]) == 16
    # the session is a frozen snapshot: later scenario edits do not reach it
    c.post(f"{S}/scenarios/{sid}/nodes", json=honest("late"))
    assert len(c.get(f"{S}/sessions/{ses['id']}").json()["nodes"]) == 4
    q1 = c.post(f"{S}/sessions/{ses['id']}/step")
    assert q1.status_code == 202 and q1.json()["status"] == "queued"
    busy = c.post(f"{S}/sessions/{ses['id']}/run", json={"rounds": 2})
    assert busy.status_code == 409 and busy.json()["type"].endswith("session-busy")
    # pausing a queued session cancels its job at once
    p = c.post(f"{S}/sessions/{ses['id']}/pause").json()
    assert p["status"] == "paused"
    assert q.job_status(c.app.state.db, p["job_id"]) == "cancelled"  # type: ignore[attr-defined]
    st = c.post(f"{S}/sessions/{ses['id']}/stop").json()
    assert st["status"] == "stopped"
    r = c.post(f"{S}/sessions/{ses['id']}/resume")
    assert r.status_code == 409 and r.json()["type"].endswith("session-ended")
    r = c.post(f"{S}/sessions/{ses['id']}/nodes", json=honest("z"))
    assert r.status_code == 409
    assert c.get(f"{S}/sessions/nope").status_code == 404
    assert [s["id"] for s in c.get(f"{S}/sessions").json()["items"]] == [ses["id"]]


def test_session_whose_job_died_is_paused_not_stuck(client: TestClient) -> None:
    c = client
    sid = new_scenario(c, rounds=3)["id"]
    c.post(f"{S}/scenarios/{sid}/nodes/bulk", json={"count": 3})
    ses = c.post(f"{S}/sessions", json={"scenario_id": sid}).json()
    job = c.post(f"{S}/sessions/{ses['id']}/step").json()["job_id"]
    db = c.app.state.db  # type: ignore[attr-defined]
    with db.session() as s:
        row = s.get(StudioSession, ses["id"])
        assert row is not None
        row.status = "running"  # a worker claimed it ...
        jrow = s.get(Job, job)
        assert jrow is not None
        jrow.status = "running"
    q.interrupt(db, job, "worker killed")  # ... and died mid-round
    again = c.get(f"{S}/sessions/{ses['id']}").json()
    assert again["status"] == "paused"
    assert c.post(f"{S}/sessions/{ses['id']}/resume").status_code == 202


# ---------------------------------------------------------------- scripted session (worker)


def _independent_scoreboard(
    runs: Path, session: str, rounds: list[dict[str, Any]], seed: int
) -> dict[str, int]:
    """Role x merged from the audit log (what the firewall decided, keyed by the submitted id)
    and the rosters the session stored (who you designated); no service code involved."""
    verdicts: dict[tuple[str, str], str] = {}
    for line in (runs / "studio" / session / "audit.jsonl").read_text().splitlines():
        rec = json.loads(line)
        verdicts[(rec["round_id"], rec["client_id"])] = rec["verdict"]
    m = {"malicious_excluded": 0, "malicious_merged": 0, "honest_excluded": 0, "honest_merged": 0}
    for r in rounds:
        rid = f"round-{r['round_index']:03d}"
        for node in r["roster"]:
            rn = RosterNode.model_validate(node)
            v = verdicts[(rid, submitted_id(rn, r["round_index"], seed))]
            key = f"{rn.designated_role}_{'merged' if v == 'ALLOW' else 'excluded'}"
            m[key] += 1
    return m


def test_scripted_session_end_to_end(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    settings = _settings(runs)
    app = create_app(settings)
    with TestClient(app) as c, running_worker(settings):
        sc = c.post(
            f"{S}/presets/sybil-40/instantiate", json={"mode": "synthetic", "seed": 7, "name": "CI"}
        ).json()
        c.patch(f"{S}/scenarios/{sc['id']}", json={"rounds": 4})
        ses = c.post(f"{S}/sessions", json={"scenario_id": sc["id"]}).json()
        sid = ses["id"]
        # step: one round
        assert c.post(f"{S}/sessions/{sid}/step").status_code == 202
        s1 = wait_settled(c, sid)
        assert (s1["status"], s1["current_round"]) == ("paused", 1)
        # mid-session add: a 3-node ring, applies from the next round
        r = c.post(
            f"{S}/sessions/{sid}/nodes/bulk",
            json={
                "count": 3,
                "id_prefix": "late",
                "designated_role": "malicious",
                "profile": {"attack": "backdoor", "ring_id": "late-ring"},
            },
        )
        assert r.status_code == 201 and len(r.json()["nodes"]) == 23
        c.patch(f"{S}/sessions/{sid}/nodes/node-01", json={"leave_round": 2})
        # run 2 more, then resume to the end
        assert c.post(f"{S}/sessions/{sid}/run", json={"rounds": 2}).status_code == 202
        s3 = wait_settled(c, sid)
        assert (s3["status"], s3["current_round"]) == ("paused", 3)
        assert c.post(f"{S}/sessions/{sid}/resume").status_code == 202
        fin = wait_settled(c, sid)
        assert (fin["status"], fin["current_round"]) == ("finished", 4)
        r = c.post(f"{S}/sessions/{sid}/step")
        assert r.status_code == 409 and r.json()["type"].endswith("session-ended")

        rounds = c.get(f"{S}/sessions/{sid}/rounds").json()["items"]
        assert [r["round_index"] for r in rounds] == [0, 1, 2, 3]
        ids = [{n["node_id"] for n in r["nodes"]} for r in rounds]
        assert not any(i.startswith("late") for i in ids[0])
        assert all({"late-01", "late-02", "late-03"} <= i for i in ids[1:])
        assert "node-01" in ids[1] and "node-01" not in ids[2]
        assert all(r["experiment_id"] == f"studio--{sid}" for r in rounds)

        # the scoreboard equals an independent recount from the audit log
        board = c.get(f"{S}/sessions/{sid}/scoreboard").json()
        db = app.state.db
        from sqlalchemy import select

        from delora_api.db.models import SessionRound

        with db.session() as s:
            stored = [
                {"round_index": x.round_index, "roster": x.roster}
                for x in s.execute(
                    select(SessionRound)
                    .where(SessionRound.session_id == sid)
                    .order_by(SessionRound.round_index)
                ).scalars()
            ]
        assert board["matrix"] == _independent_scoreboard(runs, sid, stored, seed=7)
        mx = board["matrix"]
        assert board["rounds_completed"] == 4
        assert sum(mx.values()) == sum(len(r["nodes"]) for r in rounds)
        excl = mx["malicious_excluded"] + mx["honest_excluded"]
        if excl:
            assert board["precision"] == pytest.approx(mx["malicious_excluded"] / excl)
        assert board["recall"] == pytest.approx(
            mx["malicious_excluded"] / (mx["malicious_excluded"] + mx["malicious_merged"])
        )
        assert board["max_wall_ms"] >= board["mean_wall_ms"] > 0

        # the attack monitor (P5-08) shows the designated roles and the scoreboard's own numbers
        mon = c.get(f"/api/v1/runs/studio--{sid}/attacks").json()
        assert mon["truth"] == "studio_roles" and mon["definition"] == board["definition"]
        assert [r["recall"] for r in mon["rounds"]] == [r["recall"] for r in board["rounds"]]
        assert [r["honest_fpr"] for r in mon["rounds"]] == [
            r["honest_fpr"] for r in board["rounds"]
        ]
        assert [a["name"] for a in mon["attacks"]] == ["backdoor"]
        shown_settings = mon["attacks"][0]["settings"]
        assert shown_settings["trigger"] and "attacker_ratio" not in shown_settings
        for shown, r in zip(mon["rounds"], rounds, strict=True):
            assert {
                (x["client_id"], x["actual"] != "honest", x["verdict"]) for x in shown["clients"]
            } == {
                (n["submitted_id"], n["designated_role"] == "malicious", n["verdict"])
                for n in r["nodes"]
            }

        # a round that lands while the monitor is being read is left for the next request
        studio = app.state.studio
        read, calls = studio._rounds, []

        def growing(s_id: str) -> Any:
            calls.append(s_id)
            return read(s_id)[: 1 + len(calls)]

        studio._rounds = growing
        try:
            assert list(studio.attack_truth(f"studio--{sid}").rounds) == ["round-000", "round-001"]
            assert calls == [sid]  # one look at the database, so nothing can lie between two
        finally:
            studio._rounds = read

        tl = c.get(f"{S}/sessions/{sid}/timeline").json()
        assert tl["rounds"][1]["added"] == ["late-01", "late-02", "late-03"]
        assert tl["rounds"][2]["removed"] == ["node-01"]
        late = next(n for n in tl["nodes"] if n["node_id"] == "late-01")
        assert late["cells"][0]["verdict"] is None and late["cells"][1]["verdict"]

        # the run is indexed like any other run
        exp = c.get(f"/api/v1/experiments/studio--{sid}/rounds")
        assert exp.status_code == 200, exp.text
        assert len(exp.json()["items"]) == 4

        # events, every payload valid against its schema
        with c.websocket_connect("/api/v1/ws/events?since_seq=0") as ws:
            got: list[dict[str, Any]] = []
            end = time.monotonic() + 10
            while time.monotonic() < end and not any(
                e["type"] == "studio.session.finished" for e in got
            ):
                got.append(json.loads(ws.receive_text()))
        studio = [e for e in got if e["type"].startswith("studio.")]
        for e in studio:
            validate(e)
        types = [e["type"] for e in studio]
        assert types[0] == "studio.session.started"
        assert types.count("studio.round.completed") == 4
        assert "studio.node.added" in types and "studio.node.changed" in types
        assert types[-1] == "studio.session.finished"
        added = next(e for e in studio if e["type"] == "studio.node.added")
        assert added["payload"]["applies_from_round"] == 1

    # scope lock 6: no designated role, ring id or profile in any file the session wrote
    for f in (runs / "studio" / sid).rglob("*"):
        if f.is_file() and f.suffix in (".json", ".jsonl", ".yaml"):
            text = f.read_text()
            for w in (*ROLE_WORDS, "late-ring"):
                assert w not in text, (f, w)


def test_removing_a_session_node_is_announced(client: TestClient) -> None:
    sid = new_scenario(client)["id"]
    for name in ("a", "b"):
        client.post(f"{S}/scenarios/{sid}/nodes", json=honest(name))
    session = client.post(f"{S}/sessions", json={"scenario_id": sid}).json()["id"]
    with client.websocket_connect("/api/v1/ws/events") as ws:
        assert client.delete(f"{S}/sessions/{session}/nodes/b").status_code == 200
        while (ev := json.loads(ws.receive_text()))["type"] != "studio.node.removed":
            pass
    validate(ev)
    assert ev["payload"] == {"session_id": session, "node_id": "b", "applies_from_round": 0}


def test_stop_while_running_settles_stopped(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    settings = _settings(runs)
    with TestClient(create_app(settings)) as c, running_worker(settings):
        sc = c.post(f"{S}/presets/clean-20/instantiate", json={"mode": "synthetic"}).json()
        c.patch(f"{S}/scenarios/{sc['id']}", json={"rounds": 20})
        sid = c.post(f"{S}/sessions", json={"scenario_id": sc["id"]}).json()["id"]
        c.post(f"{S}/sessions/{sid}/resume")
        end = time.monotonic() + 30
        while c.get(f"{S}/sessions/{sid}").json()["current_round"] < 1:
            assert time.monotonic() < end
            time.sleep(0.02)
        c.post(f"{S}/sessions/{sid}/stop")
        fin = wait_settled(c, sid)
        assert fin["status"] == "stopped" and 1 <= fin["current_round"] < 20
        rounds = c.get(f"{S}/sessions/{sid}/rounds").json()["items"]
        assert len(rounds) == fin["current_round"]


def test_real_training_is_the_default_mode(client: TestClient) -> None:
    """Decision 2026-12-17: real LoRA training is the default; synthetic is an explicit fast
    preview. A scenario created or instantiated without a mode is real; nothing is trained here."""
    c = client
    assert new_scenario(c, mode="real")["mode"] == "real"
    r = c.post(f"{S}/scenarios", json={"name": "default"})
    assert r.status_code == 201 and r.json()["mode"] == "real"
    assert all(p["mode"] == "real" for p in c.get(f"{S}/presets").json()["items"])
    sc = c.post(f"{S}/presets/sybil-40/instantiate", json={}).json()
    assert sc["mode"] == "real"
    sc = c.post(f"{S}/presets/sybil-40/instantiate", json={"mode": "synthetic"}).json()
    assert sc["mode"] == "synthetic"
