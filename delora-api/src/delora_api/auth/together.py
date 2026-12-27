"""One question for all who wait.

Every request asks whose session it carries. Asked one by one, each costs a question to the
database and a change of thread, and with 50 open pages the threads of the server got in each
other's way more than they worked. Here all that wait at the same moment are asked for together.

Nobody gets the answer to a question that was asked before they came; they wait for the next one.
So nothing is remembered: signing out or losing a role counts for the very next request.
"""

from __future__ import annotations

import asyncio
import contextvars
from collections.abc import Callable
from typing import Generic, TypeVar
from weakref import WeakKeyDictionary

K = TypeVar("K")
V = TypeVar("V")


class Together(Generic[K, V]):
    """``ask`` answers for a list of keys, in a worker thread; ``most`` keys at a time."""

    def __init__(self, ask: Callable[[list[K]], dict[K, V]], most: int = 200) -> None:
        self._ask, self._most = ask, most
        #: event loop -> who waits there, and the task that asks for them; absent while nobody does
        self._loops: WeakKeyDictionary[
            asyncio.AbstractEventLoop,
            tuple[dict[K, asyncio.Future[V]], asyncio.Task[None]],
        ] = WeakKeyDictionary()

    async def __call__(self, key: K) -> V:
        loop = asyncio.get_running_loop()
        at_work = self._loops.get(loop)
        if at_work is None:
            waiting: dict[K, asyncio.Future[V]] = {}
            # its own context: the lines it logs belong to no single request
            task = loop.create_task(self._work(loop, waiting), context=contextvars.Context())
            self._loops[loop] = (waiting, task)
        else:
            waiting = at_work[0]
        if key not in waiting:
            waiting[key] = loop.create_future()
        return await asyncio.shield(waiting[key])  # one who goes away leaves it to the others

    async def _work(
        self, loop: asyncio.AbstractEventLoop, waiting: dict[K, asyncio.Future[V]]
    ) -> None:
        asked: dict[K, asyncio.Future[V]] = {}
        try:
            while waiting:
                asked = {key: waiting.pop(key) for key in list(waiting)[: self._most]}
                try:
                    found = await asyncio.to_thread(self._ask, list(asked))
                    for key, future in asked.items():
                        future.set_result(found[key])
                except Exception as exc:
                    for future in asked.values():
                        if not future.done():
                            future.set_exception(exc)
        finally:
            del self._loops[loop]
            for future in (*asked.values(), *waiting.values()):  # the server stops
                if not future.done():
                    future.cancel()
