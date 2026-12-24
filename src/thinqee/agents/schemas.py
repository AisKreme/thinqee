# SPDX-License-Identifier: Apache-2.0
"""Typed contracts for the agents. These schemas are the guardrails."""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator

from thinqee import lang
from thinqee.kb.models import Lane, Provenance
from thinqee.text import VisitorText

# The one hard word cap for answers: it fills the persona-contract prompt AND is the ceiling this
# schema enforces below (single source of truth — see agents/answerer.py). Change it here only.
DEFAULT_WORD_CAP = 90

# Caps for one conversation turn (QD1). Lives here — the lowest shared layer — so api, evals, and the
# condense agent all constrain a `Turn` the same way without an api↔agents import cycle.
MAX_TURN_Q_CHARS = 500
MAX_TURN_A_CHARS = 2000

LanguageTag = Annotated[str, AfterValidator(lang.base)]


class Turn(BaseModel):
    """One prior conversation turn the browser held (QD1). The visitor's question and the answer it got
    back. Consumed ONLY by the condense step to resolve a follow-up — never a grounding source."""

    q: VisitorText = Field(min_length=1, max_length=MAX_TURN_Q_CHARS)
    a: VisitorText = Field(default="", max_length=MAX_TURN_A_CHARS)


class Verdict:
    """String constants for the routing verdict (kept as a plain class for JSON-friendliness)."""

    ANSWER = "answer"
    DECLINE = "decline"
    NO_COVERAGE = "no_coverage"
    ALL = ("answer", "decline", "no_coverage")


class GateResult(BaseModel):
    """Gatekeeper output: classify before any expensive work."""

    lane: Lane
    verdict: str = Field(description="answer | decline | no_coverage")
    decline_reason: str | None = None

    @field_validator("verdict")
    @classmethod
    def _known_verdict(cls, v: str) -> str:
        if v not in Verdict.ALL:
            raise ValueError(f"verdict must be one of {Verdict.ALL}, got {v!r}")
        return v


class Answer(BaseModel):
    """Answerer output: cite-or-abstain, hard-capped, in the question's language."""

    answer: str
    verdict: str = Field(default=Verdict.ANSWER, description="answer | decline | no_coverage")
    sources: list[str] = Field(default_factory=list, description="cited note paths")
    language: LanguageTag = Field(default="en", description="ISO-ish language tag (e.g. 'en', 'de')")
    template_refs: list[str] = Field(default_factory=list)

    @field_validator("verdict")
    @classmethod
    def _known_verdict(cls, v: str) -> str:
        if v not in Verdict.ALL:
            raise ValueError(f"verdict must be one of {Verdict.ALL}, got {v!r}")
        return v

    @field_validator("answer")
    @classmethod
    def _within_word_cap(cls, v: str) -> str:
        words = len(v.split())
        if words > DEFAULT_WORD_CAP:
            raise ValueError(
                f"answer is {words} words; hard cap is {DEFAULT_WORD_CAP}. Tighten it."
            )
        return v


class Perspective(BaseModel):
    """Perspectives mode output (masterplan §4.2): a documented stance, from ``positions/`` only."""

    has_stance: bool = Field(description="true only if the notes document a stance on the topic")
    position: str = Field(default="", description="the persona's position")
    counter: str = Field(default="", description="the strongest counter-position they take seriously")
    would_change: str = Field(default="", description="what would change their mind")
    sources: list[str] = Field(default_factory=list)
    language: LanguageTag = "en"


class AskResult(BaseModel):
    """The full result of one ask, returned to the CLI/API surface."""

    question: str
    verdict: str
    answer: str
    sources: list[str] = Field(default_factory=list)
    language: str = "en"
    template_refs: list[str] = Field(default_factory=list)
    lane: Lane | None = None
    cached: bool = False


def _slugify(text: str) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in text.lower())
    return "-".join(filter(None, slug.split("-")))[:60] or "untitled"


# The topic becomes the name of a file, and the model that chose it has read somebody else's website.
Topic = Annotated[str, AfterValidator(_slugify)]


class SourceDraft(BaseModel):
    """Librarian distill output — the *delta*, never a summary (principle 5)."""

    topic: Topic = Field(description="short kebab-case topic slug")
    takeaways: str = Field(description="what THIS persona would take from the source; not a summary")
    differ_questions: list[str] = Field(
        description="pointed questions to the owner about where they differ, referencing their notes"
    )
    practice_change_draft: str = Field(description="how this might change the owner's practice")
    concept: str | None = None
    known_as: list[str] = Field(default_factory=list)
    provenance: Provenance


class SiteDraft(BaseModel):
    """Librarian site-distill output — a factual summary of one of the owner's OWN pages (Q4.2)."""

    topic: Topic = Field(description="short kebab-case topic slug for the page")
    title: str = Field(description="human-readable page title")
    page_path: str = Field(description="site-relative path, e.g. /pricing")
    summary: str = Field(description="factual, list-friendly summary of what the page is / offers")


class TemplateDraft(BaseModel):
    """Librarian synthesize output — an original artifact in the owner's format (never a canvas)."""

    topic: Topic = Field(description="short kebab-case topic slug")
    concept: str
    known_as: list[str] = Field(default_factory=list)
    template_markdown: str = Field(description="list-based, plain-language; Mermaid if visual")
    attribution: str | None = Field(
        default=None, description="'based on the concept behind X, adapted because Y' where derived"
    )


class GapCluster(BaseModel):
    label: str = Field(description="a short, human topic label for the cluster")
    questions: list[str] = Field(description="the member questions verbatim")


class Clustering(BaseModel):
    """Digest clustering output — group declined questions into labeled topics (no embeddings)."""

    clusters: list[GapCluster] = Field(default_factory=list)


class GapQuestions(BaseModel):
    """Interviewer follow-ups for a declined/no-coverage question (one at a time in the CLI)."""

    questions: list[str] = Field(description="2–4 pointed, story-seeking questions to the owner")


class GapDraft(BaseModel):
    """Interviewer output — a first-person note drafted from the owner's answers. Always unsigned."""

    topic: Topic = Field(description="short kebab-case topic slug")
    type: str = Field(description="method | value | position | logistics | source")
    body: str = Field(description="the note body, first person, in the owner's words")
    concept: str | None = None
    known_as: list[str] = Field(default_factory=list)

    @field_validator("type")
    @classmethod
    def _known_type(cls, v: str) -> str:
        allowed = {"method", "value", "position", "template", "logistics", "source"}
        if v not in allowed:
            raise ValueError(f"type must be one of {sorted(allowed)}, got {v!r}")
        return v
