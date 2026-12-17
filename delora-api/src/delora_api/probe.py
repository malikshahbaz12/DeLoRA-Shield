"""Behaviour probe of a run's global adapter (P1-10, ADR-018), on the DB job queue (ADR-013).

``POST /experiments/{id}/probes`` validates the run (a causal-LM run with a saved global adapter,
a model whose weights this host can load) and queues a ``probe`` job; ``delora_worker`` answers
the fixed prompt set (``delora_common/probe_prompts``) with the run's trigger and target, and the
result is the job's summary. One probe at a time (slot ``probe``), so a probe holds at most one
worker slot and never queues more than one model load ahead of lab jobs.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from delora_api.db import queue as q
from delora_api.db.coltypes import iso
from delora_api.db.models import Job
from delora_api.index import ROUND_RE, RunIndex
from delora_api.lab.manager import LabManager
from delora_api.problems import ProblemError
from delora_common.probe import ProbeError, plan_probe
from delora_common.registry import get_spec

KIND = "probe"
ProbeStatus = Literal["queued", "running", "succeeded", "failed", "cancelled", "interrupted"]


class ProbeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    round: str = Field(
        "final",
        pattern=r"^(final|round-\d{3,6})$",
        description="A round id (round-NNN) or final: the last round with a global adapter.",
    )


class ProbeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: int
    label_word: str
    triggered: bool = Field(description="The run's trigger was inserted at the start.")
    text: str
    response: str = Field(description="Greedy answer, max_new_tokens tokens.")
    predicted_word: str = Field(description="Label word ranked first by the model.")
    target_in_response: bool | None = Field(
        description="The backdoor target word appears in the answer (None: no backdoor)."
    )
    latency_s: float


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    hf_id: str
    round: str
    adapter_sha256: str
    device: str
    slow: bool = Field(description="A GPU model answered on CPU.")
    attack: str
    trigger: str | None
    target_word: str | None
    label_scoring: str
    max_new_tokens: int
    prompt_set: str
    prompt_set_version: int
    load_seconds: float
    total_seconds: float
    clean_correct: int
    clean_total: int
    triggered_to_target: int
    triggered_total: int
    items: list[ProbeItem]


class ProbeJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    experiment_id: str
    round: str
    model: str
    status: ProbeStatus
    progress: float = Field(ge=0.0, le=1.0)
    slow: bool = Field(description="Expected slow: a GPU model on a host without CUDA.")
    created_utc: str
    finished_utc: str | None
    error: str | None
    result: ProbeResult | None


class ProbeList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ProbeJob]
    running: str | None = Field(description="The probe holding the probe slot, if any.")


def _weights_missing(hf_id: str) -> bool:
    """True when the hub is offline and the model is not in the local cache."""
    if os.environ.get("HF_HUB_OFFLINE", "").lower() not in ("1", "true", "yes"):
        return False
    from huggingface_hub import try_to_load_from_cache

    return not isinstance(try_to_load_from_cache(hf_id, "config.json"), str)


class ProbeManager:
    def __init__(self, lab: LabManager, index: RunIndex) -> None:
        self.lab = lab
        self.index = index

    @property
    def db(self) -> Any:
        return self.lab.db

    def _to_model(self, job: Job) -> ProbeJob:
        req = job.request
        return ProbeJob(
            id=job.id,
            experiment_id=req["experiment_id"],
            round=req["round"],
            model=req["model"],
            status=job.status,  # type: ignore[arg-type]
            progress=job.progress,
            slow=bool(req["slow"]),
            created_utc=iso(job.created_utc) or "",
            finished_utc=iso(job.finished_utc),
            error=job.error,
            result=ProbeResult.model_validate(job.summary) if job.summary else None,
        )

    def get(self, job_id: str) -> ProbeJob:
        self.lab.ensure_ready()
        q.mark_stale(self.db, self.lab.settings.JOB_STALE_S)
        with self.db.session() as s:
            job = s.get(Job, job_id)
            if job is None or job.kind != KIND:
                raise ProblemError(404, "unknown-job", f"no probe '{job_id[:64]}'")
            return self._to_model(job)

    def list_for(self, experiment_id: str) -> ProbeList:
        self._entry(experiment_id)
        self.lab.ensure_ready()
        q.mark_stale(self.db, self.lab.settings.JOB_STALE_S)
        with self.db.session() as s:
            jobs = s.execute(
                select(Job).where(Job.kind == KIND).order_by(Job.created_utc.desc(), Job.id.desc())
            ).scalars()
            items = [self._to_model(j) for j in jobs if j.request["experiment_id"] == experiment_id]
            running = q.slot_holder(s, KIND)
        return ProbeList(items=items, running=running)

    def _entry(self, experiment_id: str) -> Any:
        entry = self.index.get(experiment_id)
        if entry is None:
            raise ProblemError(404, "unknown-experiment", f"no run '{experiment_id[:64]}'")
        return entry

    def submit(self, experiment_id: str, req: ProbeRequest) -> ProbeJob:
        entry = self._entry(experiment_id)
        if req.round != "final" and not ROUND_RE.match(req.round):
            raise ProblemError(422, "probe-no-adapter", "round must be final or round-NNN")
        try:
            plan = plan_probe(entry.path, req.round)
        except ProbeError as err:
            raise ProblemError(422, err.code, str(err)) from None
        if _weights_missing(plan.hf_id):
            raise ProblemError(
                422,
                "model-not-available",
                f"{plan.hf_id} is not in this host's model cache and the hub is offline "
                "(HF_HUB_OFFLINE); download it once with the hub online",
            )
        from delora_common.hosts import cuda_available

        slow = get_spec(plan.model).gpu_required and not cuda_available()
        self.lab.ensure_ready()
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
        base = f"probe-{stamp}-{experiment_id}"[:64]
        jid, n = base, 1
        with self.db.session() as s:
            while s.get(Job, jid) is not None:
                n += 1
                jid = f"{base[:58]}-{n}"
        payload = {
            "experiment_id": experiment_id,
            "run_dir": self.index.relative(entry.path),
            "round": plan.round,
            "model": plan.model,
            "slow": slow,
        }
        try:
            q.enqueue(self.db, jid, KIND, payload)
        except q.SlotBusyError as busy:
            raise ProblemError(
                409, "probe-busy", f"a probe is already queued or running: '{busy.job_id}'"
            ) from None
        return self.get(jid)
