"""The threads of the served API stay on one processor core (delora_api/cores.py).

What is tried out here lasts for a whole process, so it happens in processes of its own.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import delora_api.__main__ as entry
from delora_api import cores
from delora_api.auth import passwords

many = pytest.mark.skipif(
    not hasattr(os, "sched_getaffinity") or len(os.sched_getaffinity(0)) < 2,
    reason="needs Linux and two cores",
)
TRY = """
import json, os, threading
from delora_api import cores

def of_a_new_thread():
    got = []
    t = threading.Thread(target=lambda: got.append(sorted(os.sched_getaffinity(0))))
    t.start(); t.join()
    return got[0]

seen = {"before": of_a_new_thread()}
seen["core"] = cores.share_one_core()
seen["after"] = of_a_new_thread()
with cores.all_cores():
    seen["inside"] = of_a_new_thread()
seen["then"] = of_a_new_thread()
try:
    with cores.all_cores():
        raise KeyError
except KeyError:
    seen["after an error"] = of_a_new_thread()
print(json.dumps(seen))
"""


@many
def test_new_threads_stay_on_the_core_and_native_work_may_leave_it() -> None:
    done = subprocess.run([sys.executable, "-c", TRY], capture_output=True, text=True, check=True)
    seen = json.loads(done.stdout)
    assert len(seen["before"]) > 1 and seen["core"] in seen["before"]
    assert seen["after"] == seen["then"] == seen["after an error"] == [seen["core"]]
    assert seen["inside"] == seen["before"]


@many
def test_this_process_was_left_alone() -> None:
    before = os.sched_getaffinity(0)
    with cores.all_cores():  # nobody shared a core here, so there is nothing to give back
        assert os.sched_getaffinity(0) == before
    stored = passwords.hash_password("a long enough password")
    assert passwords.verify_password(stored, "a long enough password")
    assert not passwords.verify_password(stored, "another long password")
    assert os.sched_getaffinity(0) == before


def test_elsewhere_and_where_it_is_forbidden_nothing_happens(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def refuse(*_: Any) -> None:
        raise PermissionError

    for text in (None, "", "12 (python) S 1", "12 (a) b) S " + "x " * 40):
        if text is not None:
            (tmp_path / "stat").write_text(text)
        with monkeypatch.context() as m:
            m.setattr(cores, "STAT", tmp_path / "stat")
            assert cores.share_one_core() is None, "a /proc that says something else"
    monkeypatch.setattr(os, "sched_setaffinity", refuse, raising=False)
    assert cores.share_one_core() is None
    monkeypatch.delattr(os, "sched_setaffinity")
    assert cores.share_one_core() is None
    with cores.all_cores():
        pass


@pytest.mark.parametrize(("switch", "called"), [(None, 1), ("1", 1), ("0", 0)])
def test_the_switch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, switch: str | None, called: int
) -> None:
    import uvicorn

    order: list[str] = []
    monkeypatch.setattr(cores, "share_one_core", lambda: order.append("core"))
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: order.append("serve"))
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(tmp_path))
    if switch is not None:
        monkeypatch.setenv("DELORA_API_ONE_CORE", switch)
    entry.main(["serve"])
    assert order == ["core"] * called + ["serve"], "before the server starts its threads"
