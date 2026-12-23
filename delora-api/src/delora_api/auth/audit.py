"""The user action audit for ordinary routes (I-33 task 3).

Sign-in, sign-out, failed sign-ins, lockouts and user changes are written by ``AuthService``
itself. Every other audited action is listed in ``AUDITED`` by operation id and recorded by the
API's request middleware after a successful response (status below 400), with the user, time,
client address, request id, the route's path parameters as the target and, for an export, the
format and the filters. A route that creates something names the new id with ``created``.

This log is separate from the firewall's ``audit.jsonl``: it records what people did in the
console, never firewall verdicts, and it holds no designated roles.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Final, TypeVar

from fastapi.routing import APIRoute
from starlette.requests import Request

from delora_api.auth.deps import client_ip
from delora_api.auth.service import AuthService, Principal
from delora_api.problems import request_id

log = logging.getLogger("delora.api.audit")

AUDITED: Final[dict[str, str]] = {
    # quick runs
    "createLabJob": "lab.job_created",
    "cancelLabJob": "lab.job_cancelled",
    "retryLabJob": "lab.job_retried",
    "createProbe": "probe.created",
    # scenarios
    "instantiateStudioPreset": "studio.scenario_created",
    "createScenario": "studio.scenario_created",
    "importScenario": "studio.scenario_imported",
    "reimportScenario": "studio.scenario_reimported",
    "patchScenario": "studio.scenario_changed",
    "deleteScenario": "studio.scenario_deleted",
    "duplicateScenario": "studio.scenario_created",
    "addScenarioNode": "studio.node_added",
    "bulkAddScenarioNodes": "studio.node_added",
    "patchScenarioNode": "studio.node_changed",
    "deleteScenarioNode": "studio.node_removed",
    # sessions
    "startStudioSession": "studio.session_started",
    "stepStudioSession": "studio.session_run",
    "runStudioSession": "studio.session_run",
    "resumeStudioSession": "studio.session_run",
    "pauseStudioSession": "studio.session_paused",
    "stopStudioSession": "studio.session_stopped",
    "addSessionNode": "studio.node_added",
    "bulkAddSessionNodes": "studio.node_added",
    "patchSessionNode": "studio.node_changed",
    "deleteSessionNode": "studio.node_removed",
    "createComparison": "studio.comparison_started",
    "stopComparison": "studio.comparison_stopped",
    # live runs
    "createLiveRun": "live.run_created",
    "addLiveNode": "live.node_added",
    "revokeLiveNode": "live.node_removed",
    "closeLiveRound": "live.round_closed",
    "stopLiveRun": "live.run_stopped",
    # exports
    "exportAudit": "export.audit_log",
    "exportScenario": "export.scenario",
    "exportSession": "export.session",
    "getSessionReport": "export.report",
    "exportUserActions": "export.user_actions",
}

#: query parameters of an export that say how the file is written, not what is in it
_HOW: Final = frozenset({"table", "format", "columns", "order"})

_T = TypeVar("_T")


def created(request: Request, obj: _T) -> _T:
    """Name the id of what this request created (for its audit line); returns ``obj``."""
    request.state.audit_created = getattr(obj, "id", None)
    return obj


def _filters(request: Request) -> dict[str, str]:
    """The filters an export was asked for. Only those its route reads: a misspelt one changed
    nothing, so the log must not claim it did."""
    route = request.scope.get("route")
    todo = [route.dependant] if isinstance(route, APIRoute) else []
    known: set[str] = set()
    while todo:
        d = todo.pop()
        known |= {p.alias for p in d.query_params}
        todo += d.dependencies
    asked = request.query_params
    return {k: asked[k] for k in asked if k in known - _HOW and asked[k] != ""}


async def record_after(request: Request, status: int) -> None:
    op: str | None = getattr(request.state, "operation", None)
    action = AUDITED.get(op or "")
    principal: Principal | None = getattr(request.state, "principal", None)
    if action is None or principal is None or status >= 400:
        return
    params: dict[str, Any] = dict(request.path_params)
    target = ", ".join(f"{k}={v}" for k, v in params.items()) or None
    new_id = getattr(request.state, "audit_created", None)
    detail: dict[str, Any] = {}
    if new_id:
        detail["created"] = new_id
        target = target or str(new_id)
    for key in ("table", "format"):
        if key in request.query_params:
            detail[key] = request.query_params[key]
    if action.startswith("export.") and (filters := _filters(request)):
        detail["filters"] = filters
    auth: AuthService = request.app.state.auth
    try:
        await asyncio.to_thread(
            auth.record,
            action,
            principal,
            target,
            detail,
            ip=client_ip(request),
            request_id=request_id(request),
        )
    except Exception:  # the action happened; a failed audit write is logged, not raised
        log.exception("user action audit write failed", extra={"action": action})
