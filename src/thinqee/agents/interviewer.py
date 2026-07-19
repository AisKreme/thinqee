# SPDX-License-Identifier: Apache-2.0
"""Interviewer agent — turns a declined question + the owner's answers into an unsigned draft.

This powers the learning loop's HITL gate: a real "not in my notes" moment becomes a signed note.
The agent NEVER sets ``signed: true`` — that is hard-coded here, not left to the prompt (axiom 1).
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from thinqee.agents.prompts import load_prompt_text
from thinqee.agents.schemas import GapDraft, GapQuestions
from thinqee.kb.loader import KnowledgeBase
from thinqee.kb.models import frontmatter_block
from thinqee.agents import retry as _retry

if TYPE_CHECKING:
    from pydantic_ai.models import Model

# type → the directory its note lives in.
_TYPE_DIR = {
    "method": "methods", "position": "positions", "template": "templates",
    "source": "sources", "value": "values",
}


def _interviewer(model: "Model", output_type, override_dir: str | None):
    from pydantic_ai import Agent

    return Agent(
        model,
        output_type=output_type,
        instructions=load_prompt_text("interviewer", override_dir=override_dir),
        name="interviewer",
        retries=2,
    )


def gap_questions(
    question: str, kb: KnowledgeBase, model: "Model", *, override_dir: str | None = None
) -> list[str]:
    """Generate 2–4 story-seeking follow-ups for a declined/no-coverage question."""
    agent = _interviewer(model, GapQuestions, override_dir)
    prompt = (
        f"The machine had to decline or couldn't answer: {question!r}\n"
        f"The owner's voice (persona):\n{kb.persona}\n\n"
        "Generate follow-up questions to extract the honest answer."
    )
    return _retry.run_sync(agent, prompt).output.questions


def draft_from_gap(
    question: str,
    transcript: list[str],
    kb: KnowledgeBase,
    model: "Model",
    *,
    override_dir: str | None = None,
) -> GapDraft:
    """Draft a first-person note from the owner's answers. Unsigned by construction."""
    agent = _interviewer(model, GapDraft, override_dir)
    answers = "\n".join(f"- {a}" for a in transcript)
    prompt = (
        f"DECLINED/UNCOVERED QUESTION: {question!r}\n\n"
        f"OWNER'S ANSWERS:\n{answers}\n\n"
        f"OWNER'S VOICE (persona):\n{kb.persona}\n\n"
        "Draft the note. Invent nothing beyond the answers."
    )
    return _retry.run_sync(agent, prompt).output


def note_dir_for(draft: GapDraft) -> str | None:
    """Return the subdirectory for this note type, or None for ``logistics`` (which lives in a YAML)."""
    return _TYPE_DIR.get(draft.type)


def to_note(draft: GapDraft, *, updated: date | None = None, drafted_by: str | None = None) -> str:
    """Render a GapDraft as a markdown note — always ``signed: false`` (never negotiable).

    ``drafted_by`` (Q18: ``ai:<model_id>``) records AI provenance in the frontmatter when set;
    ``frontmatter_block`` drops it when ``None``, so a hand-authored draft carries no such key."""
    block = frontmatter_block({
        "topic": draft.topic,
        "type": draft.type,
        "updated": (updated or date.today()).isoformat(),
        "confidence": "draft",
        "concept": draft.concept,
        "known_as": draft.known_as,
        "drafted_by": drafted_by,  # None → omitted by frontmatter_block
        "signed": False,  # hard-coded; the agent cannot sign
    })
    return f"{block}\n{draft.body.strip()}\n"
