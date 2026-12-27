"""In-process event broadcaster with a replay ring buffer (IF-API-13, TELEMETRY_EVENTS.md).

Every event has a monotonic ``seq``. The last ``size`` events (500) are kept, so a client that
reconnects with ``since_seq=N`` receives exactly the events after N. When N is older than the
buffer (or newer than the latest seq, e.g. after an API restart) the client gets a ``resync``
event instead and refetches.
"""

from __future__ import annotations

import asyncio
import datetime as dt
from collections import deque
from collections.abc import Callable
from functools import cached_property
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from delora_common.logging_utils import get_logger

SCHEMA_VERSION = "1.0"
EventType = Literal[
    "round.started",
    "client.validated",
    "stage1.completed",
    "verdict.issued",
    "round.completed",
    "round.aggregated",
    "round.measured",
    "results.updated",
    "lab.job.progress",
    "lab.job.finished",
    "chain.status.changed",
    "chain.round.updated",
    "chain.slash.executed",
    "studio.session.started",
    "studio.round.completed",
    "studio.node.added",
    "studio.node.changed",
    "studio.node.removed",
    "studio.session.finished",
    "resync",
]
#: Types the API may broadcast; job events of any other type stay in the database (I-29).
PUBLIC_TYPES = frozenset(get_args(EventType)) - {"resync"}
# Names of the first design, never emitted: `chain.round.updated` took their place (ADR-020).
RESERVED_TYPES = ("commit.received", "reveal.received", "reveal.timed_out", "slash.executed")


_log = get_logger("api.events")


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    type: EventType
    seq: int = Field(ge=0)
    ts: str = Field(description="ISO 8601 UTC.")
    experiment: str | None = Field(description="Indexed run id, if the event belongs to one.")
    round: str | None
    payload: dict[str, Any]

    @cached_property
    def text(self) -> str:
        """What goes over the socket, made once for all pages. An event never changes."""
        return self.model_dump_json()


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Broadcaster:
    def __init__(self, size: int = 500, backlog: int = 2000) -> None:
        self._buf: deque[Event] = deque(maxlen=size)
        #: events a client may fall behind before it is dropped
        self.backlog = backlog
        self._seq = 0
        self._subs: set[asyncio.Queue[Event]] = set()
        #: called with every published event (metrics, I-34); an exception is logged, not raised
        self.listeners: list[Callable[[Event], None]] = []

    @property
    def subscribers(self) -> int:
        """Open WebSocket subscriptions."""
        return len(self._subs)

    @property
    def seq(self) -> int:
        return self._seq

    def publish(
        self,
        type_: EventType,
        *,
        experiment: str | None = None,
        round_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> Event:
        """Append and fan out an event. Call from the event loop thread."""
        if type_ == "resync":
            raise ValueError("resync events are per connection, not broadcast")
        self._seq += 1
        ev = Event(
            type=type_,
            seq=self._seq,
            ts=_now(),
            experiment=experiment,
            round=round_id,
            payload=payload or {},
        )
        self._buf.append(ev)
        for listener in self.listeners:
            try:
                listener(ev)
            except Exception:
                _log.exception("event listener failed", extra={"event": type_})
        for q in list(self._subs):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:  # a stalled client: its socket is closed, it connects again
                self._subs.discard(q)
        return ev

    def since(self, seq: int) -> list[Event] | None:
        """Events after ``seq``, or None when they can no longer be replayed exactly."""
        if seq > self._seq:
            return None
        if seq == self._seq:
            return []
        oldest = self._buf[0].seq if self._buf else self._seq + 1
        if seq < oldest - 1:
            return None
        return [e for e in self._buf if e.seq > seq]

    def resync(self, reason: str) -> Event:
        return Event(
            type="resync",
            seq=self._seq,
            ts=_now(),
            experiment=None,
            round=None,
            payload={"reason": reason, "latest_seq": self._seq},
        )

    def subscribe(self) -> asyncio.Queue[Event]:
        q: asyncio.Queue[Event] = asyncio.Queue(maxsize=self.backlog)
        self._subs.add(q)
        return q

    def subscribed(self, q: asyncio.Queue[Event]) -> bool:
        """False once ``publish`` dropped the queue because it was full."""
        return q in self._subs

    def unsubscribe(self, q: asyncio.Queue[Event]) -> None:
        self._subs.discard(q)
