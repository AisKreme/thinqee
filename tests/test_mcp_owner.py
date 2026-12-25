"""Owner-MCP (Slice Q18): backend seam + six tools, the local proxy for the learning loop.

No network: the remote backend is driven through a ``TestClient`` (httpx-based, sync) against a real
``create_app`` — full stack, the owner Bearer really authenticates. No model needed: the interviewer is
monkeypatched where a draft is exercised.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from thinqee.agents.schemas import AskResult, Verdict
from thinqee.api.app import create_app
from thinqee.config import get_settings
from thinqee.kb.loader import load_kb
from thinqee.kb.models import Lane
from thinqee.mcp.owner import LocalOwnerBackend, RemoteOwnerBackend, build_owner_mcp_server

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"
TOKEN = "s3cret-owner-token-at-least-32-chars-long"


def _stub_answer(question: str, mode: str = "qa", page: str | None = None) -> AskResult:
    return AskResult(question=question, verdict=Verdict.ANSWER, answer="ans", sources=[],
                     language="en", lane=Lane.CRAFT)


def _call(mcp, name: str, args: dict) -> str:
    return asyncio.run(mcp.call_tool(name, args)).content[0].text


def _fingerprint(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class FakeBackend:
    """A backend with no model / no server — exercises the tool wiring in isolation."""

    def __init__(self) -> None:
        self.resolved: list = []
        self.promoted: list = []

    def queue_list(self, status):
        return [{"id": 1, "question_text": "how deploy?", "verdict": "no_coverage",
                 "lane": "craft", "has_contact": False}]

    def queue_resolve(self, item_id, note_path):
        self.resolved.append((item_id, note_path))
        return {"ok": True}

    def digest(self, period):
        return {"period": period or "2026-W29", "total": 1,
                "verdict_split": {"no_coverage": 1}, "clusters": []}

    def interview_questions(self, question):
        return ["What exactly happened last time?"]

    def draft_note(self, question, answers):
        return {"filename": "methods/deploy.md", "dir": "methods",
                "content": "---\ntopic: deploy\ntype: method\ndrafted_by: ai:test\nsigned: false\n---\nI deploy.\n"}

    def promote_snippet(self, item_id, expected):
        self.promoted.append(item_id)
        return {"snippet": "- id: t\n", "target_hint": "evals/questions.md"}


# --- tool wiring --------------------------------------------------------------------------------

def test_owner_tools_listed_with_the_two_persona_tools() -> None:
    mcp = build_owner_mcp_server(FakeBackend(), _stub_answer, persona_name="qee")
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert names == {"ask", "perspective", "queue_list", "queue_resolve", "digest",
                     "interview_questions", "draft_note", "promote_snippet"}


def test_owner_flow_runs_end_to_end_via_tool_calls() -> None:
    be = FakeBackend()
    mcp = build_owner_mcp_server(be, _stub_answer, persona_name="qee")
    pending = json.loads(_call(mcp, "queue_list", {"status": "pending"}))
    assert pending[0]["id"] == 1
    qs = json.loads(_call(mcp, "interview_questions", {"question": "how deploy?"}))
    assert qs and isinstance(qs, list)
    draft = json.loads(_call(mcp, "draft_note",
                             {"question": "how deploy?", "answers": [{"q": "?", "a": "docker"}]}))
    assert "signed: false" in draft["content"] and "drafted_by: ai:" in draft["content"]
    _call(mcp, "queue_resolve", {"item_id": 1, "note_path": draft["filename"]})
    assert be.resolved == [(1, "methods/deploy.md")]


# --- remote backend: rides the owner Bearer over the real REST ---------------------------------

def _app_with_token(monkeypatch, tmp_path):
    monkeypatch.setenv("THINQEE_OWNER_TOKEN", TOKEN)
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PERSONA_NAME", "Qee")
    kb = load_kb(FIXTURE, persona_name="Qee")
    return create_app(get_settings(FIXTURE), kb=kb, ask_fn=_stub_answer)


def test_remote_backend_sends_bearer_and_hits_owner_rest(monkeypatch, tmp_path) -> None:
    app = _app_with_token(monkeypatch, tmp_path)
    client = TestClient(app)
    be = RemoteOwnerBackend("http://test", TOKEN, client=client)
    assert be.queue_list("pending") == []            # empty queue, but the authed call succeeded
    dg = be.digest("2026-W29")
    assert dg["period"] == "2026-W29" and dg["total"] == 0   # the digest endpoint answered too


def test_token_never_appears_in_errors_or_logs(monkeypatch, tmp_path) -> None:
    app = _app_with_token(monkeypatch, tmp_path)
    client = TestClient(app)
    bad = RemoteOwnerBackend("http://test", "the-wrong-token", client=client)
    with pytest.raises(RuntimeError) as ei:
        bad.queue_list("pending")                    # 401 → clean RuntimeError, no token echoed
    msg = str(ei.value)
    assert "the-wrong-token" not in msg and TOKEN not in msg and "401" in msg


def test_a_server_that_redirects_is_an_error_with_a_number() -> None:
    """`http://` often ends in one. Following it would send the token a second time, to another address."""
    client = httpx.Client(base_url="http://test", transport=httpx.MockTransport(
        lambda request: httpx.Response(301, headers={"location": "https://test/"})))
    with pytest.raises(RuntimeError, match="301"):
        RemoteOwnerBackend("http://test", TOKEN, client=client).queue_list("pending")


# --- local backend: reads the queue.db, drafts in-process, never writes the KB -----------------

def test_local_backend_reads_queue_db(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    from thinqee.api.queue import QueueLog

    QueueLog(tmp_path / "queue.db").log("how deploy?", "no_coverage", "craft",
                                        contact_email="asker@example.org")
    be = LocalOwnerBackend(get_settings(FIXTURE), load_kb(FIXTURE, persona_name="Qee"))
    items = be.queue_list("pending")
    assert len(items) == 1 and items[0]["question_text"] == "how deploy?"
    assert "contact_email" not in items[0] and items[0]["has_contact"] is True   # redacted


def _local_with_fake_draft(monkeypatch, tmp_path, *, note_type="method", topic="voice"):
    import thinqee.agents.interviewer as itv
    import thinqee.backend as backend
    from thinqee.agents.schemas import GapDraft

    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(backend, "build_model", lambda s: object())
    monkeypatch.setattr(itv, "draft_from_gap",
                        lambda *a, **k: GapDraft(topic=topic, type=note_type, body="I type only."))
    return LocalOwnerBackend(get_settings(FIXTURE), load_kb(FIXTURE, persona_name="Qee"))


def test_draft_note_returns_content_and_never_writes(monkeypatch, tmp_path) -> None:
    before = _fingerprint(FIXTURE)
    be = _local_with_fake_draft(monkeypatch, tmp_path)
    d = be.draft_note("voice?", [{"q": "?", "a": "no mic"}])
    assert d["filename"] == "methods/voice.md"
    assert "signed: false" in d["content"] and "drafted_by: ai:" in d["content"]
    assert _fingerprint(FIXTURE) == before           # the KB is byte-identical over the MCP path


def test_draft_note_never_names_an_existing_note(monkeypatch, tmp_path) -> None:
    """An agent writes the file it is told to. That must not be a note the owner has signed."""
    note = next(FIXTURE.glob("methods/*.md")).stem
    be = _local_with_fake_draft(monkeypatch, tmp_path, topic=f"../methods/{note}")
    assert be.draft_note("x?", [])["filename"] == f"methods/methods-{note}.md"
    be = _local_with_fake_draft(monkeypatch, tmp_path, topic=note)
    assert be.draft_note("x?", [])["filename"] == f"methods/{note}-2.md"


def test_logistics_draft_returns_hint_not_file(monkeypatch, tmp_path) -> None:
    be = _local_with_fake_draft(monkeypatch, tmp_path, note_type="logistics", topic="pricing")
    d = be.draft_note("what does it cost?", [])
    assert d["dir"] is None and "logistics.yaml" in d["hint"]
