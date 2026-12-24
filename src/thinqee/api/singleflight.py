# SPDX-License-Identifier: Apache-2.0
"""Async single-flight: identical questions asked at the same time share one computation.

Without this, a chip everyone taps at once would fan out into N cold model calls. With it, the
first request computes and the others get the same result — or the same failure, instead of lining up
to run into it one after the other.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class SingleFlight:
    def __init__(self) -> None:
        self._running: dict[str, asyncio.Task] = {}

    async def run(self, key: str, factory: Callable[[], Coroutine[Any, Any, T]]) -> tuple[T, bool]:
        """The result, and whether it comes from a computation that was already under way."""
        task = self._running.get(key)
        joined = task is not None
        if task is None:
            task = asyncio.create_task(factory())
            self._running[key] = task
            task.add_done_callback(lambda _: self._running.pop(key, None))
        # shield: somebody who closes the page must not take the answer away from the others.
        return await asyncio.shield(task), joined
