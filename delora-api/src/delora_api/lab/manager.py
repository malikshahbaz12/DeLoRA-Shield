"""Detection Lab job queue (IF-API-14): one job at a time, in a worker process.

The single slot is the lab's process pool of size 1: a job runs as one child process
(``python -m delora_api.lab.worker``), so a cancel can stop it outright and the API's event loop
never blocks on training. Job bookkeeping lives in ``RUNS_DIR/_lab_jobs/<id>/`` (never indexed);
results in ``RUNS_DIR/lab/<id>/`` (indexed as ``lab--<id>``). Cancelling removes the result folder.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import json
import shutil
import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from delora_api.events.broadcaster import Broadcaster
from delora_api.lab.models import LabJob, LabJobList, LabJobRequest
from delora_api.problems import ProblemError
from delora_api.settings import Settings

LOG_TAIL = 200
POLL_S = 0.2


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class LabManager:
    def __init__(
        self,
        settings: Settings,
        events: Broadcaster,
        on_runs_changed: Callable[[], None] | None = None,
    ) -> None:
        self.settings = settings
        self.events = events
        # Called before every event that follows a change under runs/lab/, so a client that
        # refetches on the event sees the change (the run index is otherwise cached for a TTL).
        self._on_runs_changed = on_runs_changed or (lambda: None)
        self.root = settings.runs_root()
        self.jobs: dict[str, LabJob] = {}
        self.running: str | None = None
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    # ------------------------------------------------------------- paths
    def job_dir(self, job_id: str) -> Path:
        return self.root / "_lab_jobs" / job_id

    def out_dir(self, job_id: str) -> Path:
        return self.root / "lab" / job_id

    def _new_id(self, req: LabJobRequest) -> str:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-{req.mode}-s{req.seed}"
        jid, n = base, 1
        while jid in self.jobs or self.job_dir(jid).exists() or self.out_dir(jid).exists():
            n += 1
            jid = f"{base}-{n}"
        return jid

    # ------------------------------------------------------------- API
    def submit(self, req: LabJobRequest) -> LabJob:
        """Start a job, or raise 409 naming the running one. No await before the slot is
        taken, so two concurrent requests can never both start."""
        if self.running is not None:
            raise ProblemError(
                409, "lab-busy", f"a lab run is already in progress: job '{self.running}'"
            )
        jid = self._new_id(req)
        self.running = jid
        job = LabJob(
            id=jid,
            request=req,
            status="queued",
            progress=0.0,
            step=None,
            log_tail=[],
            experiment_id=None,
            created_utc=_now(),
            finished_utc=None,
            error=None,
            summary=None,
        )
        self.jobs[jid] = job
        self._tasks[jid] = asyncio.create_task(self._run(jid))
        return job

    def get(self, job_id: str) -> LabJob:
        job = self.jobs.get(job_id)
        if job is None:
            raise ProblemError(404, "unknown-job", f"no lab job '{job_id[:64]}'")
        return job.model_copy(update={"log_tail": self._log_tail(job_id)})

    def list_jobs(self) -> LabJobList:
        items = sorted(self.jobs.values(), key=lambda j: j.created_utc, reverse=True)
        return LabJobList(items=[self.get(j.id) for j in items], running=self.running)

    async def cancel(self, job_id: str) -> LabJob:
        job = self.get(job_id)
        if job.status in ("succeeded", "failed", "cancelled"):
            return job
        self._set(job_id, status="cancelled", finished_utc=_now())
        proc = self._procs.get(job_id)
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=10)
            except TimeoutError:
                proc.kill()
                await proc.wait()
        task = self._tasks.get(job_id)
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        shutil.rmtree(self.out_dir(job_id), ignore_errors=True)  # no partial rounds remain
        self._set(job_id, experiment_id=None)
        if self.running == job_id:
            self.running = None
        self._finished(job_id)
        return self.get(job_id)

    async def shutdown(self) -> None:
        if self.running:
            await self.cancel(self.running)

    # ------------------------------------------------------------- internals
    def _set(self, job_id: str, **upd: Any) -> None:
        self.jobs[job_id] = self.jobs[job_id].model_copy(update=upd)

    def _log_tail(self, job_id: str) -> list[str]:
        p = self.job_dir(job_id) / "log.txt"
        if not p.is_file():
            return []
        with p.open(encoding="utf-8", errors="replace") as fh:
            return [ln.rstrip("\n") for ln in deque(fh, maxlen=LOG_TAIL)]

    def _finished(self, job_id: str) -> None:
        job = self.jobs[job_id]
        self._on_runs_changed()
        self.events.publish(
            "lab.job.finished",
            experiment=job.experiment_id,
            payload={
                "job_id": job_id,
                "status": job.status,
                "summary": job.summary,
                "error": job.error,
                "experiment_id": job.experiment_id,
            },
        )

    def _job_spec(self, jid: str, req: LabJobRequest) -> dict[str, Any]:
        s = self.settings
        return {
            "id": jid,
            "request": req.model_dump(),
            "out_dir": str(self.out_dir(jid)),
            "synthetic_policy": str(s.LAB_SYNTHETIC_POLICY.expanduser().resolve()),
            "real_policy": str((s.policies_root() / s.ACTIVE_POLICY).resolve()),
            "real_base_config": str(s.LAB_REAL_CONFIG.expanduser().resolve()),
        }

    async def _run(self, jid: str) -> None:
        job = self.jobs[jid]
        jd = self.job_dir(jid)
        jd.mkdir(parents=True, exist_ok=True)
        (jd / "job.json").write_text(json.dumps(self._job_spec(jid, job.request), indent=1))
        self._set(jid, status="running", experiment_id=f"lab--{jid}")
        offset = 0
        try:
            with (jd / "log.txt").open("wb") as log:
                proc = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "delora_api.lab.worker",
                    str(jd),
                    stdout=log,
                    stderr=asyncio.subprocess.STDOUT,
                )
                self._procs[jid] = proc
                while True:
                    offset = self._drain(jid, offset)
                    if proc.returncode is not None:
                        break
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(proc.wait(), timeout=POLL_S)
                offset = self._drain(jid, offset)
            if self.jobs[jid].status == "cancelled":
                return
            res = (
                json.loads((jd / "result.json").read_text())
                if (jd / "result.json").exists()
                else {}
            )
            if proc.returncode == 0 and res.get("ok"):
                self._set(
                    jid,
                    status="succeeded",
                    progress=1.0,
                    summary=res.get("summary"),
                    finished_utc=_now(),
                )
            else:
                shutil.rmtree(self.out_dir(jid), ignore_errors=True)
                self._set(
                    jid,
                    status="failed",
                    experiment_id=None,
                    finished_utc=_now(),
                    error=res.get("error") or f"worker exited with {proc.returncode}",
                )
            self.running = None
            self._finished(jid)
        finally:
            self._procs.pop(jid, None)

    def _drain(self, jid: str, offset: int) -> int:
        p = self.job_dir(jid) / "progress.jsonl"
        if not p.is_file():
            return offset
        with p.open("rb") as fh:
            fh.seek(offset)
            chunk = fh.read()
        end = chunk.rfind(b"\n") + 1
        exp = f"lab--{jid}"
        for raw in chunk[:end].splitlines():
            line = json.loads(raw)
            if self.jobs[jid].status == "cancelled":
                break
            self._set(jid, progress=float(line["progress"]), step=line["step"])
            ev = line.get("event")
            if ev:
                self._on_runs_changed()
                self.events.publish(
                    ev["type"],
                    experiment=exp,
                    round_id=ev.get("round"),
                    payload=ev.get("payload", {}),
                )
            self.events.publish(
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
