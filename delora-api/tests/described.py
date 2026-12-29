"""Look up an answer in the API's own description, the committed ``openapi.json``."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

PROBLEM = "application/problem+json"
URN = "urn:delora-shield:problem:"


@cache
def document() -> dict[str, Any]:
    spec = Path(__file__).parent.parent / "openapi.json"
    doc: dict[str, Any] = json.loads(spec.read_text(encoding="utf-8"))
    return doc


def answers(op: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The answers of an operation, those that it shares with others in full."""
    shared = document()["components"].get("responses", {})
    return {
        code: shared[a["$ref"].rsplit("/", 1)[-1]] if "$ref" in a else a
        for code, a in op["responses"].items()
    }


@cache
def routes() -> list[tuple[str, re.Pattern[str], dict[str, Any]]]:
    doc = document()
    found = []
    # fixed addresses first: /scenarios/import is not a scenario named "import"
    for path in sorted(doc["paths"], key=lambda p: (p.count("{"), p)):
        shape = re.compile(re.sub(r"\\{\w+\\}", "[^/]+", re.escape(path)))
        found += [(method.upper(), shape, op) for method, op in doc["paths"][path].items()]
    return found


def operation(method: str, path: str) -> dict[str, Any] | None:
    return next((op for m, shape, op in routes() if m == method and shape.fullmatch(path)), None)


def undescribed(answer: Any) -> str | None:
    """What the description does not say about a refusal; None when it says everything."""
    kind = answer.headers.get("content-type", "").partition(";")[0]
    method, path, code = answer.request.method, answer.request.url.path, str(answer.status_code)
    op = operation(method, path)
    if op is None or method == "HEAD":
        return None if kind == PROBLEM or method == "HEAD" else f"{method} {path}: {code} is {kind}"
    name = op["operationId"]
    said = answers(op).get(code)
    if said is None:
        return f"{name}: {code} is not described ({answer.text[:90]})"
    if kind not in said.get("content", {}):
        return f"{name}: {code} is {kind}, described as {sorted(said.get('content', {}))}"
    if kind != PROBLEM:
        return None
    slug = answer.json()["type"].removeprefix(URN)
    return None if slug in said["description"] else f"{name}: {code} does not name {slug}"
