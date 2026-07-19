"""Shared test fixtures / isolation."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _clean_owner_token(monkeypatch):
    """Start every test token-less.

    A repo-local ``.env`` may carry ``THINQEE_OWNER_TOKEN``, and the CLI's ``load_dotenv`` (exercised
    by the CliRunner tests) leaks it into ``os.environ`` for the rest of the session. Since Q14 made
    ``/`` and ``/studio`` sensitive to whether a token is configured, a leaked token would flip those
    routes under other tests. Clear it here; tests that need a token set it explicitly via monkeypatch.
    """
    monkeypatch.delenv("THINQEE_OWNER_TOKEN", raising=False)
