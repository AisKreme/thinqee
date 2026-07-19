"""MCP + perspective-mode tests (Slice 08) — mocked, no network, no MCP client needed."""

from __future__ import annotations

import asyncio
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
    res = asyncio.run(mcp.call_tool(name, args))
    content = res[0] if isinstance(res, tuple) else res
    return content[0].text


# --- MCP tools ----------------------------------------------------------------------------

def test_tools_are_listed_read_only() -> None:
    mcp = build_mcp_server(StubAnswer(_answer()), persona_name="qee")
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert set(tools) == {"ask", "perspective"}
    ann = tools["ask"].annotations
    assert ann is not None and ann.readOnlyHint is True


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


# --- remote transport smoke (mount + lifespan don't break the app) ------------------------

def test_remote_mcp_mount_does_not_break_app(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONA_NAME", "qee")
    monkeypatch.setenv("THINQEE_MCP", "1")
    kb = load_kb(FIXTURE, persona_name="qee")
    app = create_app(get_settings(FIXTURE), kb=kb, ask_fn=StubAnswer(_answer()))
    with TestClient(app) as client:  # context manager runs the (MCP) lifespan
        assert client.get("/healthz").status_code == 200
