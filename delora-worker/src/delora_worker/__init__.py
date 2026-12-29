"""DeLoRA-Shield job worker (I-27).

Claims queued jobs from the database (``FOR UPDATE SKIP LOCKED`` on PostgreSQL, an atomic claim
column on SQLite), runs up to ``DELORA_WORKER_CONCURRENCY`` at once, heartbeats every 5 s, writes
``job_events`` for the API to relay, honours cancellation, and on SIGTERM marks its running jobs
``interrupted`` so they can be retried. Start it with ``make worker``.
"""

from delora_common.recursion import keep_recursion_guard

__version__ = "0.5.0.dev0"

keep_recursion_guard()
