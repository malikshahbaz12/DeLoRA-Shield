"""Payload model per event type: the source of the JSON Schemas in TELEMETRY_EVENTS.md.

``python -m delora_api.events.payloads`` prints the schema section of that document; a test
validates every event the tailer and the lab emit against these models.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _P(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoundStarted(_P):
    n_clients: int | None = Field(default=None, description="Lab runs only.")


class ClientValidated(_P):
    client_id: str
    passed: bool = Field(description="Stage 0 passed.")


class Stage1Completed(_P):
    ran: bool | None = Field(default=None, description="Lab runs: Stage 1 ran (enough clients).")
    spectral_ratio: float | None
    stage1_ms: float | None
    triggered: bool | None = None
    threshold: float | None = None
    statistic: str | None = None


class VerdictIssued(_P):
    client_id: str
    verdict: str
    stage: str
    reasons: list[str]
    run_tag: str | None = None


class RoundCompleted(_P):
    verdict_counts: dict[str, int] | None
    run_tag: str | None = None


class RoundAggregated(_P):
    artifact: str = Field(description="The round's merged adapter, relative to the round folder.")


class RoundMeasured(_P):
    cta: float | None = Field(description="Clean test accuracy of the model the round made.")
    asr: float | None = Field(description="Attack success rate of the model the round made.")


class ResultsUpdated(_P):
    results_file: str = Field(description="Relative to RUNS_DIR.")


class LabJobProgress(_P):
    job_id: str
    progress: float = Field(ge=0, le=1)
    step: str = Field(description="simulate | stage0 | stage1 | aggregate")
    message: str


class LabJobFinished(_P):
    job_id: str
    status: str = Field(description="succeeded | failed | cancelled | interrupted")
    summary: dict[str, int] | None
    error: str | None
    experiment_id: str | None


class ChainStatusChanged(_P):
    mode: str
    chain_id: int | None


class ChainRoundUpdated(_P):
    run_id: str
    round_id: str
    phase: str = Field(
        description="commit | reveal | verifying | finalized, or the bridge's status before the"
        " round is on the chain: queued | failed"
    )


class ChainSlashExecuted(_P):
    run_id: str | None = Field(description="Null for a round that no run here opened.")
    round_id: str | None
    attackers: int
    burned: str = Field(description="In wei (10^-18 DLORA), as text.")
    redistributed: str = Field(description="In wei (10^-18 DLORA), as text.")


class StudioSessionStarted(_P):
    session_id: str
    scenario_id: str | None
    name: str
    mode: str = Field(description="synthetic | real")
    rounds: int
    n_nodes: int


class StudioRoundCompleted(_P):
    session_id: str
    round_index: int
    verdict_counts: dict[str, int]
    merged: int = Field(description="Updates merged into the global adapter.")
    excluded: int
    wall_ms: float
    session_status: str
    current_round: int = Field(description="Rounds completed so far.")


class StudioNodeChanged(_P):
    session_id: str
    node_id: str
    applies_from_round: int = Field(description="Node edits take effect from the next round.")


class StudioSessionFinished(_P):
    session_id: str
    status: str = Field(description="finished | stopped | failed")
    rounds_completed: int
    error: str | None = None


class Resync(_P):
    reason: str
    latest_seq: int


PAYLOADS: dict[str, type[_P]] = {
    "round.started": RoundStarted,
    "client.validated": ClientValidated,
    "stage1.completed": Stage1Completed,
    "verdict.issued": VerdictIssued,
    "round.completed": RoundCompleted,
    "round.aggregated": RoundAggregated,
    "round.measured": RoundMeasured,
    "results.updated": ResultsUpdated,
    "lab.job.progress": LabJobProgress,
    "lab.job.finished": LabJobFinished,
    "chain.status.changed": ChainStatusChanged,
    "chain.round.updated": ChainRoundUpdated,
    "chain.slash.executed": ChainSlashExecuted,
    "studio.session.started": StudioSessionStarted,
    "studio.round.completed": StudioRoundCompleted,
    "studio.node.added": StudioNodeChanged,
    "studio.node.changed": StudioNodeChanged,
    "studio.node.removed": StudioNodeChanged,
    "studio.session.finished": StudioSessionFinished,
    "resync": Resync,
}


def validate(event: dict[str, Any]) -> None:
    PAYLOADS[event["type"]].model_validate(event["payload"])


def schema_markdown() -> str:
    from delora_api.events.broadcaster import Event

    out = [
        "### Envelope",
        "",
        "```json",
        json.dumps(Event.model_json_schema(), indent=1),
        "```",
        "",
    ]
    for name, model in PAYLOADS.items():
        out += [
            f"### `{name}` payload",
            "",
            "```json",
            json.dumps(model.model_json_schema(), indent=1),
            "```",
            "",
        ]
    return "\n".join(out)


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    print(schema_markdown())
