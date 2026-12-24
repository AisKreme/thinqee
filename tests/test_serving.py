"""The public endpoint with a real model client behind it: many visitors, a slow or broken model.

The other API tests stub the pipeline. These run it for real, against a model on localhost.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from model_server import ANSWER, ModelServer
from thinqee.api.app import create_app
from thinqee.config import get_settings
from thinqee.kb.loader import load_kb

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"


@pytest.fixture
def model():
    server = ModelServer()
    yield server
    server.close()


@pytest.fixture
def serve(monkeypatch, tmp_path, model):
    """Build the app the way `thinqee serve` does; the keyword arguments are environment variables."""

    def build(**env):
        base = {"THINQEE_DATA_DIR": tmp_path / "data", "PERSONA_NAME": "qee", "AI_MODEL": "stand-in",
                "AI_BASE_URL": model.url, "AI_API_KEY": "x",
                "THINQEE_RATE_PER_MIN": 1000, "THINQEE_DAILY_BUDGET": 1000}
        for key, value in {**base, **env}.items():
            monkeypatch.setenv(key, str(value))
        return create_app(get_settings(FIXTURE), kb=load_kb(FIXTURE, persona_name="qee"))

    return build


def ask_all(app, questions: list[str], *, at_once: int = 8, patience: float = 10.0) -> list[dict]:
    """Ask every question, ``at_once`` of them in parallel. A lost question is reported, not awaited."""

    async def go():
        gate = asyncio.Semaphore(at_once)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://t", timeout=None) as client:

            async def one(question: str) -> dict:
                async with gate:
                    try:
                        call = client.post("/api/ask", json={"question": question})
                        resp = await asyncio.wait_for(call, patience)
                    except TimeoutError:
                        return {"status": None, "verdict": "lost"}
                    body = resp.json() if "json" in resp.headers["content-type"] else {}
                    return {"status": resp.status_code, "verdict": None, **body}

            return await asyncio.gather(*(one(q) for q in questions))

    return asyncio.run(go())


def test_parallel_questions_all_get_their_answer(serve, model) -> None:
    model.delay = 0.03  # long enough for the questions to overlap
    replies = ask_all(serve(), [f"How do you run retro number {i}?" for i in range(32)])
    assert Counter(r["verdict"] for r in replies) == {"answer": 32}


def test_a_question_contacts_nothing_but_the_configured_model(tmp_path, model) -> None:
    """The model library greets a terminal with a banner and then checks for updates online. An engine
    that promises to call only the configured endpoint must do neither."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST") and k != "CI"}
    env |= {"AI_MODEL": "stand-in", "AI_BASE_URL": model.url, "PERSONA_NAME": "qee",
            "THINQEE_KB_PATH": str(FIXTURE), "THINQEE_DATA_DIR": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"), "CLAUDECODE": "1"}  # a reader for the banner
    run = subprocess.run([sys.executable, "-m", "thinqee.cli.main", "ask", "How do retros work?"],
                         env=env, cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert ANSWER["answer"] in run.stdout, run.stderr
    assert run.stderr == ""
    assert not (tmp_path / "cache").exists()


# --- the daily budget -------------------------------------------------------------------------


def test_parallel_questions_cannot_overspend_the_budget(serve, model) -> None:
    model.delay = 0.05
    app = serve(THINQEE_DAILY_BUDGET=3)
    replies = ask_all(app, [f"How do you run retro number {i}?" for i in range(10)], at_once=10)
    assert Counter(r["verdict"] for r in replies) == {"answer": 3, "budget": 7}


def test_a_follow_up_needs_budget_before_the_model_rewrites_it(serve, model) -> None:
    """Making sense of "why?" is a model call of its own, so it has to be covered as well."""
    client = TestClient(serve(THINQEE_DAILY_BUDGET=0))
    follow_up = {"question": "Why?", "history": [{"q": "Do you timebox retros?", "a": "Yes."}]}
    for body in (follow_up, {"question": "Why?", "context": "the retro page"}):
        assert client.post("/api/ask", json=body).json()["verdict"] == "budget"
    assert model.requests == []


def test_a_follow_up_costs_one_question_not_two(serve) -> None:
    client = TestClient(serve(THINQEE_DAILY_BUDGET=1))
    follow_up = {"question": "Why?", "history": [{"q": "Do you timebox retros?", "a": "Yes."}]}
    assert client.post("/api/ask", json=follow_up).json()["verdict"] == "answer"
    assert client.post("/api/ask", json={"question": "Anything else?"}).json()["verdict"] == "budget"
