"""I-15: events (WebSocket, replay, resync, tailer), Detection Lab jobs, chain status."""

from __future__ import annotations

import asyncio
import json
import shutil
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import uvicorn
import websockets.sync.client as ws_client
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from websockets.exceptions import ConnectionClosed

from delora_api.app import create_app
from delora_api.events.broadcaster import Broadcaster
from delora_api.events.payloads import validate
from delora_api.events.tailer import Tailer
from delora_api.index import RunIndex
from delora_api.lab.models import LabJobRequest
from delora_api.settings import Settings

sys.path.insert(0, str(Path(__file__).parent))
import synth
from conftest import running_worker

REPO = Path(__file__).parent.parent.parent
V1 = "/api/v1"
JOB: dict[str, Any] = {
    "mode": "synthetic",
    "n_clients": 20,
    "attacker_ratio": 0.4,
    "dirichlet_alpha": 0.5,
    "attack": "backdoor",
    "rounds": 1,
    "seed": 42,
}


def _settings(runs: Path, **kw: Any) -> Settings:
    return Settings(
        RUNS_DIR=runs,
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=REPO / "experiments/gates.yaml",
        LAB_SYNTHETIC_POLICY=REPO / "experiments/lab/synthetic_policy.yaml",
        LAB_REAL_CONFIG=REPO / "experiments/configs/demo_40.yaml",
        INDEX_TTL_S=0.0,
        EVENTS_POLL_S=0.05,
        **kw,
    )


def _wait_job(c: TestClient, jid: str, timeout: float = 60.0) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        j = c.get(f"{V1}/lab/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "cancelled"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# ---------------------------------------------------------------- broadcaster


def test_replay_and_resync_rules() -> None:
    b = Broadcaster(size=5)
    for i in range(8):
        b.publish("round.started", experiment="x", round_id=f"round-{i:03d}")
    assert b.seq == 8
    replay = b.since(5)
    assert replay is not None and [e.seq for e in replay] == [6, 7, 8]
    assert b.since(3) is not None  # 4..8 are all buffered
    assert b.since(2) is None  # 3 was evicted: exact replay impossible -> resync
    assert b.since(9) is None  # newer than anything published (API restarted) -> resync
    assert b.since(8) == []
    rs = b.resync("test")
    assert rs.type == "resync" and rs.payload["latest_seq"] == 8
    with pytest.raises(ValueError, match="resync"):
        b.publish("resync")


def test_ws_events_in_seq_order_and_exact_replay(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    events: Broadcaster = app.state.events
    with TestClient(app) as c:
        for i in range(5):
            events.publish("round.started", experiment="e", round_id=f"round-{i:03d}")
        with c.websocket_connect(f"{V1}/ws/events?since_seq=0") as ws:
            got = [json.loads(ws.receive_text()) for _ in range(5)]
        assert [e["seq"] for e in got] == [1, 2, 3, 4, 5]
        assert all(e["schema_version"] == "1.0" for e in got)
        # client saw up to 3, disconnects; 4 more events happen; reconnect replays exactly 4..9
        for i in range(4):
            events.publish("verdict.issued", experiment="e", round_id="round-000", payload={"i": i})
        with c.websocket_connect(f"{V1}/ws/events?since_seq=3") as ws:
            replay = [json.loads(ws.receive_text()) for _ in range(6)]
            assert [e["seq"] for e in replay] == [4, 5, 6, 7, 8, 9]
            events.publish("round.completed", experiment="e", round_id="round-000")
            live = json.loads(ws.receive_text())
            assert live["seq"] == 10 and live["type"] == "round.completed"


def test_ws_resync_when_buffer_overrun(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as c:
        for _ in range(510):
            app.state.events.publish("round.started")
        with c.websocket_connect(f"{V1}/ws/events?since_seq=2") as ws:
            ev = json.loads(ws.receive_text())
        assert ev["type"] == "resync" and ev["payload"]["latest_seq"] == 510


def test_tailer_turns_new_artifacts_into_events(tmp_path: Path) -> None:
    runs = synth.build(tmp_path / "runs")
    app = create_app(_settings(runs))
    with TestClient(app) as c, c.websocket_connect(f"{V1}/ws/events") as ws:
        time.sleep(0.3)  # the tailer primes on existing files silently
        synth.write_round(runs / "synth", "round-003", seed=3, simulated=True)
        types: list[str] = []
        while "round.completed" not in types:
            ev = json.loads(ws.receive_text())
            assert ev["experiment"] == "synth"
            validate(ev)
            types.append(ev["type"])
        assert types[0] == "round.started" or "round.started" in types
        assert types.count("verdict.issued") == 10 and types.count("client.validated") == 10
        assert "stage1.completed" in types


def test_tailer_reports_the_merge_and_new_results(tmp_path: Path) -> None:
    """Both files are written after round_result.json, so round.completed alone misses them."""
    runs = synth.build(tmp_path / "runs")
    app = create_app(_settings(runs))
    with TestClient(app) as c, c.websocket_connect(f"{V1}/ws/events") as ws:
        time.sleep(0.3)  # the tailer primes on existing files silently
        rid = "round-000"
        merged = runs / "synth" / rid / "global_out.safetensors"
        assert not merged.exists()
        assert c.get(f"{V1}/experiments/synth/rounds/{rid}").json()["aggregate"] is None
        merged.write_bytes(b"x")
        ev = json.loads(ws.receive_text())
        validate(ev)
        assert (ev["type"], ev["experiment"], ev["round"]) == ("round.aggregated", "synth", rid)
        assert c.get(f"{V1}/experiments/synth/rounds/{rid}").json()["aggregate"] is not None

        (runs / "_private").mkdir()
        (runs / "_private" / "results.json").write_text("[]")
        (runs / "synth" / "results.json").write_text("[]")
        ev = json.loads(ws.receive_text())
        validate(ev)
        assert ev["type"] == "results.updated" and ev["experiment"] is None
        assert ev["payload"] == {"results_file": "synth/results.json"}


def test_tailer_reports_what_was_measured_after_a_round(tmp_path: Path) -> None:
    """A run trained from the command line measures its new model after the merge, and writes who
    was merged at the same moment. On a GPU host its results.json is hours away."""
    runs = synth.build(tmp_path / "runs")
    state = runs / "synth" / "federated_state.json"

    def write(rounds: int) -> None:
        done = [
            {"round": i, "allowed": ["client-00"], "row": {"cta": 0.8 + i / 10, "asr": None}}
            for i in range(rounds)
        ]
        state.write_text(json.dumps({"rounds": done, "initial": {"cta": 0.7}}))

    write(1)
    app = create_app(_settings(runs))
    with TestClient(app) as c, c.websocket_connect(f"{V1}/ws/events") as ws:
        time.sleep(0.3)  # the tailer primes on existing files silently
        write(3)  # two rounds ended between two passes: both are told
        for i in (1, 2):
            ev = json.loads(ws.receive_text())
            validate(ev)
            rid = f"round-00{i}"
            assert (ev["type"], ev["experiment"], ev["round"]) == ("round.measured", "synth", rid)
            assert ev["payload"] == {"cta": pytest.approx(0.8 + i / 10), "asr": None}
        assert (
            c.get(f"{V1}/experiments/synth/rounds/{rid}/lineage").json()["steps"][2]["cta"] == 1.0
        )


def test_a_new_run_is_noticed_on_the_next_pass(tmp_path: Path) -> None:
    """The index is reused for INDEX_TTL_S by requests, but never delays an event."""
    runs = synth.build(tmp_path / "runs")
    index = RunIndex(runs, ttl_s=3600)
    tailer = Tailer(index)
    assert tailer.scan() == []
    synth.write_round(runs / "later", "round-000", seed=5, simulated=True)
    types = [(t, exp) for t, exp, _, _ in tailer.scan()]
    assert ("round.started", "later") in types and ("round.completed", "later") in types
    assert "later" in index.entries()  # requests between two passes see it as well
    assert tailer.scan() == []


# ---------------------------------------------------------------- lab jobs


def test_lab_request_validation() -> None:
    LabJobRequest.model_validate(JOB)
    bad = [
        {"n_clients": 4},
        {"n_clients": 21},
        {"attacker_ratio": 0.05},
        {"attacker_ratio": 0.7},
        {"attacker_ratio": 0.25},
        {"dirichlet_alpha": 0.3},
        {"attack": "label_flip"},
        {"rounds": 0},
        {"rounds": 6},
        {"mode": "fast"},
        {"extra": 1},
    ]
    for b in bad:
        with pytest.raises(ValidationError):
            LabJobRequest.model_validate({**JOB, **b})


def test_lab_disabled_is_403_with_instructions(tmp_path: Path) -> None:
    c = TestClient(create_app(_settings(tmp_path, LAB_ENABLED=False)))
    r = c.post(f"{V1}/lab/jobs", json=JOB)
    assert r.status_code == 403
    assert "DELORA_LAB_ENABLED=1" in r.json()["detail"]
    assert r.headers["content-type"] == "application/problem+json"


def test_synthetic_job_runs_streams_and_is_labelled(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    settings = _settings(runs, LAB_ENABLED=True)
    app = create_app(settings)
    with (
        running_worker(settings),
        TestClient(app) as c,
        c.websocket_connect(f"{V1}/ws/events?since_seq=0") as ws,
    ):
        start = time.perf_counter()
        r = c.post(f"{V1}/lab/jobs", json=JOB)
        assert r.status_code == 202
        jid = r.json()["id"]
        progress: list[float] = []
        while True:
            ev = json.loads(ws.receive_text())
            validate(ev)
            if ev["type"] == "lab.job.progress":
                progress.append(ev["payload"]["progress"])
            if ev["type"] == "lab.job.finished":
                break
        elapsed = time.perf_counter() - start
        job = c.get(f"{V1}/lab/jobs/{jid}").json()
    assert job["status"] == "succeeded" and job["progress"] == 1.0
    assert elapsed < 15, f"synthetic 20-client job took {elapsed:.1f} s"
    assert progress == sorted(progress) and progress[-1] == 1.0
    assert job["summary"] == {"ALLOW": 12, "QUARANTINE": 8}
    rdir = runs / "lab" / jid / "round-000"
    m = json.loads((rdir / "manifest.json").read_text())
    assert (m["lab"], m["mode"], m["simulated"]) == (True, "synthetic", True)
    assert job["experiment_id"] == f"lab--{jid}"
    assert any(line.endswith("done {'ALLOW': 12, 'QUARANTINE': 8}") for line in job["log_tail"])
    with TestClient(app) as c:
        listed = {e["id"]: e for e in c.get(f"{V1}/experiments").json()["items"]}
    assert listed[f"lab--{jid}"]["lab"] is True
    assert listed[f"lab--{jid}"]["lab_mode"] == "synthetic"


def test_finished_lab_run_is_listed_at_once_despite_index_cache(tmp_path: Path) -> None:
    """A client that refetches /experiments on lab.job.finished must see the new run, even when
    the run index was scanned (and cached) before the job wrote it."""
    runs = tmp_path / "runs"
    runs.mkdir()
    settings = _settings(runs, LAB_ENABLED=True).model_copy(update={"INDEX_TTL_S": 3600.0})
    app = create_app(settings)
    with (
        running_worker(settings),
        TestClient(app) as c,
        c.websocket_connect(f"{V1}/ws/events?since_seq=0") as ws,
    ):
        assert c.get(f"{V1}/experiments").json()["items"] == []  # index cached, empty
        jid = c.post(f"{V1}/lab/jobs", json=JOB).json()["id"]
        while json.loads(ws.receive_text())["type"] != "lab.job.finished":
            pass
        ids = [e["id"] for e in c.get(f"{V1}/experiments").json()["items"]]
    assert f"lab--{jid}" in ids


def test_concurrent_posts_one_202_one_409(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, LAB_ENABLED=True))

    async def both() -> list[int]:
        import httpx

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as ac:
            rs = await asyncio.gather(
                ac.post(f"{V1}/lab/jobs", json=JOB), ac.post(f"{V1}/lab/jobs", json=JOB)
            )
            codes = sorted(r.status_code for r in rs)
            busy = next(r for r in rs if r.status_code == 409).json()["detail"]
            ok = next(r for r in rs if r.status_code == 202).json()["id"]
            assert ok in busy
            await app.state.lab.cancel(ok)
            return codes

    assert asyncio.run(both()) == [202, 409]


def test_cancel_leaves_no_partial_round(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    settings = _settings(runs, LAB_ENABLED=True)
    app = create_app(settings)
    with running_worker(settings), TestClient(app) as c:
        jid = c.post(f"{V1}/lab/jobs", json={**JOB, "rounds": 5}).json()["id"]
        end = time.monotonic() + 30
        while time.monotonic() < end:  # cancel mid-run, once a round folder exists
            if any((runs / "lab" / jid).glob("round-*")):
                break
            time.sleep(0.01)
        r = c.delete(f"{V1}/lab/jobs/{jid}")
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        assert not (runs / "lab" / jid).exists()
        assert jid not in json.dumps(c.get(f"{V1}/experiments").json())
        # the slot is free again: the form is usable
        again = c.post(f"{V1}/lab/jobs", json=JOB)
        assert again.status_code == 202
        assert _wait_job(c, again.json()["id"])["status"] == "succeeded"


def test_lab_runs_never_in_results(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    shutil.copytree(REPO / "delora-api/tests/fixtures/runs", runs)
    settings = _settings(runs, LAB_ENABLED=True)
    app = create_app(settings)
    with running_worker(settings), TestClient(app) as c:
        jid = c.post(f"{V1}/lab/jobs", json=JOB).json()["id"]
        assert _wait_job(c, jid)["status"] == "succeeded"
        body = c.get(f"{V1}/results").text
        assert "lab" not in json.loads(body).__repr__().lower().replace("label", "")
        assert jid not in body


# ---------------------------------------------------------------- chain


def test_chain_status_modes(tmp_path: Path) -> None:
    def st(**kw: Any) -> dict[str, Any]:
        return TestClient(create_app(_settings(tmp_path, **kw))).get(f"{V1}/chain/status").json()

    off = st()
    assert off["mode"] == "not_deployed" and off["contracts"] == {} and off["simulated"] is False
    assert st(CHAIN_ID=421614)["mode"] == "not_deployed"  # no RPC and no addresses
    sep = st(
        CHAIN_RPC_URL="http://x", CHAIN_ID=421614, CHAIN_CONTRACTS={"Staking": "0x" + "1" * 40}
    )
    assert sep["mode"] == "sepolia" and sep["explorer_url"] == "https://sepolia.arbiscan.io"
    sim = st(CHAIN_SIMULATED=True, CHAIN_ID=31337)
    assert (
        sim["mode"] == "simulated"
        and sim["simulated"] is True
        and sim["network"] == "Anvil (local)"
    )
    sysinfo = TestClient(create_app(_settings(tmp_path))).get(f"{V1}/system").json()
    assert sysinfo["chain"]["status"] == "not_deployed"


def test_round_detail_reports_aggregate_evidence(tmp_path: Path) -> None:
    """Lab rounds carry their merge record; experiment rounds without one report null (M4)."""
    runs = tmp_path / "runs"
    shutil.copytree(REPO / "delora-api/tests/fixtures/runs", runs)
    settings = _settings(runs, LAB_ENABLED=True)
    app = create_app(settings)
    with running_worker(settings), TestClient(app) as c:
        jid = c.post(f"{V1}/lab/jobs", json=JOB).json()["id"]
        assert _wait_job(c, jid)["status"] == "succeeded"
        lab = c.get(f"{V1}/experiments/lab--{jid}/rounds/round-000").json()
        assert lab["aggregate"]["artifact"] == "lab_aggregate.json"
        assert lab["aggregate"]["included"] == 12 and lab["aggregate"]["excluded"] == 8
        e2 = c.get(f"{V1}/experiments/e2_detection--backdoor-r0_4-a0_5-s0/rounds/round-000").json()
        assert e2["aggregate"] is None


@dataclass
class Live:
    """The API under uvicorn on a free port, as in production."""

    server: uvicorn.Server
    thread: threading.Thread
    loop: asyncio.AbstractEventLoop
    events_url: str


@contextmanager
def _live_server(app: FastAPI) -> Iterator[Live]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=lambda: loop.run_until_complete(server.serve()), daemon=True)
    thread.start()
    try:
        _wait_for(lambda: server.started, 10)
        yield Live(server, thread, loop, f"ws://127.0.0.1:{port}{V1}/ws/events")
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert not thread.is_alive(), "the API did not stop"
    loop.close()


def _wait_for(condition: Callable[[], bool], seconds: float = 3.0) -> float:
    """Seconds until ``condition`` held."""
    start = time.monotonic()
    while not condition():
        assert time.monotonic() - start < seconds, "still waiting"
        time.sleep(0.01)
    return time.monotonic() - start


def test_real_server_accepts_websocket(tmp_path: Path) -> None:
    """The live server (uvicorn), not only TestClient, must speak WebSocket: a WS library has to
    be installed or uvicorn answers /ws/events with 404 (found in the I-18 browser check)."""
    app = create_app(_settings(tmp_path))
    with _live_server(app) as live:
        origin: Any = "http://127.0.0.1:5173"
        url = f"{live.events_url}?since_seq=999"
        with ws_client.connect(url, origin=origin, open_timeout=5) as ws:
            ev = json.loads(ws.recv(timeout=5))
        assert ev["type"] == "resync"


def test_a_closed_page_leaves_no_connection_behind(tmp_path: Path) -> None:
    """Nothing is published here: the API must notice by itself that the browser has gone, or a
    quiet system collects dead connections and shows a wrong number of them."""
    app = create_app(_settings(tmp_path))
    events: Broadcaster = app.state.events
    with _live_server(app) as live:
        pages = [ws_client.connect(live.events_url, open_timeout=5) for _ in range(3)]
        _wait_for(lambda: events.subscribers == 3)
        for page in pages:
            page.close()
        _wait_for(lambda: events.subscribers == 0)


def test_the_api_stops_at_once_while_pages_are_open(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with _live_server(app) as live, ws_client.connect(live.events_url, open_timeout=5) as page:
        _wait_for(lambda: app.state.events.subscribers == 1)
        live.server.should_exit = True
        with pytest.raises(ConnectionClosed) as closed:
            page.recv(timeout=5)
        assert closed.value.rcvd is not None and closed.value.rcvd.code == 1012  # restarting
        _wait_for(lambda: not live.thread.is_alive())


def test_a_client_that_reads_too_slowly_is_told_to_connect_again(tmp_path: Path) -> None:
    """A dropped client whose socket stayed open would show "Live" and never hear anything."""
    app = create_app(_settings(tmp_path))
    events: Broadcaster = app.state.events
    events.backlog = 3

    def publish(n: int) -> None:  # in one go: the client has no chance to read in between
        for _ in range(n):
            events.publish("round.started")

    with _live_server(app) as live:
        with ws_client.connect(live.events_url, open_timeout=5) as ws:
            _wait_for(lambda: events.subscribers == 1)
            live.loop.call_soon_threadsafe(publish, 1)
            assert json.loads(ws.recv(timeout=5))["seq"] == 1
            live.loop.call_soon_threadsafe(publish, 6)
            assert [json.loads(ws.recv(timeout=5))["seq"] for _ in range(3)] == [2, 3, 4]
            with pytest.raises(ConnectionClosed) as closed:
                ws.recv(timeout=5)
            assert closed.value.rcvd is not None and closed.value.rcvd.code == 1013
        with ws_client.connect(f"{live.events_url}?since_seq=4", open_timeout=5) as ws:
            assert [json.loads(ws.recv(timeout=5))["seq"] for _ in range(3)] == [5, 6, 7]
