"""Sliding-window rate limits (I-33 task 5): 10 login attempts per minute per client address,
30 job-creating requests per minute per user.

The counters live in the API process. One API process is the supported deployment (I-35); with
several replicas each counts on its own, so put the limit in the reverse proxy as well.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

LOGIN_PER_MINUTE = 10
JOBS_PER_MINUTE = 30
#: wrong or withdrawn node keys, per client address (ADR-023)
WRONG_KEYS_PER_MINUTE = 30
WINDOW_S = 60.0


class RateLimiter:
    def __init__(
        self, limit: int, window_s: float = WINDOW_S, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window_s = window_s
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> float:
        """Count one request for ``key``. Returns 0 when it is allowed, otherwise the seconds
        until the oldest request in the window expires (it is then not counted)."""
        now = self._clock()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - self.window_s:
                q.popleft()
            if len(q) >= self.limit:
                return max(1.0, math.ceil(q[0] + self.window_s - now))
            q.append(now)
            if len(self._hits) > 10_000:  # forget idle keys so the map cannot grow without end
                for k in [
                    k for k, v in self._hits.items() if not v or v[-1] <= now - self.window_s
                ]:
                    del self._hits[k]
            return 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
