# SPDX-License-Identifier: Apache-2.0
"""The owner console: the questions your notes could not answer, in the browser.

The learning loop's read side used to be reachable only over `ssh` + `docker compose exec api thinqee
queue review`. That is a chore, and a chore is a loop that quietly stops running. So the deployed
instance is the owner's admin app (ADR-022): sign in at `/`, and `/console` shows the loop.

Three rules shape it, and they are why this file is small:

1. **A token, not an account system.** `THINQEE_OWNER_TOKEN` in the environment is the whole auth
   story: one person owns one persona. Without that env var the router is never registered — the
   routes 404 and the console markup is never even served. Off means invisible, not merely closed.
2. **The console never writes to the knowledge base.** Notes live in git, and signing them is a human
   act (principle 1). A note written into a container's filesystem would be lost on the next deploy
   and would bypass the sign-off gate — so the browser flow ends in a *draft you download*, not in a
   server-side write. The only state this file mutates is the queue's own bookkeeping.
3. **The console never sees a contact email.** Consent addresses exist for exactly one follow-up mail
   (`thinqee queue followup`) and are deleted on dispatch. The queue view redacts them to a boolean.

NB: no ``from __future__ import annotations`` here, for the same reason ``api/app.py`` avoids it —
FastAPI has to *resolve* the endpoint parameter types at registration, and stringized annotations
naming types imported inside the factory would be unresolvable (every request then 422s).
"""

import os
import secrets
from typing import TYPE_CHECKING, Optional

from thinqee.api.caller import caller, trusted_proxies
from thinqee.config import ConfigError

if TYPE_CHECKING:
    from thinqee.config import Settings

# The console page itself lives in `thinqee.api.pages.console` (Q23: one shared shell for every
# admin page). This module keeps what it always owned: the auth story and the data API.


def owner_token() -> str:
    """The configured owner token, or ``""`` when the console is switched off entirely."""
    return os.environ.get("THINQEE_OWNER_TOKEN", "").strip()


def check_owner_token() -> None:
    """Refuse a token that locks out the owner or nobody. It travels in a header and in a cookie, which take
    plain ASCII. And it is the only lock there is, so its length is what keeps everybody else out."""
    token = owner_token()
    if token and (len(token) < 32 or not token.isascii()):
        raise ConfigError("THINQEE_OWNER_TOKEN needs at least 32 random characters, all of them plain ASCII. "
                          "Make one with: openssl rand -hex 32")


def _is_token(offered: str) -> bool:
    """``compare_digest``, because a plain ``==`` leaks the token prefix through timing. It refuses text
    beyond ASCII with an exception, and a real token has none (``create_app`` checks that). Nothing at all
    is never a token."""
    return bool(offered) and offered.isascii() and secrets.compare_digest(offered, owner_token())


# The session cookie the browser console rides on (Q14). The login POST sets the env token itself as
# this cookie — HttpOnly, so page JS never holds the token again (XSS can't exfiltrate it). Session
# cookie: no Max-Age, dies with the browser (sessionStorage parity).
COOKIE_NAME = "qee-owner"


def authenticated(request) -> bool:
    """Whether a request presents the owner token — as a ``Bearer`` header OR the session cookie.

    Returns ``False`` when no token is configured (the caller decides what an un-gated surface does)."""
    if not owner_token():
        return False
    header = request.headers.get("authorization", "")
    offered = header[7:].strip() if header.lower().startswith("bearer ") else ""
    return _is_token(offered) or _is_token(request.cookies.get(COOKIE_NAME, ""))


def _cookie_is_secure(request) -> bool:
    """Set ``Secure`` on the cookie behind TLS — direct https, or through a trusted reverse proxy (Caddy).
    Whoever opens the port on the machine itself has no TLS, and Safari would drop the cookie."""
    return request.url.scheme == "https" or (trusted_proxies() > 0 and "x-forwarded-for" in request.headers)


# Request bodies for the write-adjacent endpoints. Defined at module scope (not inside the factory) so
# FastAPI can resolve them at registration — the same reason this module avoids `from __future__`.
from pydantic import BaseModel  # noqa: E402 — kept next to the models it types


class _InterviewQuestion(BaseModel):
    question: str


class _QA(BaseModel):
    q: str
    a: str


class _DraftRequest(BaseModel):
    question: str
    answers: list[_QA]


class _ResolveRequest(BaseModel):
    note_path: str


class _PromoteRequest(BaseModel):
    expected: str


class _LoginRequest(BaseModel):
    token: str


def build_owner_router(settings: "Settings", kb, queue, *, gap_fn=None, draft_fn=None) -> Optional[list]:
    """The owner routers, or ``None`` when no token is configured (the surface then does not exist).

    Returns a list ``[auth_router, protected_router]`` (Q14): login/logout are unprotected (you can't
    require being logged in to log in); everything else sits behind ``require_owner``.

    It reports what is deployed and what went unanswered, and runs the gap-interview in the browser —
    but the interview ends in a *draft you download*, never a server-side note. The only writes are the
    queue's own bookkeeping (``resolved``/``promoted``). See the module docstring.

    ``gap_fn(question) -> [str]`` and ``draft_fn(question, transcript) -> GapDraft`` are injectable for
    testing; by default they lazily build the model and call the interviewer agent.
    """
    token = owner_token()
    if not token:
        return None

    from fastapi import APIRouter, Depends, HTTPException, Request, Response

    from thinqee.api.ratelimit import RateLimiter

    # The interview needs a model; build each role's lazily (keyed by its settings, so roles that are
    # asked the same way share ONE built model), so a model-less deployment still serves the read views
    # (status/queue) and only the model endpoints degrade — to a clean 503, not a 500.
    override_dir = settings.prompts_dir
    _model_box: dict = {}

    def _model(role_settings=None):
        rs = role_settings if role_settings is not None else settings
        if rs not in _model_box:
            from thinqee.backend import build_model
            _model_box[rs] = build_model(rs)
        return _model_box[rs]

    def _default_gap(question: str):
        from thinqee.agents.interviewer import gap_questions
        return gap_questions(question, kb, _model(settings.for_interviewer()), override_dir=override_dir)

    def _default_draft(question: str, transcript: list):
        from thinqee.agents.interviewer import draft_from_gap
        return draft_from_gap(question, transcript, kb, _model(settings.for_interviewer()),
                              override_dir=override_dir)

    gap = gap_fn or _default_gap
    draft = draft_fn or _default_draft

    # Whoever keeps guessing hears no more than "too many". What makes guessing hopeless is the length of
    # the token; the right one always gets in, so nobody can lock the owner out with wrong ones.
    guard = RateLimiter(rate_per_min=5, burst=5)

    def require_owner(request: Request, response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"  # queue text must never sit in a proxy cache
        # Bearer (curl/tests/MCP proxy) OR the browser's session cookie (Q14) — see `authenticated`.
        if not authenticated(request):
            if not guard.allow(caller(request)):
                raise HTTPException(status_code=429, detail="Too many attempts.")
            raise HTTPException(status_code=401, detail="Bad or missing owner token.")

    # Login/logout live OUTSIDE the protected router (a login can't require being logged in). They share
    # the same brute-force `guard` and the same `if token` branch, so they too are invisible when off.
    auth_router = APIRouter(prefix="/api/owner", include_in_schema=False)

    @auth_router.post("/login")
    def login(body: _LoginRequest, request: Request, response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        if not _is_token(body.token.strip()):
            if not guard.allow(caller(request)):
                raise HTTPException(status_code=429, detail="Too many attempts.")
            raise HTTPException(status_code=401, detail="Bad owner token.")
        # The env token IS the cookie value; HttpOnly keeps it out of JS. Session cookie (no max_age).
        response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", path="/",
                            secure=_cookie_is_secure(request))
        return {"ok": True}

    @auth_router.post("/logout")
    def logout(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        response.delete_cookie(COOKIE_NAME, path="/")  # stateless sign-out — nothing server-side to clear
        return {"ok": True}

    router = APIRouter(prefix="/api/owner", dependencies=[Depends(require_owner)],
                       include_in_schema=False)

    @router.get("/status")
    def status() -> dict:
        from thinqee import __version__

        return {
            "persona_name": settings.persona_name,
            "kb_sha": kb.manifest.kb_commit_sha,
            "note_count": kb.manifest.note_count,
            "pending_count": len(queue.pending()),
            "praise_count": queue.praise_total(),   # Q16: positive feedback, a bare counter
            "engine_version": __version__,
            # Q26: the effective model slug per agent role — read-only display in the console.
            # Slugs only; a key or base URL never enters this response.
            "models": settings.role_models(),
        }

    @router.get("/queue")
    def queue_items(status: str = "pending") -> dict:
        rows = queue.all() if status == "all" else queue.pending()
        return {"items": [_redact(row) for row in rows]}

    @router.get("/digest")
    def digest(period: str | None = None) -> dict:
        """The week's gaps clustered into the notes worth writing next (Q18). Scoped to an ISO week
        `YYYY-Www` (default: this week). Clustering needs a model; without one (or without `[agents]`)
        it degrades to stats-only (`clusters: []`), never a 500 — the same graceful path the interview
        endpoints use. Like them, it runs past the visitor daily budget (owner work, not traffic)."""
        from thinqee.learning.digest import build_digest, week_bounds

        label, start, end = week_bounds(period)
        rows = [r for r in queue.all() if start <= r["created_at"] < end]
        try:
            model = _model(settings.for_digest())   # AI_MODEL_DIGEST (Q26), else the default
        except Exception:  # noqa: BLE001 — no key / no [agents] → stats-only, not an error
            model = None
        try:
            d = build_digest(rows, model, period=label)
        except Exception:  # noqa: BLE001 — a clustering backend error also degrades to stats-only
            d = build_digest(rows, None, period=label)
        return {"period": d.period, "total": d.total,
                "verdict_split": d.verdict_split, "clusters": d.clusters}

    def _model_unavailable(exc: Exception) -> "HTTPException":
        # Same actionable message the CLI gives — a missing key or the un-installed agents extra.
        from thinqee.agents.trouble import explain

        return HTTPException(status_code=503, detail=explain(exc) or f"The model backend is unavailable: {exc}")

    @router.post("/interview/questions")
    def interview_questions(body: _InterviewQuestion) -> dict:
        """Step 1 of the gap interview: story-seeking follow-ups for one unanswered question. This and
        the draft below never touch the answer cache or the visitor's daily budget."""
        try:
            return {"questions": gap(body.question)}
        except Exception as exc:  # noqa: BLE001 — any backend failure is a clean 503, never a 500
            raise _model_unavailable(exc)

    @router.post("/interview/draft")
    def interview_draft(body: _DraftRequest) -> dict:
        """Step 2: the owner's answers → an UNSIGNED draft note (a download, not a server write)."""
        transcript = [f"Q: {qa.q}\nA: {qa.a}" for qa in body.answers]
        try:
            d = draft(body.question, transcript)
        except Exception as exc:  # noqa: BLE001
            raise _model_unavailable(exc)
        from thinqee.agents.interviewer import note_dir_for, to_note
        from thinqee.kb.models import draft_path

        # signed: false is hard-coded in to_note — the browser cannot sign. drafted_by records that the
        # server's model produced the draft (Q18); it survives the human's later sign-off. It names the
        # interviewer role's model (Q26) — the one that actually drafted.
        content = to_note(d, drafted_by=f"ai:{settings.for_interviewer().model_id}")
        sub = note_dir_for(d)
        if sub is None:  # a logistics fact belongs in logistics.yaml, not a note (mirror the CLI)
            return {"type": d.type, "topic": d.topic, "dir": None,
                    "hint": "add to logistics.yaml by hand", "content": content}
        return {"type": d.type, "topic": d.topic, "dir": sub,
                "filename": draft_path(settings.kb_path, sub, d.topic), "content": content}

    @router.post("/queue/{item_id}/resolve")
    def queue_resolve(item_id: int, body: _ResolveRequest) -> dict:
        """Mark the gap as resolved to a note path — exactly as the CLI does when it writes the draft.
        This is queue bookkeeping on the data volume, not a knowledge-base write."""
        queue.resolve(item_id, body.note_path)
        return {"ok": True}

    @router.post("/queue/{item_id}/promote")
    def queue_promote(item_id: int, body: _PromoteRequest) -> dict:
        """Turn a real question into an eval-set candidate — returned as a YAML snippet to paste into
        the repo's ``evals/questions.md``. The engine never writes to that git-tracked file itself; the
        only server change is marking the queue item promoted (bookkeeping on the data volume)."""
        from thinqee.evals.dataset import EXPECTED
        from thinqee.learning.evals import render_eval_candidate

        if body.expected not in EXPECTED:
            raise HTTPException(status_code=400, detail=f"expected must be one of {EXPECTED}")
        row = next((r for r in queue.all() if r["id"] == item_id), None)
        if row is None:
            raise HTTPException(status_code=404, detail="No such queue item.")
        snippet = render_eval_candidate(row["question_text"], expected=body.expected, lane=row["lane"])
        queue.mark_promoted(item_id)
        return {"snippet": snippet, "target_hint": "evals/questions.md"}

    # --- Q15: the read-only KB inspector. "What does my persona actually know right now?" — the notes
    # behind the deployed `kb_sha`, with eval coverage. Read-only by construction: no write endpoint
    # exists, and the detail read only ever addresses a note through the in-memory list.
    @router.get("/kb")
    def kb_list() -> dict:
        coverage = _eval_coverage(settings, kb)
        notes = []
        for n in sorted(kb.notes, key=lambda n: (n.lane.value, n.path)):
            fm = n.frontmatter
            notes.append({
                "path": n.path, "topic": fm.topic, "type": fm.type.value, "lane": n.lane.value,
                "signed": fm.signed, "confidence": fm.confidence.value,
                "updated": fm.updated.isoformat(), "words": len(n.body.split()),
                "eval_items": (coverage.get(n.path, []) if coverage is not None else None),
            })
        return {"kb_sha": kb.manifest.kb_commit_sha, "notes": notes}

    @router.get("/kb/{topic}")
    def kb_detail(topic: str) -> dict:
        note = next((n for n in kb.notes if n.frontmatter.topic == topic), None)
        if note is None:
            raise HTTPException(status_code=404, detail="No such note.")
        # `note.path` comes from the trusted in-memory note list, never the URL topic — but resolve and
        # confirm it is under the KB root before reading the deployed file bytes (defence in depth).
        root = settings.kb_path.resolve()
        target = (settings.kb_path / note.path).resolve()
        try:
            raw = target.read_text(encoding="utf-8") if target.is_relative_to(root) else note.body
        except OSError:
            raw = note.body  # never 500 on a read glitch; the parsed body is a faithful fallback
        return {"path": note.path,
                "frontmatter": note.frontmatter.model_dump(mode="json", exclude_none=True), "raw": raw}

    return [auth_router, router]


def _eval_coverage(settings, kb) -> "dict | None":
    """Map every note path → the ids of the ``answer`` eval items that name it in ``source_notes``
    (Q17 sets), or ``None`` when no eval file is present/parseable.

    Read-only: the console *reads* the eval set, it never re-validates. The truth stays ``thinqee eval``
    / ``coverage_check``. A broken or absent file degrades the whole column to "—", never a 500 (the
    same graceful-degradation the digest view uses)."""
    kb_path = settings.kb_path
    evals_dir = kb_path / "evals" if (kb_path / "evals").is_dir() else kb_path.parent / "evals"
    questions = evals_dir / "questions.md"
    if not questions.is_file():
        return None
    try:
        from thinqee.evals.dataset import load_eval_set

        items = load_eval_set(questions)
    except Exception:  # noqa: BLE001 — a malformed eval file must not take the console down
        return None
    coverage: dict = {n.path: [] for n in kb.notes}  # every note starts uncovered → [] is a blind spot
    for item in items:
        if item.expected != "answer":
            continue
        for src in item.source_notes:
            if src in coverage:  # skip non-note sources like logistics.yaml
                coverage[src].append(item.id)
    return coverage


def _redact(row: dict) -> dict:
    """A queue row as the console may see it: the consent address never leaves the server.

    It exists for exactly one follow-up mail (``thinqee queue followup``, which deletes it on send).
    The console has no use for it, so it never gets it — only whether one is there.
    """
    out = {k: v for k, v in row.items() if k != "contact_email"}
    out["has_contact"] = bool(row.get("contact_email"))
    return out
