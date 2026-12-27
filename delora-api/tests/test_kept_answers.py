"""What is worked out once and kept has to be right again the moment its file changes, and a quick
look at the database must not change how the next one writes to it."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, update

from delora_api.db import Database, Job, migrate, utcnow
from delora_api.readers import log_tail, read_policy_hash
from delora_api.settings import Settings
from delora_common.policy import load_policy, policy_hash

POLICIES = Path(__file__).parent.parent.parent / "policies"


def test_the_end_of_a_log_follows_the_log(tmp_path: Path) -> None:
    log = tmp_path / "log.txt"
    assert log_tail(log, 2) == [], "no file yet"
    log.write_text("one\ntwo\nthree\n")
    kept = log_tail(log, 2)
    assert kept == ["two", "three"]
    kept.clear()
    assert log_tail(log, 2) == ["two", "three"], "nobody changes what the next one gets"
    with log.open("a") as fh:
        fh.write("four")
    assert log_tail(log, 2) == ["three", "four"]
    assert log_tail(log, 9) == ["one", "two", "three", "four"]
    log.unlink()
    assert log_tail(log, 2) == []
    assert log_tail(tmp_path, 2) == [], "a folder has no lines"


def test_the_hash_of_a_policy_follows_its_file(tmp_path: Path) -> None:
    files = sorted(POLICIES.glob("*.yaml"))
    assert files
    for f in files:
        assert read_policy_hash(f) == read_policy_hash(f) == policy_hash(load_policy(f)), f.name
    mine = tmp_path / "policy.yaml"
    shutil.copy(files[0], mine)
    before = read_policy_hash(mine)
    mine.write_text("# changed by hand\n" + mine.read_text())
    assert read_policy_hash(mine) == before, "a remark is not another policy"
    text, n = re.subn(r"(?m)^version:.*$", 'version: "9.9.9"', mine.read_text())
    assert n == 1
    mine.write_text(text)
    assert read_policy_hash(mine) == policy_hash(load_policy(mine)) != before


def test_after_a_quick_look_a_failed_change_is_still_undone_as_a_whole() -> None:
    url = Settings().DATABASE_URL
    migrate.upgrade(url)
    db = Database(url)

    def jobs() -> int:
        with db.reading() as s:
            return s.scalar(select(func.count()).select_from(Job)) or 0

    assert jobs() == 0
    with pytest.raises(RuntimeError, match="half way"), db.session() as s:
        s.add(Job(id="a" * 12, kind="lab", status="queued", request={}, created_utc=utcnow()))
        s.flush()
        raise RuntimeError("half way")
    assert jobs() == 0
    with db.session() as s:
        s.add(Job(id="b" * 12, kind="lab", status="queued", request={}, created_utc=utcnow()))
    assert jobs() == 1, "what was written is seen by the next look"
    with db.session() as s:
        s.execute(update(Job).values(status="done"))
    with db.reading() as s:
        assert s.scalar(select(Job.status)) == "done"
    with db.session() as s:
        s.execute(delete(Job))
    assert jobs() == 0
    db.dispose()
