"""App factory: ``create_app(settings)``. Run with ``make api`` (uvicorn, loopback only)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from delora_api import __version__, housekeeping, problems, routers, settlement
from delora_api.auth import audit
from delora_api.auth.deps import CSRF_HEADER, authorize
from delora_api.auth.ratelimit import (
    JOBS_PER_MINUTE,
    LOGIN_PER_MINUTE,
    WRONG_KEYS_PER_MINUTE,
    RateLimiter,
)
from delora_api.auth.router import router as auth_router
from delora_api.auth.service import AuthService, local_principal
from delora_api.bodies import BodyLimit
from delora_api.db import Database, utcnow
from delora_api.describe import describe_refusals
from delora_api.events import tailer
from delora_api.events.broadcaster import Broadcaster
from delora_api.hot import HotAnswers
from delora_api.index import RunIndex
from delora_api.lab.manager import LabManager
from delora_api.live.router import router as live_router
from delora_api.live.service import LiveService
from delora_api.names import LocalNames
from delora_api.ops.metrics import Metrics
from delora_api.ops.router import router as ops_router
from delora_api.ops.system import DiskMeter, error_buffer
from delora_api.settings import Settings
from delora_api.studio.router import router as studio_router
from delora_api.studio.service import StudioService
from delora_api.validation import ValidationService
from delora_api.validation import router as validation_router
from delora_common.logging_utils import get_logger, log_context, set_level

_INCOMING_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


#: sent with every response (I-33 task 4); a route may set its own Content-Security-Policy
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(),"
    " interest-cohort=()",
}
#: JSON and file responses run no script and load nothing
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
HSTS = "max-age=31536000; includeSubDomains"


class InsecureSettingsError(RuntimeError):
    """Server mode was asked to start with a missing or placeholder secret."""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    problems_found = settings.server_secret_problems()
    if problems_found:
        raise InsecureSettingsError(
            "refusing to start in server mode: "
            + "; ".join(problems_found)
            + " (see docs/ops/CONFIGURATION.md)"
        )
    server = settings.MODE == "server"
    set_level(settings.LOG_LEVEL)
    error_buffer()  # recent errors for the System page (I-34)
    index = RunIndex(settings.runs_root(), settings.INDEX_TTL_S)
    events = Broadcaster(size=500)
    db = Database(settings.DATABASE_URL)
    lab = LabManager(settings, events, on_runs_changed=index.invalidate, db=db)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        tasks = [
            asyncio.create_task(tailer.run(tailer.Tailer(index), events, settings.EVENTS_POLL_S)),
            # Job events written by delora_worker reach the WebSocket through the database.
            asyncio.create_task(lab.relay()),
            # So do those of the bridge (ADR-020).
            asyncio.create_task(settlement.relay(db, events, settings.JOB_EVENTS_POLL_S)),
        ]
        if server:  # in local mode nobody signs in
            tasks.append(asyncio.create_task(housekeeping.clear_up(_app.state.auth)))
        housekeeping.start_loading(settings)
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            # Lab jobs run in delora_worker and survive an API restart (I-27).
            db.dispose()

    app = FastAPI(
        lifespan=lifespan,
        title="DeLoRA-Shield API",
        version=__version__,
        summary="Read-only access to firewall run artifacts (Tier 4, read side).",
        # The interactive docs load scripts from a CDN and run inline code: local mode only.
        docs_url=None if server else "/api/docs",
        redoc_url=None,
        openapi_url=None if server else "/api/v1/openapi.json",
        dependencies=[Depends(authorize)],
    )
    app.state.settings = settings
    app.state.index = index
    app.state.events = events
    app.state.lab = lab
    app.state.db = db
    app.state.started_utc = utcnow()
    app.state.metrics = metrics = Metrics(db, settings, events)
    app.state.disk = DiskMeter(settings.runs_root())
    app.state.auth = AuthService(settings, db, ready=lab.ensure_ready)
    app.state.login_limiter = RateLimiter(LOGIN_PER_MINUTE)
    app.state.job_limiter = RateLimiter(JOBS_PER_MINUTE)
    app.state.key_limiter = RateLimiter(WRONG_KEYS_PER_MINUTE)
    app.state.live = LiveService(settings, db, ready=lab.ensure_ready)
    app.state.validation = ValidationService(db, index, ready=lab.ensure_ready)
    app.state.studio = StudioService(
        settings, db, events, ready=lab.ensure_ready, stage2=lambda: _stage2_available(settings)
    )
    access = get_logger("api.access")

    def new_request_id(incoming: str) -> str:
        return incoming if _INCOMING_ID.match(incoming) else uuid.uuid4().hex

    def note(
        method: str, path: str, rid: str, route: str, status: int, start: float, who: Any
    ) -> None:
        elapsed = time.perf_counter() - start
        metrics.observe_request(method, route, status, elapsed)
        access.log(
            # 503 is a state (not ready, schema outdated), not a fault of this request
            logging.INFO if status < 500 else logging.WARNING if status == 503 else logging.ERROR,
            "request",
            extra={
                "request_id": rid,
                "method": method,
                "path": path,
                "status": status,
                "duration_ms": round(elapsed * 1000.0, 2),
                "user_id": (who.user_id or who.username) if who else None,
            },
        )

    app.add_middleware(BodyLimit)  # the first one added stands behind the others

    @app.middleware("http")
    async def request_id_and_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = new_request_id(request.headers.get("x-request-id", ""))
        request.state.request_id = rid
        start = time.perf_counter()
        status = 500
        try:
            with log_context(request_id=rid):  # handlers' log lines carry it too (I-34)
                response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            for name, value in SECURITY_HEADERS.items():
                response.headers.setdefault(name, value)
            if not request.url.path.startswith("/api/docs"):
                response.headers.setdefault("Content-Security-Policy", API_CSP)
            response.headers.setdefault("Cache-Control", "no-store")
            if server:
                response.headers.setdefault("Strict-Transport-Security", HSTS)
            await audit.record_after(request, status)
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", None) or "unmatched"
            principal = getattr(request.state, "principal", None)
            note(request.method, request.url.path, rid, route, status, start, principal)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID", CSRF_HEADER],
        allow_credentials=True,
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(  # the last one added stands in front of the others
        HotAnswers,
        state=app.state,
        request_id=new_request_id,
        done=lambda scope, rid, route, start, who: note(
            "GET", scope["path"], rid, route, 200, start, who or local_principal()
        ),
    )
    if not server:
        app.add_middleware(
            LocalNames,
            names=settings.LOCAL_NAMES,
            headers={
                **SECURITY_HEADERS,
                "Content-Security-Policy": API_CSP,
                "Cache-Control": "no-store",
            },
            request_id=new_request_id,
            note=note,
        )
    problems.install(app, settings.runs_root())
    for router in routers.ALL:
        app.include_router(router)
    app.include_router(studio_router)
    app.include_router(live_router)
    app.include_router(validation_router)
    app.include_router(auth_router)
    app.include_router(ops_router)
    describe_refusals(app)
    return app


def _stage2_available(settings: Settings) -> bool:
    """Stage 2 runs in Studio sessions: the engine implements it AND the active policy has a
    ``stage2`` block (ADR-019); otherwise a preset that needs it would claim a defence that
    never runs."""
    from delora_common.policy import load_policy
    from delora_engine.capabilities import stage_available

    if not stage_available("stage2"):
        return False
    try:
        policy = load_policy((settings.policies_root() / settings.ACTIVE_POLICY).resolve())
    except (OSError, ValueError):
        return False
    return policy.stage2 is not None
