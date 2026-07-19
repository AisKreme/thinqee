# SPDX-License-Identifier: Apache-2.0
"""Per-IP token bucket rate limiting (in-memory) — the free-tier spike armor's first layer.

In-memory is intentional: a single-worker deployment (the boring EU VPS in ADR-005) needs nothing
more, and no IP is ever persisted (privacy, §11 — buckets live only in RAM and evaporate).
"""

from __future__ import annotations

import time


class RateLimiter:
    def __init__(self, *, rate_per_min: int = 10, burst: int = 5) -> None:
        self.capacity = rate_per_min + burst
        self.refill_per_sec = rate_per_min / 60.0
        self._buckets: dict[str, tuple[float, float]] = {}  # ip -> (tokens, last_refill)

    def allow(self, ip: str) -> bool:
        now = time.monotonic()
        tokens, last = self._buckets.get(ip, (float(self.capacity), now))
        tokens = min(self.capacity, tokens + (now - last) * self.refill_per_sec)
        if tokens < 1.0:
            self._buckets[ip] = (tokens, now)
            return False
        self._buckets[ip] = (tokens - 1.0, now)
        return True
