"""App factory: ``create_app(settings)``. Run with ``make api`` (uvicorn, loopback only)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from delora_api import __version__, problems, routers
from delora_api.events import tailer
from delora_api.events.broadcaster import Broadcaster
from delora_api.index import RunIndex
from delora_api.lab.manager import LabManager
from delora_api.settings import Settings
from delora_common.logging_utils import get_logger

_INCOMING_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    index = RunIndex(settings.runs_root(), settings.INDEX_TTL_S)
    events = Broadcaster(size=500)
    lab = LabManager(settings, events, on_runs_changed=index.invalidate)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(tailer.run(tailer.Tailer(index), events, settings.EVENTS_POLL_S))
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            await lab.shutdown()

    app = FastAPI(
        lifespan=lifespan,
        title="DeLoRA-Shield API",
        version=__version__,
        summary="Read-only access to firewall run artifacts (Tier 4, read side).",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    app.state.settings = settings
    app.state.index = index
    app.state.events = events
    app.state.lab = lab
    access = get_logger("api.access")

    @app.middleware("http")
    async def request_id_and_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _INCOMING_ID.match(incoming) else uuid.uuid4().hex
        request.state.request_id = rid
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            access.log(
                logging.INFO if status < 500 else logging.ERROR,
                "request",
                extra={
                    "request_id": rid,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000.0, 2),
                },
            )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    problems.install(app)
    for router in routers.ALL:
        app.include_router(router)
    return app
