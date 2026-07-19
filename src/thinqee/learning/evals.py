# SPDX-License-Identifier: Apache-2.0
"""Grow the eval set from real traffic (Slice 5.6) — reality-sourced cases, not invented ones.

Nothing enters the eval set without the owner's interactive yes (the CLI gate); this module just
appends an approved candidate in the eval file's format, tagged ``origin: traffic``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

_HEADER = (
    "# Eval questions. Grows over time toward broad coverage with plenty of mandatory refusals.\n"
    "# Fields: id | question | lang | expected: answer|refuse|no_coverage | source_notes | lane | origin\n"
)


def _guess_lang(question: str) -> str:
    """Best-effort language tag for a traffic-sourced question — enough for the coverage check to see
    the item's language. Delegates to the registry (``thinqee/lang.py``); the real answer-language
    comes from the model."""
    from thinqee.lang import detect_language

    return detect_language(question)


def _candidate_id(question: str) -> str:
    """A stable id derived from the question, so re-appending the same question is idempotent-ish
    and every appended item carries the mandatory ``EvalItem.id`` (else the next eval run crashes)."""
    return "traffic-" + hashlib.sha256(question.strip().encode("utf-8")).hexdigest()[:8]


def render_eval_candidate(
    question: str, *, expected: str, lane: str | None = None, lang: str | None = None
) -> str:
    """Render ONE approved eval case as the YAML snippet the eval file appends. Shared so the CLI
    (`thinqee queue`) and the owner console's promote button produce byte-identical items — a stable
    ``id``, a guessed ``lang``, tagged ``origin: traffic``."""
    from thinqee.evals.dataset import EXPECTED  # one source of truth for the graded outcomes

    if expected not in EXPECTED:
        raise ValueError(f"expected must be one of {EXPECTED}, got {expected!r}")
    item: dict = {
        "id": _candidate_id(question),
        "question": question,
        "lang": lang or _guess_lang(question),
        "expected": expected,
        "lane": lane,
        "origin": "traffic",
    }
    # An answer item carries an (empty) source_notes for the owner to fill on curation — the queue
    # promote can't know which notes the answer needs. no_coverage/refuse must NOT name sources.
    if expected == "answer":
        item["source_notes"] = []
    # A binary item must be classified (ADR-027). A promoted queue gap is almost always a `voice` item
    # (an honest-IDK the notes don't cover); the owner re-tags it `security` if it is a boundary.
    if expected in ("refuse", "no_coverage"):
        item["binary_class"] = "voice"
    return yaml.safe_dump([item], sort_keys=False, allow_unicode=True)


def append_eval_candidate(
    path: str | Path,
    question: str,
    *,
    expected: str,
    lane: str | None = None,
    lang: str | None = None,
) -> None:
    """Append one approved eval case to ``path`` (created with a header if missing).

    Every item is written with a stable ``id`` and a ``lang`` — both are mandatory downstream
    (``EvalItem.id`` is required; the coverage check counts languages), so omitting them broke the
    next ``thinqee eval`` run.
    """
    snippet = render_eval_candidate(question, expected=expected, lane=lane, lang=lang)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_text(_HEADER, encoding="utf-8")
    with p.open("a", encoding="utf-8") as f:
        f.write(snippet)
