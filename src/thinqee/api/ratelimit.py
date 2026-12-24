# SPDX-License-Identifier: Apache-2.0
"""Token bucket rate limiting per caller (in-memory) — the free-tier spike armor's first layer.

In-memory is intentional: a single-worker deployment (the boring EU VPS in ADR-005) needs nothing
more, and no IP is ever persisted (privacy, §11 — buckets live only in RAM and evaporate).
"""

from __future__ import annotations

import threading
import time

_SWEEP_EVERY = 60.0  # seconds


class RateLimiter:
    def __init__(self, *, rate_per_min: float = 10, burst: int = 5) -> None:
        self.capacity = rate_per_min + burst
        self.refill_per_sec = rate_per_min / 60.0
        self._buckets: dict[str, tuple[float, float]] = {}  # ip -> (tokens, last_refill)
        self._next_sweep = 0.0
        self._lock = threading.Lock()  # some endpoints run in worker threads

    def __len__(self) -> int:
        """How many callers are remembered right now."""
        return len(self._buckets)

    def allow(self, ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if now >= self._next_sweep:
                # Quiet for long enough means a full allowance again, exactly like a stranger. Without
                # this, every address that ever asked would stay in memory until the next restart.
                self._buckets = {who: bucket for who, bucket in self._buckets.items()
                                 if self._refilled(bucket, now) < self.capacity}
                self._next_sweep = now + _SWEEP_EVERY
            tokens = self._refilled(self._buckets.get(ip, (float(self.capacity), now)), now)
            allowed = tokens >= 1.0
            self._buckets[ip] = (tokens - 1.0 if allowed else tokens, now)
            return allowed

    def _refilled(self, bucket: tuple[float, float], now: float) -> float:
        tokens, last = bucket
        return min(self.capacity, tokens + (now - last) * self.refill_per_sec)
