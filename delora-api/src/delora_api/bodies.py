"""How large a request may be (OWASP API4:2023). The server in front lets a node's update of 64 MB
through, and without this every other route would read as much into memory, the sign-in first."""

from __future__ import annotations

import re

from fastapi import HTTPException, Request
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from delora_api.inputs import MAX_BODY_BYTES
from delora_api.problems import problem_response

#: written to a file part by part and counted there (live/router.py, putNodeUpdate)
_UPDATE = re.compile(r"/api/v1/live/node/rounds/[^/]+/update")
TOO_LARGE = f"a request holds at most {MAX_BODY_BYTES // 1024**2} MiB"


class BodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (
            scope["method"] == "PUT" and _UPDATE.fullmatch(scope["path"])
        ):
            await self.app(scope, receive, send)
            return
        said = Headers(scope=scope).get("content-length", "")
        if said.isdecimal() and (len(said) > 18 or int(said) > MAX_BODY_BYTES):
            refusal = problem_response(Request(scope), 413, "too-large", TOO_LARGE)
            await refusal(scope, receive, send)
            return
        read = 0

        async def counted() -> Message:
            nonlocal read
            message = await receive()
            if message["type"] == "http.request":
                read += len(message.get("body", b""))
                if read > MAX_BODY_BYTES:  # sent in parts, without saying how long it is
                    raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)
