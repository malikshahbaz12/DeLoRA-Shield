"""Operations routes (I-34): liveness, readiness, Prometheus metrics, the Admin System page."""

from __future__ import annotations

import contextlib
import hmac

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from delora_api.ops.health import Liveness, Readiness, readiness
from delora_api.ops.metrics import Metrics
from delora_api.ops.system import SystemStatus, system_status
from delora_api.problems import ProblemError
from delora_api.schemas import Problem

router = APIRouter(tags=["operations"])


def _prepare_database(request: Request) -> None:
    """Local mode migrates on first use; server mode only reports an old schema."""
    with contextlib.suppress(ProblemError):
        request.app.state.lab.ensure_ready()


@router.get(
    "/api/v1/healthz",
    operation_id="getHealthz",
    response_model=Liveness,
    summary="Liveness: the process answers",
)
def get_healthz() -> Liveness:
    return Liveness(status="ok")


@router.get(
    "/api/v1/readyz",
    operation_id="getReadyz",
    response_model=Readiness,
    summary="Readiness: database at head, a worker online (when needed), RUNS_DIR writable",
    responses={503: {"model": Readiness, "description": "Not ready; see the failed checks."}},
)
def get_readyz(request: Request) -> Response:
    _prepare_database(request)
    ready = readiness(request.app.state.db, request.app.state.settings)
    return JSONResponse(ready.model_dump(), status_code=200 if ready.status == "ready" else 503)


@router.get(
    "/metrics",
    operation_id="getMetrics",
    summary="Prometheus metrics (server mode: bearer DELORA_METRICS_TOKEN)",
    response_class=Response,
    responses={
        200: {
            "content": {"text/plain": {"schema": {"type": "string"}}},
            "description": "Prometheus text exposition format 0.0.4.",
        },
        401: {
            "model": Problem,
            "description": "Server mode: missing or wrong bearer token (unauthenticated).",
        },
        404: {
            "model": Problem,
            "description": "Server mode without DELORA_METRICS_TOKEN (not-found).",
        },
    },
)
def get_metrics(request: Request) -> Response:
    settings = request.app.state.settings
    if settings.MODE == "server":
        token = settings.METRICS_TOKEN.get_secret_value() if settings.METRICS_TOKEN else None
        if token is None:
            raise ProblemError(404, "not-found", "metrics are off: DELORA_METRICS_TOKEN is not set")
        given = request.headers.get("authorization", "")
        scheme, _, value = given.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(
            value.strip().encode(), token.encode()
        ):
            raise ProblemError(
                401,
                "unauthenticated",
                "send Authorization: Bearer <DELORA_METRICS_TOKEN>",
                headers={"WWW-Authenticate": "Bearer"},
            )
    metrics: Metrics = request.app.state.metrics
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)


@router.get(
    "/api/v1/admin/system",
    operation_id="getSystemStatus",
    response_model=SystemStatus,
    summary="Versions, uptime, readiness, queue, workers, disk use, recent errors (Admin)",
)
def get_system_status(request: Request) -> SystemStatus:
    _prepare_database(request)
    st = request.app.state
    return system_status(st.db, st.settings, st.started_utc, st.disk)
