# SPDX-License-Identifier: Apache-2.0
"""Answer cache + daily budget — SQLite on a volume, no Redis, no managed KV (principle 7).

The cache key is the mechanism behind "the same question gets smarter": it binds the answer to
the content of the notes and prompts and to the way the model is asked, so a new note (or a better
prompt, or a different backend) is a clean cache miss that recomputes a better answer.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from thinqee.config import Settings
    from thinqee.kb.loader import KnowledgeBase

_WS_RE = re.compile(r"\s+")
# Bump when the cached payload SHAPE or the meaning of its fields changes, to invalidate old entries.
# s2: sources → {path,title,href}. s3: runtime grounding (ADR-029) — cached answers may carry a now-
# stripped source or a downgraded verdict, so pre-s3 entries must be recomputed under the invariant.
CACHE_SCHEMA = "s3"


def normalize_question(question: str) -> str:
    """Trim, lowercase, collapse whitespace, strip trailing punctuation — nothing cleverer."""
    collapsed = _WS_RE.sub(" ", question.strip().lower())
    return collapsed.rstrip(" .!?,;:")


def cache_key(
    question: str, *, kb_sha: str, prompt_version: str, model_id: str, mode: str = "qa",
    page: str | None = None, context: str | None = None, language: str = "",
) -> str:
    """sha256 over the key components. ``mode`` and ``page`` join the key so qa/perspective and
    per-page answers never collide; ``language`` keeps the replies to a question apart that says
    nothing about its own; ``CACHE_SCHEMA`` invalidates old payload shapes.

    ``context`` (QD2) is appended ONLY when present, so a request without it keys byte-identically to the
    pre-QD2 path, while two requests with different context get different keys (owner note 2, ADR-028) —
    different app context means a different intent, and must not share a cache entry."""
    parts = [normalize_question(question), kb_sha, prompt_version, model_id, mode,
             page or "", language, CACHE_SCHEMA]
    if context:
        parts.append(context.strip())
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def answer_keys(settings: "Settings", kb: "KnowledgeBase") -> Callable[..., str]:
    """``cache_key`` for one deployment; the question, mode, page and context are left to fill in.

    The API, the warm-up and ``thinqee diff`` all get their keys here, so they cannot drift apart."""
    from thinqee.agents.prompts import load_prompt_text
    from thinqee.lang import detect_language

    # `condense` is missing on purpose: it rewrites a follow-up before the key is built from the result.
    prompts = [load_prompt_text(name, override_dir=settings.prompts_dir)
               for name in ("gatekeeper", "persona_contract", "perspective")]
    content = hashlib.sha256("\x1f".join([kb.fingerprint(), *prompts]).encode("utf-8")).hexdigest()
    asked = (settings.model_id, settings.for_fast().model_id, settings.reasoning_effort, settings.temperature,
             settings.max_output_tokens, settings.output_mode)
    for_deployment = partial(cache_key, kb_sha=content, prompt_version=settings.prompt_version,
                             model_id=repr(asked))
    return lambda question, **rest: for_deployment(question, language=detect_language(question, kb), **rest)


class Cache:
    """TTL answer cache. Values are JSON blobs (the AskResult payload)."""

    def __init__(self, path: str | Path, *, ttl_days: int = 30) -> None:
        self.path = str(path)
        self.ttl = ttl_days * 86_400
        self._init()

    def _conn(self) -> sqlite3.Connection:
        # A fresh connection per call keeps it safe across FastAPI's threadpool.
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS cache "
                "(key TEXT PRIMARY KEY, value TEXT NOT NULL, created_at REAL NOT NULL)"
            )
            c.execute(
                "CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, count INTEGER NOT NULL)"
            )

    def get(self, key: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT value, created_at FROM cache WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        value, created_at = row
        if time.time() - created_at > self.ttl:
            self.delete(key)
            return None
        return json.loads(value)

    def set(self, key: str, value: dict) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO cache (key, value, created_at) VALUES (?, ?, ?)",
                (key, json.dumps(value, ensure_ascii=False), time.time()),
            )

    def delete(self, key: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM cache WHERE key=?", (key,))

    def prune(self) -> int:
        cutoff = time.time() - self.ttl
        with self._conn() as c:
            cur = c.execute("DELETE FROM cache WHERE created_at < ?", (cutoff,))
            return cur.rowcount

    # --- daily budget (questions per day that reach the model) --------------------------

    def budget_count(self, *, day: str | None = None) -> int:
        day = day or date.today().isoformat()
        with self._conn() as c:
            row = c.execute("SELECT count FROM budget WHERE day=?", (day,)).fetchone()
        return row[0] if row else 0

    def budget_take(self, limit: int, *, day: str | None = None) -> bool:
        """Take one of the day's ``limit`` questions; ``False`` when none is left.

        Called before the model, not after it: a call that fails or times out has usually been paid
        for as well. And a single statement, so parallel questions cannot both take the last one."""
        if limit < 1:
            return False
        day = day or date.today().isoformat()
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO budget (day, count) VALUES (?, 1) "
                "ON CONFLICT(day) DO UPDATE SET count = count + 1 WHERE count < ?",
                (day, limit),
            )
            return cur.rowcount == 1
