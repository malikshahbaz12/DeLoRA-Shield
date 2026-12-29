"""Keeps Python's guard against endless nesting.

Python stops code that calls itself more than 1000 times deep, and its reader of JSON likewise.
``py_ecc``, which eth-account brings along, raises this to 100,000 for the whole process as soon as
it is imported: its pairing curves need that, and nothing here uses them. Without the guard a
request of some thousand nested brackets, for which nobody has to sign in, overflows the stack and
ends the program with a segmentation fault.
"""

from __future__ import annotations

import contextlib
import importlib
import sys

#: What Python starts with.
LIMIT = 1000


def keep_recursion_guard() -> None:
    """Call before anything imports eth-account or web3: a module is set up only once, so the later
    import raises nothing."""
    with contextlib.suppress(ImportError):  # a node without a wallet has no eth-account
        importlib.import_module("py_ecc")
    sys.setrecursionlimit(LIMIT)
