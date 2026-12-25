"""Provider rate-limit backoff: a 429 is waited out, anything else is raised at once.

A burst (the eval gate grading dozens of items) trips every hosted provider's per-second limit.
An unretried 429 aborts the run — a slow gate is fine, a broken one is not.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from pydantic_ai.exceptions import ModelHTTPError

from thinqee.agents import retry

if TYPE_CHECKING:
    from pydantic_ai import Agent


class _Agent:
    """Stands in for a pydantic-ai Agent: fails with `status` until `fail_times` is exhausted."""

    def __init__(self, fail_times: int, status: int = 429) -> None:
        self.fail_times, self.status, self.calls = fail_times, status, 0

    async def run(self, prompt: str):  # noqa: ARG002 — signature parity with Agent
        self.calls += 1
        if self.calls <= self.fail_times:
            raise ModelHTTPError(status_code=self.status, model_name="m", body=None)
        return "ok"


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    """Assert on the backoff schedule without actually waiting for it."""
    slept: list[float] = []
    monkeypatch.setattr(retry.time, "sleep", slept.append)
    return slept


def test_rate_limit_is_retried_until_it_succeeds(_no_real_sleep) -> None:
    agent = _Agent(fail_times=3)
    assert retry.run_sync(cast("Agent", agent), "q") == "ok"
    assert agent.calls == 4
    # Exponential, and each wait is at least the un-jittered base for that attempt.
    assert len(_no_real_sleep) == 3
    assert _no_real_sleep[0] >= retry.BASE_DELAY
    assert _no_real_sleep == sorted(_no_real_sleep)  # strictly backing off, never speeding up


def test_rate_limit_gives_up_after_max_attempts(_no_real_sleep) -> None:
    agent = _Agent(fail_times=99)
    with pytest.raises(ModelHTTPError):
        retry.run_sync(cast("Agent", agent), "q", max_attempts=3)
    assert agent.calls == 3
    assert len(_no_real_sleep) == 2  # no pointless sleep after the final attempt


def test_other_http_errors_are_not_retried(_no_real_sleep) -> None:
    """A bad key (401) is not a condition that waiting fixes — fail fast and say so."""
    agent = _Agent(fail_times=1, status=401)
    with pytest.raises(ModelHTTPError):
        retry.run_sync(cast("Agent", agent), "q")
    assert agent.calls == 1
    assert _no_real_sleep == []


def test_backoff_is_capped() -> None:
    assert retry.BASE_DELAY * 2 ** (retry.MAX_ATTEMPTS - 1) > retry.MAX_DELAY  # the cap bites
