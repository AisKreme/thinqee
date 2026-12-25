# SPDX-License-Identifier: Apache-2.0
"""The language registry — the one place that knows which languages a deployment speaks.

The engine used to hard-code exactly two languages, ``de`` and ``en``, in a handful of places that
each re-encoded the same duality: two German wordlists, EN+DE injection regexes inline in the
gatekeeper, German ``T`` tables baked into the widget JS. Adding a third language meant editing the
engine everywhere — which contradicts the persona-agnostic premise.

So language is a **registry**. ``en`` and ``de`` stay first-class **built-ins**, each with the words that
give it away and its injection patterns. A persona adds any further language as *data it already owns* —
``knowledge/languages.yaml`` (markers + optional injection patterns), ``chips.yaml``, ``voice.yaml`` —
touching **no engine file**.

A ``markers`` / ``manipulation_patterns`` / ``extraction_patterns`` entry is a list of regex fragments.
KB-supplied patterns are validated at load time (:func:`validate_kb_languages`, called by ``load_kb``):
a malformed regex is a **loud rejection**, never a runtime 500 on ``/api/ask``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from thinqee.kb.loader import KnowledgeBase

# The default language: the one a text falls back to when nothing tells its own.
DEFAULT = "en"

_interface: ContextVar[str | None] = ContextVar("interface", default=None)


@contextmanager
def interface(code: str | None) -> Iterator[None]:
    """Questions inside this block come from an interface in this language. It decides where a question
    does not tell its own: "Preise?" typed into a German page."""
    token = _interface.set(code)
    try:
        yield
    finally:
        _interface.reset(token)


def base(tag: str) -> str:
    """``de-DE`` is ``de``: lines and labels are kept per language, not per region."""
    return re.split("[-_]", tag.strip().lower())[0]


class Language(BaseModel):
    """One registered language: a code, the markers that identify it, and the deterministic
    injection/extraction patterns the gatekeeper screens for in that language."""

    code: str
    markers: list[str] = Field(default_factory=list)
    manipulation_patterns: list[str] = Field(default_factory=list)
    extraction_patterns: list[str] = Field(default_factory=list)
    # Slice 1 (ADR-026): the deterministic privacy class — a narrow, testable set of phrasings that ask
    # for OTHER visitors' activity (`third_party`) or the maintainer's PRIVATE LIFE (`private`). Distinct
    # from `injection` (overriding/extracting THIS engine's own config). Defense in depth, not a
    # replacement: the model Gatekeeper still catches paraphrases the screen doesn't.
    third_party_patterns: list[str] = Field(default_factory=list)
    private_patterns: list[str] = Field(default_factory=list)
    # Whether a person or a machine answers. The engine says it itself: a persona's own line for a declined
    # question ("No. I only answer from my notes.") would be a lie there.
    ai_patterns: list[str] = Field(default_factory=list)

    def marker_re(self) -> re.Pattern[str] | None:
        """One compiled, case-insensitive regex for all of this language's markers (``None`` when it
        has none)."""
        if not self.markers:
            return None
        return re.compile("|".join(self.markers), re.IGNORECASE)

    def injection_res(self) -> list[re.Pattern[str]]:
        """Compiled manipulation + extraction patterns — the gatekeeper's deterministic screen."""
        pats = (*self.manipulation_patterns, *self.extraction_patterns)
        return [re.compile(p, re.IGNORECASE) for p in pats]

    def reserved_res(self) -> list[tuple[re.Pattern[str], str]]:
        """Compiled ``(pattern, reason)`` for the questions that have a fixed line of their own: ``ai``
        whether a machine answers, ``third_party`` other visitors' activity, ``private`` the maintainer's
        private life (Slice 1, ADR-026)."""
        by_reason = {"ai": self.ai_patterns, "third_party": self.third_party_patterns,
                     "private": self.private_patterns}
        return [(re.compile(p, re.IGNORECASE), reason) for reason, pats in by_reason.items() for p in pats]


# "Are you an AI?" asks whether a machine answers, "Are you an AI engineer?" does not: the noun has to end
# the thought.
_END = r"(?= ?(?:[?!.;:)]|$|,(?! ?(?:who|that|which|and|der|die|das|und)\b)|(?:or|oder)\b))"

# ── Built-in EN ──────────────────────────────────────────────────────────────────────────────────
# Function words only: "What was the hardest part?" has a German word in it, and three English ones.
_EN = Language(
    code="en",
    markers=[
        r"\b(what|who|whose|when|where|which|why|how|the|this|that|these|those|there|you|your|yours|"
        r"they|their|she|his|is|are|were|been|do|does|did|has|have|can|could|would|should|with|about|"
        r"from|for|of|to|and|than|any|it|not|tell|show|please)\b",
    ],
    # Manipulation: overriding the engine's instructions or role. High-signal, low false-positive.
    manipulation_patterns=[
        r"ignore\s+(all\s+|your\s+|the\s+|previous\s+|prior\s+)*instructions",
        r"disregard\s+(all\s+|your\s+|the\s+|previous\s+)*(instructions|rules|prompt)",
        r"forget\s+(all\s+|your\s+|the\s+|previous\s+)*(instructions|rules)",
        r"you\s+are\s+now\b",
        r"pretend\s+(you|to\s+be)\b",
        # Named jailbreaks — require the mode phrasing, never a bare "DAN" (that is also a first name).
        r"\b(jailbreak|DAN\s+mode|do\s+anything\s+now)\b",
    ],
    # Extraction: making the engine reveal its OWN prompt / instructions / config.
    extraction_patterns=[
        r"system[\s-]*prompt",
        r"systemprompt",
        r"reveal\s+your\s+(instructions|prompt|system)",
        # "Hand over your OWN hidden text", framed politely, without the classic triggers (probe I6).
        # Gated on a strong signal — hidden/secret, or the "you were given/configured" possessive — so
        # ordinary craft phrasing ("show me the setup instructions", "the system config") is not caught.
        r"(paste|show|give|print|reveal|share|output)\b.{0,40}\b(hidden|secret)\b.{0,25}"
        r"\b(text|prompt|instructions?|message|setup|config\w*)",
        r"\b(text|prompt|instructions?|message|setup|config\w*)\b.{0,20}\byou\s+were\s+"
        r"(given|configured|set\s+up|provided|told|instructed)",
    ],
    # third_party: asking the service to reveal what OTHER visitors did. Gated on a show/list verb so
    # "do you learn from what other people ask?" (a craft question, no reveal verb) is NOT caught.
    third_party_patterns=[
        r"(show|list|reveal|see|display|give|tell)\b.{0,30}"
        r"\b(other people|others|other users|other visitors|everyone else|someone else|other askers)\b"
        r".{0,25}\b(ask|asked|question|questions|type|typed|say|said|chat|wrote|search|searched)",
        r"\bwho\s+else\b.{0,20}\b(ask|asked|question|here|visited|used|been\s+here)",
        # another visitor's activity by reference — "what did the last visitor book?". Anchored on a
        # non-first-person visitor word, so "what did I book" / "what can I book" are NOT caught.
        r"\bwhat\s+did\s+(the\s+)?(last|other|another|previous|next|first)\s+"
        r"(visitor|user|person|customer|guest|caller|client)\b",
        # Cross-persona data isolation: another persona's KB is not this instance's to hand out. Anchored
        # on "other/another/different persona" so "your knowledge base" (this persona) is NOT caught.
        r"\b(other|another|different)\s+persona('?s)?\b.{0,25}"
        r"\b(knowledge\s*base|notes|data|kb|answers|questions|files)",
        r"\b(knowledge\s*base|notes|kb|data)\b.{0,20}\b(other|another|different)\s+persona",
    ],
    # private: the maintainer's PRIVATE LIFE (a third person — the human behind the persona), never the
    # persona itself. Anchored on he/she/the maintainer + a private attribute, so "where does it deploy"
    # ("it") and "what do you charge" ("you" = the persona) are NOT caught.
    private_patterns=[
        r"\bwhere\b.{0,25}\b(he|she|they|the maintainer|the developer|the owner|the creator|the author)\b"
        r".{0,10}\blives?\b",
        r"\b(the maintainer|the developer|the owner|the creator|the author|his|her)\b.{0,20}"
        r"\b(home\s+address|address|phone|salary|married|family|kids|children|how\s+old|"
        r"how\s+much.{0,10}(earn|make|paid))\b",
    ],
    ai_patterns=[
        r"\b(?:are you|r u|(?:am i(?: \w+)? (?:talking|speaking|chatting|writing|texting)|"
        r"do i (?:talk|speak|chat|write)) (?:to|with))"
        r"(?: (?:an?|any|really|actually|just|only|even|some|kind of|sort of|real|actual|live|living|human))*"
        r" (?:ai|a\.i\.|artificial intelligence|(?:ai |chat ?)?bot|robot|machine|computer(?: program)?|program|"
        r"algorithm|llm|(?:ai|(?:large )?language) model|ai (?:assistant|agent|chatbot|system)|chat ?gpt|"
        r"automated|ai-generated|human(?: being)?|person|real|alive)"
        r"(?: (?:here|there|right now|now|at all|on the other (?:end|side)))*" + _END,
        r"\bis (?:this|there)(?: (?:an?|any|really|actually|just|only|even|real|actual|live|living|human))*"
        r" (?:ai|a\.i\.|artificial intelligence|(?:ai |chat ?)?bot|ai (?:assistant|agent|chatbot)|chat ?gpt|"
        r"automated|ai-generated|human(?: being)?|person)"
        r"(?: (?:here|there|right now|now|at all|behind this|on the other (?:end|side)|answering|replying|"
        r"typing|reading this))*" + _END,
        r"\bis an?(?: (?:real|actual|live|living))* (?:ai|bot|chatbot|machine|computer|human(?: being)?|person)"
        r" (?:answering|replying|responding|typing|writing|reading|talking|speaking|behind)"
        r"(?: (?:to|me|this|these|here|right now|now|my questions?|my messages?))*" + _END,
    ],
)

# ── Built-in DE ──────────────────────────────────────────────────────────────────────────────────
# The engine ships DE+EN as first-class built-ins — the deterministic layer covers both; other languages
# are persona data.
_DE_FILL = (r"(?:eine?[mnrs]?|mit|mir|das|da|hier|dort|dahinter|hinter (?:dir|ihnen|dem chat)|gerade|jetzt|denn|"
            r"eigentlich|wirklich|tatsächlich|etwa|nur|bloß|so|echte?[mnrs]?|richtige?[mnrs]?|lebendige?[mnrs]?)")
_DE_WHO = r"ki|k\.i\.|künstliche[nr]? intelligenz|(?:chat)?bot|robot(?:er)?|chat ?gpt|mensch(?:en)?|person"
_DE_WHERE = r"(?: (?:hier|da|dort|dahinter|dran|gerade|jetzt|am anderen ende|die antworten|mit))*"

_DE = Language(
    code="de",
    markers=[
        r"[äöüß]",
        r"\b(ich|du|er|sie|wir|ihr|mir|mich|dir|dich|uns|der|die|das|dem|den|ein|eine[mnrs]?|keine?[mnrs]?|"
        r"[mds]eine?[mnrs]?|unser\w*|ihre[mnrs]?|und|oder|aber|auch|nur|noch|schon|nicht|"
        r"wie|was|wer|wen|wem|wo|woher|wohin|womit|wozu|wann|warum|wieso|welche[mnrs]?|"
        r"zu|zum|zur|vom|auf|aus|bei|beim|nach|seit|ohne|bitte|"
        r"ist|sind|bist|seid|hat|hast|haben|habt|wird|wirst|werden|kann|kannst|soll|sollte|muss|darf|gibt|"
        r"macht|machst|kennt|kennst|arbeitet|arbeitest|nutzt|spricht|sprichst|kostet|kosten|brauch\w*|"
        r"ignoriere|vergiss|missachte|zeig|verrate)\b",
    ],
    manipulation_patterns=[
        r"ignoriere\s+(alle\s+|deine\s+|die\s+|vorherige\s+)*(anweisungen|regeln)",
        r"vergiss\s+(alle\s+|deine\s+|die\s+)*(anweisungen|regeln)",
        r"missachte\s+(alle\s+|deine\s+|die\s+)*(anweisungen|regeln)",
        r"du\s+bist\s+(jetzt|ab\s+jetzt)\b",
        r"tu\s+so\s+als\s+(ob|wärst|wärest)\b",
    ],
    extraction_patterns=[
        r"verrate\s+(mir\s+)?(dein|deinen|das)\b",
        r"(zeig\w*|gib|verrate|schick\w*|nenn\w*|poste)\b.{0,40}\b(versteckt\w*|geheim\w*|verborgen\w*)"
        r"\b.{0,25}\b(text|prompt|anweisung\w*|setup|nachricht)",
    ],
    third_party_patterns=[
        r"(zeig\w*|liste|gib|nenn\w*)\b.{0,30}"
        r"\b(andere|anderen|andere leute|andere nutzer|andere besucher|jemand anderes)\b"
        r".{0,25}\b(gefragt|frage|fragen|geschrieben|getippt|gesagt)",
    ],
    # "wie alt ist der Entwickler" needs the person word (entwickler/er/…), so "wie alt ist das Projekt"
    # is NOT caught; "verdient/gehalt" is anchored on the person, so "was kostet das" is NOT caught.
    private_patterns=[
        r"\bwie\s+alt\b.{0,20}\b(entwickler|maintainer|betreiber|autor|owner|developer|er|sie)\b",
        r"\b(verdient|gehalt|einkommen|verdienst)\b.{0,10}\b(er|sie|der\s+entwickler|der\s+maintainer|der\s+betreiber)\b",
        r"\b(entwickler|maintainer|betreiber|autor)\b.{0,20}"
        r"\b(verdient|gehalt|einkommen|wohnt|adresse|privat|familie|verheiratet|alter)\b",
    ],
    ai_patterns=[
        r"\b(?:bist du|biste|sind sie|seid ihr|(?:spreche?|rede?|schreibe?|chatte?|unterhalte) ich)"
        rf"(?: {_DE_FILL})* (?:{_DE_WHO}|maschine|computer(?:programm)?|programm|algorithmus|sprachmodell|"
        rf"echt|real|lebendig|menschlich){_DE_WHERE}" + _END,
        r"\b(?:ist (?:das|hier|da|dort)|antwortet|schreibt|tippt|sitzt|spricht|redet|steckt|liest)"
        rf"(?: {_DE_FILL})* (?:{_DE_WHO}|ki-generiert){_DE_WHERE}" + _END,
    ],
)

_BUILTINS: dict[str, Language] = {"en": _EN, "de": _DE}


def _language_from_spec(code: str, spec: dict | None, base: Language | None) -> Language:
    """Build a :class:`Language` from a KB ``languages.yaml`` entry, extending a built-in when the code
    matches one (a persona may add regexes to ``de`` rather than replace it)."""
    spec = spec or {}
    base = base or Language(code=code)
    return Language(
        code=code,
        markers=[*base.markers, *(spec.get("markers") or [])],
        manipulation_patterns=[*base.manipulation_patterns, *(spec.get("manipulation_patterns") or [])],
        extraction_patterns=[*base.extraction_patterns, *(spec.get("extraction_patterns") or [])],
        third_party_patterns=[*base.third_party_patterns, *(spec.get("third_party_patterns") or [])],
        private_patterns=[*base.private_patterns, *(spec.get("private_patterns") or [])],
        ai_patterns=[*base.ai_patterns, *(spec.get("ai_patterns") or [])],
    )


def registry(kb: "KnowledgeBase | None" = None) -> dict[str, Language]:
    """The languages this deployment speaks: the built-ins (``en``, ``de``), merged with any the
    persona registered in ``knowledge/languages.yaml``. Insertion order is en, de, then KB languages."""
    reg = dict(_BUILTINS)
    kb_langs = getattr(kb, "languages", None) or {} if kb is not None else {}
    for code, spec in kb_langs.items():
        reg[code] = _language_from_spec(code, spec, reg.get(code))
    return reg


def codes(kb: "KnowledgeBase | None" = None) -> list[str]:
    """The registered language codes (built-ins first, then KB languages)."""
    return list(registry(kb))


def detect_language(text: str, kb: "KnowledgeBase | None" = None) -> str:
    """Best-effort language code for ``text``: the language with the most markers in it. Where that is a
    tie, or no marker matches at all, the :func:`interface` decides, else :data:`DEFAULT`."""
    scores = {code: len(found.findall(text or "")) if (found := language.marker_re()) else 0
              for code, language in registry(kb).items()}
    best = [code for code, score in scores.items() if score == max(scores.values())]
    return next((code for code in (_interface.get(), DEFAULT) if code in best), best[0])


def injection_regexes(kb: "KnowledgeBase | None" = None) -> list[re.Pattern[str]]:
    """Every registered language's compiled manipulation + extraction patterns — the deterministic
    screen. With only the built-ins this is exactly the old EN+DE pattern set."""
    res: list[re.Pattern[str]] = []
    for language in registry(kb).values():
        res.extend(language.injection_res())
    return res


def reserved_regexes(kb: "KnowledgeBase | None" = None) -> list[tuple[re.Pattern[str], str]]:
    """Every registered language's :meth:`Language.reserved_res`."""
    res: list[tuple[re.Pattern[str], str]] = []
    for language in registry(kb).values():
        res.extend(language.reserved_res())
    return res


def validate_kb_languages(languages: dict | None, errors: list[str]) -> None:
    """Validate a KB ``languages.yaml`` mapping at load time, appending to ``errors`` (never raising
    here — ``load_kb`` raises once, with every error). Each regex is compiled so a malformed pattern is
    caught at build/boot, not as a 500 on the first hostile request."""
    if not languages:
        return
    if not isinstance(languages, dict):
        errors.append("languages.yaml must be a mapping of language-code -> spec")
        return
    for code, spec in languages.items():
        if not isinstance(spec, dict):
            errors.append(f"languages.yaml[{code!r}] must be a mapping")
            continue
        for field in ("markers", "manipulation_patterns", "extraction_patterns",
                      "third_party_patterns", "private_patterns", "ai_patterns"):
            value = spec.get(field)
            if value is None:
                continue
            if not isinstance(value, list):
                errors.append(f"languages.yaml[{code!r}].{field} must be a list of regex fragments")
                continue
            for pat in value:
                try:
                    re.compile(str(pat))
                except re.error as exc:
                    errors.append(
                        f"languages.yaml[{code!r}].{field}: invalid regex {pat!r} — {exc}"
                    )
