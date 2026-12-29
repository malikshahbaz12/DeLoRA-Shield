"""RFC 9457 problem details (``application/problem+json``) with the request id.

Every error the API returns has this shape; no stack traces or file system paths are sent.
``type`` is a URN, so it names the problem without pretending to be a resolvable document.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Sequence
from http import HTTPStatus
from pathlib import Path
from typing import Any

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
    413: "too-large",
}

SAID_PROBLEMS = 5
#: a text without control characters. It stands here because the sentence about it does
PLAIN = r"^[^\x00-\x1f\x7f-\x9f]*$"


def shown(value: Any, most: int = 80) -> str:
    """Something a caller sent, short enough and safe to be repeated in a sentence."""
    try:
        text = value if isinstance(value, str) else repr(value)
    except ValueError:  # a number of more digits than Python writes
        return "a very long number"
    text = text[: most + 1]
    text = "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)
    return text if len(text) <= most else f"{text[:most]}…"


def in_words(errors: Sequence[Any], prefix: str = "", whole: str = "the request") -> str:
    """The first problems that pydantic found, each with its place and never with the value."""
    said = []
    for e in errors[:SAID_PROBLEMS]:
        place = ".".join(shown(p) for p in e["loc"])
        if e["type"] == "string_pattern_mismatch" and e["ctx"]["pattern"] == PLAIN:
            what = "holds a character that cannot be seen"
        else:
            what = shown(e["msg"].removeprefix("Value error, "), 300)
        said.append(f"{prefix}{place}: {what}" if place else f"{whole}: {what}")
    more = len(errors) - SAID_PROBLEMS
    return "; ".join(said) + (f"; and {more} more" if more > 0 else "")


def _place(error: Any) -> tuple[Any, ...]:
    """Where a value stands, as its sender knows it: the name of the field."""
    part, *rest = error.get("loc") or ("body",)
    if error.get("type") == "json_invalid":
        return ()
    if part == "body":
        return tuple(rest)
    return (f"{'.'.join(map(str, rest))} (in the {'header' if part == 'header' else 'address'})",)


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
        errors: list[Any] = [{**e, "loc": _place(e)} for e in exc.errors()]
        return problem_response(request, 422, "validation", in_words(errors))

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
