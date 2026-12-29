"""``authorize``: the one dependency every route runs first (I-33).

It finds the route's entry in ``roles.ROUTES`` (fail closed: an unlisted route is refused), then

- local mode: the caller is the local operator (Admin), no sign-in;
- server mode: the session cookie must name a live session whose user has at least the route's
  role (401 ``unauthenticated``, 403 ``forbidden``), and a request that changes something must
  carry that session's CSRF token in ``X-CSRF-Token`` (403 ``csrf-failed``).

The routes of a live run's nodes (``NODE``) accept a node's key as a bearer token, in both modes,
and no user (ADR-023). Those of the validators do the same with a validator's key (ADR-026).

In both modes a request that changes something and comes from a browser page on another origin
is refused (403 ``origin-not-allowed``), and job-creating routes are rate limited per user.
"""

from __future__ import annotations

import asyncio
import hmac
from urllib.parse import urlsplit

from fastapi import WebSocketException, status
from starlette.requests import HTTPConnection

from delora_api.auth.ratelimit import RateLimiter
from delora_api.auth.roles import (
    JOB_CREATING,
    NODE,
    PROBES,
    PUBLIC,
    ROUTES,
    SIGNED_IN,
    VALIDATOR,
    Role,
)
from delora_api.auth.service import AuthService, Principal, local_principal
from delora_api.problems import ProblemError
from delora_api.settings import Settings
from delora_common.logging_utils import bind

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "X-CSRF-Token"


def client_ip(conn: HTTPConnection) -> str | None:
    """The peer address (behind a reverse proxy, uvicorn's --proxy-headers sets it)."""
    return conn.client.host[:64] if conn.client else None  # a proxy passes on what it was told


def operation_of(conn: HTTPConnection) -> str | None:
    route = conn.scope.get("route")
    return getattr(route, "operation_id", None) or getattr(route, "name", None)


def origin_allowed(conn: HTTPConnection, settings: Settings) -> bool:
    """No Origin (not a browser page), the API's own origin, or a configured console origin."""
    origin = conn.headers.get("origin")
    if origin is None:
        return True
    if origin in settings.CORS_ORIGINS:
        return True
    parts = urlsplit(origin)
    host = conn.headers.get("host", "")
    return bool(parts.netloc) and parts.netloc == host


def _refuse(conn: HTTPConnection, status_code: int, slug: str, detail: str) -> Exception:
    if conn.scope["type"] == "websocket":
        return WebSocketException(code=status.WS_1008_POLICY_VIOLATION, reason=slug)
    return ProblemError(status_code, slug, detail)


async def _authorize_key(conn: HTTPConnection, need: str) -> None:
    """The caller is the node or the validator whose key it holds. A browser sends no such header by itself, so
    there is nothing here for another site to misuse."""
    scheme, _, key = conn.headers.get("authorization", "").partition(" ")
    challenge = {"WWW-Authenticate": "Bearer"}
    if scheme.lower() != "bearer" or not key.strip():
        raise ProblemError(
            401, "unauthenticated", f"send the {need}'s key as a bearer token", challenge
        )
    state = conn.app.state
    find = state.live.node_for_key if need == NODE else state.validation.for_key
    who = await asyncio.to_thread(find, key.strip())
    if who is None:
        wait = conn.app.state.key_limiter.hit(client_ip(conn) or "unknown")
        if wait:
            raise ProblemError(
                429,
                "rate-limited",
                f"too many wrong keys; try again in {int(wait)} s",
                headers={"Retry-After": str(int(wait))},
            )
        raise ProblemError(
            401, f"unknown-{need}-key", "this key is wrong or was withdrawn", challenge
        )
    setattr(conn.state, need, who)


async def authorize(conn: HTTPConnection) -> None:
    settings: Settings = conn.app.state.settings
    auth: AuthService = conn.app.state.auth
    op = operation_of(conn)
    need = ROUTES.get(op or "")
    if need is None:
        raise _refuse(conn, 403, "forbidden", "this route is not in the access table")
    is_ws = conn.scope["type"] == "websocket"
    method = "GET" if is_ws else conn.scope.get("method", "GET")
    changes = method not in SAFE_METHODS

    principal: Principal | None
    if need in (NODE, VALIDATOR):
        conn.state.principal = None
        conn.state.operation = op
        if changes and not origin_allowed(conn, settings):
            raise _refuse(conn, 403, "origin-not-allowed", "requests from this origin are refused")
        await _authorize_key(conn, str(need))
        return
    if op in PROBES:
        conn.state.principal = None
        conn.state.operation = op
        return
    if settings.MODE == "local":
        principal = local_principal()
    else:
        cookie = conn.cookies.get(auth.cookie_name)
        if (cookie or need != PUBLIC) and not conn.app.state.lab.ready:
            # sessions live in the database: an outdated schema is a 503, not a crash
            await asyncio.to_thread(conn.app.state.lab.ensure_ready)
        principal = await auth.who(cookie) if cookie else None
    conn.state.principal = principal
    conn.state.operation = op
    if principal is not None:  # every later log line of this request names the user (I-34)
        bind(user_id=principal.user_id or principal.username)

    if (changes or is_ws) and not origin_allowed(conn, settings):
        raise _refuse(conn, 403, "origin-not-allowed", "requests from this origin are refused")
    if need == PUBLIC:
        return
    if principal is None:
        raise _refuse(conn, 401, "unauthenticated", "sign in first")
    if isinstance(need, Role) and principal.role < need:
        raise _refuse(
            conn,
            403,
            "forbidden",
            f"this needs the {need.label} role; you are {principal.role.label}",
        )
    if need != SIGNED_IN and auth.must_set_up(principal):
        raise _refuse(
            conn,
            403,
            "second-factor-required",
            "this server asks your role for a second factor: set one up first",
        )
    if changes and principal.mode == "server":
        sent = conn.headers.get(CSRF_HEADER, "")
        if not principal.csrf_token or not hmac.compare_digest(sent, principal.csrf_token):
            raise ProblemError(403, "csrf-failed", f"missing or wrong {CSRF_HEADER} header")
    if op in JOB_CREATING:
        limiter: RateLimiter = conn.app.state.job_limiter
        wait = limiter.hit(principal.user_id or principal.username)
        if wait:
            raise ProblemError(
                429,
                "rate-limited",
                f"at most {limiter.limit} runs per minute; try again in {int(wait)} s",
                headers={"Retry-After": str(int(wait))},
            )
