"""``delora-admin backup`` and ``restore`` (I-34).

A backup is one ``delora-backup-<UTC time>.tar.gz`` (mode 0600) holding:

* ``backup.json``: format, creation time, API version, database dialect, migration revision,
  each table's row count and the sha256 of its file;
* ``database/<table>.jsonl``: every row of every table, one JSON object per line. The dump is
  logical, so a SQLite backup restores into PostgreSQL and back;
* ``runs-index.json``: every ``manifest.json`` under RUNS_DIR with its size and sha256.

RUNS_DIR itself is not copied: it can be very large and is backed up with file system tools
(docs/ops/BACKUP.md). After restoring it, the index proves it matches the database.

Sign-in sessions (``auth_sessions``) are not backed up: after a restore everyone signs in again.
The archive holds password hashes and Studio data, so it is written readable by its owner only.

``restore`` replaces every row of the database with the archive's, in one transaction. The
database must be empty (it is migrated to the archive's revision first) or already at that
revision; run ``python -m delora_api db upgrade`` afterwards when the code is newer. A dry run
checks the archive and reports what would change, and changes nothing.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, MetaData, Table, delete, func, insert, inspect, select, text
from sqlalchemy.engine import Connection

from delora_api import __version__
from delora_api.db import Database, migrate
from delora_api.db import queue as q
from delora_api.settings import Settings

FORMAT = 1
#: not backed up: sign-ins are not restored; alembic_version is the revision in backup.json
SKIP_TABLES = frozenset({"auth_sessions", "alembic_version"})
MAX_MEMBER_BYTES = 2 * 1024**3


class BackupError(Exception):
    """The archive is unusable or the target database is not in a state to restore into."""


# ----------------------------------------------------------------------------- helpers
def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _jsonable(value: Any) -> Any:
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:  # SQLite: naive values are UTC (UtcDateTime)
            value = value.replace(tzinfo=dt.UTC)
        return value.astimezone(dt.UTC).isoformat()
    if isinstance(value, bytes | bytearray | memoryview):
        raise BackupError("binary columns are not supported by the backup format")
    return value


def _reflect(conn: Connection) -> MetaData:
    md = MetaData()
    md.reflect(bind=conn)
    return md


def _tables(md: MetaData) -> list[Table]:
    """Data tables in foreign-key order (parents first)."""
    return [t for t in md.sorted_tables if t.name not in SKIP_TABLES]


def runs_index(root: Path) -> dict[str, Any]:
    """Every manifest.json under ``root`` (symbolic links are not followed)."""
    entries = []
    if root.is_dir():
        for dirpath, dirs, names in os.walk(root):
            dirs.sort()
            if "manifest.json" in names:
                p = Path(dirpath) / "manifest.json"
                if p.is_symlink():
                    continue
                data = p.read_bytes()
                entries.append(
                    {
                        "path": p.relative_to(root).as_posix(),
                        "bytes": len(data),
                        "sha256": _sha256(data),
                    }
                )
    entries.sort(key=lambda e: str(e["path"]))
    return {"manifests": entries}


# ----------------------------------------------------------------------------- backup
@dataclass
class BackupResult:
    path: Path
    revision: str | None
    tables: dict[str, int]
    manifests: int


def backup(settings: Settings, out_dir: Path, *, now: dt.datetime | None = None) -> BackupResult:
    db = Database(settings.DATABASE_URL)
    try:
        revision = migrate.current_revision(db.url)
        if revision is None:
            raise BackupError("the database has no schema yet; nothing to back up")
        files: dict[str, bytes] = {}
        counts: dict[str, int] = {}
        with db.engine.connect() as conn, conn.begin():  # one consistent snapshot
            for table in _tables(_reflect(conn)):
                pk = list(table.primary_key.columns)
                rows = conn.execute(select(table).order_by(*pk)).mappings()
                buf = io.StringIO()
                n = 0
                for row in rows:
                    buf.write(json.dumps({k: _jsonable(v) for k, v in row.items()}))
                    buf.write("\n")
                    n += 1
                files[f"database/{table.name}.jsonl"] = buf.getvalue().encode()
                counts[table.name] = n
        dialect = db.dialect
    finally:
        db.dispose()
    index = runs_index(settings.runs_root())
    files["runs-index.json"] = json.dumps(index, indent=1).encode()
    stamp = (now or dt.datetime.now(dt.UTC)).astimezone(dt.UTC)
    meta = {
        "format": FORMAT,
        "created_utc": stamp.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "api_version": __version__,
        "dialect": dialect,
        "revision": revision,
        "tables": counts,
        "files": {name: _sha256(data) for name, data in files.items()},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"delora-backup-{stamp.strftime('%Y%m%dT%H%M%SZ')}.tar.gz"
    final = out_dir / name
    if final.exists():
        raise BackupError(f"{final} already exists")
    fd, tmp = tempfile.mkstemp(prefix=".delora-backup-", dir=out_dir)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w:gz") as tar:
            for member, data in [
                ("backup.json", json.dumps(meta, indent=1).encode()),
                *files.items(),
            ]:
                info = tarfile.TarInfo(member)
                info.size = len(data)
                info.mtime = int(stamp.timestamp())
                info.mode = 0o600
                tar.addfile(info, io.BytesIO(data))
        os.replace(tmp, final)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return BackupResult(final, revision, counts, len(index["manifests"]))


# ----------------------------------------------------------------------------- restore
@dataclass
class Archive:
    meta: dict[str, Any]
    tables: dict[str, list[dict[str, Any]]]
    runs_index: dict[str, Any]


def read_archive(path: Path) -> Archive:
    """Read and verify an archive in memory (members are never extracted to disk)."""
    blobs: dict[str, bytes] = {}
    try:
        with tarfile.open(path, mode="r:gz") as tar:
            for m in tar.getmembers():
                if not m.isfile() or m.size > MAX_MEMBER_BYTES:
                    raise BackupError(f"unexpected archive member {m.name!r}")
                fh = tar.extractfile(m)
                assert fh is not None
                blobs[m.name] = fh.read()
    except (OSError, tarfile.TarError, EOFError) as exc:
        raise BackupError(f"not a readable backup archive: {exc}") from None
    if "backup.json" not in blobs:
        raise BackupError("backup.json is missing")
    meta = json.loads(blobs.pop("backup.json"))
    if meta.get("format") != FORMAT:
        raise BackupError(f"unsupported backup format {meta.get('format')!r}")
    expected: dict[str, str] = meta.get("files", {})
    if set(expected) != set(blobs):
        raise BackupError("the archive's files do not match backup.json")
    for name, digest in expected.items():
        if _sha256(blobs[name]) != digest:
            raise BackupError(f"{name} does not match its checksum")
    tables: dict[str, list[dict[str, Any]]] = {}
    for name, data in blobs.items():
        if name.startswith("database/") and name.endswith(".jsonl"):
            rows = [json.loads(line) for line in data.decode().splitlines() if line]
            tables[name.removeprefix("database/").removesuffix(".jsonl")] = rows
    if {t: len(r) for t, r in tables.items()} != meta.get("tables"):
        raise BackupError("row counts do not match backup.json")
    return Archive(meta, tables, json.loads(blobs["runs-index.json"]))


@dataclass
class RunsCheck:
    matching: int = 0
    missing: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    not_in_backup: list[str] = field(default_factory=list)


def check_runs(index: dict[str, Any], root: Path) -> RunsCheck:
    now = {e["path"]: e["sha256"] for e in runs_index(root)["manifests"]}
    out = RunsCheck()
    for e in index.get("manifests", []):
        have = now.pop(e["path"], None)
        if have is None:
            out.missing.append(e["path"])
        elif have != e["sha256"]:
            out.changed.append(e["path"])
        else:
            out.matching += 1
    out.not_in_backup = sorted(now)
    return out


@dataclass
class RestorePlan:
    archive_revision: str
    database_revision: str | None
    migrate_first: bool
    tables: dict[str, tuple[int, int]]  # name -> (rows now, rows after)
    runs: RunsCheck
    live_workers: int
    applied: bool = False


def _parse(value: Any, column: Any, dialect: str) -> Any:
    if value is None or not isinstance(column.type, DateTime) or not isinstance(value, str):
        return value
    parsed = dt.datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    parsed = parsed.astimezone(dt.UTC)
    return parsed.replace(tzinfo=None) if dialect == "sqlite" else parsed


def plan_restore(settings: Settings, archive: Archive) -> RestorePlan:
    db = Database(settings.DATABASE_URL)
    try:
        rev = migrate.current_revision(db.url)
        target = archive.meta["revision"]
        empty = rev is None and not [
            t for t in inspect(db.engine).get_table_names() if t != "alembic_version"
        ]
        if rev != target and not empty:
            raise BackupError(
                f"the database is at revision {rev}, the backup at {target}: restore into an"
                f" empty database, or migrate this one to {target} first"
            )
        counts: dict[str, tuple[int, int]] = {}
        if not empty:
            with db.engine.connect() as conn:
                md = _reflect(conn)
                for t in _tables(md):
                    now_n = int(conn.execute(select(func.count()).select_from(t)).scalar_one())
                    counts[t.name] = (now_n, len(archive.tables.get(t.name, [])))
                unknown = set(archive.tables) - {t.name for t in _tables(md)}
                if unknown:
                    raise BackupError(f"tables in the backup but not the database: {unknown}")
            live = q.live_workers(db, settings.JOB_STALE_S)
        else:
            counts = {name: (0, len(rows)) for name, rows in archive.tables.items()}
            live = 0
    finally:
        db.dispose()
    return RestorePlan(
        archive_revision=target,
        database_revision=rev,
        migrate_first=empty,
        tables=counts,
        runs=check_runs(archive.runs_index, settings.runs_root()),
        live_workers=live,
    )


def restore(
    settings: Settings, archive: Archive, *, dry_run: bool, force: bool = False
) -> RestorePlan:
    plan = plan_restore(settings, archive)
    if dry_run:
        return plan
    if plan.live_workers and not force:
        raise BackupError(
            f"{plan.live_workers} worker(s) are running: stop the API and the workers first"
            " (or pass --force)"
        )
    db = Database(settings.DATABASE_URL)
    try:
        if plan.migrate_first:
            migrate.upgrade(db.url, plan.archive_revision)
        dialect = db.dialect
        with db.engine.begin() as conn:  # all or nothing
            md = _reflect(conn)
            tables = _tables(md)
            for t in reversed(tables):
                conn.execute(delete(t))
            if "auth_sessions" in md.tables:  # nobody stays signed in across a restore
                conn.execute(delete(md.tables["auth_sessions"]))
            for t in tables:
                rows = archive.tables.get(t.name, [])
                if rows:
                    cols = t.columns
                    conn.execute(
                        insert(t),
                        [{k: _parse(v, cols[k], dialect) for k, v in r.items()} for r in rows],
                    )
            if dialect == "postgresql":  # explicit ids were inserted: move the sequences on
                for t in tables:
                    for c in t.primary_key.columns:
                        if c.autoincrement is True or (
                            c.autoincrement == "auto" and c.type.python_type is int
                        ):
                            conn.execute(
                                text(
                                    "SELECT setval(pg_get_serial_sequence(:t, :c),"
                                    f" COALESCE((SELECT MAX({c.name}) FROM {t.name}), 1),"
                                    f" (SELECT MAX({c.name}) FROM {t.name}) IS NOT NULL)"
                                ),
                                {"t": t.name, "c": c.name},
                            )
    finally:
        db.dispose()
    plan.applied = True
    return plan
