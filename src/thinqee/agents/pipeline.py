# SPDX-License-Identifier: Apache-2.0
"""The answer loop, minus the cache (added later).

    question -> Gatekeeper (deterministic screen | cheap lane+verdict call)
             -> deterministic decline? -> fixed in-voice refusal (model never sees the input)
             -> otherwise -> Answerer (authoritative: answer | decline | no_coverage), cited
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from thinqee import voice
from thinqee.agents.answerer import answer as run_answerer
from thinqee.agents.answerer import perspective_answer
from thinqee.agents.gatekeeper import classify, deterministic_screen
from thinqee.agents.schemas import AskResult, Verdict
from thinqee.kb.loader import KnowledgeBase
from thinqee.kb.models import Lane, NoteType
from thinqee.observability import span

if TYPE_CHECKING:
    from pydantic_ai.models import Model

# Declines the pipeline honors with a fixed in-voice refusal line, WITHOUT running the answerer.
# injection/empty/too_long are caught deterministically before any model call. smalltalk/gibberish
# are the model gatekeeper's semantic declines (Q6.4): a cite-or-abstain answerer can't be trusted to
# refuse them — it may route a greeting or gibberish into a lane and answer from a superficially
# matching note (a misroute the review reproduced). third_party/private (Slice 1, ADR-026) join them:
# a privacy refusal must not ride on the model's mood (axiom 3), so the deterministic screen's hits are
# honored here with their own in-voice decline line rather than fed to the answerer. "ai" (does a machine
# answer?) as well: an answerer that speaks as the persona has said it is human.
_DETERMINISTIC_DECLINE_REASONS = {"injection", "empty", "too_long", "smalltalk", "gibberish",
                                  "third_party", "private", "ai"}
# Reason → the voice.yaml key for its in-voice decline line (everything else uses the generic one).
_PRIVACY_VOICE = {"third_party": "decline_third_party", "private": "decline_private"}
_QUOTES = "\"“”„«»"


def _decline_line(reason: str | None, question: str, kb: KnowledgeBase) -> str:
    """The in-voice decline line for a deterministic decline, in the question's language. Privacy
    reasons get their own line, "are you an AI?" the notice every visitor has already read; everything
    else gets the generic ``decline_line``."""
    language = voice.detect_language(question, kb)
    if reason == "ai":
        return voice.ui_strings(kb, language)["ai_notice"]
    return voice.line(_PRIVACY_VOICE.get(reason or "", "decline_line"), kb, lang=language)


def _language(verdict: str, reported: str, question: str, kb: KnowledgeBase) -> str:
    """The language of what the visitor reads: the model's for its answer, ours for a line of ours."""
    return reported if verdict == Verdict.ANSWER else voice.detect_language(question, kb)


def _guardrail_line(text: str, kb: KnowledgeBase) -> str | None:
    """``text``, if it is one of the decline lines the owner wrote: ``guardrails.md`` lists them in
    quotes, one per topic, and the persona contract asks the model to repeat one word for word."""
    line = " ".join(text.split()).strip(_QUOTES)
    listed = " ".join(kb.guardrails.split())
    return line if line and re.search(f"[{_QUOTES}]{re.escape(line)}[{_QUOTES}]", listed) else None


def _enforce_grounding(verdict: str, answer: str, sources: list[str], kb: KnowledgeBase,
                       question: str) -> tuple[str, str, list[str]]:
    """Cite-or-abstain as a RUNTIME invariant (ADR-029). An ``answer`` must cite at least one real,
    signed, citable note. Strip any invalid/unsigned/hallucinated citations; keep the answer when ≥1
    valid source remains; downgrade to ``no_coverage`` when none do.

    An abstention has no source to check the model's wording against, so the wording is not the model's:
    what a visitor reads is a sentence the owner wrote. Guarantees the serving path never emits text
    grounded in nothing real, whatever the model said; every surface (API, MCP, CLI) inherits it because
    they all run this pipeline."""
    if verdict == Verdict.ANSWER:
        valid = [s for s in sources if kb.citable_source(s)]
        if valid:
            return verdict, answer, valid
        verdict = Verdict.NO_COVERAGE
    if verdict == Verdict.NO_COVERAGE:
        answer = voice.line("no_coverage_line", kb, lang=voice.detect_language(question, kb))
    else:
        answer = _guardrail_line(answer, kb) or _decline_line(None, question, kb)
    return verdict, answer, []


def _real_templates(refs: list[str], kb: KnowledgeBase) -> list[str]:
    """Templates are references like the sources, so nothing gets out that is not a signed note either."""
    templates = {n.path for n in kb.notes if n.frontmatter.type is NoteType.TEMPLATE}
    return [ref for ref in refs if ref in templates and kb.citable_source(ref)]


def _perspective(question: str, kb: KnowledgeBase, model: "Model",
                 *, override_dir: str | None = None) -> AskResult:
    """Perspectives mode (masterplan §4.2): three fields from positions/, or an honest fallback."""
    with span("thinqee.ask", **{"thinqee.question": question, "thinqee.mode": "perspective"}):
        screened = deterministic_screen(question, kb)
        if screened is not None and screened.verdict == Verdict.DECLINE:
            decline = _decline_line(screened.decline_reason, question, kb)
            return AskResult(question=question, verdict=Verdict.DECLINE, answer=decline,
                             lane=Lane.VALUES, language=voice.detect_language(question, kb))
        with span("perspective"):
            p = perspective_answer(question, model, kb, override_dir=override_dir)
        label = {**voice.UI_STRINGS["en"], **voice.ui_strings(kb, p.language)}
        body = "\n".join(f"{label[part]}: {getattr(p, part)}" for part in ("position", "counter", "would_change"))
        verdict, answer, sources = _enforce_grounding(
            Verdict.ANSWER if p.has_stance else Verdict.NO_COVERAGE, body, p.sources, kb, question)
        return AskResult(question=question, verdict=verdict, answer=answer, sources=sources,
                         lane=Lane.VALUES, language=_language(verdict, p.language, question, kb))


def ask(
    question: str,
    kb: KnowledgeBase,
    model: "Model",
    *,
    override_dir: str | None = None,
    mode: str = "qa",
    page: str | None = None,
    fast_model: "Model | None" = None,
) -> AskResult:
    """Run one question through the pipeline and return a typed result.

    The deterministic decline line is resolved from the persona's ``voice.yaml`` in the question's
    language (Q9.1). ``page`` (Q4.3) is the chat skin's single context field — it nudges site retrieval.
    ``fast_model`` (Q13/ADR-016) runs only the gatekeeper on a cheaper model; the answerer always uses
    ``model``. When ``None`` the gatekeeper shares the main model (behaviour before the slice).
    """
    if mode == "perspective":
        return _perspective(question, kb, model, override_dir=override_dir)
    # One request reads as one trace (identity-free attributes; never a contact email).
    with span("thinqee.ask", **{"thinqee.question": question, "thinqee.mode": "qa"}) as root:
        with span("gatekeeper"):
            gate = classify(question, fast_model or model, kb, override_dir=override_dir)
        if root is not None:
            root.set_attribute("thinqee.lane", gate.lane.value)

        if gate.verdict == Verdict.DECLINE and gate.decline_reason in _DETERMINISTIC_DECLINE_REASONS:
            if root is not None:
                root.set_attribute("thinqee.verdict", Verdict.DECLINE)
            return AskResult(
                question=question,
                verdict=Verdict.DECLINE,
                answer=_decline_line(gate.decline_reason, question, kb),
                lane=gate.lane,
                language=voice.detect_language(question, kb),
            )

        with span("answerer", **{"thinqee.note_count": len(kb.by_lane(gate.lane))}):
            ans = run_answerer(
                question, model, kb, gate.lane, override_dir=override_dir, page=page
            )
        # ADR-029: cite-or-abstain enforced in code, not only the prompt — strip invalid citations, or
        # downgrade to no_coverage when the answer is grounded in nothing valid.
        verdict, answer, sources = _enforce_grounding(ans.verdict, ans.answer, ans.sources, kb, question)
        if root is not None:
            root.set_attribute("thinqee.verdict", verdict)
        return AskResult(
            question=question,
            verdict=verdict,
            answer=answer,
            sources=sources,
            language=_language(verdict, ans.language, question, kb),
            template_refs=_real_templates(ans.template_refs, kb) if verdict == Verdict.ANSWER else [],
            lane=gate.lane,
        )
