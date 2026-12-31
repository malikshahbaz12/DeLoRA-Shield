"""Run a Detection Lab job (IF-API-14) for the queue: the same child process the API ran before
I-27 (``python -m delora_api.lab.worker <job dir>``), with its progress turned into job updates
and ``job_events`` rows that the API relays as ``lab.job.progress`` and round events.

Cancellation: the API marks the job cancelled; this loop sees it, stops the process and removes
the partial result folder. Worker shutdown: the process is stopped and the job becomes
``interrupted`` (retryable). Either way no partial round is left in ``runs/lab/``.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import signal
import subprocess
import sys
from typing import Any

from delora_api.db import queue as q
from delora_api.db.models import Job
from delora_api.lab import paths
from delora_api.lab.models import LabJobRequest
from delora_worker.worker import JobContext

STOP_TIMEOUT_S = 10.0


def _stop_process(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=STOP_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _why_it_ended(code: int) -> str:
    """For a program that ended before it could say anything itself."""
    if code == -signal.SIGKILL:  # nobody here sends it: _stop_process ends in other branches
        return (
            "the computer ended this run, most likely because memory ran out: "
            "use fewer clients, or give the worker more memory"
        )
    return f"worker exited with {code}"


def _drain(ctx: JobContext, offset: int) -> int:
    """Turn new complete lines of progress.jsonl into job progress and events."""
    jid = ctx.job.id
    p = paths.job_dir(ctx.settings, jid) / "progress.jsonl"
    if not p.is_file():
        return offset
    with p.open("rb") as fh:
        fh.seek(offset)
        chunk = fh.read()
    end = chunk.rfind(b"\n") + 1
    if end == 0:
        return offset
    exp = f"lab--{jid}"
    with ctx.db.session() as s:
        job = s.get(Job, jid)
        if job is None or job.status != "running":
            return offset + end
        for raw in chunk[:end].splitlines():
            line: dict[str, Any] = json.loads(raw)
            job.progress, job.step = float(line["progress"]), line["step"]
            ev = line.get("event")
            if ev:
                q.add_event(
                    s,
                    jid,
                    ev["type"],
                    experiment=exp,
                    round_id=ev.get("round"),
                    payload=ev.get("payload", {}),
                )
            q.add_event(
                s,
                jid,
                "lab.job.progress",
                experiment=exp,
                payload={
                    "job_id": jid,
                    "progress": line["progress"],
                    "step": line["step"],
                    "message": line["message"],
                },
            )
    return offset + end


def run_lab_job(ctx: JobContext) -> None:
    jid = ctx.job.id
    req = LabJobRequest.model_validate(ctx.job.request)
    jd, od = paths.job_dir(ctx.settings, jid), paths.out_dir(ctx.settings, jid)
    if ctx.job.attempt > 1:  # a retry starts clean
        shutil.rmtree(jd, ignore_errors=True)
        shutil.rmtree(od, ignore_errors=True)
    jd.mkdir(parents=True, exist_ok=True)
    (jd / "job.json").write_text(json.dumps(paths.job_spec(ctx.settings, jid, req), indent=1))
    with ctx.db.session() as s:
        job = s.get(Job, jid)
        if job is not None:
            job.experiment_id = f"lab--{jid}"
    offset = 0
    stopped_by_worker = False
    with (jd / "log.txt").open("wb") as log:
        proc = subprocess.Popen(
            [sys.executable, "-m", "delora_api.lab.worker", str(jd)],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            while True:
                offset = _drain(ctx, offset)
                if proc.poll() is not None:
                    break
                if q.job_status(ctx.db, jid) == "cancelled":
                    _stop_process(proc)
                    break
                if ctx.stop.is_set():
                    stopped_by_worker = True
                    _stop_process(proc)
                    break
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=ctx.poll_s)
            offset = _drain(ctx, offset)
        finally:
            _stop_process(proc)

    if stopped_by_worker:
        shutil.rmtree(od, ignore_errors=True)
        q.interrupt(ctx.db, jid, "the worker stopped while the job was running; retry it")
        return
    if q.job_status(ctx.db, jid) == "cancelled":
        shutil.rmtree(od, ignore_errors=True)  # no partial rounds remain
        q.cancelled_cleanup_done(ctx.db, jid)
        return
    res = json.loads((jd / "result.json").read_text()) if (jd / "result.json").exists() else {}
    if proc.returncode == 0 and res.get("ok"):
        if not q.finish(ctx.db, jid, "succeeded", summary=res.get("summary")):
            # Cancelled in the last moment: honour the cancel.
            shutil.rmtree(od, ignore_errors=True)
            q.cancelled_cleanup_done(ctx.db, jid)
        return
    shutil.rmtree(od, ignore_errors=True)
    q.finish(
        ctx.db,
        jid,
        "failed",
        keep_experiment=False,
        error=res.get("error") or _why_it_ended(proc.returncode),
    )
