"""I-34: metrics, liveness and readiness, logs without secrets, the System page, backups.

* ``/readyz`` fails when the worker heartbeat is stale (and when the database or RUNS_DIR is not
  usable); ``/healthz`` answers without the database.
* ``/metrics`` counts requests by route template and reads queue, job and worker metrics from
  the database; in server mode it needs the bearer token.
* No password, cookie, CSRF token, secret key or metrics token reaches a log line, and request
  lines carry the request id and user id.
* ``delora-admin backup`` + ``restore`` round-trip every table; a dry run changes nothing; a
  tampered archive and a schema mismatch are refused.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import logging
import os
import sys
import tarfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from delora_api import admin_cli
from delora_api.app import create_app
from delora_api.db import Database, Job, migrate, utcnow
from delora_api.db import queue as q
from delora_api.db.models import WorkerRecord
from delora_api.ops import backup as bk
from delora_api.settings import Settings
from delora_common.logging_utils import REDACTED, JsonFormatter, get_logger

sys.path.insert(0, str(Path(__file__).parent))
from conftest import _postgres_database
from test_auth_i33 import PASSWORD, SECRET, server_settings, sign_in
from test_studio_i29 import S, _settings, new_scenario

V1 = "/api/v1"
METRICS_TOKEN = "m" * 40


def _worker(db: Database, *, age_s: float, wid: str = "w-1") -> None:
    beat = utcnow() - dt.timedelta(seconds=age_s)
    with db.session() as s:
        s.add(
            WorkerRecord(
                id=wid, hostname="h", pid=1, concurrency=1, started_utc=beat, heartbeat_utc=beat
            )
        )


# ---------------------------------------------------------------- health


def test_healthz_and_readyz(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(_settings(runs, JOB_STALE_S=30.0))
    with TestClient(app) as c:
        assert c.get(f"{V1}/healthz").json() == {"status": "ok"}
        r = c.get(f"{V1}/readyz")  # no worker yet (local mode: this migrates the database)
        assert r.status_code == 503
        body = r.json()
        assert body["status"] == "not_ready"
        assert body["checks"]["database"]["status"] == "ok"
        assert body["checks"]["runs_dir"]["status"] == "ok"
        assert body["checks"]["worker"]["status"] == "fail"

        _worker(app.state.db, age_s=1)
        r = c.get(f"{V1}/readyz")
        assert r.status_code == 200 and r.json()["status"] == "ready", r.text

        with app.state.db.session() as s:  # the heartbeat goes stale
            s.execute(
                update(WorkerRecord).values(heartbeat_utc=utcnow() - dt.timedelta(seconds=120))
            )
        r = c.get(f"{V1}/readyz")
        assert r.status_code == 503
        assert r.json()["checks"]["worker"] == {
            "status": "fail",
            "detail": "no worker heartbeat in the last 30 s",
        }


def test_readyz_without_lab_needs_no_worker_but_a_writable_runs_dir(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path / "missing", LAB_ENABLED=False))
    with TestClient(app) as c:
        r = c.get(f"{V1}/readyz")
        checks = r.json()["checks"]
        assert checks["worker"]["status"] == "not_required"
        assert checks["runs_dir"] == {"status": "fail", "detail": "RUNS_DIR does not exist"}
        assert r.status_code == 503
        assert str(tmp_path) not in r.text, "no paths in a public answer"
        (tmp_path / "missing").mkdir()
        assert c.get(f"{V1}/readyz").status_code == 200


def test_readyz_fails_on_an_outdated_schema_and_healthz_still_answers(tmp_path: Path) -> None:
    s = server_settings(tmp_path, LAB_ENABLED=False)
    (tmp_path / "runs").mkdir()
    migrate.upgrade(s.DATABASE_URL, "0002")
    app = create_app(s)
    with TestClient(app) as c:
        assert c.get(f"{V1}/healthz").status_code == 200
        r = c.get(f"{V1}/readyz")
        assert r.status_code == 503
        assert r.json()["checks"]["database"]["detail"].startswith("schema at 0002")
        migrate.upgrade(s.DATABASE_URL)  # the operator upgrades: ready without a restart
        assert c.get(f"{V1}/readyz").status_code == 200
    # leaving the block shut the app down cleanly: the event relay waited for the schema


# ---------------------------------------------------------------- metrics


def _metric(text: str, name: str, **labels: str) -> float | None:
    for line in text.splitlines():
        if line.startswith("#") or not line.startswith(name):
            continue
        head, _, value = line.rpartition(" ")
        if head.split("{")[0] != name:
            continue
        if all(f'{k}="{v}"' in head for k, v in labels.items()):
            return float(value)
    return None


def test_metrics_local(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(_settings(runs))
    db = app.state.db
    with TestClient(app) as c:
        app.state.lab.ensure_ready()
        c.get(f"{V1}/experiments/zz-none/rounds")  # 404, by route template
        c.get(f"{V1}/health")
        q.enqueue(db, "job-queued", "lab", {})
        _worker(db, age_s=3, wid="w-metrics")
        with db.session() as s:  # one finished job of 90 s
            start = utcnow() - dt.timedelta(seconds=100)
            s.add(
                Job(
                    id="job-done",
                    kind="studio",
                    status="succeeded",
                    slot=None,
                    request={},
                    progress=1.0,
                    attempt=1,
                    cancel_requested=False,
                    created_utc=start,
                    started_utc=start,
                    finished_utc=start + dt.timedelta(seconds=90),
                )
            )
        ev = app.state.events
        ev.publish("stage1.completed", experiment="e", round_id="r", payload={"stage1_ms": 40})
        ev.publish(
            "round.completed",
            experiment="e",
            round_id="r",
            payload={"verdict_counts": {"ALLOW": 7, "QUARANTINE": 3}},
        )
        r = c.get("/metrics")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
        t = r.text
    route = "/api/v1/experiments/{experiment_id}/rounds"
    assert _metric(t, "delora_http_requests_total", route=route, status="404") == 1
    assert _metric(t, "delora_http_request_duration_seconds_count", route=route) == 1
    assert _metric(t, "delora_job_queue_depth", kind="lab") == 1
    assert _metric(t, "delora_jobs_running", kind="lab") == 0
    assert _metric(t, "delora_job_duration_seconds_count", kind="studio", status="succeeded") == 1
    assert _metric(t, "delora_job_duration_seconds_sum", kind="studio", status="succeeded") == 90
    done = {"kind": "studio", "status": "succeeded"}
    assert _metric(t, "delora_job_duration_seconds_bucket", **done, le="60.0") == 0
    assert _metric(t, "delora_job_duration_seconds_bucket", **done, le="120.0") == 1
    age = _metric(t, "delora_worker_heartbeat_age_seconds", worker="w-metrics")
    assert age is not None and 2.0 <= age < 30.0
    assert _metric(t, "delora_workers_online") == 1
    assert _metric(t, "delora_stage1_seconds_count") == 1
    assert _metric(t, "delora_stage1_seconds_sum") == pytest.approx(0.04)
    assert _metric(t, "delora_verdicts_total", verdict="QUARANTINE") == 3
    assert _metric(t, "delora_websocket_connections") == 0
    assert _metric(t, "delora_database_up") == 1
    size = _metric(t, "delora_runs_disk_size_bytes")
    free = _metric(t, "delora_runs_disk_free_bytes")
    assert size is not None and free is not None and 0 <= free <= size


def test_a_job_that_never_failed_is_counted_as_zero(tmp_path: Path) -> None:
    """Prometheus counts what a series gains, and one that begins with the first failure has not
    gained it: the alert about three failed jobs came with the fourth."""
    runs = tmp_path / "runs"
    runs.mkdir()
    with TestClient(create_app(_settings(runs))) as c:
        c.get(f"{V1}/lab/jobs")
        t = c.get("/metrics").text
    for kind in q.KINDS:
        assert _metric(t, "delora_job_duration_seconds_count", kind=kind, status="failed") == 0


def test_metrics_server_mode_needs_the_token(tmp_path: Path) -> None:
    s = server_settings(tmp_path)
    migrate.upgrade(s.DATABASE_URL)
    with TestClient(create_app(s)) as c:
        r = c.get("/metrics")
        assert r.status_code == 404  # no token configured: off
    s = server_settings(tmp_path, METRICS_TOKEN=METRICS_TOKEN)
    with TestClient(create_app(s)) as c:
        assert c.get("/metrics").status_code == 401
        assert c.get("/metrics", headers={"Authorization": "Bearer nope"}).status_code == 401
        r = c.get("/metrics", headers={"Authorization": f"Bearer {METRICS_TOKEN}"})
        assert r.status_code == 200 and "delora_http_requests_total" in r.text


def test_short_metrics_token_is_refused(tmp_path: Path) -> None:
    s = server_settings(tmp_path, METRICS_TOKEN="short")
    assert any("METRICS_TOKEN" in p for p in s.server_secret_problems())


# ---------------------------------------------------------------- logs


@pytest.fixture
def log_lines() -> Iterator[io.StringIO]:
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("delora")
    get_logger("test")
    old = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield buf
    finally:
        root.removeHandler(handler)
        root.setLevel(old)


def test_no_secret_reaches_the_logs(tmp_path: Path, log_lines: io.StringIO) -> None:
    s = server_settings(tmp_path, METRICS_TOKEN=METRICS_TOKEN, LOG_LEVEL="DEBUG")
    migrate.upgrade(s.DATABASE_URL)
    app = create_app(s)
    new_password = "second-blue-harbour-lamp-77"
    with sign_in(app, "alice", "admin") as c:
        cookie = next(iter(c.cookies.values()))
        csrf = c.headers["X-CSRF-Token"]
        c.post(f"{V1}/auth/login", json={"username": "alice", "password": "wrong-" + PASSWORD})
        r = c.post(
            f"{V1}/admin/users",
            json={"username": "bob", "password": PASSWORD + "x", "role": "viewer"},
        )
        assert r.status_code == 201, r.text
        r = c.post(
            f"{V1}/auth/password",
            json={"current_password": PASSWORD, "new_password": new_password},
        )
        assert r.status_code == 204, r.text
        c.get("/metrics", headers={"Authorization": f"Bearer {METRICS_TOKEN}"})
        uid = c.get(f"{V1}/auth/me").json()["user"]["id"]
    get_logger("test").info("probe", extra={"password": "p-1", "csrf_token": "t-1", "n": 2})
    text = log_lines.getvalue()
    for secret in (PASSWORD, new_password, SECRET, cookie, csrf, METRICS_TOKEN, "p-1", "t-1"):
        assert secret not in text, f"a secret reached the logs: {secret[:6]}..."
    lines = [json.loads(x) for x in text.splitlines()]
    probe = next(x for x in lines if x["msg"] == "probe")
    assert probe["password"] == REDACTED and probe["csrf_token"] == REDACTED and probe["n"] == 2
    created = [x for x in lines if x["msg"] == "request" and x["path"] == f"{V1}/admin/users"]
    assert created and created[0]["user_id"] == uid and len(created[0]["request_id"]) >= 16


def test_log_level_from_settings(tmp_path: Path) -> None:
    create_app(_settings(tmp_path / "runs", LOG_LEVEL="WARNING"))
    assert logging.getLogger("delora").level == logging.WARNING
    create_app(_settings(tmp_path / "runs"))
    assert logging.getLogger("delora").level == logging.INFO


# ---------------------------------------------------------------- the System page


def test_system_status(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    (runs / "x").mkdir(parents=True)
    (runs / "x" / "f.bin").write_bytes(b"0" * 1000)
    app = create_app(_settings(runs))
    with TestClient(app) as c:
        app.state.lab.ensure_ready()
        q.enqueue(app.state.db, "job-q", "lab", {})
        _worker(app.state.db, age_s=1)
        get_logger("api.test").error("something broke", extra={"job_id": "job-q"})
        r = c.get(f"{V1}/admin/system")
        assert r.status_code == 200, r.text
        st = r.json()
    assert st["deployment_mode"] == "local" and st["uptime_s"] >= 0
    assert st["versions"]["schema_revision"] == st["versions"]["schema_head"]
    assert st["readiness"]["status"] == "ready"
    assert st["queue"] == [{"kind": "lab", "queued": 1, "running": 0}]
    assert [w["online"] for w in st["workers"]] == [True]
    assert st["disk"]["runs_bytes"] == 1000 and st["disk"]["runs_files"] == 1
    err = st["recent_errors"][0]
    assert (err["message"], err["job_id"]) == ("something broke", "job-q")


# ---------------------------------------------------------------- backups


def _dump(url: str) -> dict[str, list[dict[str, Any]]]:
    """Every row of every backed-up table, comparable across databases."""
    db = Database(url)
    try:
        with db.engine.connect() as conn:
            md = bk._reflect(conn)
            return {
                t.name: [
                    {k: bk._jsonable(v) for k, v in row.items()}
                    for row in conn.execute(select(t).order_by(*t.primary_key.columns)).mappings()
                ]
                for t in bk._tables(md)
            }
    finally:
        db.dispose()


def _populate(tmp_path: Path) -> tuple[Settings, Any]:
    runs = tmp_path / "runs"
    (runs / "e1" / "round-000").mkdir(parents=True)
    (runs / "e1" / "round-000" / "manifest.json").write_text('{"a": 1}')
    s = _settings(runs)
    app = create_app(s)
    with TestClient(app) as c:
        sc = new_scenario(c, rounds=3)
        c.post(f"{S}/scenarios/{sc['id']}/nodes/bulk", json={"count": 4, "id_prefix": "n"})
        c.post(f"{S}/sessions", json={"scenario_id": sc["id"]})
        app.state.auth.create_user("carol", PASSWORD, "operator")
    q.enqueue(app.state.db, "job-1", "lab", {"seed": 1, "nested": {"k": [1, 2]}})
    return s, app


def test_backup_restore_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s, _app = _populate(tmp_path)
    before = _dump(s.DATABASE_URL)
    assert before["users"] and before["nodes"] and before["jobs"] and before["sessions"]

    res = bk.backup(s, tmp_path / "backups")
    assert res.path.name.startswith("delora-backup-") and res.path.name.endswith(".tar.gz")
    assert (res.path.stat().st_mode & 0o777) == 0o600
    assert res.manifests == 1 and res.revision == migrate.head_revision()

    # restore into a different, empty database
    if os.environ.get("DELORA_TEST_BACKEND") == "postgres":
        gen = _postgres_database()
        other = next(gen)
    else:
        gen = None
        other = f"sqlite:///{tmp_path / 'restored.db'}"
    try:
        target = s.model_copy(update={"DATABASE_URL": other})
        archive = bk.read_archive(res.path)
        dry = bk.restore(target, archive, dry_run=True)
        assert dry.migrate_first and not dry.applied
        assert migrate.current_revision(other) is None, "a dry run changes nothing"
        done = bk.restore(target, archive, dry_run=False)
        assert done.applied and done.runs.matching == 1
        assert _dump(other) == before
        # the restored database works: new rows get fresh ids
        q.enqueue(Database(other), "job-2", "studio", {})
    finally:
        if gen is not None:
            gen.close()

    # restore over the changed original brings it back, and signs everyone out
    db = Database(s.DATABASE_URL)
    with db.session() as sess:
        sess.execute(update(Job).values(status="failed"))
    archive = bk.read_archive(res.path)
    plan = bk.restore(s, archive, dry_run=True)
    assert plan.tables["jobs"] == (1, 1) and not plan.migrate_first
    bk.restore(s, archive, dry_run=False)
    assert _dump(s.DATABASE_URL) == before


def test_a_backup_of_another_version_can_be_restored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What counts is the revision of the database, not the version that is written beside it."""
    s, _app = _populate(tmp_path)
    before = _dump(s.DATABASE_URL)
    monkeypatch.setattr(bk, "__version__", "0.5.0.dev0")
    res = bk.backup(s, tmp_path / "backups")
    monkeypatch.undo()
    archive = bk.read_archive(res.path)
    assert archive.meta["api_version"] == "0.5.0.dev0"
    assert bk.restore(s, archive, dry_run=False).applied
    assert _dump(s.DATABASE_URL) == before


def test_restore_checks_runs_workers_archive_and_revision(tmp_path: Path) -> None:
    s, app = _populate(tmp_path)
    res = bk.backup(s, tmp_path / "backups")
    archive = bk.read_archive(res.path)

    manifest = Path(s.RUNS_DIR) / "e1" / "round-000" / "manifest.json"
    manifest.write_text('{"a": 2}')
    (Path(s.RUNS_DIR) / "e2").mkdir()
    (Path(s.RUNS_DIR) / "e2" / "manifest.json").write_text("{}")
    rc = bk.restore(s, archive, dry_run=True).runs
    assert rc.changed == ["e1/round-000/manifest.json"] and rc.not_in_backup == ["e2/manifest.json"]

    _worker(app.state.db, age_s=1)
    with pytest.raises(bk.BackupError, match="worker"):
        bk.restore(s, archive, dry_run=False)
    assert bk.restore(s, archive, dry_run=False, force=True).applied

    # a tampered archive is refused
    bad = tmp_path / "bad.tar.gz"
    with tarfile.open(res.path) as src, tarfile.open(bad, "w:gz") as dst:
        for m in src.getmembers():
            data = src.extractfile(m).read()  # type: ignore[union-attr]
            if m.name == "database/users.jsonl":
                data = data.replace(b"carol", b"mallo")
            m.size = len(data)
            dst.addfile(m, io.BytesIO(data))
    with pytest.raises(bk.BackupError, match="checksum"):
        bk.read_archive(bad)
    (tmp_path / "junk.tar.gz").write_bytes(b"not a tar")
    with pytest.raises(bk.BackupError, match="not a readable"):
        bk.read_archive(tmp_path / "junk.tar.gz")

    # a database at another revision is refused
    other = s.model_copy(update={"DATABASE_URL": f"sqlite:///{tmp_path / 'old.db'}"})
    if os.environ.get("DELORA_TEST_BACKEND") != "postgres":
        migrate.upgrade(other.DATABASE_URL, "0002")
        with pytest.raises(bk.BackupError, match="revision"):
            bk.restore(other, archive, dry_run=True)


def test_admin_cli_backup_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    s, _app = _populate(tmp_path)
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(s.RUNS_DIR))
    out = tmp_path / "bk"
    assert admin_cli.main(["backup", "--out", str(out)]) == 0
    archive = next(out.glob("delora-backup-*.tar.gz"))
    assert "RUNS_DIR is not in the archive" in capsys.readouterr().out
    assert admin_cli.main(["restore", str(archive), "--dry-run"]) == 0
    text = capsys.readouterr().out
    assert "dry run: nothing changed" in text and "1 manifests match" in text
    with pytest.raises(SystemExit):  # neither --dry-run nor --yes
        admin_cli.main(["restore", str(archive)])
    assert admin_cli.main(["restore", str(archive), "--yes"]) == 0
    assert "restored" in capsys.readouterr().out
    assert admin_cli.main(["restore", str(tmp_path / "none.tar.gz"), "--dry-run"]) == 1


def test_a_new_database_may_be_opened_by_several_at_once(tmp_path: Path) -> None:
    """The API and the worker of a new installation open the same new file in the same moment.
    Without the wait in db/engine.py about one opener in thirty is told "database is locked"."""
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import text

    from delora_api.db.engine import make_engine

    for n in range(25):
        gate = threading.Barrier(6)

        def first_words(url: str, gate: threading.Barrier = gate) -> str:
            engine = make_engine(url)
            gate.wait()
            try:
                with engine.connect() as c:
                    return str(c.execute(text("PRAGMA journal_mode")).scalar_one())
            finally:
                engine.dispose()

        with ThreadPoolExecutor(6) as pool:
            assert set(pool.map(first_words, [f"sqlite:///{tmp_path / str(n)}.db"] * 6)) == {"wal"}
