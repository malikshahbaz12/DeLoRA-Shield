"""I-27: database, migrations, job queue and worker.

* migrations go up and down (SQLite here; PostgreSQL too when DELORA_TEST_POSTGRES_URL is set,
  as in CI);
* two workers (separate processes) never claim the same job;
* a worker killed mid-job leaves the job interrupted, and retry runs it to the end;
* SIGTERM stops the worker cleanly and leaves the job interrupted (resumable);
* concurrency is configurable; heartbeats and job events are written;
* lab jobs survive an API restart.
"""

from __future__ import annotations

import multiprocessing as mp
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from delora_api.app import create_app
from delora_api.db import Database, migrate, utcnow
from delora_api.db import queue as q
from delora_api.db.models import Base, Job, JobEvent, WorkerRecord
from delora_api.settings import Settings
from delora_worker.worker import JobContext, default_handlers

sys.path.insert(0, str(Path(__file__).parent))
from conftest import running_worker

REPO = Path(__file__).resolve().parents[2]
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
TEST_SECRET = "test-key-" + "x" * 40
TEST_PASSWORD = "tall-river-quiet-lamp-42"
TABLES = {
    "jobs",
    "job_events",
    "workers",
    "scenarios",
    "nodes",
    "sessions",
    "session_rounds",
    "comparisons",
    "auth_sessions",
    "live_runs",
    "live_nodes",
    "live_updates",
    "chain_deployments",
    "chain_bridges",
    "chain_attachments",
    "chain_wallets",
    "chain_rounds",
    "chain_steps",
    "chain_events",
    "chain_files",
    "bridge_events",
    "users",
    "user_actions",
}


def _settings(tmp: Path, **kw: Any) -> Settings:
    runs = tmp / "runs"
    runs.mkdir(exist_ok=True)
    return Settings(
        RUNS_DIR=runs,
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=REPO / "experiments/gates.yaml",
        LAB_SYNTHETIC_POLICY=REPO / "experiments/lab/synthetic_policy.yaml",
        LAB_REAL_CONFIG=REPO / "experiments/configs/demo_40.yaml",
        LAB_ENABLED=True,
        INDEX_TTL_S=0.0,
        EVENTS_POLL_S=0.05,
        JOB_EVENTS_POLL_S=0.05,
        **kw,
    )


def _wait(pred: Any, timeout: float = 60.0, step: float = 0.05) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return
        time.sleep(step)
    raise AssertionError("condition not reached in time")


def _status(c: TestClient, jid: str) -> dict[str, Any]:
    body: dict[str, Any] = c.get(f"{V1}/lab/jobs/{jid}").json()
    return body


def _urls(tmp: Path) -> list[str]:
    urls = [f"sqlite:///{tmp / 'm.db'}"]
    pg = os.environ.get("DELORA_TEST_POSTGRES_URL")
    if pg:
        urls.append(pg)
    return urls


# ---------------------------------------------------------------- migrations


def test_migrations_go_up_and_down(tmp_path: Path) -> None:
    for url in _urls(tmp_path):
        migrate.downgrade(url, "base") if migrate.current_revision(url) else None
        assert migrate.current_revision(url) is None
        migrate.upgrade(url)
        assert migrate.current_revision(url) == migrate.head_revision() == "0008"
        engine = Database(url).engine
        names = set(inspect(engine).get_table_names())
        assert names >= TABLES and "alembic_version" in names
        engine.dispose()
        migrate.downgrade(url, "base")
        engine = Database(url).engine
        assert set(inspect(engine).get_table_names()) & TABLES == set()
        engine.dispose()
        migrate.upgrade(url)  # and up again
        assert migrate.is_current(url)


def test_models_match_the_migrations(tmp_path: Path) -> None:
    """No model change without a migration: autogenerate finds nothing to do."""
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    url = f"sqlite:///{tmp_path / 'diff.db'}"
    migrate.upgrade(url)
    engine = Database(url).engine
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == []


def test_server_mode_refuses_an_old_schema(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    s = _settings(
        tmp_path, MODE="server", DATABASE_URL=url, SECRET_KEY=TEST_SECRET, COOKIE_SECURE=False
    )
    app = create_app(s)
    c = TestClient(app)
    r = c.get(f"{V1}/lab/jobs")
    assert r.status_code == 503 and "db upgrade" in r.json()["detail"]
    r = c.post(f"{V1}/auth/login", json={"username": "op", "password": "x"})
    assert r.status_code == 503  # sign-in needs the schema too
    migrate.upgrade(url)
    assert c.get(f"{V1}/lab/jobs").status_code == 401  # now only the sign-in is missing
    app.state.auth.create_user("op", TEST_PASSWORD, "operator")
    assert c.post(f"{V1}/auth/login", json={"username": "op", "password": TEST_PASSWORD}).is_success
    assert c.get(f"{V1}/lab/jobs").status_code == 200


# ---------------------------------------------------------------- claiming


def _insert_free_jobs(db: Database, n: int, kind: str = "test") -> list[str]:
    ids = [f"job-{i:03d}-{uuid.uuid4().hex[:4]}" for i in range(n)]
    with db.session() as s:
        for i, jid in enumerate(ids):
            s.add(
                Job(
                    id=jid,
                    kind=kind,
                    status="queued",
                    slot=None,
                    request={"i": i},
                    progress=0.0,
                    attempt=1,
                    cancel_requested=False,
                    created_utc=utcnow(),
                )
            )
    return ids


def _claim_all(url: str, worker: str, out: Any) -> None:
    db = Database(url)
    got: list[str] = []
    while True:
        job = q.claim_next(db, worker, ["test"])
        if job is None:
            break
        got.append(job.id)
    out.put((worker, got))
    db.dispose()


def test_two_workers_never_claim_the_same_job(tmp_path: Path) -> None:
    for url in _urls(tmp_path):
        migrate.upgrade(url)
        db = Database(url)
        with db.session() as s:
            s.query(Job).delete()
        ids = _insert_free_jobs(db, 60)
        ctx = mp.get_context("spawn")
        out = ctx.Queue()
        procs = [ctx.Process(target=_claim_all, args=(url, f"w{i}", out)) for i in range(4)]
        for p in procs:
            p.start()
        results = [out.get(timeout=120) for _ in procs]
        for p in procs:
            p.join(timeout=60)
        claimed = [jid for _, got in results for jid in got]
        assert sorted(claimed) == sorted(ids), "every job claimed exactly once"
        assert len(set(claimed)) == len(claimed)
        with db.session() as s:
            rows = s.execute(select(Job.id, Job.claimed_by)).all()
        owner = {jid: w for w, got in results for jid in got}
        assert all(owner[jid] == by for jid, by in rows)
        db.dispose()


def test_one_lab_slot_across_api_processes(tmp_path: Path) -> None:
    """The slot is a unique column: a second enqueue (as from another API) is refused."""
    db = Database(f"sqlite:///{tmp_path / 's.db'}")
    migrate.upgrade(db.url)
    q.enqueue(db, "a", "lab", JOB)
    with pytest.raises(q.SlotBusyError) as busy:
        q.enqueue(db, "b", "lab", JOB)
    assert busy.value.job_id == "a"


# ---------------------------------------------------------------- worker behaviour


def test_concurrency_heartbeats_and_events(tmp_path: Path) -> None:
    s = _settings(tmp_path, JOB_HEARTBEAT_S=0.1)
    started: list[str] = []
    gate = threading.Event()

    def slow(ctx: JobContext) -> None:
        started.append(ctx.job.id)
        with ctx.db.session() as sess:
            q.add_event(sess, ctx.job.id, "lab.job.progress", payload={"i": 1})
        gate.wait(10)
        q.finish(ctx.db, ctx.job.id, "succeeded", summary={"ALLOW": 1})

    db = Database(s.DATABASE_URL)
    migrate.upgrade(db.url)
    ids = _insert_free_jobs(db, 3)
    with running_worker(s, concurrency=2, handlers={"test": slow}) as w:
        _wait(lambda: len(started) == 2)
        time.sleep(0.4)
        assert len(started) == 2, "concurrency 2: the third job waits"
        with db.session() as sess:
            beats = {
                j.id: j.heartbeat_utc
                for j in sess.execute(select(Job).where(Job.status == "running")).scalars()
            }
            rec = sess.get(WorkerRecord, w.worker_id)  # type: ignore[attr-defined]
            assert rec is not None and rec.concurrency == 2
        assert len(beats) == 2 and all(b is not None for b in beats.values())
        time.sleep(0.3)
        with db.session() as sess:
            later = {j.id: j.heartbeat_utc for j in sess.execute(select(Job)).scalars()}
        assert all(later[j] > beats[j] for j in beats), "heartbeats move on"  # type: ignore[operator]
        gate.set()
        _wait(lambda: q.job_status(db, ids[2]) == "succeeded")
    with db.session() as sess:
        types = [e.type for e in sess.execute(select(JobEvent).order_by(JobEvent.id)).scalars()]
        rec = sess.get(WorkerRecord, w.worker_id)  # type: ignore[attr-defined]
    assert types.count("lab.job.progress") == 3 and types.count("test.job.finished") == 3
    assert rec is not None and rec.stopped_utc is not None


def test_a_crashing_handler_fails_the_job_not_the_worker(tmp_path: Path) -> None:
    s = _settings(tmp_path)

    def boom(_ctx: JobContext) -> None:
        raise RuntimeError("boom")

    db = Database(s.DATABASE_URL)
    migrate.upgrade(db.url)
    a, b = _insert_free_jobs(db, 2)
    with running_worker(s, handlers={"test": boom}):
        _wait(lambda: q.job_status(db, b) == "failed")
    with db.session() as sess:
        assert "boom" in (sess.get(Job, a).error or "")  # type: ignore[union-attr]


def _start_worker_process(s: Settings, *extra_env: tuple[str, str]) -> subprocess.Popen[bytes]:
    env = {
        **os.environ,
        "DATABASE_URL": s.DATABASE_URL,
        "DELORA_API_RUNS_DIR": str(s.RUNS_DIR),
        "DELORA_API_POLICIES_DIR": str(s.POLICIES_DIR),
        "DELORA_API_LAB_SYNTHETIC_POLICY": str(s.LAB_SYNTHETIC_POLICY),
        "DELORA_API_JOB_HEARTBEAT_S": str(s.JOB_HEARTBEAT_S),
        "DELORA_API_JOB_STALE_S": str(s.JOB_STALE_S),
        **dict(extra_env),
    }
    # Own session: killing the group also kills the lab child process, as a crash would.
    return subprocess.Popen(
        [sys.executable, "-m", "delora_worker"], env=env, start_new_session=True
    )


@pytest.fixture
def lab(tmp_path: Path) -> Iterator[tuple[Settings, TestClient]]:
    s = _settings(tmp_path, JOB_HEARTBEAT_S=0.2, JOB_STALE_S=1.5)
    with TestClient(create_app(s)) as c:
        yield s, c


def _running_with_a_round(s: Settings, c: TestClient, jid: str) -> None:
    _wait(
        lambda: (
            _status(c, jid)["status"] == "running"
            and any((Path(s.RUNS_DIR) / "lab" / jid).glob("round-*"))
        ),
        timeout=60,
        step=0.01,
    )


def test_killed_worker_leaves_job_interrupted_and_retry_finishes_it(
    lab: tuple[Settings, TestClient],
) -> None:
    s, c = lab
    proc = _start_worker_process(s)
    try:
        jid = c.post(f"{V1}/lab/jobs", json={**JOB, "rounds": 5}).json()["id"]
        _running_with_a_round(s, c, jid)
        os.killpg(proc.pid, signal.SIGKILL)  # no chance to clean up
        proc.wait(timeout=10)
        _wait(lambda: _status(c, jid)["status"] == "interrupted", timeout=15)
        job = _status(c, jid)
        assert "heartbeat" in job["error"] and job["experiment_id"] is None
        assert c.get(f"{V1}/lab/jobs").json()["running"] is None  # the slot is free
        r = c.post(f"{V1}/lab/jobs/{jid}/retry")
        assert r.status_code == 202 and r.json()["status"] == "queued"
        assert r.json()["attempt"] == 2
        assert c.post(f"{V1}/lab/jobs/{jid}/retry").status_code == 409  # not interrupted now
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
    proc = _start_worker_process(s)
    try:
        _wait(lambda: _status(c, jid)["status"] == "succeeded", timeout=90)
        job = _status(c, jid)
        assert job["summary"] and job["experiment_id"] == f"lab--{jid}"
        rounds = sorted(p.name for p in (Path(s.RUNS_DIR) / "lab" / jid).glob("round-*"))
        assert rounds == [f"round-{i:03d}" for i in range(5)]
    finally:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=30)


def test_sigterm_stops_cleanly_and_leaves_the_job_resumable(
    lab: tuple[Settings, TestClient],
) -> None:
    s, c = lab
    # A synthetic round takes ~60 ms, so a fast machine can finish all five rounds between the
    # poll that sees round 0 and the signal. Such an attempt proves nothing either way: start a
    # new job and signal again. A job that was still running when signalled must be interrupted.
    for _attempt in range(5):
        proc = _start_worker_process(s)
        jid = c.post(f"{V1}/lab/jobs", json={**JOB, "n_clients": 20, "rounds": 5}).json()["id"]
        _running_with_a_round(s, c, jid)
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=30) == 0
        job = _status(c, jid)
        if job["status"] != "succeeded":
            break
    assert job["status"] == "interrupted" and "retry" in job["error"]
    assert not (Path(s.RUNS_DIR) / "lab" / jid).exists(), "no partial round left"
    assert c.post(f"{V1}/lab/jobs/{jid}/retry").status_code == 202


def test_request_stop_takes_no_lock(tmp_path: Path) -> None:
    """Signal handlers call request_stop(); it must not need the Event's lock, which the main
    thread holds inside stop_event.wait() (calling stop_event.set() there deadlocked the worker)."""
    from delora_worker.worker import Worker

    w = Worker(_settings(tmp_path))
    done = threading.Event()

    def while_lock_held() -> None:
        with w.stop_event._cond:  # type: ignore[attr-defined]  # what wait() holds
            w.request_stop()
        done.set()

    t = threading.Thread(target=while_lock_held, daemon=True)
    t.start()
    assert done.wait(5), "request_stop blocked on the Event's lock"
    thread = w.start_in_thread()
    thread.join(timeout=10)
    assert not thread.is_alive(), "run() did not honour request_stop"


def test_idle_worker_exits_on_repeated_sigterm(tmp_path: Path) -> None:
    """A process-group kill plus a launcher (uv run) forwarding it delivers SIGTERM more than once."""
    s = _settings(tmp_path)
    db = Database(s.DATABASE_URL)
    migrate.upgrade(db.url)
    proc = _start_worker_process(s)
    try:
        _wait(lambda: bool(q.live_workers(db, 30.0)), timeout=30)
        for _ in range(5):
            proc.send_signal(signal.SIGTERM)
            time.sleep(0.05)
        assert proc.wait(timeout=15) == 0
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        db.dispose()


def test_lab_jobs_survive_an_api_restart(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    with TestClient(create_app(s)) as c:
        jid = c.post(f"{V1}/lab/jobs", json=JOB).json()["id"]
    # The API is gone; the worker runs the job; a new API process sees it finished.
    with running_worker(s), TestClient(create_app(s)) as c2:
        _wait(lambda: _status(c2, jid)["status"] == "succeeded", timeout=60)
        listed = [e["id"] for e in c2.get(f"{V1}/experiments").json()["items"]]
        assert f"lab--{jid}" in listed
        assert c2.get(f"{V1}/lab/jobs").json()["items"][0]["id"] == jid


def test_cancel_a_queued_job_without_a_worker(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    with TestClient(create_app(s)) as c:
        jid = c.post(f"{V1}/lab/jobs", json=JOB).json()["id"]
        assert _status(c, jid)["status"] == "queued"
        r = c.delete(f"{V1}/lab/jobs/{jid}")
        assert r.json()["status"] == "cancelled"
        assert c.post(f"{V1}/lab/jobs", json=JOB).status_code == 202


def test_worker_online_is_reported(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    with TestClient(create_app(s)) as c:
        assert c.get(f"{V1}/capabilities").json()["lab"]["worker_online"] is False
        with running_worker(s):
            _wait(lambda: c.get(f"{V1}/capabilities").json()["lab"]["worker_online"])


def test_worker_main_parses_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    import delora_worker.__main__ as main

    seen: dict[str, Any] = {}

    class Fake:
        def __init__(self, _settings: Settings, concurrency: int | None = None) -> None:
            seen["concurrency"] = concurrency

        def request_stop(self) -> None: ...

        def run(self) -> None:
            seen["ran"] = True

    monkeypatch.setattr(main, "Worker", Fake)
    main.main(["--concurrency", "3"])
    assert seen == {"concurrency": 3, "ran": True}


def test_worker_check_says_whether_this_computers_worker_is_alive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The health check of the worker's container (ADR-024)."""
    import delora_worker.__main__ as main

    s = _settings(tmp_path)
    monkeypatch.setattr(main, "Settings", lambda: s)
    with pytest.raises(SystemExit) as no_schema:
        main.main(["--check"])
    assert no_schema.value.code == 1  # the database has no tables yet

    migrate.upgrade(s.DATABASE_URL)
    with Database(s.DATABASE_URL).session() as db:
        db.add(WorkerRecord(id="w1", hostname="another-host", pid=1, concurrency=1))
        db.add(WorkerRecord(id="w2", hostname="this-host", pid=2, concurrency=1))
    monkeypatch.setattr(main.socket, "gethostname", lambda: "this-host")
    with pytest.raises(SystemExit) as fresh:
        main.main(["--check"])
    assert fresh.value.code == 0

    with Database(s.DATABASE_URL).session() as db:
        db.get_one(WorkerRecord, "w2").stopped_utc = utcnow()
    with pytest.raises(SystemExit) as stopped:
        main.main(["--check"])
    assert stopped.value.code == 1


# ---------------------------------------------------------------- graceful shutdown (I-34)


def test_shutdown_grace_then_interrupt(tmp_path: Path) -> None:
    """A job still running after SHUTDOWN_GRACE_S is marked interrupted by the stopping worker
    (resumable at once, not only after JOB_STALE_S); a job that ends within the grace is not."""
    s = _settings(tmp_path, SHUTDOWN_GRACE_S=0.5, JOB_STALE_S=600.0)
    release = threading.Event()

    def stubborn(ctx: JobContext) -> None:  # ignores stop until released
        release.wait(20)

    db = Database(s.DATABASE_URL)
    migrate.upgrade(db.url)
    (jid,) = _insert_free_jobs(db, 1)
    from delora_worker.worker import Worker

    w = Worker(s, poll_s=0.05, handlers={"test": stubborn})
    t = w.start_in_thread()
    _wait(lambda: q.job_status(db, jid) == "running")
    started = time.monotonic()
    w.stop()
    t.join(timeout=10)
    assert not t.is_alive() and time.monotonic() - started < 5
    with db.session() as sess:
        job = sess.get(Job, jid)
        assert job is not None and job.status == "interrupted"
        assert "stopped during a round" in (job.error or "")
    release.set()
    assert _retry_ok(db, jid)


def _retry_ok(db: Database, jid: str) -> bool:
    q.retry(db, jid)
    return q.job_status(db, jid) == "queued"


def test_stopping_worker_pauses_a_studio_session_after_its_round(tmp_path: Path) -> None:
    """SIGTERM path for the Studio: the session finishes the round it is in, pauses, and
    resumes from the next round under a new worker; no round is lost or run twice."""
    from delora_worker.worker import Worker

    s = _settings(tmp_path)
    S = f"{V1}/studio"
    with TestClient(create_app(s)) as c:
        sc = c.post(
            f"{S}/presets/sybil-40/instantiate", json={"mode": "synthetic", "seed": 3, "name": "t"}
        ).json()
        c.patch(f"{S}/scenarios/{sc['id']}", json={"rounds": 20})
        sid = c.post(f"{S}/sessions", json={"scenario_id": sc["id"]}).json()["id"]
        w = Worker(s, poll_s=0.05)
        t = w.start_in_thread()
        assert c.post(f"{S}/sessions/{sid}/resume").status_code == 202
        _wait(lambda: c.get(f"{S}/sessions/{sid}").json()["current_round"] >= 1, timeout=60)
        w.request_stop()  # what the SIGTERM handler calls
        t.join(timeout=60)
        assert not t.is_alive()
        ses = c.get(f"{S}/sessions/{sid}").json()
        assert ses["status"] == "paused", ses
        done = ses["current_round"]
        assert 1 <= done < 20, "stopped between rounds, not at the end"
        rounds = c.get(f"{S}/sessions/{sid}/rounds").json()["items"]
        assert [r["round_index"] for r in rounds] == list(range(done))
        with running_worker(s):
            assert c.post(f"{S}/sessions/{sid}/resume").status_code == 202
            _wait(lambda: c.get(f"{S}/sessions/{sid}").json()["status"] == "finished", 120)
        rounds = c.get(f"{S}/sessions/{sid}/rounds").json()["items"]
        assert [r["round_index"] for r in rounds] == list(range(20))


def test_every_kind_of_job_has_a_handler() -> None:
    assert sorted(default_handlers()) == sorted(q.KINDS)


@pytest.mark.parametrize(
    ("program", "says"),
    [
        ("kill -9 $$", ("memory", "fewer clients")),  # what the computer does when memory runs out
        ("exit 3", ("worker exited with 3",)),
    ],
)
def test_a_run_whose_program_ends_early_says_what_helps(
    lab: tuple[Settings, TestClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    program: str,
    says: tuple[str, ...],
) -> None:
    s, c = lab
    fake = tmp_path / "program"
    fake.write_text(f"#!/bin/sh\n{program}\n")
    fake.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(fake))
    with running_worker(s):
        jid = c.post(f"{V1}/lab/jobs", json=JOB).json()["id"]
        _wait(lambda: _status(c, jid)["status"] == "failed")
    error = _status(c, jid)["error"]
    assert all(words in error for words in says), error
    assert "-9" not in error
