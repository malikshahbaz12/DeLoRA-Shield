"""The API of DeLoRA-Shield (I-27).

    python -m delora_api                      serve on DELORA_API_HOST:DELORA_API_PORT (127.0.0.1:8000)
    python -m delora_api openapi [PATH]       write the description of the API (OpenAPI, JSON)
    python -m delora_api db upgrade [REV]     bring the database at DATABASE_URL to the newest schema
    python -m delora_api db downgrade REV     take it back to an older one
    python -m delora_api db current           say which schema it has

Every setting: docs/ops/CONFIGURATION.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from delora_api import cores
from delora_api.app import create_app
from delora_api.settings import Settings


def openapi_json() -> str:
    """Deterministic OpenAPI document (committed as delora-api/openapi.json)."""
    return json.dumps(create_app(Settings()).openapi(), indent=1, sort_keys=True) + "\n"


def db_command(action: str, revision: str | None) -> None:
    from delora_api.db import migrate

    url = Settings().DATABASE_URL
    match action:
        case "upgrade":
            migrate.upgrade(url, revision or "head")
        case "downgrade":
            assert revision is not None  # the parser asks for it
            migrate.downgrade(url, revision)
        case "current":
            sys.stdout.write(f"{migrate.current_revision(url)} (head {migrate.head_revision()})\n")


def _words(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="python -m delora_api",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="command", metavar="[serve | openapi | db]")
    sub.add_parser("serve", help="serve the API (also without any word)")
    spec = sub.add_parser("openapi", help="write the description of the API")
    spec.add_argument("path", nargs="?", type=Path, help="a file; without it, to the screen")
    db = sub.add_parser("db", help="bring the database to a schema, or say which one it has")
    db.add_argument("action", choices=("upgrade", "downgrade", "current"))
    db.add_argument("revision", nargs="?", help="upgrade: the newest one when it is left out")
    a = ap.parse_args(argv)
    if a.command == "db" and a.action == "downgrade" and a.revision is None:
        db.error("downgrade needs the revision to go back to")
    if a.command == "db" and a.action == "current" and a.revision is not None:
        db.error("current takes no revision")
    return a


def main(argv: list[str] | None = None) -> None:
    a = _words(argv)
    if a.command == "db":
        db_command(a.action, a.revision)
        return
    if a.command == "openapi":
        text = openapi_json()
        if a.path:
            a.path.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return
    import uvicorn

    settings = Settings()
    # uvicorn's own lines use the same JSON formatter as the request log (one object per line).
    log_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"json": {"()": "delora_common.logging_utils.JsonFormatter"}},
        "handlers": {
            "stderr": {
                "class": "logging.StreamHandler",
                "formatter": "json",
                "stream": "ext://sys.stderr",
            }
        },
        "loggers": {
            "uvicorn": {"handlers": ["stderr"], "level": settings.LOG_LEVEL, "propagate": False},
            "uvicorn.error": {"level": settings.LOG_LEVEL},
        },
    }
    app = create_app(settings)
    if settings.ONE_CORE:
        cores.share_one_core()
    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        access_log=False,
        log_config=log_config,
        # SIGTERM: stop accepting, let open requests finish for up to SHUTDOWN_GRACE_S (event
        # WebSockets are closed with 1012 and the console reconnects), then stop (I-34).
        timeout_graceful_shutdown=int(settings.SHUTDOWN_GRACE_S) or None,
        # events are a few hundred bytes each: compressing every one for every open page costs
        # more than it saves
        ws_per_message_deflate=False,
        ws_max_size=4096,  # a page only listens; the default would take 16 MB from it
        # client address from X-Forwarded-For only when the peer is in uvicorn's
        # FORWARDED_ALLOW_IPS (default 127.0.0.1: a proxy on the same host)
        proxy_headers=True,
    )


if __name__ == "__main__":
    main()
