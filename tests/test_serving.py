"""The public endpoint with a real model client behind it: many visitors, a slow or broken model.

The other API tests stub the pipeline. These run it for real, against a model on localhost.
"""

from __future__ import annotations

import asyncio
import gc
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from model_server import ANSWER
from thinqee import voice
from thinqee.api.app import create_app
from thinqee.config import get_settings
from thinqee.kb.loader import load_kb

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"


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


def test_a_page_on_another_address_may_load_the_widget_and_ask(serve) -> None:
    """An address copied from the browser ends in a slash, and the header a browser sends never does."""
    client = TestClient(serve(THINQEE_ALLOWED_ORIGINS="https://bakery.example/, https://blog.example"))
    for origin in ("https://bakery.example", "https://blog.example"):
        page = {"Origin": origin}
        for reply in (client.get("/widget.js", headers=page), client.get("/api/config", headers=page),
                      client.post("/api/ask", json={"question": "How do you run retros?"}, headers=page)):
            assert reply.headers.get("access-control-allow-origin") == origin, reply.request.url
    stranger = client.get("/widget.js", headers={"Origin": "https://elsewhere.example"})
    assert "access-control-allow-origin" not in stranger.headers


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


# --- a slow or broken model -------------------------------------------------------------------


def test_a_model_that_hangs_ends_in_a_clean_503(serve, model) -> None:
    model.delay = 5
    app = serve(THINQEE_ANSWER_TIMEOUT=0.4)
    started = time.monotonic()
    [reply] = ask_all(app, ["How do retros work?"])
    assert time.monotonic() - started < 2
    assert (reply["status"], reply["verdict"]) == (503, "unavailable")
    assert reply["answer"] == voice.line("unavailable", load_kb(FIXTURE), lang="en")


def test_a_model_that_fails_ends_in_a_clean_503_and_a_discreet_log(serve, model, caplog) -> None:
    model.status = 401
    [reply] = ask_all(serve(AI_API_KEY="sk-secret"), ["How does Jane Doe run retros?"])
    assert (reply["status"], reply["verdict"]) == (503, "unavailable")
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name == "thinqee")
    assert "401" in logged  # enough for the owner to see that the key is wrong
    assert "Jane Doe" not in logged and "sk-secret" not in logged


def test_a_failure_nobody_waits_for_stays_out_of_the_log(serve, model, caplog) -> None:
    """Python prints an exception that nobody collects, with its message and everything in it."""
    model.status, model.delay = 400, 0.2
    app = serve()

    async def go() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            asking = asyncio.create_task(
                client.post("/api/ask", json={"question": "How does Jane Doe run retros?"}))
            await asyncio.sleep(0.1)
            asking.cancel()
            await asyncio.sleep(0.3)

    asyncio.run(go())
    gc.collect()
    assert len(model.requests) == 1  # the question was on its way when the visitor left
    assert "Jane Doe" not in caplog.text


def test_a_visitor_waits_out_a_rate_limit_once(serve, model, monkeypatch) -> None:
    """The provider is busy. Asking again and again would only keep it busy and the visitor waiting."""
    from thinqee.agents import retry

    monkeypatch.setattr(retry, "BASE_DELAY", 0.01)
    model.status = 429
    [reply] = ask_all(serve(), ["How do retros work?"])
    assert (reply["status"], reply["verdict"]) == (503, "unavailable")
    assert len(model.requests) <= 2 * 3  # the provider's own client tries three times per call


def test_the_same_question_asked_at_once_fails_once(serve, model) -> None:
    """Five people tap the same suggestion while the model hangs. One attempt, one share of the
    budget, and nobody queues behind the others for a second and third time limit."""
    model.delay = 5
    app = serve(THINQEE_ANSWER_TIMEOUT=0.4)
    started = time.monotonic()
    replies = ask_all(app, ["How do retros work?"] * 5)
    assert [r["status"] for r in replies] == [503] * 5
    assert time.monotonic() - started < 2
    assert len(model.requests) == 1
    assert app.state.cache.budget_count() == 1


def test_a_visitor_who_leaves_does_not_take_the_answer_along(serve, model) -> None:
    model.delay = 0.2
    app = serve()

    async def go() -> dict:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            first, second = (asyncio.create_task(
                client.post("/api/ask", json={"question": "How do retros work?"})) for _ in range(2))
            await asyncio.sleep(0.1)
            first.cancel()
            return (await second).json()

    assert asyncio.run(go())["verdict"] == "answer"
    assert len(model.requests) == 2  # one gatekeeper call, one answer


def test_the_health_check_answers_while_every_worker_waits_for_the_model(serve, model) -> None:
    """A platform restarts a container whose health check hangs, and with it every open question."""
    model.delay = 5
    app = serve(THINQEE_ANSWER_TIMEOUT=1.5)

    async def go() -> float:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            asking = [asyncio.create_task(client.post("/api/ask", json={"question": f"Question {i}?"}))
                      for i in range(60)]
            await asyncio.sleep(0.5)
            started = time.monotonic()
            assert (await client.get("/healthz")).status_code == 200
            took = time.monotonic() - started
            await asyncio.gather(*asking)
            return took

    assert asyncio.run(go()) < 0.5
