# SPDX-License-Identifier: Apache-2.0
"""Deterministic lane routing — a KB-grounded prior for the Gatekeeper (Slice QR).

Lane routing used to be entirely the model Gatekeeper's guess, and under a capable-but-variable model
it occasionally landed in the wrong lane ("which model does it use?" -> logistics, "what happens to a
question your notes can't answer?" -> logistics) — the Answerer then never saw the note that holds the
answer. This module adds a *deterministic* prior, in the spirit of ``deterministic_screen``: it scores
the question against each note's own routing signals (``topic``, ``known_as`` textbook synonyms, the
``**Trigger:**`` line, ``concept``) and, when one lane is a clear winner, proposes that lane.

It is lexical on purpose — no embeddings, no vector DB (ADR-002). When the signal is weak or ambiguous
(a paraphrase the notes don't spell out, a pure-fact ``logistics`` question that matches no note, a
question in a language the KB's synonyms aren't written in) it returns ``None`` and the model decides,
exactly as before. So the prior only ever *helps*; it never makes routing worse than the model alone.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from thinqee.kb.models import Lane

if TYPE_CHECKING:
    from thinqee.kb.loader import KnowledgeBase
    from thinqee.kb.models import Note

# A note's lane only overrides the model's when it clears this score AND leads the next-best *lane* by
# this margin — deliberately conservative: the prior fires only on an unambiguous KB signal (e.g. a
# `known_as` phrase like "API key") and stays out of genuinely two-lane questions (a "studio" that is
# both a site page and a craft feature), which it leaves to the model.
_FLOOR = 2.0
_MARGIN = 2.0

# Weights: a multi-word `known_as` phrase that appears verbatim is the strongest signal (it is the
# textbook wording authored precisely so an asker "lands in your vocabulary"); a topic-word hit is
# strong; a `known_as`/concept token is medium; a Trigger-line word is a weak tie-breaker.
_W_PHRASE, _W_TOPIC, _W_KNOWN, _W_CONCEPT, _W_TRIGGER = 3.0, 2.0, 1.5, 1.0, 0.5

# Common EN+DE words carry no routing signal; dropping them keeps "the studio" from matching on "the".
_STOP = frozenset("""
the a an and or of to in on for is are was were be been do does did how what why when where which who
you your yours it its this that these those with without can could would should i me my we our they them
his her their as at by from into about over under not no nor but if then than so such use used using get
was ist sind wie warum wann wo welche wer mit ohne für auf von zu den der die das ein eine und oder nicht
kann könnte man ich mein wir unser sie ihr als bei aus über unter dann noch auch nur schon
""".split())


def _tokens(text: str) -> set[str]:
    """Lowercased alphanumeric tokens of length >= 3, minus stop-words."""
    return {t for t in re.findall(r"[a-z0-9äöüß]+", text.lower()) if len(t) >= 3 and t not in _STOP}


def _norm(text: str) -> str:
    """NFKC-fold and collapse whitespace, lowercased — for verbatim phrase matching."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).lower()


def _trigger_line(body: str) -> str:
    """The text of a note's ``**Trigger:** …`` line (empty when a note has none, e.g. site notes)."""
    m = re.search(r"\*\*Trigger:\*\*(.+)", body)
    return m.group(1) if m else ""


def _score(q_norm: str, q_tokens: set[str], note: "Note") -> float:
    fm = note.frontmatter
    score = 0.0
    for ka in fm.known_as:
        ka_norm = _norm(ka)
        if " " in ka_norm and ka_norm in q_norm:  # multi-word synonym, verbatim
            score += _W_PHRASE
    score += _W_TOPIC * len(q_tokens & _tokens(fm.topic.replace("-", " ")))
    score += _W_KNOWN * len(q_tokens & _tokens(" ".join(fm.known_as)))
    if fm.concept:
        score += _W_CONCEPT * len(q_tokens & _tokens(fm.concept.replace("-", " ")))
    score += _W_TRIGGER * len(q_tokens & _tokens(_trigger_line(note.body)))
    return score


def lane_hint(question: str, kb: "KnowledgeBase") -> Lane | None:
    """The lane the KB's own routing signals point to, or ``None`` when the signal is weak/ambiguous.

    Scores every note lexically, keeps the best score per lane, and returns the top lane only when it
    clears ``_FLOOR`` and leads the runner-up lane by ``_MARGIN``. Routing is a lane decision, so the
    exact winning note doesn't matter — once the lane is right the Answerer sees all of its notes."""
    q_norm = _norm(question)
    q_tokens = _tokens(question)
    best_by_lane: dict[Lane, float] = {}
    for note in kb.notes:
        s = _score(q_norm, q_tokens, note)
        if s > best_by_lane.get(note.lane, 0.0):
            best_by_lane[note.lane] = s
    if not best_by_lane:
        return None
    ranked = sorted(best_by_lane.items(), key=lambda kv: kv[1], reverse=True)
    top_lane, top_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    if top_score >= _FLOOR and (top_score - runner_up) >= _MARGIN:
        return top_lane
    return None
