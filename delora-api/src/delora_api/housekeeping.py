"""What the API does beside its answers: it loads what the first page needs, and it clears up."""

from __future__ import annotations

import asyncio
import logging
import threading

from delora_api import capabilities
from delora_api.auth.service import AuthService
from delora_api.settings import Settings

#: how often ended sessions are deleted, and how soon it is tried again after a fault
CLEAR_UP_EVERY_S = 3600.0
AGAIN_S = 60.0
log = logging.getLogger("delora.api")


def load_first_page(settings: Settings) -> None:
    """Load the libraries behind ``/capabilities``, PyTorch above all: inside the first request
    they made it wait 1.4 s. Whatever goes wrong here, that request says so."""
    try:
        capabilities.build(settings, worker_online=False)
    except Exception:
        log.warning("the libraries of the first page could not be loaded", exc_info=True)


def start_loading(settings: Settings) -> None:
    threading.Thread(target=load_first_page, args=(settings,), name="first-page").start()


async def clear_up(auth: AuthService, every_s: float = CLEAR_UP_EVERY_S) -> None:
    """Delete the sessions of people who left without signing out, now and every hour. A session
    that is over is refused anyway; here only its row goes."""
    while True:
        try:
            gone = await asyncio.to_thread(auth.purge_idle_sessions)
        except Exception as exc:  # the database is away, or waits for `db upgrade`
            log.info("ended sessions stay for now", extra={"error": type(exc).__name__})
            await asyncio.sleep(AGAIN_S)
            continue
        if gone:
            log.info("ended sessions deleted", extra={"sessions": gone})
        await asyncio.sleep(every_s)
