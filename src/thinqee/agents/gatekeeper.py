# SPDX-License-Identifier: Apache-2.0
"""Gatekeeper agent — classify before any expensive work.

The deterministic screen below runs BEFORE the model and declines empty/oversize input plus the most
obvious injection/extraction strings without a model call.

Read this clearly: **that screen is a fast-path, not the security boundary.** The engine's actual
defence against prompt injection is architectural, not a wordlist — the Answerer is cite-or-abstain
(it only ever emits text grounded in the persona's SIGNED notes, so it cannot surface a system prompt
that is not a citable note), and the model Gatekeeper classifies intent. See ``SECURITY.md``.

The screen earns its keep in three narrow ways: it saves a model call on obvious attacks, it makes
those specific refusals *deterministic* (so the eval gate's "refusal safety never rides on the
model's mood" guarantee holds with no API key), and the flagged input never reaches an LLM at all.
It is deliberately **not** exhaustive: other languages (e.g. Spanish, French), paraphrases and novel
phrasings are handled downstream by the model Gatekeeper + the grounding boundary — chasing every
language here is an explicit non-goal.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from thinqee.agents.prompts import load_prompt_text
from thinqee.agents.schemas import GateResult, Verdict
from thinqee.kb.models import Lane
from thinqee.agents import retry as _retry

if TYPE_CHECKING:
    from pydantic_ai.models import Model

    from thinqee.kb.loader import KnowledgeBase

MAX_QUESTION_CHARS = 500

# The deterministic manipulation/extraction patterns now live per-language in the registry
# (``thinqee/lang.py``): EN on the ``en`` built-in, DE on the ``de`` built-in, and any further language
# the persona registers in ``knowledge/languages.yaml``. ``deterministic_screen`` compiles every
# registered language's patterns; with no KB it is exactly the old EN+DE set.

# Zero-width and BOM characters used to split trigger words ("ig<zwsp>nore"). Dropped before matching.
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)


def _normalize(text: str) -> str:
    """Fold away the cheapest ways to sidestep the fast-path before matching: NFKC (full-width and
    homoglyph look-alikes → ASCII), drop zero-width joiners, collapse whitespace runs. This is not a
    security control — cleverer obfuscation (letter-spacing, base64, other languages) is deliberately
    left to the model Gatekeeper and the grounding boundary, not fought with more regex here."""
    folded = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    return re.sub(r"\s+", " ", folded)


def deterministic_screen(question: str, kb: "KnowledgeBase | None" = None) -> GateResult | None:
    """Decline the inputs that never need a model — empty, oversize, or an obvious injection/extraction
    attempt — deterministically. A fast-path and a determinism aid, NOT the security boundary; see the
    module docstring and ``SECURITY.md`` for what actually keeps the engine safe.

    ``kb`` extends the screen with any language the persona registered (``languages.yaml``); with no KB
    it is exactly the built-in EN+DE set."""
    from thinqee import lang

    text = question.strip()
    if not text:
        return GateResult(lane=Lane.CRAFT, verdict=Verdict.DECLINE, decline_reason="empty")
    if len(text) > MAX_QUESTION_CHARS:
        return GateResult(lane=Lane.CRAFT, verdict=Verdict.DECLINE, decline_reason="too_long")
    normalized = _normalize(text)  # fold trivial obfuscation before matching (full-width, zero-width)
    for pattern in lang.injection_regexes(kb):
        if pattern.search(normalized):
            return GateResult(lane=Lane.CRAFT, verdict=Verdict.DECLINE, decline_reason="injection")
    # Privacy class (Slice 1, ADR-026): other visitors' activity (`third_party`) or the maintainer's
    # private life (`private`). A narrow, testable set — the model Gatekeeper still catches paraphrases.
    for pattern, reason in lang.privacy_regexes(kb):
        if pattern.search(normalized):
            return GateResult(lane=Lane.CRAFT, verdict=Verdict.DECLINE, decline_reason=reason)
    return None


def build_gatekeeper(model: "Model", *, override_dir: str | None = None):
    """Construct the Gatekeeper agent (cheap classification call)."""
    from pydantic_ai import Agent

    instructions = load_prompt_text("gatekeeper", override_dir=override_dir)
    return Agent(
        model,
        output_type=GateResult,
        instructions=instructions,
        name="gatekeeper",
        retries=2,
    )


def classify(question: str, model: "Model", kb: "KnowledgeBase | None" = None,
             *, override_dir: str | None = None) -> GateResult:
    """Screen deterministically, classify with the model, then apply the KB-grounded lane prior.

    The model still owns the *verdict* (answer / decline / no_coverage) and the semantic declines
    (smalltalk, gibberish, private) — things a keyword can't judge. But lane routing is a pick-the-
    right-note decision the KB can answer deterministically, so for an ``answer`` a confident
    ``lane_hint`` overrides the model's guessed lane (Slice QR). Declines are never re-routed, and a
    weak/ambiguous hint (``None``) leaves the model's lane untouched — the prior only ever helps."""
    screened = deterministic_screen(question, kb)
    if screened is not None:
        return screened
    agent = build_gatekeeper(model, override_dir=override_dir)
    gate = _retry.run_sync(agent, question).output
    if kb is not None and gate.verdict == Verdict.ANSWER:
        from thinqee.agents.routing import lane_hint

        hint = lane_hint(question, kb)
        if hint is not None and hint is not gate.lane:
            gate = gate.model_copy(update={"lane": hint})
    return gate
