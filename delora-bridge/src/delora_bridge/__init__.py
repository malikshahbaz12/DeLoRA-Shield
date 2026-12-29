"""DeLoRA-Shield bridge (FR-11, ADR-020): settles finished rounds on the contracts.

It is the only program with keys and the only one that talks to a chain. The engine and the API
stay without both. It reads the verdicts of a finished round from RUNS_DIR, never changes them, and
reports nothing but BLOCK. It shares the database with the API, which shows what it did; it serves
no HTTP itself. Start it with ``make bridge``; what to do when something is stuck:
docs/ops/BRIDGE_RUNBOOK.md.
"""

from delora_common.recursion import keep_recursion_guard

__version__ = "0.5.0.dev0"

keep_recursion_guard()
