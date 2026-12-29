"""What the API's description says about refusals, because one place does it for all routes.

Every answer from 400 up is a problem document (RFC 9457). What the shared checks can say (sign-in,
role, origin, size, form, rate, database) stands once under ``components/responses``, and every
route that can give such an answer refers to it. A route that says more about the same status keeps
its own words, and those of the shared check follow.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any, Final

from fastapi import FastAPI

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
from delora_api.bodies import TOO_LARGE
from delora_api.problems import PROBLEM_MEDIA_TYPE

_PROBLEM: Final = {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": "#/components/schemas/Problem"}}}
#: schemas that stand for "an error" in what FastAPI and the routes write
_ERRORS: Final = ("Problem", "HTTPValidationError")

_ELSEWHERE = "The request comes from another website (origin-not-allowed)."
_FACTOR = "The server asks this role for a second factor first (second-factor-required)."
_ROLE = "The role is too low (forbidden)."
_CSRF = "The X-CSRF-Token header is missing or wrong (csrf-failed)."

#: name of the shared answer -> its status and what it says
SHARED: Final[dict[str, tuple[str, str]]] = {
    "NotReadable": ("400", "The body cannot be read as JSON (bad-request)."),
    "SignInFirst": ("401", "Server mode: nobody is signed in (unauthenticated)."),
    "KeyNeeded": ("401", "No key was sent (unauthenticated), or it is wrong or withdrawn."),
    "SecondFactorFirst": ("403", _FACTOR),
    "RoleTooLow": ("403", f"{_ROLE} {_FACTOR}"),
    "ChangeRefused": ("403", f"{_ELSEWHERE} {_ROLE} {_FACTOR} {_CSRF}"),
    "OwnChangeRefused": ("403", f"{_ELSEWHERE} {_CSRF}"),
    "OtherWebsite": ("403", _ELSEWHERE),
    "TooLarge": ("413", f"Too large: {TOO_LARGE} (too-large)."),
    "UnknownName": ("421", "Local mode: this is no name of the computer (unknown-name)."),
    "NotValid": ("422", "The request does not have the right form (validation)."),
    "TooManyRuns": ("429", "Too many runs were started within a minute (rate-limited)."),
    "TooManyKeys": ("429", "Too many wrong keys came from this address (rate-limited)."),
    "Fault": (
        "500",
        "A fault of the server (internal), or a file it needs cannot be read (unreadable-artifact).",
    ),
    "NoDatabase": (
        "503",
        "The database does not answer (database-unreachable), or it has to be upgraded first"
        " (schema-outdated).",
    ),
}


def _shared(method: str, op: dict[str, Any]) -> list[str]:
    """What the shared checks can answer to this operation, in the order of ``authorize``."""
    name = op["operationId"]
    need = ROUTES[name]
    changes = method not in ("get", "head", "options")
    out = ["UnknownName", "Fault"]
    if "requestBody" in op:
        out.append("TooLarge")
        if "application/json" in op["requestBody"]["content"]:
            out.append("NotReadable")
    if "422" in op["responses"]:
        out.append("NotValid")
    if name in PROBES:
        return out
    out.append("NoDatabase")
    if need in (NODE, VALIDATOR):
        out += ["KeyNeeded", "TooManyKeys", *(["OtherWebsite"] if changes else [])]
    elif need == PUBLIC:
        out += ["OtherWebsite"] if changes else []
    elif need == SIGNED_IN:
        out += ["SignInFirst", *(["OwnChangeRefused"] if changes else [])]
    else:
        assert isinstance(need, Role)
        reading = "RoleTooLow" if need > Role.viewer else "SecondFactorFirst"
        out += ["SignInFirst", "ChangeRefused" if changes else reading]
    if name in JOB_CREATING:
        out.append("TooManyRuns")
    return out


def _is_error(answer: dict[str, Any]) -> bool:
    """No other body is declared (``/readyz`` says 503 with its own report)."""
    schemas = [c.get("schema", {}) for c in answer.get("content", {}).values()]
    return all(s.get("$ref", "Problem").rsplit("/", 1)[-1] in _ERRORS for s in schemas)


def _own_words(code: str, answer: dict[str, Any]) -> str:
    """What the route itself says; FastAPI fills an empty description with a phrase."""
    text = str(answer.get("description", ""))
    return "" if text in ("", "Validation Error", HTTPStatus(int(code)).phrase) else text


def describe_refusals(app: FastAPI) -> None:
    make = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            doc = make()
            doc["components"]["responses"] = {
                name: {"description": text, "content": _PROBLEM}
                for name, (_, text) in SHARED.items()
            }
            for operations in doc["paths"].values():
                for method, op in operations.items():
                    _describe(method, op)
        return make()  # the same document, kept by FastAPI

    app.openapi = openapi  # type: ignore[method-assign]


def _describe(method: str, op: dict[str, Any]) -> None:
    answers: dict[str, Any] = op["responses"]
    for name in _shared(method, op):
        code, text = SHARED[name]
        own = _own_words(code, answers.get(code, {}))
        if own and _is_error(answers[code]):
            answers[code] = {"description": f"{own} {text}", "content": _PROBLEM}
        elif not own:
            answers[code] = {"$ref": f"#/components/responses/{name}"}
    for code, answer in answers.items():
        if code >= "400" and "$ref" not in answer and _is_error(answer):
            answer["content"] = _PROBLEM
    op["responses"] = dict(sorted(answers.items()))
