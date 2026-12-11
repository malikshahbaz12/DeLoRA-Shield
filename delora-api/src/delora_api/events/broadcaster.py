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
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"
EventType = Literal[
    "round.started",
    "client.validated",
    "stage1.completed",
    "verdict.issued",
    "round.completed",
    "lab.job.progress",
    "lab.job.finished",
    "chain.status.changed",
    "resync",
]
# Reserved for M5; never emitted before the chain tier exists.
RESERVED_TYPES = ("commit.received", "reveal.received", "reveal.timed_out", "slash.executed")


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    type: EventType
    seq: int = Field(ge=0)
    ts: str = Field(description="ISO 8601 UTC.")
    experiment: str | None = Field(description="Indexed run id, if the event belongs to one.")
    round: str | None
    payload: dict[str, Any]


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Broadcaster:
    def __init__(self, size: int = 500) -> None:
        self._buf: deque[Event] = deque(maxlen=size)
        self._seq = 0
        self._subs: set[asyncio.Queue[Event]] = set()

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
        for q in list(self._subs):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:  # a stalled client: drop it; it will reconnect and resync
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
        q: asyncio.Queue[Event] = asyncio.Queue(maxsize=2000)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[Event]) -> None:
        self._subs.discard(q)
