# SPDX-License-Identifier: Apache-2.0
"""Request/response contracts for the public API."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from thinqee.agents.schemas import Turn
from thinqee.text import VisitorText

MAX_QUESTION_CHARS = 500
# The visitor's browser may carry a few recent turns for follow-up resolution (QD1). Bounded on
# purpose: 3 turns is enough for coreference, and the ceiling is also the condense step's injection
# surface. History lives client-side and is sent per request — no server session, no identity (§11).
MAX_HISTORY_TURNS = 3
# Optional free-form app context an embedder may pass (QD2). Bounded — it is condense input and an
# injection surface, like history. Client-supplied, ephemeral, identity-free (no PII — see EMBEDDING.md).
MAX_CONTEXT_CHARS = 1000
# One address and nothing around it: the owner's mail server sends to whatever stands here.
_ONE_ADDRESS = r"^[^\s@,;:<>()\[\]\\\"]+@[^\s@,;:<>()\[\]\\\"]+\.[^\s@,;:<>()\[\]\\\"]+$"

# ``de-DE`` is how a browser says it. A persona's lines are kept per language, not per region.
LanguageCode = Annotated[VisitorText, AfterValidator(lambda tag: re.split("[-_]", tag.lower())[0])]


class AskRequest(BaseModel):
    question: VisitorText = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    lang: LanguageCode | None = Field(default=None, max_length=35)  # the longest tag there is (RFC 5646)
    mode: str = Field(default="qa", pattern="^(qa|perspective)$")
    # The one context field the chat skin may send (Q4.3): the current page path. No referrer,
    # no identity — a single string that nudges retrieval toward the matching site-note.
    page: VisitorText | None = Field(default=None, max_length=512)
    # Opt-in only, for a single follow-up when a note ships (Slice 05). Never required.
    contact_email: str | None = Field(default=None, max_length=254, pattern=_ONE_ADDRESS)
    # Prior turns the browser held (QD1). Empty = a first turn (byte-identical to the pre-QD1 path).
    # Consumed ONLY by the condense step to resolve the follow-up; never a grounding source.
    history: list[Turn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)
    # Optional app context (QD2): free-form "where the user is" the embedder supplies. Distinct from
    # `page` (which nudges retrieval toward a site-note) — `context` feeds the condense step to sharpen
    # the question. Consumed ONLY by condense; never grounds the answer. No PII (see EMBEDDING.md).
    context: VisitorText | None = Field(default=None, max_length=MAX_CONTEXT_CHARS)


class FeedbackRequest(BaseModel):
    """One bit of feedback on an *answered* question (Q16). No free-text field exists — the question is
    the identifier (the server re-derives the cached answer from it), never a comment box."""

    question: VisitorText = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    signal: str = Field(pattern="^(up|down)$")
    mode: str = Field(default="qa", pattern="^(qa|perspective)$")
    page: VisitorText | None = Field(default=None, max_length=512)
    # Whether the rated answer came from a rewritten follow-up (QD1). For a rewritten turn the
    # `question` above is the RESOLVED question (so the cache key matches); this bit lets the review
    # queue tell "bad answer" apart from "bad resolution". Identity-free — it's a single boolean.
    rewritten: bool = False
    # The same app context sent on the matching /api/ask (QD2), so the feedback finds the same cache
    # entry (context rides in the key). Optional; omitted for context-free asks.
    context: VisitorText | None = Field(default=None, max_length=MAX_CONTEXT_CHARS)


class Source(BaseModel):
    """A citation as a human-readable object (Q4 Addendum A). ``path`` stays for evals/debug; ``href``
    comes only from signed frontmatter (site-note page_path or an explicit href) — never model-made."""

    path: str
    title: str
    href: str | None = None


class AskResponse(BaseModel):
    answer: str
    verdict: str
    sources: list[Source] = Field(default_factory=list)
    template_refs: list[str] = Field(default_factory=list)
    lane: str | None = None
    language: str = "en"
    cached: bool = False
    # QD1, request-scoped (never stored in the cache payload — a cached answer is shared across threads,
    # but whether THIS request rewrote its follow-up is not). `resolved_question` is ALWAYS set: it is
    # the question actually answered, equal to the sent question when nothing was rewritten. One field,
    # one case — a client never distinguishes "absent" from "unchanged".
    rewritten: bool = False
    resolved_question: str = ""


class ConfigResponse(BaseModel):
    persona_name: str
    # Suggested questions and widget chrome, keyed by language code. The engine ships DE/EN; a persona
    # adds a language (with its chips + voice) and it appears here with no engine change (Q20).
    chips: dict[str, list[str]] = Field(default_factory=dict)
    strings: dict[str, dict[str, str]] = Field(default_factory=dict)
    mailto: str | None = None
    privacy_note: str
