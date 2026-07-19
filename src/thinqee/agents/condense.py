# SPDX-License-Identifier: Apache-2.0
"""Condense agent (QD1) — rewrite a follow-up into a standalone question.

The conversational feel lives entirely here: given the recent turns the browser held plus a follow-up,
this returns a single self-contained question. Everything downstream (gatekeeper → routing → answerer →
cache) then runs on that standalone question exactly as it does for a first turn.

Two boundaries make this safe, and they are the whole point of the design:

* **History resolves the question, it never grounds the answer.** The transcript is consumed only by
  this rewriter; the Answerer still sees ONLY signed notes. So a "fact" a visitor plants in an earlier
  turn cannot become an answer — cite-or-abstain is untouched.
* **Flagged input never reaches this LLM.** The caller runs the deterministic screen on the raw
  follow-up FIRST and skips condensing entirely when it declines (see ``api/app.py`` /
  ``_default_resolve_fn``). An obvious injection in the current turn is refused without ever being fed
  to the rewriter.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

from pydantic import BaseModel, Field

from thinqee.agents import retry as _retry
from thinqee.agents.prompts import load_prompt_text
from thinqee.agents.schemas import MAX_TURN_Q_CHARS

if TYPE_CHECKING:
    from pydantic_ai.models import Model


class StandaloneQuestion(BaseModel):
    """Condense output — the follow-up made self-contained (or returned unchanged)."""

    question: str = Field(description="the follow-up as a single standalone question, in its language")


def _format_history(history: Iterable) -> str:
    """Render prior turns as ``Q:``/``A:`` blocks. Accepts ``Turn`` objects or ``{q,a}`` mappings."""
    lines: list[str] = []
    for t in history:
        q = getattr(t, "q", None) if not isinstance(t, dict) else t.get("q")
        a = getattr(t, "a", None) if not isinstance(t, dict) else t.get("a")
        lines.append(f"Q: {q or ''}\nA: {a or ''}")
    return "\n\n".join(lines) if lines else "(no prior turns)"


def condense(question: str, history: Iterable, model: "Model",
             *, context: str | None = None, override_dir: str | None = None) -> str:
    """Return the follow-up rewritten as a standalone question, or the original unchanged.

    ``context`` (QD2) is optional free-form app context the embedder supplied ("where the user is"). Like
    ``history`` it only ever *sharpens* the question — it is never a fact the answer may draw on. The
    caller decides whether a rewrite happened (authoritative bit = normalized string inequality, see
    ``api/app.py``); this only ever returns the resolved text. An empty model result falls back to the
    original question rather than answering an empty string."""
    from pydantic_ai import Agent

    template = load_prompt_text("condense", override_dir=override_dir)
    instructions = template.format(history=_format_history(history),
                                   context=(context.strip() if context else "(none)"))
    agent = Agent(model, output_type=StandaloneQuestion, instructions=instructions,
                  name="condense", retries=2)
    out = _retry.run_sync(agent, question).output
    resolved = (out.question or "").strip()
    return resolved[:MAX_TURN_Q_CHARS] or question
