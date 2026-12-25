"""Shared test fixtures / isolation."""

from __future__ import annotations

import pytest

from model_server import ModelServer


@pytest.fixture(autouse=True)
def _clean_owner_token(monkeypatch):
    """Start every test token-less.

    A repo-local ``.env`` may carry ``THINQEE_OWNER_TOKEN``, and the CLI's ``load_dotenv`` (exercised
    by the CliRunner tests) leaks it into ``os.environ`` for the rest of the session. Since Q14 made
    ``/`` and ``/studio`` sensitive to whether a token is configured, a leaked token would flip those
    routes under other tests. Clear it here; tests that need a token set it explicitly via monkeypatch.
    """
    monkeypatch.delenv("THINQEE_OWNER_TOKEN", raising=False)


@pytest.fixture(autouse=True)
def _data_of_its_own(monkeypatch, tmp_path_factory):
    """No test touches the ``data/`` of whoever runs it, and two runs at once don't meet there."""
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path_factory.mktemp("data")))


@pytest.fixture
def model():
    """A model on localhost, for tests about what really goes over the wire."""
    server = ModelServer()
    yield server
    server.close()
