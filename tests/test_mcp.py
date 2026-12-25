"""MCP + perspective-mode tests (Slice 08) — mocked, no network, no MCP client needed."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from thinqee.agents.schemas import AskResult, Verdict
from thinqee.api.app import create_app
from thinqee.api.cache import cache_key
from thinqee.config import get_settings
from thinqee.kb.loader import load_kb
from thinqee.kb.models import Lane
from thinqee.mcp.server import build_mcp_server

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"


class StubAnswer:
    """Records the mode it was called with; returns a canned AskResult."""

    def __init__(self, result: AskResult) -> None:
        self.result = result
        self.modes: list[str] = []

    def __call__(self, question: str, mode: str = "qa", page: str | None = None) -> AskResult:
        self.modes.append(mode)
        return self.result.model_copy(update={"question": question})


def _answer(**kw) -> AskResult:
    base: dict[str, Any] = dict(question="q", verdict=Verdict.ANSWER, answer="I timebox retros.",
                                sources=["methods/retros.md"], language="en", lane=Lane.CRAFT)
    base.update(kw)
    return AskResult(**base)


def _call(mcp, name: str, args: dict) -> str:
    return asyncio.run(mcp.call_tool(name, args)).content[0].text


# --- MCP tools ----------------------------------------------------------------------------

def test_tools_are_listed_read_only() -> None:
    mcp = build_mcp_server(StubAnswer(_answer()), persona_name="qee")
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert set(tools) == {"ask", "perspective"}
    ann = tools["ask"].annotations
    assert ann is not None and ann.read_only_hint is True


def test_ask_tool_routes_qa_and_cites() -> None:
    stub = StubAnswer(_answer())
    out = _call(build_mcp_server(stub, persona_name="qee"), "ask", {"question": "how retros?"})
    assert stub.modes == ["qa"]
    assert "timebox" in out and "methods/retros.md" in out


def test_perspective_tool_routes_perspective_mode() -> None:
    stub = StubAnswer(_answer(answer="Position: X\nStrongest counter: Y\nWhat would change: Z"))
    out = _call(build_mcp_server(stub, persona_name="qee"), "perspective", {"topic": "story points"})
    assert stub.modes == ["perspective"]
    assert "Position:" in out


def test_decline_passes_through_untouched() -> None:
    stub = StubAnswer(_answer(verdict=Verdict.DECLINE, answer="Not something I'll do.", sources=[]))
    out = _call(build_mcp_server(stub, persona_name="qee"), "ask", {"question": "gossip?"})
    assert out.strip() == "Not something I'll do."  # no sources footer, verbatim


# --- perspective mode on the API ----------------------------------------------------------

def test_api_mode_perspective_routes_and_keys_separately(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONA_NAME", "qee")
    stub = StubAnswer(_answer())
    kb = load_kb(FIXTURE, persona_name="qee")
    client = TestClient(create_app(get_settings(FIXTURE), kb=kb, ask_fn=stub))

    client.post("/api/ask", json={"question": "story points?", "mode": "perspective"})
    assert stub.modes == ["perspective"]
    # qa and perspective for the same question never collide in the cache.
    client.post("/api/ask", json={"question": "story points?", "mode": "qa"})
    assert stub.modes == ["perspective", "qa"]  # a second real call, not a cache hit


def test_cache_key_includes_mode() -> None:
    base = dict(kb_sha="a", prompt_version="v1", model_id="m")
    assert cache_key("q", **base, mode="qa") != cache_key("q", **base, mode="perspective")


# --- the remote endpoint, spoken to over HTTP the way a client does --------------------------

MCP_HEADERS = {"accept": "application/json, text/event-stream"}


def _remote(monkeypatch, tmp_path, ask_fn, *, host: str = "ask.example.eu", **env) -> TestClient:
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONA_NAME", "qee")
    monkeypatch.setenv("THINQEE_MCP", "1")
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    kb = load_kb(FIXTURE, persona_name="qee")
    return TestClient(create_app(get_settings(FIXTURE), kb=kb, ask_fn=ask_fn),
                      base_url=f"https://{host}", follow_redirects=False)


def _rpc(client: TestClient, method: str, params: dict, **headers) -> Any:
    """One JSON-RPC request to the documented address; returns the raw HTTP response."""
    return client.post("/mcp", headers={**MCP_HEADERS, **headers},
                       json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})


def _message(resp) -> dict:
    """The JSON-RPC message of a response, whichever of the two allowed encodings carries it."""
    if resp.headers["content-type"].startswith("text/event-stream"):
        data = [ln[5:].strip() for ln in resp.text.splitlines() if ln.startswith("data:")]
        return json.loads(next(d for d in data if d))
    return resp.json()


def _tool(client: TestClient, name: str, args: dict) -> dict:
    resp = _rpc(client, "tools/call", {"name": name, "arguments": args})
    assert resp.status_code == 200, resp.text
    return _message(resp)["result"]


def test_remote_endpoint_answers_at_the_documented_address(monkeypatch, tmp_path) -> None:
    """`/mcp`, on a public host name, without a redirect: what README and the notes promise."""
    with _remote(monkeypatch, tmp_path, StubAnswer(_answer())) as client:
        assert client.get("/healthz").status_code == 200
        result = _tool(client, "ask", {"question": "how retros?"})
    text = result["content"][0]["text"]
    assert "I timebox retros." in text and "methods/retros.md" in text


def test_remote_endpoint_refuses_foreign_web_pages(monkeypatch, tmp_path) -> None:
    """A browser always sends Origin. Only the sites the owner allows may drive the endpoint from
    one; programs send no Origin and are not affected."""
    with _remote(monkeypatch, tmp_path, StubAnswer(_answer()),
                 THINQEE_ALLOWED_ORIGINS="https://example.eu") as client:
        foreign = _rpc(client, "tools/list", {}, origin="https://evil.example")
        own = _rpc(client, "tools/list", {}, origin="https://example.eu")
        program = _rpc(client, "tools/list", {})
    assert (foreign.status_code, own.status_code, program.status_code) == (403, 200, 200)


def _says(client: TestClient, question: str) -> str:
    return _tool(client, "ask", {"question": question})["content"][0]["text"]


def test_remote_questions_count_against_the_daily_budget(monkeypatch, tmp_path) -> None:
    from thinqee import voice

    stub = StubAnswer(_answer())
    with _remote(monkeypatch, tmp_path, stub, THINQEE_DAILY_BUDGET=1) as client:
        assert "I timebox retros." in _says(client, "first?")
        assert _says(client, "second?") == voice.line("budget_exhausted", load_kb(FIXTURE))
    assert stub.modes == ["qa"]  # the second question never reached the model


def test_remote_questions_share_rate_limit_and_cache_with_the_api(monkeypatch, tmp_path) -> None:
    from thinqee import voice

    stub = StubAnswer(_answer())
    with _remote(monkeypatch, tmp_path, stub, THINQEE_RATE_PER_MIN=0, THINQEE_RATE_BURST=2) as client:
        client.post("/api/ask", json={"question": "how retros?"})
        assert "I timebox retros." in _says(client, "how retros?")
        assert stub.modes == ["qa"]  # answered from the cache the API filled
        assert _says(client, "a third one?") == voice.line("rate_limited", load_kb(FIXTURE))


def test_remote_tools_cap_the_question_length(monkeypatch, tmp_path) -> None:
    """The API caps a question at 500 characters. An uncapped tool would be the expensive way in."""
    stub = StubAnswer(_answer())
    with _remote(monkeypatch, tmp_path, stub) as client:
        for name, argument in (("ask", "question"), ("perspective", "topic")):
            assert _tool(client, name, {argument: "x" * 501})["isError"] is True
            assert _tool(client, name, {argument: ""})["isError"] is True
        listed = _message(_rpc(client, "tools/list", {}))["result"]["tools"]
    assert stub.modes == []
    assert listed[0]["inputSchema"]["properties"]["question"]["maxLength"] == 500  # a client can see it
