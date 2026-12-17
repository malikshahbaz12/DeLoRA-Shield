"""Run a behaviour probe job (P1-10, ADR-018) for the queue.

The model is loaded in this worker thread (a probe is a few seconds on a GPU; on CPU a
TinyLlama probe is marked slow when queued). Between prompts the handler checks the stop event
(worker shutdown: the job becomes ``interrupted``, retryable) and a cancel request (the job ends
``cancelled``). The result is stored as the job's summary.
"""

from __future__ import annotations

from delora_api.db import queue as q
from delora_api.db.models import Job
from delora_common.probe import ProbeError, plan_probe
from delora_worker.worker import JobContext


def run_probe_job(ctx: JobContext) -> None:
    jid = ctx.job.id
    req = ctx.job.request
    root = ctx.settings.runs_root()
    run_dir = (root / str(req["run_dir"])).resolve()
    if not run_dir.is_relative_to(root):
        q.finish(ctx.db, jid, "failed", error="run folder outside RUNS_DIR")
        return
    try:
        plan = plan_probe(run_dir, str(req["round"]))
    except ProbeError as err:
        q.finish(ctx.db, jid, "failed", error=str(err))
        return

    def progress(done: int, total: int) -> None:
        with ctx.db.session() as s:
            job = s.get(Job, jid)
            if job is not None and job.status == "running":
                job.progress, job.step = done / total, f"prompt {done}/{total}"

    def should_stop() -> bool:
        return ctx.stop.is_set() or q.cancel_requested(ctx.db, jid)

    from delora_client.probe import ProbeStoppedError, run_probe

    try:
        result = run_probe(plan, should_stop=should_stop, on_progress=progress)
    except ProbeStoppedError:
        if q.cancel_requested(ctx.db, jid):
            q.cancelled_cleanup_done(ctx.db, jid)
        else:
            q.interrupt(ctx.db, jid, "the worker stopped during the probe; retry it")
        return
    if not q.finish(ctx.db, jid, "succeeded", summary=result):
        q.cancelled_cleanup_done(ctx.db, jid)  # cancelled in the last moment
