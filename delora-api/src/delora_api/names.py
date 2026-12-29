"""The names the API answers to in local mode (ADR-030).

Local mode has no accounts: whoever reaches the API may use it, and only this computer can reach it.
A browser breaks that rule for a page elsewhere that points its own name at 127.0.0.1 (DNS
rebinding). To the browser the API is then that page's own server, so ``Origin`` and ``Host`` agree
and nothing else tells the page from the console. ``Host`` holds the name the page was opened by, and
a page cannot change it: a name that is not one of this computer's gets no answer.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Collection
from typing import Any

from fastapi import Request
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocketClose

from delora_api.problems import problem_response
from delora_api.settings import is_loopback

_HOST = re.compile(r"(\[[0-9a-f:.]+\]|[^\s\[\]:/@?#]+)(?::\d{1,5})?", re.IGNORECASE)
REFUSED = (
    "in local mode the API answers only to the names of this computer: localhost, a loopback"
    " address, or a name in DELORA_API_LOCAL_NAMES"
)


def is_own_name(host: str, names: Collection[str] = ()) -> bool:
    """Whether ``host``, a Host header with or without a port, names this computer. ``names`` are
    further ones, in small letters."""
    found = _HOST.fullmatch(host)
    if found is None:
        return False
    name = found[1].strip("[]").lower()
    return is_loopback(name) or name in names


class LocalNames:
    """Stands in front of everything else, the shared answers of ``hot.py`` too. ``note`` counts and
    logs the refused request."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        names: Collection[str],
        headers: dict[str, str],
        request_id: Callable[[str], str],
        note: Callable[[str, str, str, str, int, float, Any], None],
    ) -> None:
        self.app, self.headers = app, headers
        self.names = frozenset(n.strip().lower() for n in names)
        self.request_id, self.note = request_id, note

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or is_own_name(_host(scope), self.names):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await WebSocketClose(code=1008, reason="unknown-name")(scope, receive, send)
            return
        start = time.perf_counter()
        request = Request(scope)
        request.state.request_id = rid = self.request_id(request.headers.get("x-request-id", ""))
        answer = problem_response(request, 421, "unknown-name", REFUSED, self.headers)
        await answer(scope, receive, send)
        self.note(request.method, request.url.path, rid, "refused", 421, start, None)


def _host(scope: Scope) -> str:
    return next((v.decode("latin-1") for k, v in scope["headers"] if k == b"host"), "")
