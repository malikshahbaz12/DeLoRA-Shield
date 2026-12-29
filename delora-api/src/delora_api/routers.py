"""Routes under /api/v1, one router per resource. Handlers only delegate to :mod:`service`."""

from __future__ import annotations

import asyncio
from functools import partial
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, WebSocket, WebSocketDisconnect

from delora_api import (
    __version__,
    attacks,
    audit_log,
    capabilities,
    chain,
    lineage,
    projection,
    service,
    settlement,
)
from delora_api import results as results_mod
from delora_api.at_work import at_work
from delora_api.auth.audit import created
from delora_api.events.broadcaster import Broadcaster, Event
from delora_api.index import RunIndex
from delora_api.inputs import MOST, FileName, RowNumber, ShortText, StoredName
from delora_api.lab.manager import LabManager
from delora_api.lab.models import LabJob, LabJobList, LabJobRequest
from delora_api.probe import ProbeJob, ProbeList, ProbeManager, ProbeRequest
from delora_api.problems import PLAIN, ProblemError
from delora_api.schemas import (
    AuditPage,
    ChainRoundDetail,
    ChainRoundPage,
    ChainSlashes,
    ChainStatus,
    ClientHistory,
    ClientList,
    ExperimentList,
    Health,
    PolicyDetail,
    PolicyList,
    Problem,
    Projection,
    Results,
    RoundDetail,
    RoundEvaluation,
    RoundLineage,
    RoundList,
    RunAttacks,
    SystemInfo,
)
from delora_api.settings import Settings
from delora_common.schemas import Verdict

PREFIX = "/api/v1"


def _none(*what: str) -> dict[int | str, dict[str, Any]]:
    """The 404 of a route; each part names what is not there and its problem type."""
    return {404: {"model": Problem, "description": f"{', or '.join(what)}."}}


_RUN = "Unknown run (unknown-experiment)"
_ROUND = "unknown round (unknown-round, round-result-missing)"
_GONE = "its files were removed while they were read (removed)"
_NO_AUDIT = "the run has no audit log (audit-missing)"
_NO_TRUTH = "the run has no ground truth (evaluation-unavailable)"
#: Verdicts are shown only when both files that hold them say the same.
_DISAGREE: dict[int | str, dict[str, Any]] = {
    409: {
        "model": Problem,
        "description": "The audit log and round_result.json disagree (audit-mismatch).",
    }
}


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def _index(request: Request) -> RunIndex:
    i: RunIndex = request.app.state.index
    return i


health = APIRouter(prefix=PREFIX, tags=["health"])
system = APIRouter(prefix=PREFIX, tags=["system"])
experiments = APIRouter(prefix=PREFIX, tags=["experiments"])
rounds = APIRouter(prefix=PREFIX, tags=["rounds"])
clients = APIRouter(prefix=PREFIX, tags=["clients"])


@health.get("/health", response_model=Health, operation_id="getHealth")
def get_health(request: Request) -> Health:
    return Health(
        status="ok",
        api_version=__version__,
        runs_dir_readable=_index(request).root.is_dir(),
    )


@system.get("/system", response_model=SystemInfo, operation_id="getSystem")
def get_system(request: Request) -> SystemInfo:
    return service.system_info(_settings(request), _index(request), request.app.state.db)


@experiments.get("/experiments", response_model=ExperimentList, operation_id="listExperiments")
def list_experiments(request: Request) -> ExperimentList:
    return service.experiments(_index(request))


@rounds.get(
    "/experiments/{experiment_id}/rounds",
    response_model=RoundList,
    responses=_none(_RUN, _GONE),
    operation_id="listRounds",
)
def list_rounds(request: Request, experiment_id: FileName) -> RoundList:
    return service.rounds(_index(request), experiment_id)


@rounds.get(
    "/experiments/{experiment_id}/rounds/{round_id}",
    response_model=RoundDetail,
    responses=_none(_RUN, _ROUND, _GONE),
    operation_id="getRound",
)
def get_round(request: Request, experiment_id: FileName, round_id: FileName) -> RoundDetail:
    return service.round_detail(_index(request), experiment_id, round_id)


@rounds.get(
    "/experiments/{experiment_id}/rounds/{round_id}/lineage",
    response_model=RoundLineage,
    responses={**_none(_RUN, _ROUND, _GONE), **_DISAGREE},
    operation_id="getRoundLineage",
    summary="How the round's model was made: open-source model, nodes, new adapter (IF-API-22)",
)
def get_round_lineage(
    request: Request, experiment_id: FileName, round_id: FileName
) -> RoundLineage:
    state = request.app.state
    return lineage.round_lineage(
        _index(request),
        experiment_id,
        round_id,
        state.studio.measured(experiment_id),
        partial(at_work, state.lab),
    )


@clients.get(
    "/experiments/{experiment_id}/rounds/{round_id}/clients",
    response_model=ClientList,
    responses={
        **_none(_RUN, _ROUND, _NO_AUDIT, _GONE),
        **_DISAGREE,
    },
    operation_id="listClients",
)
def list_clients(request: Request, experiment_id: FileName, round_id: FileName) -> ClientList:
    return service.clients(_index(request), experiment_id, round_id)


projections = APIRouter(prefix=PREFIX, tags=["projection"])
history = APIRouter(prefix=PREFIX, tags=["clients"])
audit = APIRouter(prefix=PREFIX, tags=["audit"])
policies = APIRouter(prefix=PREFIX, tags=["policies"])
results = APIRouter(prefix=PREFIX, tags=["results"])
evaluation = APIRouter(prefix=PREFIX, tags=["evaluation"])
_UNPROCESSABLE: dict[int | str, dict[str, Any]] = {
    422: {
        "model": Problem,
        "description": "No projection is possible for this run (projection-unsupported, too-few-clients).",
    }
}


@projections.get(
    "/experiments/{experiment_id}/rounds/{round_id}/projection",
    response_model=Projection,
    responses={
        **_none(_RUN, _ROUND, _NO_AUDIT, "an update is missing (update-missing)", _GONE),
        **_DISAGREE,
        **_UNPROCESSABLE,
    },
    operation_id="getProjection",
)
def get_projection(request: Request, experiment_id: FileName, round_id: FileName) -> Projection:
    return projection.projection(_index(request), experiment_id, round_id)


@history.get(
    "/experiments/{experiment_id}/clients/{client_id}/history",
    response_model=ClientHistory,
    responses=_none(_RUN, "unknown client (unknown-client)", _GONE),
    operation_id="getClientHistory",
)
def get_history(request: Request, experiment_id: FileName, client_id: FileName) -> ClientHistory:
    return service.history(_index(request), experiment_id, client_id)


def _audit_filter(
    verdict: Verdict | None = None,
    client_id: str | None = Query(None, max_length=255, pattern=PLAIN),
    round: str | None = Query(None, max_length=255, pattern=PLAIN),
    reason_code: str | None = Query(
        None, max_length=64, pattern=PLAIN, description="e.g. S1:SKEW_PROJECTED_PEER"
    ),
    policy: str | None = Query(
        None, max_length=32, pattern=PLAIN, description="A policy version, e.g. 0.3.0"
    ),
    scoring: Literal["all", "current"] = Query(
        "all",
        description="current: only the records the rounds' results count, without the earlier "
        "scorings of the same rounds.",
    ),
) -> audit_log.AuditFilter:
    return audit_log.AuditFilter(
        verdict=verdict.value if verdict else None,
        client_id=client_id,
        round_id=round,
        reason=reason_code,
        policy=policy,
        current_only=scoring == "current",
    )


@audit.get(
    "/experiments/{experiment_id}/audit",
    response_model=AuditPage,
    responses=_none(_RUN, _NO_AUDIT, _GONE),
    operation_id="listAudit",
)
def list_audit(
    request: Request,
    experiment_id: FileName,
    wanted: Annotated[audit_log.AuditFilter, Depends(_audit_filter)],
    cursor: int = Query(
        0, ge=0, le=MOST, description="Line offset; use next_cursor of the last page."
    ),
    limit: int = Query(50, ge=1, le=audit_log.MAX_LIMIT),
    order: Literal["asc", "desc"] = Query(
        "asc",
        description="desc: newest record first; `cursor` then means the records before that line, "
        "and 0 starts at the end of the log.",
    ),
) -> AuditPage:
    return audit_log.page(
        _index(request),
        experiment_id,
        wanted,
        cursor=cursor,
        limit=limit,
        newest_first=order == "desc",
    )


@audit.get(
    "/experiments/{experiment_id}/audit/export",
    operation_id="exportAudit",
    summary="Every audit record that matches the filters, as CSV or JSONL (IF-API-23)",
    response_class=Response,
    responses={
        **_none(_RUN, _NO_AUDIT, _GONE),
        200: {
            "content": {
                "text/csv": {"schema": {"type": "string"}},
                "application/x-ndjson": {"schema": {"type": "string"}},
            },
            "description": "The records as an attachment.",
        },
        422: {"model": Problem, "description": "A column that does not exist (unknown-column)."},
    },
)
def export_audit(
    request: Request,
    experiment_id: FileName,
    wanted: Annotated[audit_log.AuditFilter, Depends(_audit_filter)],
    format: Literal["csv", "jsonl"] = Query(
        "csv",
        description="csv: the columns asked for. jsonl: each record as the firewall wrote it.",
    ),
    columns: str | None = Query(
        None,
        max_length=200,
        description="CSV columns in the wanted order, separated by commas; all when left out. "
        f"Known: {', '.join(audit_log.COLUMNS)}.",
    ),
    order: Literal["asc", "desc"] = Query("asc", description="desc: newest record first."),
) -> Response:
    name, text = audit_log.export(
        _index(request),
        experiment_id,
        wanted,
        fmt=format,
        names=audit_log.columns(columns),
        newest_first=order == "desc",
    )
    return Response(
        text,
        media_type="text/csv" if format == "csv" else "application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@policies.get("/policies", response_model=PolicyList, operation_id="listPolicies")
def list_policies(request: Request) -> PolicyList:
    return service.policies(_settings(request), _index(request))


@policies.get(
    "/policies/{version}",
    response_model=PolicyDetail,
    responses=_none("Unknown policy (unknown-policy)"),
    operation_id="getPolicy",
)
def get_policy(request: Request, version: ShortText) -> PolicyDetail:
    return service.policy_detail(_settings(request), _index(request), version)


@results.get("/results", response_model=Results, operation_id="getResults")
def get_results(request: Request) -> Results:
    s = _settings(request)
    return _index(request).shared(
        "results",
        lambda _: results_mod.results(s.runs_root(), s.policies_root(), s.gates_file()),
    )


@evaluation.get(
    "/experiments/{experiment_id}/rounds/{round_id}/evaluation",
    response_model=RoundEvaluation,
    responses={**_none(_RUN, _ROUND, _NO_AUDIT, _NO_TRUTH, _GONE), **_DISAGREE},
    operation_id="getEvaluation",
    summary="Simulation ground truth overlay (simulated runs only, ADR-006)",
)
def get_evaluation(
    request: Request, experiment_id: FileName, round_id: FileName
) -> RoundEvaluation:
    return service.evaluation(_index(request), experiment_id, round_id)


@evaluation.get(
    "/runs/{run_id}/attacks",
    response_model=RunAttacks,
    responses={**_none(_RUN, _GONE), **_DISAGREE},
    operation_id="getRunAttacks",
    summary="Attack monitor: verdicts, suspected and actual attacks per round (IF-API-21)",
)
def get_run_attacks(request: Request, run_id: FileName) -> RunAttacks:
    """``run_id`` is the experiment id of the run list. Ground truth as in getEvaluation."""
    return attacks.run_attacks(
        _index(request),
        run_id,
        request.app.state.studio.attack_truth(run_id),
        settlement.run_stake(request.app.state.db, run_id),
    )


_BASE = (
    health,
    system,
    experiments,
    rounds,
    clients,
    projections,
    history,
    audit,
    policies,
    results,
    evaluation,
)


# ---------------------------------------------------------------- I-15

lab = APIRouter(prefix=PREFIX, tags=["lab"])
chain_router = APIRouter(prefix=PREFIX, tags=["chain"])
ws = APIRouter(prefix=PREFIX, tags=["events"])
LAB_DISABLED = (
    "The Detection Lab is disabled. Start the API with DELORA_LAB_ENABLED=1 to enable it, "
    "e.g. `DELORA_LAB_ENABLED=1 make api`."
)
_LAB_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: {
        "model": Problem,
        "description": "The lab is off; the detail says how to enable it (lab-disabled).",
    },
    404: {"model": Problem, "description": "Unknown job (unknown-job)."},
}


def _lab(request: Request) -> LabManager:
    if not _settings(request).LAB_ENABLED:
        raise ProblemError(403, "lab-disabled", LAB_DISABLED)
    m: LabManager = request.app.state.lab
    return m


@lab.post(
    "/lab/jobs",
    response_model=LabJob,
    status_code=202,
    responses={
        **_LAB_RESPONSES,
        409: {
            "model": Problem,
            "description": "A lab run is already in progress; the detail names it (lab-busy).",
        },
        422: {
            "model": Problem,
            "description": "A real run whose model needs a GPU this host lacks (model-needs-gpu; such runs are"
            " imported, ADR-018).",
        },
    },
    operation_id="createLabJob",
)
def create_lab_job(request: Request, body: LabJobRequest) -> LabJob:
    return created(request, _lab(request).submit(body))


@lab.get(
    "/lab/jobs", response_model=LabJobList, responses=_LAB_RESPONSES, operation_id="listLabJobs"
)
def list_lab_jobs(request: Request) -> LabJobList:
    return _lab(request).list_jobs()


@lab.get(
    "/lab/jobs/{job_id}", response_model=LabJob, responses=_LAB_RESPONSES, operation_id="getLabJob"
)
def get_lab_job(request: Request, job_id: ShortText) -> LabJob:
    return _lab(request).get(job_id)


@lab.delete(
    "/lab/jobs/{job_id}",
    response_model=LabJob,
    responses=_LAB_RESPONSES,
    operation_id="cancelLabJob",
)
async def cancel_lab_job(request: Request, job_id: ShortText) -> LabJob:
    return await _lab(request).cancel(job_id)


@lab.post(
    "/lab/jobs/{job_id}/retry",
    response_model=LabJob,
    status_code=202,
    responses={
        **_LAB_RESPONSES,
        409: {
            "model": Problem,
            "description": "Only an interrupted job can be retried (not-retryable), or another lab run is in"
            " progress (lab-busy).",
        },
    },
    operation_id="retryLabJob",
)
def retry_lab_job(request: Request, job_id: ShortText) -> LabJob:
    """Queue an interrupted job again (its worker died or stopped). Attempt counts up."""
    return _lab(request).retry(job_id)


capabilities_router = APIRouter(prefix=PREFIX, tags=["system"])


@capabilities_router.get(
    "/capabilities", response_model=capabilities.Capabilities, operation_id="getCapabilities"
)
def get_capabilities(request: Request) -> capabilities.Capabilities:
    """What this deployment can do: firewall stages (Stage 2 only if the engine reports it),
    attacks with parameter schemas, aggregators, run modes, lab and studio, auth and chain."""
    settings = _settings(request)
    m: LabManager = request.app.state.lab
    return capabilities.build(settings, worker_online=m.worker_online(), db=request.app.state.db)


@chain_router.get("/chain/status", response_model=ChainStatus, operation_id="getChainStatus")
def get_chain_status(request: Request) -> ChainStatus:
    """The contracts in use, their rules and the state of the bridge. No chain is asked."""
    return chain.status(_settings(request), request.app.state.db)


@chain_router.get(
    "/chain/rounds",
    response_model=ChainRoundPage,
    operation_id="listChainRounds",
    summary="Rounds that the bridge settles, newest first (IF-API-25)",
)
def list_chain_rounds(
    request: Request,
    run_id: StoredName | None = None,
    cursor: RowNumber = 0,
    limit: Annotated[int, Query(ge=1, le=settlement.MAX_LIMIT)] = 50,
) -> ChainRoundPage:
    """Only of the contracts that were seen last. Phases, counts and deadlines come from confirmed
    events; ``status`` says where the bridge stands."""
    return settlement.rounds(request.app.state.db, run_id, cursor, limit)


@chain_router.get(
    "/chain/rounds/{run_id}/{round_id}",
    response_model=ChainRoundDetail,
    responses=_none("The bridge has not settled this round (chain-round-not-found)"),
    operation_id="getChainRound",
    summary="One round on the chain: clients, evidence, events and transactions (IF-API-25)",
)
def get_chain_round(request: Request, run_id: StoredName, round_id: StoredName) -> ChainRoundDetail:
    """``evidence.table`` is the text whose keccak256 the reporter put on the chain."""
    return settlement.round_detail(request.app.state.db, run_id, round_id)


@chain_router.get(
    "/chain/slashes",
    response_model=ChainSlashes,
    operation_id="listChainSlashes",
    summary="Slashed stake: who lost what, what was burned and who got the rest (IF-API-25)",
)
def list_chain_slashes(request: Request, run_id: StoredName | None = None) -> ChainSlashes:
    """Stakes before and after each slash, from the vault's own events. Amounts are DLORA."""
    return settlement.slashes(request.app.state.db, run_id)


async def _send_events(
    websocket: WebSocket, events: Broadcaster, queue: asyncio.Queue[Event], last: int
) -> None:
    """Send what came after ``last``, then every new event, until the broadcaster drops the
    client because it reads too slowly."""
    missed = events.since(last)
    if missed is None:
        missed = [events.resync("since_seq is outside the replay buffer; refetch")]
    for ev in missed:
        await websocket.send_text(ev.text)
        last = ev.seq
    while events.subscribed(queue) or not queue.empty():
        ev = await queue.get()
        if ev.seq > last:
            await websocket.send_text(ev.text)
            last = ev.seq
    await websocket.close(code=1013, reason="too slow, connect again")


@ws.websocket("/ws/events")
async def events_ws(websocket: WebSocket, since_seq: int | None = None) -> None:
    """Live events (TELEMETRY_EVENTS.md). ``since_seq`` replays missed events, or sends one
    ``resync`` event when they are no longer in the 500-event buffer."""
    events: Broadcaster = websocket.app.state.events
    await websocket.accept()
    queue = events.subscribe()  # subscribe first: nothing published during replay is lost
    last = events.seq if since_seq is None else since_seq
    try:
        async with asyncio.TaskGroup() as tasks:
            sender = tasks.create_task(_send_events(websocket, events, queue, last))
            # The client sends nothing. Reading is how the API learns that it has gone: without it
            # this handler would stay until the next event, and a stopping API would wait for it.
            while (await websocket.receive())["type"] != "websocket.disconnect":
                pass
            sender.cancel()
    except* WebSocketDisconnect:
        pass
    finally:
        events.unsubscribe(queue)


probes = APIRouter(prefix=PREFIX, tags=["probes"])
_PROBE_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: {
        "model": Problem,
        "description": "The lab is off; the detail says how to enable it (lab-disabled).",
    },
    404: {
        "model": Problem,
        "description": "Unknown run (unknown-experiment) or probe (unknown-job).",
    },
}


def _probes(request: Request) -> ProbeManager:
    return ProbeManager(_lab(request), _index(request))


@probes.post(
    "/experiments/{experiment_id}/probes",
    response_model=ProbeJob,
    status_code=202,
    responses={
        **_PROBE_RESPONSES,
        409: {
            "model": Problem,
            "description": "A probe is already queued or running (probe-busy).",
        },
        422: {
            "model": Problem,
            "description": "The run cannot be probed: not a causal-LM run (probe-unsupported),"
            " no saved global adapter for that round (probe-no-adapter), or the model's weights"
            " are not on this host (model-not-available).",
        },
    },
    operation_id="createProbe",
)
def create_probe(request: Request, experiment_id: FileName, body: ProbeRequest) -> ProbeJob:
    return created(request, _probes(request).submit(experiment_id, body))


@probes.get(
    "/experiments/{experiment_id}/probes",
    response_model=ProbeList,
    responses=_PROBE_RESPONSES,
    operation_id="listProbes",
)
def list_probes(request: Request, experiment_id: FileName) -> ProbeList:
    return _probes(request).list_for(experiment_id)


@probes.get(
    "/probes/{job_id}", response_model=ProbeJob, responses=_PROBE_RESPONSES, operation_id="getProbe"
)
def get_probe(request: Request, job_id: ShortText) -> ProbeJob:
    return _probes(request).get(job_id)


ALL: tuple[APIRouter, ...] = (*_BASE, capabilities_router, lab, probes, chain_router, ws)
