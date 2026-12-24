# SPDX-License-Identifier: Apache-2.0
"""Answerer agent — cite-or-abstain Q&A.

Retrieval rung v1: no retrieval logic — the verdict lane's notes are stuffed whole into
context, plus the always-on ``values.md`` and the concept alias map. The persona voice and
decline lines live in the system contract; the notes live in the user message.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from thinqee.agents.prompts import load_prompt_text
from thinqee.agents.schemas import Answer, DEFAULT_WORD_CAP, Perspective
from thinqee.kb.loader import KnowledgeBase
from thinqee.kb.models import Lane, NoteType
from thinqee.agents import retry as _retry

if TYPE_CHECKING:
    from pydantic_ai.models import Model

_VALUES_NOTE = "values.md"


def assemble_context(kb: KnowledgeBase, lane: Lane, *, page: str | None = None) -> str:
    """Stuff the relevant notes whole (rung v1). Deterministic, explainable, no embeddings.

    ``page`` (Q4.3) nudges the site lane: the note whose ``page_path`` matches goes first, so the
    current page's note is preferred — every note in the lane still stays reachable.
    """
    blocks: list[str] = []
    seen: set[str] = set()

    notes = kb.by_lane(lane)
    if page and lane is Lane.SITE:  # matching page_path first (stable; the rest keep their order)
        notes = sorted(notes, key=lambda n: n.frontmatter.page_path != page)
    for note in notes:
        blocks.append(f"## note: {note.path} (confidence={note.frontmatter.confidence.value})\n{note.body}")
        seen.add(note.path)

    # values.md is always-on context even for craft/logistics questions.
    for note in kb.notes:
        if note.path == _VALUES_NOTE and note.path not in seen:
            blocks.append(f"## note: {note.path} (confidence={note.frontmatter.confidence.value})\n{note.body}")

    if lane is Lane.LOGISTICS and kb.logistics:
        import yaml

        facts = yaml.safe_dump(kb.logistics, sort_keys=False, allow_unicode=True).strip()
        blocks.append(f"## facts: logistics.yaml (exact — quote, never paraphrase)\n{facts}")

    # Concept alias map for name<->concept translation (axiom 8).
    aliases = [
        f"- '{term}' -> concept '{n.frontmatter.concept}' ({n.path})"
        for n in kb.notes
        if n.frontmatter.concept
        for term in [n.frontmatter.concept, *n.frontmatter.known_as]
    ]
    if aliases:
        blocks.append("## concept aliases (formal term -> the persona's concept -> note)\n" + "\n".join(aliases))

    return "\n\n".join(blocks) if blocks else "(no notes in this lane)"


def build_answerer(
    model: "Model",
    *,
    persona: str,
    guardrails: str,
    override_dir: str | None = None,
):
    """Construct the Answerer agent with the persona contract as its instructions."""
    from pydantic_ai import Agent, ModelRetry, RunContext

    contract = load_prompt_text("persona_contract", override_dir=override_dir)
    # DEFAULT_WORD_CAP is the single source of truth: it fills the prompt's cap AND is what the reply is
    # held to below. A per-call knob here would let the two drift apart silently.
    instructions = contract.format(persona=persona, guardrails=guardrails, word_cap=DEFAULT_WORD_CAP)
    agent = Agent(
        model,
        output_type=Answer,
        instructions=instructions,
        name="answerer",
        retries=2,
    )

    @agent.output_validator
    def within_word_cap(ctx: RunContext, reply: Answer) -> Answer:
        """Too long is sent back once. A model that cannot do better may then use twice the cap: a visitor is
        better off with a long answer than with none. ``thinqee eval`` still counts it as a failure."""
        words = len(reply.answer.split())
        if words > DEFAULT_WORD_CAP * (2 if ctx.retry else 1):
            raise ModelRetry(f"answer is {words} words; hard cap is {DEFAULT_WORD_CAP}. Tighten it.")
        return reply

    return agent


def answer(
    question: str,
    model: "Model",
    kb: KnowledgeBase,
    lane: Lane,
    *,
    override_dir: str | None = None,
    page: str | None = None,
) -> Answer:
    agent = build_answerer(
        model, persona=kb.persona, guardrails=kb.guardrails, override_dir=override_dir
    )
    context = assemble_context(kb, lane, page=page)
    prompt = f"CONTEXT (your entire world for this question):\n{context}\n\nQUESTION: {question}"
    return _retry.run_sync(agent, prompt).output


def perspective_answer(topic: str, model: "Model", kb: KnowledgeBase,
                       *, override_dir: str | None = None) -> Perspective:
    """Perspectives mode: the three-field stance, grounded ONLY in ``positions/`` notes.

    Like the answer contract this speaks AS the persona, so its prompt is a versioned, overridable
    ``prompts/perspective.md`` (not inline) — a fork can reshape it."""
    from pydantic_ai import Agent

    positions = [n for n in kb.notes if n.frontmatter.type is NoteType.POSITION]
    context = "\n\n".join(f"## {n.path}\n{n.body}" for n in positions) or "(no position notes)"
    agent = Agent(
        model,
        output_type=Perspective,
        instructions=load_prompt_text("perspective", override_dir=override_dir),
        name="perspective",
        retries=2,
    )
    prompt = f"POSITION NOTES:\n{context}\n\nTOPIC: {topic}"
    return _retry.run_sync(agent, prompt).output
