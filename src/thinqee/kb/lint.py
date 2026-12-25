# SPDX-License-Identifier: Apache-2.0
"""Build-time integrity checks: copyright lint and retrieval-ladder watch (Slice 3.8).

These run at ``build`` (not at ``ask``): distilled ``type: source`` notes must carry provenance
and must not smuggle in long verbatim quotes (delta-over-summary is the whole premise — a source
note quotes sparingly by construction; the lint makes that enforceable, axiom 5).
"""

from __future__ import annotations

import re

from thinqee.kb.loader import KnowledgeBase
from thinqee.kb.models import NoteType

# A distilled note should never contain a long verbatim block; >20 words reads as a copy-paste.
COPYRIGHT_MAX_QUOTE_WORDS = 20
# Retrieval ladder rung-v2 triggers (stuff-the-context stops scaling around here).
LADDER_NOTE_TRIGGER = 100
LADDER_TOKEN_TRIGGER = 30_000

_INLINE_QUOTE_RE = re.compile(r"[\"“]([^\"”]+)[\"”]")


def _longest_quote_wordcount(body: str) -> tuple[int, str]:
    """Return (max words in any quoted span, that span) — blockquotes and inline quotes."""
    worst_count, worst_span = 0, ""

    # Consecutive markdown blockquote lines form one quoted block.
    block: list[str] = []

    def flush() -> None:
        nonlocal worst_count, worst_span
        if block:
            span = " ".join(line.lstrip("> ").strip() for line in block).strip()
            n = len(span.split())
            if n > worst_count:
                worst_count, worst_span = n, span
        block.clear()

    for line in body.splitlines():
        if line.lstrip().startswith(">"):
            block.append(line)
        else:
            flush()
    flush()

    # Inline "..." / “...” spans.
    for match in _INLINE_QUOTE_RE.finditer(body):
        span = match.group(1).strip()
        n = len(span.split())
        if n > worst_count:
            worst_count, worst_span = n, span

    return worst_count, worst_span


def copyright_lint(kb: KnowledgeBase) -> list[str]:
    """Return a list of copyright/provenance problems (empty = clean)."""
    errors: list[str] = []
    for note in kb.notes:
        if note.frontmatter.type is not NoteType.SOURCE:
            continue
        if note.frontmatter.provenance is None:
            errors.append(f"{note.path}: type:source note is missing `provenance` frontmatter")
        count, span = _longest_quote_wordcount(note.body)
        if count > COPYRIGHT_MAX_QUOTE_WORDS:
            preview = (span[:60] + "…") if len(span) > 60 else span
            errors.append(
                f"{note.path}: verbatim quote of {count} words exceeds the "
                f"{COPYRIGHT_MAX_QUOTE_WORDS}-word limit — distil it (\"{preview}\")"
            )
    return errors


def ladder_watch(
    kb: KnowledgeBase,
    *,
    note_trigger: int = LADDER_NOTE_TRIGGER,
    token_trigger: int = LADDER_TOKEN_TRIGGER,
) -> list[str]:
    """Return warnings when the KB approaches the rung-v2 (embeddings) trigger. Off below it."""
    warnings: list[str] = []
    m = kb.manifest
    if m.note_count >= note_trigger * 0.8:
        warnings.append(
            f"{m.note_count} notes. The model reads every note of a topic area with each question, which "
            f"works up to about {note_trigger} notes. Merge some before you add more."
        )
    if m.token_estimate >= token_trigger * 0.8:
        warnings.append(
            f"Your notes are about {m.token_estimate} tokens long. The model reads every note of a topic area "
            f"with each question, which works up to about {token_trigger}. Shorten some before you add more."
        )
    return warnings
