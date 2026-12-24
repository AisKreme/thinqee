"""The owner console (Slice Q12): the learning loop, reachable from a browser instead of an ssh session.

These tests pin the three properties that make a console safe to put on a public deployment: it does
not exist without a token, it never hands out a consent address, and it never writes to the KB.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from thinqee.api.app import create_app
from thinqee.config import ConfigError, get_settings
from thinqee.kb.loader import load_kb

TOKEN = "s3cret-owner-token-at-least-32-chars-long"


def _answer(question, mode="qa", page=None):
    from thinqee.agents.schemas import AskResult

    return AskResult(question=question, verdict="answer", answer="from the notes.",
                     sources=["methods/setup.md"], language="en")


@pytest.fixture
def kb():
    return load_kb("examples/qee", persona_name="Qee")


def _client(monkeypatch, tmp_path, kb, *, token: str | None = TOKEN) -> TestClient:
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PERSONA_NAME", "Qee")
    if token is None:
        monkeypatch.delenv("THINQEE_OWNER_TOKEN", raising=False)
    else:
        monkeypatch.setenv("THINQEE_OWNER_TOKEN", token)
    return TestClient(create_app(get_settings("examples/qee"), kb=kb, ask_fn=_answer))


def _auth(token: str = TOKEN) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _console(monkeypatch, tmp_path, kb) -> str:
    """The signed-in console page text (the server bounces an unauthenticated GET to `/`)."""
    client = _client(monkeypatch, tmp_path, kb)
    client.post("/api/owner/login", json={"token": TOKEN})
    return client.get("/console").text


# --- ADR-022: the door on / --------------------------------------------------------------------

def test_owner_api_does_not_exist_without_a_token(monkeypatch, tmp_path, kb) -> None:
    """No token configured → the owner routes are never registered. A deployment that hasn't opted
    in doesn't advertise the surface at all; `/` is the setup page (ADR-022), not a demo."""
    client = _client(monkeypatch, tmp_path, kb, token=None)
    assert client.get("/api/owner/status", headers=_auth()).status_code == 404
    assert client.get("/api/owner/queue", headers=_auth()).status_code == 404
    home = client.get("/").text
    assert "THINQEE_OWNER_TOKEN" in home     # the first-run page names the one env var…
    assert "/studio" in home                 # …and points at the open studio
    assert "qee-own" not in home             # no console markup without a token


def test_door_shows_login_when_token_set_and_not_signed_in(monkeypatch, tmp_path, kb) -> None:
    r = _client(monkeypatch, tmp_path, kb).get("/")
    assert r.status_code == 200
    assert "qsh-login" in r.text and "/api/owner/login" in r.text
    assert r.headers["cache-control"] == "no-store"


def test_door_redirects_to_console_when_signed_in(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    client.post("/api/owner/login", json={"token": TOKEN})    # sets the cookie in the client jar
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/console"


def test_door_never_contains_kb_content_or_the_token(monkeypatch, tmp_path, kb) -> None:
    """The replacement for Q14's byte-identical rule: whatever state the door is in, it never leaks
    what only the signed-in console may show — KB text, queue text, or the token itself."""
    login = _client(monkeypatch, tmp_path, kb).get("/").text
    setup = _client(monkeypatch, tmp_path, kb, token=None).get("/").text
    a_note_line = "The agents"                                # from examples/qee methods/the-agents.md
    for page in (login, setup):
        assert TOKEN not in page
        assert a_note_line not in page
        assert "sessionStorage" not in page                   # the page JS never holds the token


# --- the gate ----------------------------------------------------------------------------------

def test_owner_api_401s_without_and_with_a_wrong_token(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    assert client.get("/api/owner/status").status_code == 401
    assert client.get("/api/owner/status", headers=_auth("wrong")).status_code == 401
    assert client.get("/api/owner/status", headers=_auth()).status_code == 200


def test_brute_force_is_rate_limited(monkeypatch, tmp_path, kb) -> None:
    """A wrong token is cheap to retry — so it isn't. Guessing gets throttled to a crawl."""
    client = _client(monkeypatch, tmp_path, kb)
    codes = [client.get("/api/owner/status", headers=_auth(f"guess-{i}")).status_code
             for i in range(12)]
    assert codes[0] == 401 and 429 in codes          # the guessing stops long before it gets anywhere
    # …and the real token still works once you have it (the limiter guards attempts, not the owner).
    assert client.get("/api/owner/status", headers=_auth()).status_code == 200


def test_someone_elses_guessing_does_not_slow_the_owner(monkeypatch, tmp_path, kb) -> None:
    """Behind the proxy every connection comes from the proxy. Guesses count against the visitor."""
    monkeypatch.setenv("THINQEE_TRUST_PROXY", "1")
    client = _client(monkeypatch, tmp_path, kb)

    def guess(address: str) -> int:
        headers = {**_auth("wrong"), "X-Forwarded-For": address}
        return client.get("/api/owner/status", headers=headers).status_code

    assert 429 in [guess("203.0.113.7") for _ in range(12)]
    assert guess("198.51.100.4") == 401


def test_owner_responses_are_never_cached(monkeypatch, tmp_path, kb) -> None:
    r = _client(monkeypatch, tmp_path, kb).get("/api/owner/status", headers=_auth())
    assert r.headers["cache-control"] == "no-store"


def test_owner_routes_stay_out_of_any_schema(monkeypatch, tmp_path, kb) -> None:
    """Even with THINQEE_DEV=1 (Swagger on), the owner routes are absent from the schema."""
    monkeypatch.setenv("THINQEE_DEV", "1")
    schema = _client(monkeypatch, tmp_path, kb).get("/api/openapi.json").json()
    assert not any(p.startswith("/api/owner") for p in schema["paths"])


# --- Q14: the console door — login cookie, /console page, studio gate --------------------------

def test_login_sets_httponly_samesite_cookie(monkeypatch, tmp_path, kb) -> None:
    r = _client(monkeypatch, tmp_path, kb).post("/api/owner/login", json={"token": TOKEN})
    assert r.status_code == 200 and r.json()["ok"] is True
    sc = r.headers["set-cookie"].lower()
    assert "qee-owner=" in sc and "httponly" in sc and "samesite=strict" in sc
    assert "max-age" not in sc                                 # session cookie — dies with the browser


@pytest.mark.parametrize(("headers", "secure"), [({"X-Forwarded-For": "203.0.113.7"}, True), ({}, False)])
def test_the_cookie_is_https_only_when_the_owner_came_through_the_proxy(
        monkeypatch, tmp_path, kb, headers, secure) -> None:
    """The compose file trusts Caddy and also opens the port on the machine itself. There is no TLS on
    that way in, and Safari drops a `Secure` cookie even from localhost: signing in would do nothing."""
    monkeypatch.setenv("THINQEE_TRUST_PROXY", "1")
    r = _client(monkeypatch, tmp_path, kb).post("/api/owner/login", json={"token": TOKEN}, headers=headers)
    assert ("secure" in r.headers["set-cookie"].lower()) is secure


def test_wrong_login_401_then_rate_limited(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    codes = [client.post("/api/owner/login", json={"token": f"nope-{i}"}).status_code for i in range(12)]
    assert codes[0] == 401 and 429 in codes                   # guessing gets throttled to a crawl


def test_characters_a_token_cannot_have_are_a_failed_sign_in_not_a_crash(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    for nonsense in ("Schlüssel", "", " "):
        assert client.post("/api/owner/login", json={"token": nonsense}).status_code == 401
    bearer = [(b"authorization", "Bearer Schlüssel".encode())]
    assert client.get("/api/owner/status", headers=bearer).status_code == 401
    assert client.get("/", headers=bearer).status_code == 200


@pytest.mark.parametrize("token", ["Übergroßer-Schlüssel-mit-32-Zeichen-oder-mehr", "hunter2", "x" * 31])
def test_a_token_that_locks_out_the_owner_or_nobody_stops_the_start(monkeypatch, tmp_path, kb, token) -> None:
    """It has to travel in a header and in a cookie, where an umlaut would lock the owner out. And it is the
    only lock there is, so it must be too long to guess."""
    with pytest.raises(ConfigError, match="THINQEE_OWNER_TOKEN.*openssl rand"):
        _client(monkeypatch, tmp_path, kb, token=token)


def test_the_owners_pages_run_their_own_script_and_sit_in_no_frame(monkeypatch, tmp_path, kb) -> None:
    """A page that may be framed can be laid invisibly under something else to click on. The addresses in
    THINQEE_ALLOWED_ORIGINS are for the widget, which is no page and needs no frame."""
    monkeypatch.setenv("THINQEE_ALLOWED_ORIGINS", "https://example.org")
    client = _client(monkeypatch, tmp_path, kb)
    pages = {"login": client.get("/")}
    client.post("/api/owner/login", json={"token": TOKEN})
    pages |= {"console": client.get("/console"), "studio": client.get("/studio"),
              "setup": _client(monkeypatch, tmp_path, kb, token=None).get("/")}
    for name, page in pages.items():
        policy = page.headers["content-security-policy"]
        assert page.status_code == 200 and "frame-ancestors 'none'" in policy, name
        if name != "studio":  # its preview runs the widget from a document of its own
            assert "script-src" in policy and "script-src 'self' 'unsafe-inline'" not in policy, name


def test_cookie_authenticates_owner_api(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    client.post("/api/owner/login", json={"token": TOKEN})    # sets the cookie in the client jar
    r = client.get("/api/owner/status")                       # no Authorization header — cookie rides
    assert r.status_code == 200 and r.json()["persona_name"] == "Qee"


def test_bearer_still_authenticates_owner_api(monkeypatch, tmp_path, kb) -> None:
    # curl / tests / the MCP proxy path never touch the cookie.
    r = _client(monkeypatch, tmp_path, kb).get("/api/owner/status", headers=_auth())
    assert r.status_code == 200


def test_logout_clears_cookie(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    client.post("/api/owner/login", json={"token": TOKEN})
    assert client.get("/api/owner/status").status_code == 200
    client.post("/api/owner/logout")
    assert client.get("/api/owner/status").status_code == 401  # the cookie is gone → signed out


def test_login_absent_without_token_env(monkeypatch, tmp_path, kb) -> None:
    # Off means invisible: no token → the login route was never registered (404, not 401).
    assert _client(monkeypatch, tmp_path, kb, token=None).post(
        "/api/owner/login", json={"token": "anything"}).status_code == 404


def test_console_404s_without_token(monkeypatch, tmp_path, kb) -> None:
    assert _client(monkeypatch, tmp_path, kb, token=None).get("/console").status_code == 404


def test_console_bounces_to_the_door_when_not_signed_in(monkeypatch, tmp_path, kb) -> None:
    r = _client(monkeypatch, tmp_path, kb).get("/console", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_console_served_signed_in_and_no_store(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    client.post("/api/owner/login", json={"token": TOKEN})
    r = client.get("/console")
    assert r.status_code == 200 and "qee-own-stats" in r.text   # the signed-in app, no login view
    assert r.headers["cache-control"] == "no-store"


def test_studio_redirects_when_token_set(monkeypatch, tmp_path, kb) -> None:
    r = _client(monkeypatch, tmp_path, kb).get("/studio", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_studio_serves_with_cookie(monkeypatch, tmp_path, kb) -> None:
    client = _client(monkeypatch, tmp_path, kb)
    client.post("/api/owner/login", json={"token": TOKEN})
    assert client.get("/studio").status_code == 200


def test_studio_open_without_token(monkeypatch, tmp_path, kb) -> None:
    assert _client(monkeypatch, tmp_path, kb, token=None).get("/studio").status_code == 200


# --- what the console may see ------------------------------------------------------------------

def test_status_reports_what_is_actually_deployed(monkeypatch, tmp_path, kb) -> None:
    body = _client(monkeypatch, tmp_path, kb).get("/api/owner/status", headers=_auth()).json()
    assert body["persona_name"] == "Qee"
    assert body["note_count"] == kb.manifest.note_count
    assert body["kb_sha"] == kb.manifest.kb_commit_sha
    assert body["pending_count"] == 0 and body["engine_version"]


# --- Q26: the effective model per role — slugs only, never a key ------------------------------

def test_status_reports_models_per_role_and_never_a_key(monkeypatch, tmp_path, kb) -> None:
    monkeypatch.setenv("AI_MODEL", "mistral:main")
    monkeypatch.setenv("AI_MODEL_DIGEST", "mistral:mistral-small-latest")
    monkeypatch.setenv("AI_API_KEY", "sk-super-secret-key-value")
    r = _client(monkeypatch, tmp_path, kb).get("/api/owner/status", headers=_auth())
    models = r.json()["models"]
    assert models["default"] == "mistral:main"
    assert models["digest"] == "mistral:mistral-small-latest"
    assert models["interviewer"] == models["default"]            # unset role follows the default
    assert set(models) == {"default", "fast", "judge", "interviewer", "librarian", "digest"}
    assert "sk-super-secret-key-value" not in r.text             # a key never enters the response


def test_console_shows_the_models_card(monkeypatch, tmp_path, kb) -> None:
    console = _console(monkeypatch, tmp_path, kb)
    assert 'id="qee-own-models"' in console and "renderModels" in console
    assert "AI_MODEL_INTERVIEWER" in console                     # the how-to-change hint names the vars


def test_queue_shows_the_gaps_and_redacts_the_consent_address(monkeypatch, tmp_path, kb) -> None:
    """The console's whole point: the questions the notes could not answer. Its whole restraint: it
    never sees the address that was opted in for a single follow-up mail."""
    client = _client(monkeypatch, tmp_path, kb)
    from thinqee.api.queue import QueueLog

    q = QueueLog(tmp_path / "queue.db")
    q.log("what about voice input?", "no_coverage", "craft", contact_email="asker@example.org")
    q.log("who maintains this?", "decline", "values")

    items = client.get("/api/owner/queue", headers=_auth()).json()["items"]
    assert {i["question_text"] for i in items} == {"what about voice input?", "who maintains this?"}
    assert all("contact_email" not in i for i in items)      # never leaves the server…
    assert [i["has_contact"] for i in items].count(True) == 1  # …but the owner knows one is waiting


def test_console_renders_visitor_text_with_textcontent_only(monkeypatch, tmp_path, kb) -> None:
    """Queue rows are visitor-authored strings. The console builds every cell with textContent, so a
    question containing markup is text, not script — this is the console's only XSS surface."""
    console = _console(monkeypatch, tmp_path, kb)
    assert "innerHTML" not in console
    assert "textContent" in console
    assert "sessionStorage" not in console and "Authorization" not in console  # no token in the page JS


# --- Q11.3: the gap interview runs in the browser and ends in a downloaded, unsigned draft --------

def _router_client(monkeypatch, tmp_path, kb, *, gap_fn, draft_fn):
    """A minimal app carrying just the owner router with injected interview fns (no model needed)."""
    from fastapi import FastAPI

    from thinqee.api.owner import build_owner_router
    from thinqee.api.queue import QueueLog
    from thinqee.config import get_settings

    monkeypatch.setenv("THINQEE_OWNER_TOKEN", TOKEN)
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PERSONA_NAME", "Qee")
    queue = QueueLog(tmp_path / "queue.db")
    routers = build_owner_router(get_settings("examples/qee"), kb, queue, gap_fn=gap_fn, draft_fn=draft_fn)
    assert routers is not None  # a token is set above, so the routers exist
    app = FastAPI()
    for r in routers:  # [auth_router (login/logout), protected_router]
        app.include_router(r)
    return TestClient(app), queue


def _fake_gap(question):
    return ["What exactly happened the last time?", "Where do you differ from the textbook?"]


def _fake_draft(question, transcript):
    from thinqee.agents.schemas import GapDraft
    return GapDraft(topic="voice-input", type="method", body="I don't support voice yet; typed only.")


def test_a_downloaded_draft_is_not_named_like_an_existing_note(monkeypatch, tmp_path, kb) -> None:
    from thinqee.agents.schemas import GapDraft

    client, _ = _router_client(monkeypatch, tmp_path, kb, gap_fn=_fake_gap,
                               draft_fn=lambda *_: GapDraft(topic="Setup", type="method", body="x"))
    assert (Path("examples/qee/methods/setup.md")).is_file()
    draft = client.post("/api/owner/interview/draft", headers=_auth(), json={"question": "x", "answers": []})
    assert draft.json()["filename"] == "methods/setup-2.md"


def _tree_fingerprint(root: Path) -> dict:
    import hashlib
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_interview_roundtrip_pending_to_draft_to_resolved(monkeypatch, tmp_path, kb) -> None:
    client, queue = _router_client(monkeypatch, tmp_path, kb, gap_fn=_fake_gap, draft_fn=_fake_draft)
    item_id = queue.log("can visitors talk by voice?", "no_coverage", "craft")

    qs = client.post("/api/owner/interview/questions", headers=_auth(),
                     json={"question": "can visitors talk by voice?"}).json()
    assert len(qs["questions"]) == 2

    draft = client.post("/api/owner/interview/draft", headers=_auth(), json={
        "question": "can visitors talk by voice?",
        "answers": [{"q": qs["questions"][0], "a": "no mic support"}],
    }).json()
    assert draft["filename"] == "methods/voice-input.md"
    assert "signed: false" in draft["content"]         # unsigned by construction — the browser can't sign

    r = client.post(f"/api/owner/queue/{item_id}/resolve", headers=_auth(),
                    json={"note_path": draft["filename"]})
    assert r.status_code == 200
    assert queue.pending() == []                         # the gap left the queue


def test_logistics_gap_returns_a_hint_not_a_note_dir(monkeypatch, tmp_path, kb) -> None:
    def draft_logistics(question, transcript):
        from thinqee.agents.schemas import GapDraft
        return GapDraft(topic="pricing", type="logistics", body="It costs €X per month.")

    client, _ = _router_client(monkeypatch, tmp_path, kb, gap_fn=_fake_gap, draft_fn=draft_logistics)
    d = client.post("/api/owner/interview/draft", headers=_auth(),
                    json={"question": "what does it cost?", "answers": []}).json()
    assert d["dir"] is None and "logistics.yaml" in d["hint"]


def test_interview_never_writes_under_the_kb_path(monkeypatch, tmp_path, kb) -> None:
    """The console's core invariant, made executable: the whole gap → draft flow leaves the knowledge
    base on the server byte-for-byte unchanged. Notes are drafts you download, never server writes."""
    kb_root = Path("examples/qee")
    before = _tree_fingerprint(kb_root)
    client, queue = _router_client(monkeypatch, tmp_path, kb, gap_fn=_fake_gap, draft_fn=_fake_draft)
    item_id = queue.log("can visitors talk by voice?", "no_coverage", "craft")
    d = client.post("/api/owner/interview/draft", headers=_auth(),
                    json={"question": "can visitors talk by voice?", "answers": []}).json()
    client.post(f"/api/owner/queue/{item_id}/resolve", headers=_auth(),
                json={"note_path": d["filename"]})
    assert _tree_fingerprint(kb_root) == before          # not one byte of the KB moved


def test_interview_modal_uses_textcontent_for_the_question(monkeypatch, tmp_path, kb) -> None:
    console = _console(monkeypatch, tmp_path, kb)
    assert 'id="qee-own-mq"' in console
    assert "innerHTML" not in console                    # the whole console stays innerHTML-free


def test_interview_endpoint_503s_when_the_model_is_unavailable(monkeypatch, tmp_path, kb) -> None:
    def boom(question):
        raise RuntimeError("AI_MODEL needs an API key")

    client, _ = _router_client(monkeypatch, tmp_path, kb, gap_fn=boom, draft_fn=_fake_draft)
    r = client.post("/api/owner/interview/questions", headers=_auth(), json={"question": "q"})
    assert r.status_code == 503 and "API key" in r.json()["detail"]


# --- Q11.4: promote a real question into an eval candidate (a snippet, never a server write) -------

def test_promote_returns_a_valid_eval_snippet_and_marks_promoted(monkeypatch, tmp_path, kb) -> None:
    import yaml

    from thinqee.evals.dataset import EvalItem

    client, queue = _router_client(monkeypatch, tmp_path, kb, gap_fn=_fake_gap, draft_fn=_fake_draft)
    item_id = queue.log("can visitors talk by voice?", "no_coverage", "craft")
    r = client.post(f"/api/owner/queue/{item_id}/promote", headers=_auth(),
                    json={"expected": "no_coverage"}).json()
    assert r["target_hint"] == "evals/questions.md"
    item = EvalItem.model_validate(yaml.safe_load(r["snippet"])[0])       # a real, loadable eval item
    assert item.expected == "no_coverage" and item.question == "can visitors talk by voice?"
    assert next(x for x in queue.all() if x["id"] == item_id)["promoted"] == 1


def test_promote_rejects_an_unknown_category(monkeypatch, tmp_path, kb) -> None:
    client, queue = _router_client(monkeypatch, tmp_path, kb, gap_fn=_fake_gap, draft_fn=_fake_draft)
    item_id = queue.log("who maintains this?", "decline", "values")
    r = client.post(f"/api/owner/queue/{item_id}/promote", headers=_auth(), json={"expected": "maybe"})
    assert r.status_code == 400


# --- Q15: the read-only KB inspector ----------------------------------------------------------

def test_kb_listing_shows_signed_state_and_lane(monkeypatch, tmp_path, kb) -> None:
    body = _client(monkeypatch, tmp_path, kb).get("/api/owner/kb", headers=_auth()).json()
    assert body["kb_sha"] == kb.manifest.kb_commit_sha
    by_topic = {n["topic"]: n for n in body["notes"]}
    row = by_topic["the-agents"]                                  # a signed craft method note
    assert row["lane"] == "craft" and row["type"] == "method" and row["signed"] is True
    assert row["path"] == "methods/the-agents.md" and row["words"] > 0
    assert len(body["notes"]) == kb.manifest.note_count


def test_kb_detail_returns_raw_note_by_topic(monkeypatch, tmp_path, kb) -> None:
    d = _client(monkeypatch, tmp_path, kb).get("/api/owner/kb/the-agents", headers=_auth()).json()
    assert d["path"] == "methods/the-agents.md"
    assert d["frontmatter"]["topic"] == "the-agents" and d["frontmatter"]["signed"] is True
    assert "# The agents" in d["raw"] and "signed: true" in d["raw"]   # the deployed file bytes, raw


def test_kb_detail_unknown_topic_404s(monkeypatch, tmp_path, kb) -> None:
    assert _client(monkeypatch, tmp_path, kb).get(
        "/api/owner/kb/no-such-topic", headers=_auth()).status_code == 404


def test_kb_coverage_reads_the_eval_set(monkeypatch, tmp_path, kb) -> None:
    body = _client(monkeypatch, tmp_path, kb).get("/api/owner/kb", headers=_auth()).json()
    by_path = {n["path"]: n for n in body["notes"]}
    assert by_path["methods/setup.md"]["eval_items"]              # covered by the craft-setup items
    assert all(isinstance(n["eval_items"], list) for n in body["notes"])  # file present → lists, not null


def test_kb_coverage_degrades_to_null_without_eval_file(monkeypatch, tmp_path, kb) -> None:
    import shutil

    dst = tmp_path / "kb"
    shutil.copytree("examples/qee", dst, ignore=shutil.ignore_patterns("evals"))  # notes, no evals/
    monkeypatch.setenv("THINQEE_OWNER_TOKEN", TOKEN)
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONA_NAME", "Qee")
    kb2 = load_kb(dst, persona_name="Qee")
    app = create_app(get_settings(str(dst)), kb=kb2, ask_fn=_answer)
    body = TestClient(app).get("/api/owner/kb", headers=_auth()).json()
    assert body["notes"] and all(n["eval_items"] is None for n in body["notes"])   # degraded to "—"


def test_inspector_never_writes(monkeypatch, tmp_path, kb) -> None:
    """The read-only invariant, executable: listing and reading notes leaves the KB byte-for-byte."""
    kb_root = Path("examples/qee")
    before = _tree_fingerprint(kb_root)
    client = _client(monkeypatch, tmp_path, kb)
    client.get("/api/owner/kb", headers=_auth())
    client.get("/api/owner/kb/the-agents", headers=_auth())
    assert _tree_fingerprint(kb_root) == before


def test_the_console_works_without_a_mouse(monkeypatch, tmp_path, kb) -> None:
    """A `<dialog>` brings Escape, the focus and a page behind it that is out of reach. A row with a click
    handler is invisible to the keyboard, and an `alert()` hides the answers it is about."""
    console = _console(monkeypatch, tmp_path, kb)
    assert '<dialog class="qee-own-modal" id="qee-own-modal" aria-labelledby="qee-own-mtitle">' in console
    assert "showModal()" in console and "alert(" not in console
    assert "tr.onclick" not in console
    assert 'id="qsh-err" role="alert"' in _client(monkeypatch, tmp_path, kb).get("/").text


def test_console_kb_section_uses_textcontent_only(monkeypatch, tmp_path, kb) -> None:
    console = _console(monkeypatch, tmp_path, kb)
    assert "renderKB" in console and 'id="qee-own-kb"' in console   # the Knowledge section is wired in
    assert "innerHTML" not in console                               # KB rows built with textContent


def test_console_marks_uncovered_notes(monkeypatch, tmp_path, kb) -> None:
    console = _console(monkeypatch, tmp_path, kb)
    assert "uncovered" in console                                   # the blind-spot marker is present


# --- Q16: feedback queue schema (answered_unhelpful + praise) ---------------------------------

def test_log_unhelpful_dedupes_on_answer_key_and_increments(tmp_path) -> None:
    from thinqee.api.queue import QueueLog

    q = QueueLog(tmp_path / "queue.db")
    q.log_unhelpful("how do I deploy?", "craft", answer_key="abc")
    q.log_unhelpful("how do I deploy?", "craft", answer_key="abc")   # same answer → same row, hits++
    q.log_unhelpful("a different one?", "values", answer_key="xyz")
    rows = q.pending()
    unhelpful = [r for r in rows if r["verdict"] == "answered_unhelpful"]
    assert len(unhelpful) == 2                                       # one row per distinct answer key
    by_key = {r["answer_key"]: r for r in unhelpful}
    assert by_key["abc"]["hits"] == 2 and by_key["xyz"]["hits"] == 1


def test_praise_counts_without_queue_row(tmp_path) -> None:
    from thinqee.api.queue import QueueLog

    q = QueueLog(tmp_path / "queue.db")
    q.praise_increment("abc")
    q.praise_increment("abc")
    q.praise_increment("def")
    assert q.praise_total() == 3
    assert q.pending() == []                                         # praise never creates a queue item


def test_existing_queue_db_migrates_additively(tmp_path) -> None:
    """A DB created before Q16 (no answer_key/hits, no praise table) opens and works, no rewrite."""
    import sqlite3

    path = tmp_path / "queue.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE queue (id INTEGER PRIMARY KEY AUTOINCREMENT, question_text TEXT NOT NULL, "
        "verdict TEXT NOT NULL, lane TEXT, contact_email TEXT, created_at REAL NOT NULL, "
        "resolved_at REAL, note_path TEXT, email_sent_at REAL, promoted INTEGER DEFAULT 0)"
    )
    conn.execute("INSERT INTO queue (question_text, verdict, lane, created_at) VALUES ('old?', 'decline', 'values', 1.0)")
    conn.commit()
    conn.close()

    from thinqee.api.queue import QueueLog

    q = QueueLog(path)                                              # _init migrates additively
    assert q.pending()[0]["hits"] == 1                             # the pre-Q16 row reads with hits=1
    q.log_unhelpful("new?", "craft", answer_key="k")
    q.praise_increment("k")
    assert q.praise_total() == 1


def test_owner_status_reports_praise_count(monkeypatch, tmp_path, kb) -> None:
    from thinqee.api.queue import QueueLog

    QueueLog(tmp_path / "queue.db").praise_increment("abc")        # seed one praise on the data volume
    body = _client(monkeypatch, tmp_path, kb).get("/api/owner/status", headers=_auth()).json()
    assert body["praise_count"] == 1


def test_console_shows_hits_column(monkeypatch, tmp_path, kb) -> None:
    console = _console(monkeypatch, tmp_path, kb)
    assert '"hits"' in console and "answered_unhelpful" in console   # the new column + verdict handling
    assert "praise_count" in console and "helpful votes" in console  # the status stat


# --- Q18: GET /api/owner/digest ---------------------------------------------------------------

def _seed_row_at(db_path, question, verdict, when) -> None:
    import sqlite3

    from thinqee.api.queue import QueueLog

    QueueLog(db_path)                                            # ensure the schema exists
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO queue (question_text, verdict, lane, created_at) VALUES (?, ?, ?, ?)",
                 (question, verdict, "craft", when))
    conn.commit()
    conn.close()


def _no_model(monkeypatch) -> None:
    """Force the digest's clustering off so the test is hermetic (no network) — the endpoint then
    degrades to stats-only, which is exactly the path under test."""
    import thinqee.backend as backend

    def _boom(_settings):
        raise RuntimeError("no key in test")

    monkeypatch.setattr(backend, "build_model", _boom)


def test_digest_endpoint_scopes_to_period(monkeypatch, tmp_path, kb) -> None:
    from thinqee.learning.digest import week_bounds

    _no_model(monkeypatch)
    _, s10, _ = week_bounds("2026-W10")
    _, s11, _ = week_bounds("2026-W11")
    db = tmp_path / "queue.db"
    _seed_row_at(db, "week 10 gap", "decline", s10 + 100)
    _seed_row_at(db, "week 11 gap a", "no_coverage", s11 + 100)
    _seed_row_at(db, "week 11 gap b", "no_coverage", s11 + 200)
    client = _client(monkeypatch, tmp_path, kb)
    a = client.get("/api/owner/digest?period=2026-W10", headers=_auth()).json()
    b = client.get("/api/owner/digest?period=2026-W11", headers=_auth()).json()
    assert a["period"] == "2026-W10" and a["total"] == 1        # scoped, not the whole queue
    assert b["period"] == "2026-W11" and b["total"] == 2


def test_digest_endpoint_stats_only_without_model(monkeypatch, tmp_path, kb) -> None:
    from thinqee.learning.digest import week_bounds

    _no_model(monkeypatch)
    _, start, _ = week_bounds("2026-W12")
    db = tmp_path / "queue.db"
    _seed_row_at(db, "a gap", "decline", start + 50)
    r = _client(monkeypatch, tmp_path, kb).get("/api/owner/digest?period=2026-W12", headers=_auth())
    assert r.status_code == 200                                 # no key/model → degrade, never a 500
    body = r.json()
    assert body["clusters"] == [] and body["verdict_split"] == {"decline": 1}
