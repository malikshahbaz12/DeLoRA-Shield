"""Detection Lab request and job models (IF-API-14)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

LabMode = Literal["synthetic", "real"]
LabStatus = Literal["queued", "running", "succeeded", "failed", "cancelled", "interrupted"]
STEPS = ("simulate", "stage0", "stage1", "aggregate")
ALPHAS = (0.1, 0.5, 1.0)


class LabJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: LabMode
    n_clients: int = Field(ge=5, le=20)
    attacker_ratio: float = Field(ge=0.1, le=0.6, description="0.1 to 0.6 in steps of 0.1.")
    dirichlet_alpha: float = Field(
        ge=0.1, le=1.0, description="One of 0.1 (high skew), 0.5, 1.0 (near IID)."
    )
    attack: Literal["backdoor", "noise", "sign_flip"]
    rounds: int = Field(ge=1, le=5)
    seed: int = Field(ge=0, le=2**31 - 1)

    @field_validator("dirichlet_alpha")
    @classmethod
    def _alpha(cls, v: float) -> float:
        for allowed in ALPHAS:
            if math.isclose(v, allowed):
                return allowed
        raise ValueError("dirichlet_alpha must be one of 0.1, 0.5, 1.0")

    @field_validator("attacker_ratio")
    @classmethod
    def _step(cls, v: float) -> float:
        tenths = round(v * 10)
        if not math.isclose(v * 10, tenths, abs_tol=1e-9):
            raise ValueError("attacker_ratio must be a multiple of 0.1")
        return tenths / 10


class LabJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    request: LabJobRequest
    status: LabStatus
    progress: float = Field(ge=0.0, le=1.0)
    step: str | None = Field(description="Current step: simulate, stage0, stage1 or aggregate.")
    log_tail: list[str] = Field(description="Last 200 log lines.")
    experiment_id: str | None = Field(description="Result run id (lab--<job id>) once written.")
    created_utc: str
    finished_utc: str | None
    error: str | None
    summary: dict[str, int] | None = Field(description="Verdict counts over all rounds.")
    attempt: int = Field(
        default=1, ge=1, description="1, then +1 for each retry of an interrupted job."
    )


class LabJobList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[LabJob]
    running: str | None = Field(description="The job holding the lab slot (queued or running).")
