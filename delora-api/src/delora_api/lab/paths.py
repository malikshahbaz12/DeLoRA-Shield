"""Where a lab job keeps its files, and the spec its child process reads (shared by the API and
delora_worker). Bookkeeping: ``RUNS_DIR/_lab_jobs/<id>/`` (never indexed); results:
``RUNS_DIR/lab/<id>/`` (indexed as ``lab--<id>``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from delora_api.lab.models import LabJobRequest
from delora_api.settings import Settings


def job_dir(settings: Settings, job_id: str) -> Path:
    return settings.runs_root() / "_lab_jobs" / job_id


def out_dir(settings: Settings, job_id: str) -> Path:
    return settings.runs_root() / "lab" / job_id


def job_spec(settings: Settings, job_id: str, req: LabJobRequest) -> dict[str, Any]:
    return {
        "id": job_id,
        "request": req.model_dump(),
        "out_dir": str(out_dir(settings, job_id)),
        "synthetic_policy": str(settings.LAB_SYNTHETIC_POLICY.expanduser().resolve()),
        "real_policy": str((settings.policies_root() / settings.ACTIVE_POLICY).resolve()),
        "real_base_config": str(settings.LAB_REAL_CONFIG.expanduser().resolve()),
    }
