# SPDX-License-Identifier: Apache-2.0
"""Review queue — the learning loop's backbone. Identity-free by construction (privacy, §11).

Declined / no-coverage questions are logged here (write side, Slice 04) and then travel the read
side (Slice 05): pending → gap interview → signed note → resolved. A ``contact_email`` is stored
only on explicit opt-in and is deleted the moment its single follow-up is dispatched.

There are deliberately NO identity columns — no IP, no user agent, no fingerprint.
"""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from thinqee.text import ONE_ADDRESS, printable

_COLS = [
    "id", "question_text", "verdict", "lane", "contact_email",
    "created_at", "resolved_at", "note_path", "email_sent_at", "promoted",
    "answer_key", "hits",  # Q16: the reproducible cache key a feedback bit hangs on, and its counter
    "rewritten",  # QD1: was this logged question the resolved form of a rewritten follow-up?
]


class QueueLog:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS queue ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "question_text TEXT NOT NULL, "
                "verdict TEXT NOT NULL, "
                "lane TEXT, "
                "contact_email TEXT, "       # null unless opted in; deleted on dispatch
                "created_at REAL NOT NULL, "
                "resolved_at REAL, "          # set when a signed note ships
                "note_path TEXT, "            # the note that resolved it
                "email_sent_at REAL, "        # boolean-ish: the single follow-up went out
                "promoted INTEGER DEFAULT 0, "  # kept because it became an eval case
                "answer_key TEXT, "           # Q16: cache key of the rated answer (feedback dedupe)
                "hits INTEGER NOT NULL DEFAULT 1)"  # Q16: how many times that answer was rated unhelpful
            )
            # Additive migration for a DB created before Q16: ADD COLUMN only what's missing, never a
            # rewrite. `hits` can't take a non-constant default via ALTER, so it defaults to 1.
            have = {r["name"] for r in c.execute("PRAGMA table_info(queue)").fetchall()}
            if "answer_key" not in have:
                c.execute("ALTER TABLE queue ADD COLUMN answer_key TEXT")
            if "hits" not in have:
                c.execute("ALTER TABLE queue ADD COLUMN hits INTEGER NOT NULL DEFAULT 1")
            if "rewritten" not in have:  # QD1: a constant default IS allowed via ALTER (unlike `hits`)
                c.execute("ALTER TABLE queue ADD COLUMN rewritten INTEGER NOT NULL DEFAULT 0")
            # Praise is only a counter — positive feedback creates no queue item, no review pressure.
            c.execute(
                "CREATE TABLE IF NOT EXISTS praise "
                "(answer_key TEXT PRIMARY KEY, count INTEGER NOT NULL)"
            )

    # --- write side (Slice 04) --------------------------------------------------------

    def log(self, question_text: str, verdict: str, lane: str | None,
            *, contact_email: str | None = None, rewritten: bool = False) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO queue (question_text, verdict, lane, contact_email, created_at, rewritten) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (question_text, verdict, lane, contact_email, time.time(), int(rewritten)),
            )
            return cur.lastrowid or 0

    def log_unhelpful(self, question_text: str, lane: str | None, answer_key: str,
                      *, rewritten: bool = False) -> int:
        """Record a visitor's 'not helpful' bit on an answered question (Q16). Deduped on the answer's
        cache key: an existing UNRESOLVED `answered_unhelpful` row for that key just bumps `hits`, so
        one cached answer is at most one review item however often it is clicked. Returns the row id.

        ``rewritten`` (QD1) OR-accumulates across the deduped clicks: the row is flagged when ANY rater
        reached the answer via a rewritten follow-up, so the owner can tell a bad answer apart from a
        bad resolution."""
        with self._conn() as c:
            row = c.execute(
                "SELECT id FROM queue WHERE verdict='answered_unhelpful' AND answer_key=? "
                "AND resolved_at IS NULL LIMIT 1",
                (answer_key,),
            ).fetchone()
            if row is not None:
                c.execute("UPDATE queue SET hits = hits + 1, rewritten = rewritten | ? WHERE id=?",
                          (int(rewritten), row["id"]))
                return int(row["id"])
            cur = c.execute(
                "INSERT INTO queue (question_text, verdict, lane, created_at, answer_key, hits, rewritten) "
                "VALUES (?, 'answered_unhelpful', ?, ?, ?, 1, ?)",
                (question_text, lane, time.time(), answer_key, int(rewritten)),
            )
            return cur.lastrowid or 0

    def praise_increment(self, answer_key: str) -> None:
        """Positive feedback is a bare counter — no queue row, no review pressure."""
        with self._conn() as c:
            c.execute(
                "INSERT INTO praise (answer_key, count) VALUES (?, 1) "
                "ON CONFLICT(answer_key) DO UPDATE SET count = count + 1",
                (answer_key,),
            )

    def praise_total(self) -> int:
        with self._conn() as c:
            row = c.execute("SELECT COALESCE(SUM(count), 0) AS n FROM praise").fetchone()
        return int(row["n"])

    # --- read side (Slice 05) ---------------------------------------------------------

    def _rows(self, where: str, params: tuple = ()) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                f"SELECT {', '.join(_COLS)} FROM queue WHERE {where} ORDER BY created_at DESC",
                params,
            ).fetchall()
        # Cleaned again on the way out: an older version stored both the way they came in.
        return [{**dict(r), "question_text": printable(r["question_text"]),
                 "contact_email": r["contact_email"] and printable(r["contact_email"])} for r in rows]

    def pending(self) -> list[dict]:
        return self._rows("resolved_at IS NULL")

    def all(self) -> list[dict]:
        return self._rows("1=1")

    def resolve(self, item_id: int, note_path: str) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE queue SET resolved_at=?, note_path=? WHERE id=?",
                (time.time(), note_path, item_id),
            )

    def awaiting_dispatch(self) -> list[dict]:
        """Resolved items that carry a consent email and haven't had their follow-up sent. An older version
        stored whatever came in, and a list of addresses is nobody's consent."""
        rows = self._rows("resolved_at IS NOT NULL AND contact_email IS NOT NULL AND email_sent_at IS NULL")
        return [row for row in rows if re.fullmatch(ONE_ADDRESS, row["contact_email"])]

    def mark_dispatched(self, item_id: int) -> None:
        """Record the send as a boolean+timestamp and DELETE the address (§11: one mail, then gone)."""
        with self._conn() as c:
            c.execute(
                "UPDATE queue SET email_sent_at=?, contact_email=NULL WHERE id=?",
                (time.time(), item_id),
            )

    def mark_promoted(self, item_id: int) -> None:
        with self._conn() as c:
            c.execute("UPDATE queue SET promoted=1 WHERE id=?", (item_id,))

    def prune(self, *, unresolved_days: int = 180, resolved_days: int = 90) -> int:
        """Enforce retention (5.7): expire old unresolved items and old, non-promoted resolved ones."""
        now = time.time()
        unresolved_cut = now - unresolved_days * 86_400
        resolved_cut = now - resolved_days * 86_400
        with self._conn() as c:
            cur = c.execute(
                "DELETE FROM queue WHERE "
                "(resolved_at IS NULL AND created_at < ?) OR "
                "(resolved_at IS NOT NULL AND promoted = 0 AND resolved_at < ?)",
                (unresolved_cut, resolved_cut),
            )
            return cur.rowcount
