"""One answer for many viewers.

When a round finishes, every open page asks the same few questions at the same moment. The answers
are the same bytes, but each went through routing, a worker thread, the models and the middlewares
again, and with 50 pages the last one waited for about a second.

This layer stands in front of the app. The first request for a hot path goes through the app as
always. Those that ask meanwhile wait for its answer, and those that come later get the same bytes
for as long as the scan of RUNS_DIR they were made from is the present one (``RunIndex.token``). An
event makes a new scan, so nobody is shown the state before an event that the page has seen.

Every request is still checked, logged and counted by itself. In server mode its session is looked
up each time, so signing out or losing a role works at once. Whatever is not plain goes to the app:
other origins, a query (except for the audit log, where it chooses the page), a missing session, an
answer that is not 200. Only answers made of the runs folder alone may stand here: what a page asks
of the database can change without a new scan.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from delora_api.auth.roles import ROUTES, Role

PREFIX = "/api/v1"
_EXP = r"/experiments/[A-Za-z0-9._-]+"
#: route template, operation id, and the paths of it
HOT: Final = tuple(
    (f"{PREFIX}{template}", op, re.compile(re.escape(PREFIX) + pattern))
    for template, op, pattern in (
        ("/experiments", "listExperiments", r"/experiments"),
        ("/results", "getResults", r"/results"),
        ("/experiments/{experiment_id}/rounds", "listRounds", rf"{_EXP}/rounds"),
        (
            "/experiments/{experiment_id}/rounds/{round_id}",
            "getRound",
            rf"{_EXP}/rounds/[A-Za-z0-9._-]+",
        ),
        (
            "/experiments/{experiment_id}/rounds/{round_id}/clients",
            "listClients",
            rf"{_EXP}/rounds/[A-Za-z0-9._-]+/clients",
        ),
        (
            "/experiments/{experiment_id}/rounds/{round_id}/projection",
            "getProjection",
            rf"{_EXP}/rounds/[A-Za-z0-9._-]+/projection",
        ),
        ("/experiments/{experiment_id}/audit", "listAudit", rf"{_EXP}/audit"),
    )
)
#: a query is part of the question here; elsewhere there is none to ask
WITH_QUERY: Final = {"listAudit"}
#: made for one request; everything else in an answer is the same for all
_OWN_HEADERS = {b"x-request-id"}
#: answers kept at most; they are dropped with every new scan anyway
MOST = 256

Headers = list[tuple[bytes, bytes]]


@dataclass(frozen=True)
class Answer:
    headers: Headers
    body: bytes


def _find(path: str) -> tuple[str, str] | None:
    for template, op, pattern in HOT:
        if pattern.fullmatch(path):
            return template, op
    return None


class HotAnswers:
    """``done`` notes a finished request: scope, request id, route, start time and who asked."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        state: Any,
        request_id: Callable[[str], str],
        done: Callable[[Scope, str, str, float, Any], None],
    ) -> None:
        self.app, self.state = app, state
        self.request_id, self.done = request_id, done
        self._of: object | None = None
        self._scan: asyncio.Future[Any] | None = None
        self._answers: dict[str, asyncio.Future[Answer | None]] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "GET":
            await self.app(scope, receive, send)
            return
        found = _find(scope["path"])
        conn = HTTPConnection(scope)
        query = scope["query_string"].decode("latin-1")
        if found is None or "origin" in conn.headers or (query and found[1] not in WITH_QUERY):
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        template, op = found
        allowed, principal = await self._may(conn, op)
        token = await self._token() if allowed else None
        if token is None:
            await self.app(scope, receive, send)
            return
        if token is not self._of or len(self._answers) >= MOST:
            self._of, self._answers = token, {}
        answers, asked = self._answers, f"{scope['path']}?{query}"
        waiting = answers.get(asked)
        if waiting is None:
            answers[asked] = asyncio.get_running_loop().create_future()
            await self._first(answers, asked, scope, receive, send)
            return
        answer = await asyncio.shield(waiting)
        if answer is None:
            await self.app(scope, receive, send)
            return
        rid = self.request_id(conn.headers.get("x-request-id", ""))
        headers = [*answer.headers, (b"x-request-id", rid.encode())]
        await send({"type": "http.response.start", "status": 200, "headers": headers})
        await send({"type": "http.response.body", "body": answer.body})
        self.done(scope, rid, template, start, principal)

    async def _may(self, conn: HTTPConnection, op: str) -> tuple[bool, Any]:
        """Whether the caller may read this, by the rules of ``auth.deps.authorize``. A no is
        said by the app, which knows how."""
        if self.state.settings.MODE == "local":
            return True, None
        auth = self.state.auth
        cookie = conn.cookies.get(auth.cookie_name)
        need = ROUTES[op]
        if not cookie or not isinstance(need, Role):
            return False, None
        try:
            who = await asyncio.to_thread(auth.resolve, cookie)
        except Exception:  # the database: the app answers with its problem
            return False, None
        return who is not None and who.role >= need and not auth.must_set_up(who), who

    async def _token(self) -> object | None:
        index = self.state.index
        if index.ttl_s > 0 and index.token() is None:
            # one new scan for all who need it; one that was begun before an event does not count,
            # because the token is asked for again afterwards
            if self._scan is None or self._scan.done():
                self._scan = asyncio.ensure_future(asyncio.to_thread(index.entries))
            with contextlib.suppress(Exception):  # the app says what is wrong
                await asyncio.shield(self._scan)
        return index.token()  # type: ignore[no-any-return]

    async def _first(
        self,
        answers: dict[str, asyncio.Future[Answer | None]],
        asked: str,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        status, headers, body = 0, [], bytearray()

        async def listen(message: Message) -> None:
            nonlocal status, headers
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(k, v) for k, v in message["headers"] if k.lower() not in _OWN_HEADERS]
            elif message["type"] == "http.response.body":
                body.extend(message.get("body", b""))
                if not message.get("more_body") and status == 200:
                    settle(Answer(headers, bytes(body)))
            await send(message)

        future = answers[asked]

        def settle(answer: Answer | None) -> None:
            if not future.done():
                future.set_result(answer)

        try:
            await self.app(scope, receive, listen)
        finally:
            if not future.done():  # an error, or the caller went away: the others ask themselves
                answers.pop(asked, None)
                settle(None)
