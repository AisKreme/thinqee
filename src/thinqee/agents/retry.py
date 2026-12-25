# SPDX-License-Identifier: Apache-2.0
"""Where every model call goes through: one event loop, a time limit, backoff for rate limits.

**One event loop.** A model's HTTP client keeps its connections tied to the event loop that opened
them. pydantic-ai's own ``run_sync`` uses one loop per calling thread, so with several questions at
once a thread was handed a connection that belonged to another thread's loop, and that question
failed or never came back. All calls therefore share one loop in a thread of its own.

**Time limit.** Somebody is waiting for the answer to a visitor's question, so the API wraps it in
``time_limit``. Evals, the CLI and the warm-up are not in a hurry and run without one.

**Backoff (HTTP 429).** Every hosted provider throttles requests per second, free tier or not. A
single question never trips it; a burst does — the eval gate grades dozens of items back to back,
each costing a Gatekeeper call, an Answerer call and two Judge calls. Unretried, the first 429 aborts
the run, which turns a *slow* gate into a *broken* one and takes the CI eval job with it.

Stdlib only (principle 7 — no dependency without a failing requirement; the retry helpers in
pydantic-ai want `tenacity` plus a per-provider HTTP client, which would undo the provider-open
backend of ADR-003). pydantic-ai normalises every provider's errors to ``ModelHTTPError``, so one
wrapper covers all of them.
"""

from __future__ import annotations

import asyncio
import random
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    from pydantic_ai import Agent, AgentRunResult

RATE_LIMIT_STATUS = 429
MAX_ATTEMPTS = 6
ATTEMPTS_WITH_TIME_LIMIT = 2  # a visitor waits out a rate limit once, then gets told
BASE_DELAY = 2.0   # seconds; doubles per attempt → 2, 4, 8, 16, 32 (+ jitter)
MAX_DELAY = 60.0

# The agent's output type flows through, so a caller's ``.output`` keeps its real type (GateResult,
# Answer, …) instead of collapsing to pydantic-ai's default ``str``. A bare ``Agent`` annotation
# would resolve to ``Agent[object, str]`` and make every typed call site red.
_OutputT = TypeVar("_OutputT")

_deadline: ContextVar[float | None] = ContextVar("thinqee_model_deadline", default=None)

_loop: asyncio.AbstractEventLoop | None = None
_loop_guard = threading.Lock()


def _model_loop() -> asyncio.AbstractEventLoop:
    """The loop all model calls share, started on first use (see the module docstring)."""
    global _loop
    with _loop_guard:
        if _loop is None:
            import pydantic_ai

            # Its first run greets a terminal with a banner, and that banner checks for updates online.
            # The engine promises to call the configured endpoint and nothing else.
            pydantic_ai.BANNER_ENABLED = False
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, daemon=True, name="thinqee-model").start()
        return _loop


@contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """All model calls inside this block together get ``seconds``. When they are up, the running call
    is cancelled and ``TimeoutError`` raised."""
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


async def _within(deadline: float | None, call):
    return await asyncio.wait_for(call, None if deadline is None else deadline - time.monotonic())


def run_sync(
    agent: "Agent[Any, _OutputT]", prompt: str, *, max_attempts: int = MAX_ATTEMPTS
) -> "AgentRunResult[_OutputT]":
    """Run the agent, backing off on 429. Any other error is raised immediately — a rate limit is
    the one failure that is worth waiting out; a bad key or a broken prompt is not."""
    from pydantic_ai.exceptions import ModelHTTPError

    deadline = _deadline.get()
    if deadline is not None:
        max_attempts = min(max_attempts, ATTEMPTS_WITH_TIME_LIMIT)
    for attempt in range(max_attempts):
        try:
            call = _within(deadline, agent.run(prompt))
            return asyncio.run_coroutine_threadsafe(call, _model_loop()).result()
        except ModelHTTPError as exc:
            delay = min(BASE_DELAY * 2**attempt, MAX_DELAY)
            pointless = deadline is not None and time.monotonic() + delay >= deadline
            if exc.status_code != RATE_LIMIT_STATUS or attempt == max_attempts - 1 or pointless:
                raise
            time.sleep(delay + random.uniform(0, delay * 0.25))  # jitter: don't resync the burst
    raise AssertionError("unreachable")  # pragma: no cover
