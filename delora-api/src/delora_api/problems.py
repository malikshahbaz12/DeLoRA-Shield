"""RFC 9457 problem details (``application/problem+json``) with the request id.

Every error the API returns has this shape; no stack traces or file system paths are sent.
``type`` is a URN, so it names the problem without pretending to be a resolvable document.
"""

from __future__ import annotations

import logging
import sqlite3
from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import exc as db_errors
from starlette.exceptions import HTTPException as StarletteHTTPException

from delora_api.readers import UnreadableError
from delora_api.schemas import Problem

PROBLEM_MEDIA_TYPE = "application/problem+json"
_URN = "urn:delora-shield:problem:"
log = logging.getLogger("delora.api")


class ProblemError(Exception):
    """Raise from a route to return a problem response."""

    def __init__(
        self, status: int, slug: str, detail: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.slug = slug
        self.detail = detail
        self.headers = headers or {}


def request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or "")


def problem_response(
    request: Request, status: int, slug: str, detail: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    rid = request_id(request)
    body = Problem(
        type=_URN + slug,
        title=HTTPStatus(status).phrase,
        status=status,
        detail=detail,
        instance=request.url.path,
        request_id=rid,
    )
    return JSONResponse(
        body.model_dump(),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers={**({"X-Request-ID": rid} if rid else {}), **(headers or {})} or None,
    )


_SLUGS = {
    404: "not-found",
    405: "method-not-allowed",
    400: "bad-request",
    401: "unauthenticated",
    403: "forbidden",
}


def removed() -> ProblemError:
    return ProblemError(404, "removed", "the files of this run were removed while they were read")


#: SQLite uses one error for states that pass and for wrong statements; these words mark the first
_SQLITE_PASSES = ("locked", "unable to open", "disk")
RETRY_AFTER_S = 5


def _passes(error: Exception) -> bool:
    """The database is away, starting, or has no connection free. A wrong statement never passes."""
    cause = getattr(error, "orig", None)
    if isinstance(cause, sqlite3.Error):
        return any(word in str(cause) for word in _SQLITE_PASSES)
    return True


def install(app: FastAPI, runs_root: Path) -> None:
    """``runs_root``: a file that is missing in there was removed with its run since the list of
    runs was read (a cancelled job, a clean-up). Any other missing file is a fault of the server."""

    async def on_problem(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, ProblemError)
        return problem_response(request, exc.status, exc.slug, exc.detail, exc.headers)

    async def on_http(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, StarletteHTTPException)
        slug = _SLUGS.get(exc.status_code, "http-error")
        detail = exc.detail if isinstance(exc.detail, str) else HTTPStatus(exc.status_code).phrase
        return problem_response(request, exc.status_code, slug, detail)

    async def on_validation(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, RequestValidationError)
        fields = ", ".join(".".join(str(p) for p in e.get("loc", ())) for e in exc.errors())
        return problem_response(request, 422, "validation", f"invalid request: {fields}")

    async def on_unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", extra={"request_id": request_id(request)})
        return problem_response(request, 500, "internal", "internal error; see the server log")

    async def on_missing_file(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, OSError)
        name = exc.filename
        if not isinstance(name, str | Path) or not Path(name).is_relative_to(runs_root):
            raise exc
        return await on_problem(request, removed())

    async def on_unreadable(request: Request, exc: Exception) -> JSONResponse:
        return problem_response(request, 500, "unreadable-artifact", str(exc))

    async def on_database(request: Request, exc: Exception) -> JSONResponse:
        if not _passes(exc):
            raise exc
        cause = getattr(exc, "orig", None) or exc
        log.warning(  # only the kind: the text can hold the address of the database
            "the database does not answer",
            extra={"request_id": request_id(request), "error": type(cause).__name__},
        )
        detail = "the database does not answer; try again in a few seconds"
        again = {"Retry-After": str(RETRY_AFTER_S)}
        return problem_response(request, 503, "database-unreachable", detail, again)

    app.add_exception_handler(ProblemError, on_problem)
    app.add_exception_handler(db_errors.OperationalError, on_database)
    app.add_exception_handler(db_errors.InterfaceError, on_database)
    app.add_exception_handler(db_errors.TimeoutError, on_database)
    app.add_exception_handler(UnreadableError, on_unreadable)
    app.add_exception_handler(StarletteHTTPException, on_http)
    app.add_exception_handler(RequestValidationError, on_validation)
    app.add_exception_handler(FileNotFoundError, on_missing_file)
    app.add_exception_handler(Exception, on_unhandled)
