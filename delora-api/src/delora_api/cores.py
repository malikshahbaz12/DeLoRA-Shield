"""The threads of the served API share one processor core.

Python runs one thread at a time. When the threads of a server sit on different cores, every change
of thread wakes another core, and nobody works until it is awake. With 50 open pages the API spent
about half of its time on that. It is a known trait of Python (CPython issue 7946), and on one core
a change of thread costs next to nothing.

Work outside the interpreter loses by it, so it may use every core (``all_cores``). Linux only;
elsewhere, and with ``DELORA_API_ONE_CORE=0``, the threads are left alone.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

STAT = Path("/proc/thread-self/stat")
_allowed: set[int] = set()  #: the cores the process may use; empty while its threads are free


def share_one_core() -> int | None:
    """Keep the calling thread, and all that it starts from now on, on the core it is running on:
    the system has just chosen that one. The number of the core; None if nothing was changed."""
    try:
        allowed = os.sched_getaffinity(0)
        # field 39 of proc(5) stat; the name in brackets may hold spaces, so count from behind it
        core = int(STAT.read_text().rpartition(")")[2].split()[36])
        os.sched_setaffinity(0, {core})
    except (AttributeError, OSError, ValueError, IndexError):  # not Linux, or not allowed here
        return None
    _allowed.update(allowed)
    return core


@contextmanager
def all_cores() -> Iterator[None]:
    """For native code with threads of its own, such as argon2: the calling thread, and what it
    starts meanwhile, may use every core."""
    if not _allowed:
        yield
        return
    before = os.sched_getaffinity(0)
    os.sched_setaffinity(0, _allowed)
    try:
        yield
    finally:
        os.sched_setaffinity(0, before)
