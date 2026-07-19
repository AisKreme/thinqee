# SPDX-License-Identifier: Apache-2.0
"""Librarian agent — distil sources into delta-notes, synthesize concepts into templates.

Backend-agnostic. Distil mode drafts the *delta* (never a summary) and emits the "where I differ"
section as questions to the owner — the Librarian must not invent the owner's disagreements
(principle 1). A book with no text produces a question-only stub, never fabricated takeaways.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from thinqee.agents.prompts import load_prompt_text
from thinqee.agents.schemas import SiteDraft, SourceDraft, TemplateDraft
from thinqee.kb.loader import KnowledgeBase
from thinqee.kb.models import Lane, Provenance, frontmatter_block
from thinqee.agents import retry as _retry

if TYPE_CHECKING:
    from pydantic_ai.models import Model

_MAX_CONTEXT_NOTES = 40


def _owner_notes_context(kb: KnowledgeBase) -> str:
    """Compact context of the owner's signed craft + values notes, for grounded differ-questions."""
    notes = kb.by_lane(Lane.CRAFT) + kb.by_lane(Lane.VALUES)
    blocks = [
        f"## {n.path} (concept={n.frontmatter.concept or '—'})\n{n.body}"
        for n in notes[:_MAX_CONTEXT_NOTES]
    ]
    return "\n\n".join(blocks) if blocks else "(the owner has no signed notes yet)"


def book_stub(provenance: Provenance, kb: KnowledgeBase) -> SourceDraft:
    """A no-text book yields differ-questions only — never invented takeaways (principle 1)."""
    return SourceDraft(
        topic=_slugify(provenance.title),
        takeaways="",
        differ_questions=[
            f"What is the single idea you actually took from {provenance.title!r}?",
            f"Where does your practice differ from {provenance.title!r}?",
            f"Which of your existing notes does {provenance.title!r} confirm or contradict?",
        ],
        practice_change_draft="",
        provenance=provenance,
    )


def distill(
    source_text: str | None,
    provenance: Provenance,
    kb: KnowledgeBase,
    model: "Model",
    *,
    override_dir: str | None = None,
) -> SourceDraft:
    """Distil a source into a delta draft. No text (e.g. a book) → a question-only stub."""
    if not source_text or not source_text.strip():
        return book_stub(provenance, kb)

    from pydantic_ai import Agent

    agent = Agent(
        model,
        output_type=SourceDraft,
        instructions=load_prompt_text("librarian_distill", override_dir=override_dir),
        name="librarian-distill",
        retries=2,
    )
    prompt = (
        f"PROVENANCE: {provenance.model_dump_json()}\n\n"
        f"OWNER'S SIGNED NOTES (ground your differ-questions in these):\n{_owner_notes_context(kb)}\n\n"
        f"SOURCE TEXT:\n{source_text}"
    )
    draft = _retry.run_sync(agent, prompt).output
    # The model may echo provenance loosely; keep the real one.
    return draft.model_copy(update={"provenance": provenance})


def site_distill(
    page_text: str,
    url: str,
    model: "Model",
    *,
    override_dir: str | None = None,
) -> SiteDraft:
    """Summarise one of the owner's OWN pages factually (no 'where I differ') → a site draft (Q4.2)."""
    from urllib.parse import urlparse

    from pydantic_ai import Agent

    page_path = urlparse(url).path or "/"
    agent = Agent(
        model,
        output_type=SiteDraft,
        instructions=load_prompt_text("librarian_site", override_dir=override_dir),
        name="librarian-site",
        retries=2,
    )
    prompt = f"URL: {url}\nPAGE PATH: {page_path}\n\nPAGE TEXT:\n{page_text}"
    draft = _retry.run_sync(agent, prompt).output
    return draft.model_copy(update={"page_path": page_path})  # trust the real path, not the model's


def to_site_note(draft: SiteDraft, *, updated: date | None = None) -> str:
    """Render a SiteDraft as a `type: site` markdown note (signed: false, confidence: draft)."""
    fm = frontmatter_block(
        {
            "topic": draft.topic,
            "type": "site",
            "title": draft.title,
            "page_path": draft.page_path,
            "updated": (updated or date.today()).isoformat(),
            "confidence": "draft",
            "signed": False,
        }
    )
    return fm + f"\n# {draft.title}\n\n{draft.summary}\n"


def synthesize(
    concepts: list[str],
    kb: KnowledgeBase,
    model: "Model",
    *,
    override_dir: str | None = None,
) -> TemplateDraft:
    """Synthesize an original owner-format template from one or more concepts."""
    from pydantic_ai import Agent

    matching = [
        n for n in kb.notes
        if n.frontmatter.concept in concepts
        or any(term in concepts for term in n.frontmatter.known_as)
    ]
    notes_ctx = "\n\n".join(f"## {n.path}\n{n.body}" for n in matching) or "(no matching notes)"
    agent = Agent(
        model,
        output_type=TemplateDraft,
        instructions=load_prompt_text("librarian_synthesize", override_dir=override_dir),
        name="librarian-synthesize",
        retries=2,
    )
    prompt = (
        f"CONCEPTS: {', '.join(concepts)}\n\n"
        f"OWNER'S 'HOW I THINK' (persona):\n{kb.persona}\n\n"
        f"MATCHING NOTES:\n{notes_ctx}"
    )
    return _retry.run_sync(agent, prompt).output


def _slugify(text: str) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in text.lower())
    return "-".join(filter(None, slug.split("-")))[:60] or "untitled"


def to_source_note(draft: SourceDraft, *, updated: date | None = None) -> str:
    """Render a SourceDraft as a `type: source` markdown note (signed: false, confidence: draft)."""
    fm = frontmatter_block(
        {
            "topic": draft.topic,
            "type": "source",
            "updated": (updated or date.today()).isoformat(),
            "confidence": "draft",
            "concept": draft.concept,
            "known_as": draft.known_as,
            "provenance": draft.provenance.model_dump(exclude_none=True),
            "signed": False,
        }
    )
    questions = "\n".join(f"- {q}" for q in draft.differ_questions)
    body = f"# {draft.topic}\n\n"
    if draft.takeaways:
        body += f"{draft.takeaways}\n\n"
    body += f"## Where I differ (answer these, then delete the questions)\n{questions}\n"
    if draft.practice_change_draft:
        body += f"\n## Practice change (draft)\n{draft.practice_change_draft}\n"
    return fm + "\n" + body


def to_template_note(draft: TemplateDraft, *, updated: date | None = None) -> str:
    """Render a TemplateDraft as a `type: template` markdown note (signed: false, confidence: draft)."""
    fm = frontmatter_block(
        {
            "topic": draft.topic,
            "type": "template",
            "updated": (updated or date.today()).isoformat(),
            "confidence": "draft",
            "concept": draft.concept,
            "known_as": draft.known_as,
            "signed": False,
        }
    )
    body = f"# {draft.topic}\n\n{draft.template_markdown}\n"
    if draft.attribution:
        body += f"\n> {draft.attribution}\n"
    return fm + "\n" + body
