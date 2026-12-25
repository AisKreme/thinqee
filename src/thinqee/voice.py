# SPDX-License-Identifier: Apache-2.0
"""User-facing strings the persona owns — and the neutral system strings the engine may keep.

The engine must contain **zero** persona-specific strings (docs/architecture.md §3). That is easy to
believe about notes and easy to forget about the small lines a deployment shows around them: the
refusal for a prompt injection, the "slow down" line, the "budget spent" line. Those are spoken *as
the persona*, so the moment the engine ships one in the first person, every fork inherits somebody
else's voice — and no name-based guard can see it, because the string names nobody.

So the rule is a shape, not a wordlist:

* **Voice** — anything in the first person, anything with a personality — belongs to the persona and
  lives in its ``voice.yaml``.
* **System** — a neutral statement of fact about the service ("Too many requests") — may ship with
  the engine, because it is the *service* talking, not the person.

``tests/test_separation.py`` enforces exactly that: no default in ``NEUTRAL`` may use a first-person
pronoun. A persona that sets nothing still works; it just sounds like a machine, which is honest.

Precedence: environment variable → the persona's ``voice.yaml`` → the neutral default.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from thinqee.kb.loader import KnowledgeBase


def detect_language(text: str, kb: "KnowledgeBase | None" = None) -> str:
    """Best-effort language code for choosing a voiced line's language; defaults to ``'en'``.

    Thin re-export of :func:`thinqee.lang.detect_language` — the single German wordlist and the whole
    language set now live in the registry (``thinqee/lang.py``), so a persona's extra language is
    detected here too when its ``kb`` is passed."""
    from thinqee import lang

    return lang.detect_language(text, kb)


# Neutral service copy. No "I", no "my", no personality — see the module docstring and the guard.
# ``followup_subject``/``followup_body`` are the consent follow-up mail (Q20.3), rendered by
# learning/mailer.py with ``{question}``/``{answer_gist}``/``{terminal_url}`` interpolated per item.
NEUTRAL: dict[str, str] = {
    "decline_line": "That question can't be answered from the signed notes.",
    # ADR-029: the honest abstention, served for every question the notes don't cover and for an answer that
    # cited nothing valid — cite-or-abstain in the serving path. Neutral copy; a persona voices its own.
    "no_coverage_line": "That isn't in the signed notes.",
    # Slice 1 (ADR-026): the two deterministic-privacy declines. Neutral service copy (no first person,
    # per the separation guard); a persona voices them in its own words via voice.yaml.
    "decline_third_party": "That is about other people, not something in the signed notes.",
    "decline_private": "That is a private matter, not something in the signed notes.",
    "rate_limited": "Too many requests. Please wait a moment and ask again.",
    "budget_exhausted": "The daily budget is spent. Only cached answers are available right now.",
    "unavailable": "Answers are not available right now. Please try again later.",
    "followup_subject": "Your question is answered now",
    "followup_body": (
        "You asked: {question}\n\nThat is written down now:\n{answer_gist}\n\n"
        "Full answer: {terminal_url}\n"
    ),
}

# The same lines for a German question. A further language comes from the persona's ``voice.yaml``.
NEUTRAL_DE: dict[str, str] = {
    "decline_line": "Diese Frage lässt sich aus den geprüften Notizen nicht beantworten.",
    "no_coverage_line": "Dazu steht nichts in den geprüften Notizen.",
    "decline_third_party": "Dabei geht es um andere Menschen. Dazu steht nichts in den geprüften Notizen.",
    "decline_private": "Das ist privat und steht nicht in den geprüften Notizen.",
    "rate_limited": "Zu viele Anfragen. Bitte warte kurz und frag dann noch einmal.",
    "budget_exhausted": "Das Tagesbudget ist aufgebraucht. Im Moment gibt es nur Antworten, die schon "
                        "gespeichert sind.",
    "unavailable": "Antworten sind gerade nicht möglich. Bitte versuch es später noch einmal.",
    "followup_subject": "Deine Frage ist jetzt beantwortet",
    "followup_body": (
        "Deine Frage: {question}\n\nDas steht jetzt dazu in den Notizen:\n{answer_gist}\n\n"
        "Ganze Antwort: {terminal_url}\n"
    ),
}

_ENV_VAR: dict[str, str] = {
    "decline_line": "THINQEE_DECLINE_LINE",
    "no_coverage_line": "THINQEE_NO_COVERAGE_MSG",
    "decline_third_party": "THINQEE_DECLINE_THIRD_PARTY",
    "decline_private": "THINQEE_DECLINE_PRIVATE",
    "rate_limited": "THINQEE_RATE_LIMIT_MSG",
    "budget_exhausted": "THINQEE_BUDGET_MSG",
    "unavailable": "THINQEE_UNAVAILABLE_MSG",
    "followup_subject": "THINQEE_FOLLOWUP_SUBJECT",
    "followup_body": "THINQEE_FOLLOWUP_BODY",
}

KEYS = tuple(NEUTRAL)

# ── Widget chrome (Q20.5) ──────────────────────────────────────────────────────────────────────────
# The small strings the widget shows around an answer — a button, a placeholder, "thinking". Neutral
# *service* copy in the same class as NEUTRAL (no first person; the separation guard enforces it), so
# the engine may ship the two first-class languages. Any further language is supplied by the persona's
# voice.yaml ``ui:`` map — that is how a French deployment gets French chrome with no engine change.
# The widget JS keeps only the English set as an offline fallback; the rest arrives via /api/config.
UI_KEYS: tuple[str, ...] = (
    "thinking", "err", "ask", "send", "srcs", "ph", "helpful", "unhelpful", "thanks", "noted", "fb_prompt",
    "cached", "tagline", "understood", "ai_notice", "privacy",
    # Read out by assistive technology, never on the screen.
    "open", "close", "suggested", "question",
    # The tag above an answer, named like the verdict it stands for.
    "answer", "decline", "no_coverage", "rate_limited", "budget", "unavailable", "error",
    # The three lines of a perspective.
    "position", "counter", "would_change",
)

UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "thinking": "thinking",
        "err": "Connection hiccup — try again.",
        "ask": "ask the real human →",
        "send": "send",
        "srcs": "sources",
        "ph": "ask a question…",
        "helpful": "helpful",
        "unhelpful": "not helpful",
        "thanks": "Thanks!",
        "noted": "Noted — this goes to the owner.",
        "fb_prompt": "Was this helpful?",
        "cached": "cache ✓",
        "tagline": "answers only from verified notes",
        "understood": "understood as",
        "ai_notice": "You're talking to an AI — answers come only from signed notes.",
        "privacy": "Questions may be logged anonymously.",
        "open": "open chat",
        "close": "close chat",
        "suggested": "suggested questions",
        "question": "Your question",
        "answer": "answer",
        "decline": "declined",
        "no_coverage": "no note",
        "rate_limited": "too fast",
        "budget": "done for today",
        "unavailable": "unavailable",
        "error": "error",
        "position": "Position",
        "counter": "Strongest counterargument",
        "would_change": "What would change it",
    },
    "de": {
        "thinking": "denke nach",
        "err": "Verbindungsproblem — nochmal versuchen.",
        "ask": "frag den echten Menschen →",
        "send": "senden",
        "srcs": "Quellen",
        "ph": "Frage stellen…",
        "helpful": "hilfreich",
        "unhelpful": "nicht hilfreich",
        "thanks": "Danke!",
        "noted": "Notiert und weitergegeben.",
        "fb_prompt": "War das hilfreich?",
        "cached": "Cache ✓",
        "tagline": "antwortet nur aus geprüften Notizen",
        "understood": "verstanden als",
        "ai_notice": "Du sprichst mit einer KI — Antworten kommen nur aus signierten Notizen.",
        "privacy": "Fragen können anonym gespeichert werden.",
        "open": "Chat öffnen",
        "close": "Chat schließen",
        "suggested": "Vorschläge",
        "question": "Deine Frage",
        "answer": "Antwort",
        "decline": "abgelehnt",
        "no_coverage": "keine Notiz",
        "rate_limited": "zu schnell",
        "budget": "Tagesgrenze",
        "unavailable": "nicht erreichbar",
        "error": "Fehler",
        "position": "Position",
        "counter": "Stärkstes Gegenargument",
        "would_change": "Was daran etwas ändern würde",
    },
}


def ui_strings(kb: "KnowledgeBase | None", lang: str) -> dict[str, str]:
    """The widget chrome for one language: the engine built-in (if any) overlaid with the persona's
    ``voice.yaml`` ``ui: {<lang>: {<key>: str}}`` overrides. A language the engine has no built-in for
    (e.g. ``fr``) is served entirely from the persona's ``ui`` map."""
    base = dict(UI_STRINGS.get(lang, {}))
    if kb is not None:
        overrides = (kb.voice.get("ui") or {}).get(lang) if isinstance(kb.voice.get("ui"), dict) else None
        if isinstance(overrides, dict):
            base.update({k: str(v) for k, v in overrides.items() if k in UI_KEYS})
    # EU AI Act Art. 50: the first-contact AI disclosure is default-active and never silent. A
    # deployment may reword it (THINQEE_AI_NOTICE wins, then the persona's ``ui:`` map), but an empty
    # or missing value falls back to the engine default — in ``lang`` if built-in, else English.
    from_env = os.environ.get("THINQEE_AI_NOTICE")
    if from_env:
        base["ai_notice"] = from_env
    elif not base.get("ai_notice"):
        base["ai_notice"] = UI_STRINGS.get(lang, UI_STRINGS["en"]).get(
            "ai_notice") or UI_STRINGS["en"]["ai_notice"]
    # One deployment, one privacy line: the operator's goes to everybody, and an empty one hides it.
    if (note := os.environ.get("THINQEE_PRIVACY_NOTE")) is not None:
        base["privacy"] = note
    return base


def line(key: str, kb: "KnowledgeBase | None" = None, lang: str | None = None) -> str:
    """Resolve one user-facing line: env override → the persona's voice.yaml → neutral default (English,
    or German for ``de``).

    A ``voice.yaml`` value may be a plain string (the documented default — a fork needs no migration)
    or a per-language mapping ``{en: …, de: …}`` (Q9.1, opt-in). When it is a mapping, ``lang`` picks
    the language, falling back to ``en`` then to any provided entry."""
    return line_and_language(key, kb, lang)[0]


def line_and_language(key: str, kb: "KnowledgeBase | None", lang: str | None) -> tuple[str, str]:
    """:func:`line`, and the language it turned out to be in. Of a line without a language of its own only
    the owner knows, so that one counts as what was asked for."""
    if key not in NEUTRAL:
        raise KeyError(f"unknown voice key {key!r}; known: {KEYS}")
    asked_for = lang or "en"
    from_env = os.environ.get(_ENV_VAR[key])
    if from_env:
        return from_env, asked_for
    if kb is not None:
        from_kb = kb.voice.get(key)
        if isinstance(from_kb, dict):
            for code in (asked_for, "en", *from_kb):
                if from_kb.get(code):
                    return str(from_kb[code]), str(code)
        elif from_kb:
            return str(from_kb), asked_for
    return (NEUTRAL_DE[key], "de") if lang == "de" else (NEUTRAL[key], "en")
