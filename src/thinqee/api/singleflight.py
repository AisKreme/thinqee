# SPDX-License-Identifier: Apache-2.0
"""Async single-flight: concurrent identical questions await one in-flight computation.

Without this, a chip everyone taps at once would fan out into N cold model calls. With it, the
first request computes and caches; the rest await and read the cached result.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class SingleFlight:
    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._guard = asyncio.Lock()

    async def run(self, key: str, factory: Callable[[], Awaitable[T]]) -> T:
        async with self._guard:
            lock = self._locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                return await factory()
        finally:
            # Drop the lock when no one else is waiting, so the map doesn't grow unbounded.
            async with self._guard:
                if key in self._locks and not self._locks[key].locked():
                    self._locks.pop(key, None)
