# SPDX-License-Identifier: Apache-2.0
"""Owner-MCP (Q18): the learning-loop, for an agent working in the owner's LOCAL repo clone.

Two hard lines. (1) The server **never writes the KB**: ``draft_note`` returns file *content*; the
agent writes it into its own clone, ``thinqee eval`` runs locally, and a human reviews the diff and
signs. Git is the boundary. (2) These tools are a **local proxy**, not a third public path — ``/mcp``
stays the two read-only persona tools (ADR-009).

A ``RemoteOwnerBackend`` rides the owner Bearer token against ``/api/owner/*`` and so inherits the
server's auth, rate limit, and email redaction; a ``LocalOwnerBackend`` reads the ``queue.db`` directly
and runs the agents in-process. The token lives only in the agent host's env and appears in no tool
output, log, or error.
"""

from __future__ import annotations

import json
from typing import Any, Protocol
from urllib.parse import urlsplit

# Appended to the drafting tools: the write-boundary + the docs-vs-person-persona guardrail.
_GUARD = (
    " Write the resulting file into YOUR OWN local repo clone — the server never writes it, and setting"
    " signed:true is a human act (review the diff first). For a docs/product persona you may draft from"
    " sources you have; for a PERSON's persona draft ONLY from the interview answers — the knowledge"
    " source is the human, never invented."
)


IN_THE_CLEAR = "THINQEE_SERVER_URL is http://, so the owner token travels unencrypted. Use https://."


def sent_in_the_clear(base_url: str) -> bool:
    url = urlsplit(base_url)
    return url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1")


class OwnerBackend(Protocol):
    """What the six owner tools call. Two implementations: remote (over the owner REST) and local."""

    def queue_list(self, status: str) -> list[dict]: ...
    def queue_resolve(self, item_id: int, note_path: str) -> dict: ...
    def digest(self, period: str | None) -> dict: ...
    def interview_questions(self, question: str) -> list[str]: ...
    def draft_note(self, question: str, answers: list[dict]) -> dict: ...
    def promote_snippet(self, item_id: int, expected: str) -> dict: ...


class RemoteOwnerBackend:
    """Proxy the deployed server's ``/api/owner/*`` endpoints over the owner Bearer token."""

    def __init__(self, base_url: str, token: str, *, client: Any = None) -> None:
        self._token = token
        if client is not None:
            self._client = client                       # tests inject an ASGITransport client
        else:
            try:
                import httpx
            except ImportError as exc:  # pragma: no cover — packaging guard
                raise RuntimeError(
                    "The remote owner MCP needs httpx — install it with: pip install 'thinqee[mcp]'"
                ) from exc
            self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=30.0)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}"}

    def _result(self, resp: Any, path: str) -> dict:
        # NEVER echo headers or the token — only the status code and the endpoint path.
        # A redirect counts as an error too: following it would hand the token to another address.
        if resp.status_code >= 300:
            raise RuntimeError(f"owner API returned {resp.status_code} for {path}")
        return resp.json()

    def _get(self, path: str, params: dict | None = None) -> dict:
        return self._result(self._client.get(path, headers=self._headers(), params=params), path)

    def _post(self, path: str, body: dict) -> dict:
        return self._result(self._client.post(path, headers=self._headers(), json=body), path)

    def queue_list(self, status: str) -> list[dict]:
        return self._get("/api/owner/queue", {"status": status})["items"]

    def queue_resolve(self, item_id: int, note_path: str) -> dict:
        return self._post(f"/api/owner/queue/{item_id}/resolve", {"note_path": note_path})

    def digest(self, period: str | None) -> dict:
        return self._get("/api/owner/digest", {"period": period} if period else None)

    def interview_questions(self, question: str) -> list[str]:
        return self._post("/api/owner/interview/questions", {"question": question})["questions"]

    def draft_note(self, question: str, answers: list[dict]) -> dict:
        return self._post("/api/owner/interview/draft", {"question": question, "answers": answers})

    def promote_snippet(self, item_id: int, expected: str) -> dict:
        return self._post(f"/api/owner/queue/{item_id}/promote", {"expected": expected})


class LocalOwnerBackend:
    """No server configured: read the ``queue.db`` on disk and run the agents in-process."""

    def __init__(self, settings: Any, kb: Any) -> None:
        from thinqee.api.queue import QueueLog

        self._settings = settings
        self._kb = kb
        self._queue = QueueLog(settings.data_dir / "queue.db")
        self._model_box: dict = {}

    def _model(self, role_settings: Any = None) -> Any:
        # Per-role, keyed by its settings (Q26): roles that are asked the same way share ONE built model.
        rs = role_settings if role_settings is not None else self._settings
        if rs not in self._model_box:
            try:
                from thinqee.backend import build_model
            except ImportError as exc:
                raise RuntimeError(
                    "The local owner MCP needs the agents extra — pip install 'thinqee[agents]'"
                ) from exc
            self._model_box[rs] = build_model(rs)
        return self._model_box[rs]

    def queue_list(self, status: str) -> list[dict]:
        from thinqee.api.owner import _redact  # identity-free redaction, shared with the console

        rows = self._queue.all() if status == "all" else self._queue.pending()
        return [_redact(r) for r in rows]

    def queue_resolve(self, item_id: int, note_path: str) -> dict:
        self._queue.resolve(item_id, note_path)
        return {"ok": True}

    def digest(self, period: str | None) -> dict:
        from thinqee.learning.digest import build_digest, week_bounds

        label, start, end = week_bounds(period)
        rows = [r for r in self._queue.all() if start <= r["created_at"] < end]
        try:
            model = self._model(self._settings.for_digest())   # AI_MODEL_DIGEST (Q26)
        except Exception:  # noqa: BLE001 — no key/extra → stats-only, never a traceback
            model = None
        d = build_digest(rows, model, period=label)
        return {"period": d.period, "total": d.total,
                "verdict_split": d.verdict_split, "clusters": d.clusters}

    def interview_questions(self, question: str) -> list[str]:
        from thinqee.agents.interviewer import gap_questions

        return gap_questions(question, self._kb, self._model(self._settings.for_interviewer()),
                             override_dir=self._settings.prompts_dir)

    def draft_note(self, question: str, answers: list[dict]) -> dict:
        from thinqee.agents.interviewer import draft_from_gap, note_dir_for, to_note
        from thinqee.kb.models import draft_path

        transcript = [f"Q: {a['q']}\nA: {a['a']}" for a in answers]
        d = draft_from_gap(question, transcript, self._kb, self._model(self._settings.for_interviewer()),
                           override_dir=self._settings.prompts_dir)
        content = to_note(d, drafted_by=f"ai:{self._settings.for_interviewer().model_id}")  # signed:false hard-coded
        sub = note_dir_for(d)
        if sub is None:
            return {"type": d.type, "topic": d.topic, "dir": None,
                    "hint": "add to logistics.yaml by hand", "content": content}
        return {"type": d.type, "topic": d.topic, "dir": sub,
                "filename": draft_path(self._settings.kb_path, sub, d.topic), "content": content}

    def promote_snippet(self, item_id: int, expected: str) -> dict:
        from thinqee.evals.dataset import EXPECTED
        from thinqee.learning.evals import render_eval_candidate

        if expected not in EXPECTED:
            raise RuntimeError(f"expected must be one of {EXPECTED}")
        row = next((r for r in self._queue.all() if r["id"] == item_id), None)
        if row is None:
            raise RuntimeError("No such queue item.")
        snippet = render_eval_candidate(row["question_text"], expected=expected, lane=row["lane"])
        self._queue.mark_promoted(item_id)
        return {"snippet": snippet, "target_hint": "evals/questions.md"}


def build_owner_mcp_server(backend: OwnerBackend, answer_fn, *, persona_name: str = "the persona"):
    """An MCP server: the two public persona tools (reused) + six owner tools over ``backend``."""
    from anyio.to_thread import run_sync as run_in_thread
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations

    from thinqee.mcp.server import register_persona_tools

    mcp = MCPServer(
        f"thinqee owner · {persona_name}",
        instructions=(
            "The owner-side learning loop for a persona you maintain. Read the review queue, pull the "
            "weekly digest, run the gap interview, and get UNSIGNED draft notes + eval snippets. You "
            "write files into your local repo clone; the server never writes; a human signs. This is a "
            "local proxy — never expose it as a public endpoint."
        ),
    )
    register_persona_tools(mcp, answer_fn)  # ask / perspective stay mounted (read-only)

    read = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    mutate = ToolAnnotations(read_only_hint=False, idempotent_hint=False, destructive_hint=False,
                             open_world_hint=False)

    @mcp.tool(description="List the deployed persona's review queue — the gaps (declined / no-coverage) "
              "and answers visitors rated unhelpful. status='pending' (default) or 'all'. Read-only.",
              annotations=read)
    async def queue_list(status: str = "pending") -> str:
        return json.dumps(await run_in_thread(backend.queue_list, status))

    @mcp.tool(description="Cluster the week's queued gaps into the notes worth writing next. period is an "
              "ISO week 'YYYY-Www' (omit for the current week). Read-only.", annotations=read)
    async def digest(period: str | None = None) -> str:
        return json.dumps(await run_in_thread(backend.digest, period))

    @mcp.tool(description="Step 1 of turning a gap into a note: story-seeking follow-up questions for one "
              "unanswered question. Read-only." + _GUARD, annotations=read)
    async def interview_questions(question: str) -> str:
        return json.dumps(await run_in_thread(backend.interview_questions, question))

    @mcp.tool(description="Step 2: turn the owner's interview answers (a list of {q, a}) into an UNSIGNED "
              "draft note (signed:false, drafted_by:ai:<model>). Returns {filename, dir, content}; a "
              "logistics fact returns dir:null + a hint." + _GUARD, annotations=read)
    async def draft_note(question: str, answers: list[dict]) -> str:
        return json.dumps(await run_in_thread(backend.draft_note, question, answers))

    @mcp.tool(description="Mark a queue gap resolved to the note path that will fix it. Queue bookkeeping "
              "on the data volume only — NOT a knowledge-base write.", annotations=mutate)
    async def queue_resolve(item_id: int, note_path: str) -> str:
        return json.dumps(await run_in_thread(backend.queue_resolve, item_id, note_path))

    @mcp.tool(description="Turn a real queued question into an eval-set snippet to paste into "
              "evals/questions.md, and mark the item promoted. expected: answer|refuse|no_coverage.",
              annotations=mutate)
    async def promote_snippet(item_id: int, expected: str) -> str:
        return json.dumps(await run_in_thread(backend.promote_snippet, item_id, expected))

    return mcp
