"""Python stops code that calls itself too deeply. ``py_ecc``, a part of eth-account, switches that off
for the whole process when it is imported, and then a request of nested brackets ends the program with a
segmentation fault. Every program here keeps the guard."""

from __future__ import annotations

import subprocess
import sys

import pytest

PYTHONS_OWN = 1000
PROGRAMS = (
    "delora_api.__main__",
    "delora_api.app",
    "delora_worker.__main__",
    "delora_worker.validator",
    "delora_bridge.__main__",
    "delora_client.wallet",
)
LOOK = """
import importlib, json, sys
importlib.import_module({module!r})
from eth_account import Account
print(sys.getrecursionlimit())
try:
    json.loads("[" * 100_000)
except RecursionError:
    print("stopped")
"""


@pytest.mark.parametrize("module", PROGRAMS)
def test_deep_nesting_is_stopped_and_does_not_end_the_program(module: str) -> None:
    done = subprocess.run(
        [sys.executable, "-c", LOOK.format(module=module)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-600:]
    assert done.stdout.split() == [str(PYTHONS_OWN), "stopped"]
