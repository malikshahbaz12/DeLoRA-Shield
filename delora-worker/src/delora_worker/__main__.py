"""``python -m delora_worker`` (``make worker``): run the job worker until SIGTERM or Ctrl-C.

On SIGTERM or SIGINT the worker stops claiming, stops its running job processes and marks those
jobs ``interrupted`` (retry them from the console or ``POST /api/v1/lab/jobs/{id}/retry``).
"""

from __future__ import annotations

import argparse
import signal
import sys
from types import FrameType

from delora_api.settings import Settings
from delora_worker.worker import Worker


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="delora-worker", description=__doc__)
    ap.add_argument("--concurrency", type=int, default=None, help="jobs at the same time")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    worker = Worker(Settings(), concurrency=args.concurrency)

    def _stop(_sig: int, _frame: FrameType | None) -> None:
        worker.request_stop()  # async-signal-safe: no locks, no logging

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    worker.run()


if __name__ == "__main__":
    main()
