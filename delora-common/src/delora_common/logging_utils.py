"""Structured JSON logging (one JSON object per line on stderr).

Every line carries the fields bound with ``log_context`` (I-34: ``request_id``, ``user_id``,
``job_id``), so one request or job can be followed across loggers. Values of keys that name a
credential (password, secret, token, cookie, authorization, csrf, private key, mnemonic, JWT) are
replaced before writing: a log line never holds one, whoever logged it.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import os
import re
import sys
import time
from collections.abc import Iterator
from typing import Any

_RESERVED = set(logging.makeLogRecord({}).__dict__)
_CONTEXT: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "delora_log_context", default=None
)
#: keys whose values are never written (case-insensitive; ``token`` only as the whole key or a
#: ``_token`` suffix, so counts such as ``tokens`` or ``passed`` stay readable)
SENSITIVE_KEY = re.compile(
    r"password|passwd|passphrase|secret|(?:^|_)(?:token|jwt)$|cookie|authori[sz]ation|csrf"
    r"|api[_-]?key|private[_-]?key|mnemonic",
    re.I,
)
REDACTED = "[redacted]"
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: (REDACTED if SENSITIVE_KEY.search(str(k)) else _scrub(v)) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [_scrub(v) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    """Format records as compact JSON; context and ``extra=`` fields are included as keys."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        payload.update(_CONTEXT.get() or {})
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(_scrub(payload), default=str)


@contextlib.contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """Add ``fields`` to every log line written in this context (thread or task)."""
    token = _CONTEXT.set({**(_CONTEXT.get() or {}), **fields})
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def bind(**fields: Any) -> None:
    """Add ``fields`` to the current context until it ends (for code that cannot use a
    ``with`` block, such as a FastAPI dependency: the request's task context ends with it)."""
    _CONTEXT.set({**(_CONTEXT.get() or {}), **fields})


def level_from_env(default: str = "INFO") -> int:
    """``DELORA_LOG_LEVEL`` (DEBUG, INFO, WARNING, ERROR), else ``default``."""
    name = (os.environ.get("DELORA_LOG_LEVEL") or default).upper()
    return logging.getLevelNamesMapping()[name if name in LEVELS else default]


def set_level(level: int | str) -> None:
    """Set the level of every ``delora.*`` logger (configures the handler first)."""
    get_logger("logging")
    logging.getLogger("delora").setLevel(level)


def get_logger(name: str) -> logging.Logger:
    """Return a logger that writes JSON lines to stderr (configured once per process)."""
    root = logging.getLogger("delora")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
        root.setLevel(level_from_env())
        root.propagate = False
    return logging.getLogger(name if name.startswith("delora.") else f"delora.{name}")
