"""``python -m delora_api [serve | openapi PATH | db upgrade|downgrade REV|current]``: serve on
HOST:PORT, write the OpenAPI JSON, or migrate the database at DATABASE_URL (I-27)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from delora_api import cores
from delora_api.app import create_app
from delora_api.settings import Settings


def openapi_json() -> str:
    """Deterministic OpenAPI document (committed as delora-api/openapi.json)."""
    return json.dumps(create_app(Settings()).openapi(), indent=1, sort_keys=True) + "\n"


def db_command(args: list[str]) -> None:
    from delora_api.db import migrate

    url = Settings().DATABASE_URL
    match args:
        case ["upgrade", *rest]:
            migrate.upgrade(url, rest[0] if rest else "head")
        case ["downgrade", rev]:
            migrate.downgrade(url, rev)
        case ["current"]:
            sys.stdout.write(f"{migrate.current_revision(url)} (head {migrate.head_revision()})\n")
        case _:
            raise SystemExit(
                "usage: python -m delora_api db upgrade [REV] | downgrade REV | current"
            )


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["db"]:
        db_command(args[1:])
        return
    if args[:1] == ["openapi"]:
        out = Path(args[1]) if len(args) > 1 else None
        text = openapi_json()
        if out:
            out.write_text(text, encoding="utf-8")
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
