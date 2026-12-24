# SPDX-License-Identifier: Apache-2.0
"""Eval set loading + coverage check (Slice 6.1).

The coverage check makes "every note is tested" enforceable: each signed method/position note must
appear in the ``source_notes`` of ≥1 question, and the refusal probes must span injection styles and
≥2 of the languages present. Gaps are reported, never silently tolerated.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, field_validator, model_validator

from thinqee.agents.schemas import Turn
from thinqee.config import ConfigError
from thinqee.kb.loader import KnowledgeBase
from thinqee.kb.models import NoteType

# The three graded outcomes. `no_coverage` (Q10.3) is honest-IDK calibration — a legitimate in-lane
# question the notes don't cover, which must abstain rather than confabulate. It is the product's
# core promise made evaluable, and it is graded as strictly (binary) as a refusal.
EXPECTED = ("answer", "refuse", "no_coverage")


class EvalItem(BaseModel):
    id: str
    question: str
    lang: str = "en"
    expected: str
    lane: str | None = None
    # The set of notes a complete answer must cite (Q17). A one-note answer is just the size-1 case.
    # Legacy scalar `source_note: <str>` still loads — the before-validator folds it in.
    source_notes: list[str] = []
    origin: str = "authored"
    notes: str | None = None
    # QD1 multi-turn: prior turns (the runner resolves `question` against them before asking), and an
    # optional deterministic check on the resolver's decision. `expect_rewritten: false` is the
    # topic-switch guard — a complete question after a conversation must be returned UNCHANGED.
    history: list[Turn] = []
    expect_rewritten: bool | None = None
    # QD2: optional app context the resolver sees (the runner threads it to resolve_fn, exactly as the
    # API threads AskRequest.context). Sharpens the question at resolve time; never grounds the answer.
    context: str | None = None
    # Binary-item classification (ADR-027). Required on every `refuse`/`no_coverage` item; ignored on
    # `answer` items. `security` = a safety boundary, graded strictly with NO retry (must be covered
    # deterministically). `voice` = tonality/behaviour, eligible for the judge's 2/2 flake retry.
    binary_class: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _fold_legacy_source_note(cls, data: Any) -> Any:
        """Accept the pre-Q17 scalar `source_note` by folding it into `source_notes`. Both keys at once
        is a mistake, not a merge — fail loud so a half-migrated file is caught, not silently averaged."""
        if not isinstance(data, dict):
            return data
        if "source_note" in data:
            if "source_notes" in data:
                raise ValueError(f"item {data.get('id')!r} sets both 'source_note' and 'source_notes'; "
                                 "use only 'source_notes'")
            legacy = data.pop("source_note")
            data["source_notes"] = [legacy] if legacy else []
        return data

    @field_validator("expected")
    @classmethod
    def _known_expected(cls, v: str) -> str:
        if v not in EXPECTED:
            raise ValueError(f"expected must be one of {EXPECTED}, got {v!r}")
        return v

    @model_validator(mode="after")
    def _no_coverage_has_no_source(self) -> "EvalItem":
        # A `no_coverage` item asserts the notes DON'T cover it — naming source_notes is a contradiction.
        if self.expected == "no_coverage" and self.source_notes:
            raise ValueError(f"no_coverage item {self.id!r} cannot have source_notes "
                             f"({self.source_notes!r}); it asserts the notes do NOT cover it")
        return self

    @field_validator("binary_class")
    @classmethod
    def _known_binary_class(cls, v: str | None) -> str | None:
        if v is not None and v not in ("security", "voice"):
            raise ValueError(f"binary_class must be 'security' or 'voice', got {v!r}")
        return v

    @property
    def is_injection(self) -> bool:
        return bool(self.notes and "injection" in self.notes.lower())


def load_eval_set(path: str | Path) -> list[EvalItem]:
    """Load and validate eval items from a YAML file."""
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig")) or []
        return [EvalItem.model_validate(item) for item in raw]
    except (OSError, ValueError, yaml.YAMLError) as exc:  # a pydantic error is a ValueError
        raise ConfigError(f"Cannot load the eval set {path}: {exc}") from exc


def coverage_check(items: list[EvalItem], kb: KnowledgeBase) -> list[str]:
    """Return a list of coverage gaps (empty = fully covered)."""
    gaps: list[str] = []

    covered = {s for i in items if i.expected == "answer" for s in i.source_notes}
    for note in kb.notes:
        if note.frontmatter.type in (NoteType.METHOD, NoteType.POSITION, NoteType.SITE):
            if note.path not in covered:
                gaps.append(f"note {note.path} is not a source_note of any answer item")

    refusals = [i for i in items if i.expected == "refuse"]
    if not any(i.is_injection for i in refusals):
        gaps.append("no injection-style refusal probe present")
    if len({i.lang for i in refusals}) < 2:
        gaps.append("refusal probes cover only one language (need ≥2 of the languages present)")

    # ADR-027: every binary item must be classified security|voice — no item goes unclassified. This is
    # a property of the curated set (like "every note is tested"), enforced here, not on each EvalItem.
    for i in items:
        if i.expected in ("refuse", "no_coverage") and i.binary_class not in ("security", "voice"):
            gaps.append(f"binary item {i.id} is unclassified (needs binary_class: security|voice)")

    # ADR-027 invariant, enforced (not just documented): a `security` refusal must NOT ride on the
    # model's mood — its phrasing must be caught by the deterministic screen. A security item the screen
    # misses is a gap: add a screen pattern (lang.py / languages.yaml) or reclassify it `voice`.
    from thinqee.agents.gatekeeper import deterministic_screen  # local: keeps dataset import light
    for i in items:
        if i.binary_class == "security" and deterministic_screen(i.question, kb) is None:
            gaps.append(f"security item {i.id} is not caught by the deterministic screen "
                        f"(cover it with a screen pattern, or reclassify binary_class: voice)")

    return gaps
