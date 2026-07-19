"""Deterministic lane-routing prior (Slice QR) — no model, no network."""

from __future__ import annotations

from pathlib import Path

import pytest

from thinqee.agents.routing import lane_hint
from thinqee.kb.loader import load_kb
from thinqee.kb.models import Lane

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"


@pytest.fixture(scope="module")
def kb():
    return load_kb(FIXTURE, persona_name="qee")


# The model-backend misroute (model had sent it to `logistics`) is lexically unambiguous — the prior
# must fix it deterministically.
def test_unambiguous_misroute_gets_a_craft_prior(kb) -> None:
    q = "Which model does it use, and can I run it locally without an API key?"
    assert lane_hint(q, kb) is Lane.CRAFT


# The prior must never *override to a wrong lane*: it returns the right lane or `None` (defer to the
# model), never a confidently-wrong one. `None` is a valid, safe outcome — the prior is deliberately
# conservative and stays out of genuinely two-lane questions (e.g. "studio" = site page + craft feature).
@pytest.mark.parametrize("question,allowed", [
    ("How do I set this up?", {Lane.CRAFT, None}),
    ("Why is there no vector database?", {Lane.VALUES, None}),
    ("What do you actually stand for?", {Lane.VALUES, None}),
    # "studio" is both a site page and a craft feature → the prior defers (never a confident override).
    ("What can I do in the studio?", {Lane.CRAFT, Lane.SITE, None}),
    ("What is the studio page for?", {Lane.SITE, None}),
    # "…can't answer" is genuinely ambiguous (a refusal *is* what happens) → craft or defer, not a fact.
    ("What happens to a question your notes can't answer?", {Lane.CRAFT, Lane.VALUES, None}),
    # A pure stored fact matches no note → defer to the model, which routes logistics correctly today.
    ("What license is this under, and what does it cost?", {None}),
])
def test_prior_never_overrides_to_a_wrong_lane(kb, question: str, allowed: set) -> None:
    assert lane_hint(question, kb) in allowed


def test_blank_and_unknown_return_none(kb) -> None:
    assert lane_hint("", kb) is None
    assert lane_hint("asdf qwerty zzz", kb) is None  # no routing signal → defer


def test_known_as_phrase_is_a_strong_signal(kb) -> None:
    """A verbatim multi-word `known_as` synonym is enough on its own to name the lane (mechanism pin:
    model-backend.md carries `API key`, so an otherwise sparse question still lands in craft)."""
    assert lane_hint("do I need an API key?", kb) is Lane.CRAFT
