---
title: "ADR-013: Database job queue and worker"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# ADR-013: Database job queue and worker

**Status:** Accepted (I-27)

## Context

Until I-27 the API ran Detection Lab jobs itself: job state lived in API memory, one child
process at a time. An API restart lost every job and killed the running one. The production
addendum requires a durable queue (SQLAlchemy 2 + Alembic, SQLite by default, PostgreSQL
supported), a separate worker with heartbeats, cancellation and retry of interrupted jobs, and the
same public lab API and event types as before. Later increments (Studio sessions, I-29) queue
work through the same mechanism.

## Decision

1. **Storage.** `delora_api.db` holds the SQLAlchemy models and Alembic migrations (revision
   `0001`: `jobs`, `job_events`, `workers`, `scenarios`, `nodes`, `sessions`, `session_rounds`,
   `users`, `user_actions`). `DATABASE_URL` selects SQLite (default `sqlite:///data/delora.db`;
   WAL, foreign keys, busy timeout) or PostgreSQL (psycopg 3). In `MODE=local` the API and the
   worker apply migrations at start; in `MODE=server` they refuse an outdated schema until an
   operator runs `python -m delora_api db upgrade`.
2. **Claiming.** On PostgreSQL a worker claims the oldest queued job with
   `SELECT … FOR UPDATE SKIP LOCKED`. On SQLite it runs a conditional `UPDATE … WHERE status =
   'queued'` that writes a fresh `claim_token` (a unique column) and then reads the row back by
   that token: of two workers, only one update matches.
3. **One lab job at a time.** `jobs.slot` is a unique, nullable column. A lab job holds `slot =
   'lab'` from `queued` until it finishes, so a second submission fails on the constraint (409
   `lab-busy`), however many API processes run.
4. **Worker.** `delora_worker` (`make worker`) polls, claims up to `WORKER_CONCURRENCY` jobs
   (default 1) and runs each in a thread that supervises the existing lab child process. It
   writes a heartbeat every `JOB_HEARTBEAT_S` (5 s) to its `workers` row and to its running jobs.
   Progress lines become `job_events` rows.
5. **Interruption and retry.** A running job whose heartbeat is older than `JOB_STALE_S` (30 s)
   is marked `interrupted` by whichever API or worker notices first. A worker that receives
   SIGTERM stops its child processes and marks its jobs `interrupted` itself. Partial rounds are
   deleted in both cases. `POST /lab/jobs/{id}/retry` re-queues an interrupted job with
   `attempt + 1`. The signal handler only sets a flag (it takes no lock), and the run loop turns
   that flag into the stop event.
6. **Events.** The API relays new `job_events` rows to the WebSocket broadcaster, polling every
   `JOB_EVENTS_POLL_S`. Event types and payloads are unchanged; `lab.job.finished` gains the
   status `interrupted`.

## Consequences

- Lab jobs and their history survive API restarts; the API no longer stops running jobs when it
  shuts down.
- A lab job waits in `queued` while no worker runs. `GET /capabilities` reports
  `lab.worker_online`, and the console says how to start a worker. `make dev` and the E2E servers
  start one.
- Tests (`delora-worker/tests/test_worker.py`): migrations up and down, models equal to the
  migrations, four worker processes never claim the same one of 60 jobs, a killed worker leaves
  the job interrupted and a retry finishes it, SIGTERM leaves it interrupted with no partial round,
  repeated SIGTERM stops an idle worker, the lab slot across API processes, and jobs surviving an
  API restart. CI runs the API and worker tests on PostgreSQL 16 too.
- Event delivery adds up to `JOB_EVENTS_POLL_S` of latency.

## Alternatives considered

- **Redis or Celery.** Another service to install and operate for a single-machine default, and
  no durable job history without extra work. Rejected.
- **Keep jobs in API memory and persist snapshots.** It still loses the running job on restart,
  and cannot share one lab slot across API processes. Rejected.
- **PostgreSQL LISTEN/NOTIFY for events.** Not available on SQLite, the default. Polling an
  indexed id column works on both.

## Changelog

- 1.0.0 (2026-12-11): accepted with I-27.
