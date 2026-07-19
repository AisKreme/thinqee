"""Q4.6 / Q8.1 — the two skins must never diverge. Both `<qee-terminal>` and `<qee-chat>` hit the same
`/api/ask`, cache and guardrails. The precise promise: a NON-`site` answer is identical across both
skins AND shared as one cache entry across pages (the two-stage cache — so a warmed chip serves every
URL); a `site` answer is deliberately page-specific (the chat sends `page` as a retrieval hint).
Model-free (a deterministic stub, no key in CI)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALSET = ROOT / "examples" / "qee" / "evals" / "questions.md"


def _answer_questions(n: int = 5) -> list[str]:
    from thinqee.evals.dataset import load_eval_set

    items = [it for it in load_eval_set(EVALSET) if it.expected == "answer"]
    return [it.question for it in items[:n]]


def _client(monkeypatch, tmp_path, fake):
    from fastapi.testclient import TestClient

    from thinqee.api.app import create_app
    from thinqee.config import get_settings
    from thinqee.kb.loader import load_kb

    # Isolate the SQLite cache per test so a persistent cache never leaks a stale answer across runs.
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONA_NAME", "qee")
    settings = get_settings("examples/qee")
    kb = load_kb("examples/qee", persona_name="qee")
    return TestClient(create_app(settings, kb=kb, ask_fn=fake))


def _ask(client, q: str, page: str | None) -> dict:
    return client.post("/api/ask", json={"question": q, "page": page, "lang": "en"}).json()


def test_non_site_answers_are_shared_across_pages_and_skins(monkeypatch, tmp_path) -> None:
    """A non-`site` answer is page-independent: the terminal (no page) and the chat (a page) get the
    identical answer, and the second request is a cache hit on the ONE shared page-less entry — the
    thing that keeps a globally warmed chip from re-running the model on every URL."""
    calls: list = []

    def fake(q, mode="qa", page=None):
        calls.append((q, page))
        return {"answer": f"ANSWER::{q}", "verdict": "answer", "sources": ["methods/retros.md"],
                "template_refs": [], "lane": "craft", "language": "en"}

    client = _client(monkeypatch, tmp_path, fake)
    q = _answer_questions(1)[0]
    term = _ask(client, q, None)       # <qee-terminal> sends no page
    chat = _ask(client, q, "/")        # <qee-chat> sends a page — but it's not a site answer
    assert term["answer"] == chat["answer"] and term["sources"] == chat["sources"]
    assert term["cached"] is False and chat["cached"] is True   # chat hit the shared page-less entry
    assert calls == [(q, None)]        # the model ran exactly once, for the terminal


def test_site_answers_are_page_specific(monkeypatch, tmp_path) -> None:
    """A `site` answer may legitimately differ per page (the page is a retrieval hint), and each page
    caches independently."""
    def fake(q, mode="qa", page=None):
        return {"answer": f"{q}@{page}", "verdict": "answer", "sources": ["site/booking.md"],
                "template_refs": [], "lane": "site", "language": "en"}

    client = _client(monkeypatch, tmp_path, fake)
    q = _answer_questions(1)[0]
    a, b = _ask(client, q, "/a"), _ask(client, q, "/b")
    assert a["answer"] != b["answer"]                 # site answers vary per page — the feature
    again = _ask(client, q, "/a")
    assert again["cached"] is True and again["answer"] == a["answer"]   # same page = cached


def test_no_skin_specific_answer_path() -> None:
    """Structural: both skins render answer/verdict/sources through the shared QeeCore protocol — neither
    re-implements the answer contract (a skin owning its own format is a core feature request in disguise)."""
    from thinqee.face.widget import CHAT_JS, TERMINAL_JS

    for src in (CHAT_JS.read_text(encoding="utf-8"), TERMINAL_JS.read_text(encoding="utf-8")):
        assert "protocol.ask(" in src               # the one shared request path
        assert "d.verdict" in src                   # renders the shared response fields
        assert ".sources" in src
