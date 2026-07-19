"""Q22 — the consent-free state, frozen.

Two kinds of test live here: the privacy annex stays in sync with the code (Q22.2), and guard tests
that turn **red** the moment a future feature adds device storage or an identity column (Q22.4). The
red guard is the point — it forces the § 25 TDDDG weighing and an annex update, so doc and code can't
drift apart.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANNEX = ROOT / "docs" / "privacy-annex.md"
STATIC = ROOT / "src" / "thinqee" / "api" / "static"
WIDGET_JS = sorted(STATIC.glob("*.js")) + [ROOT / "src" / "thinqee" / "face" / "widget.js"]

# The complete allowlist of browser storage the widget is permitted to touch. All are strictly
# functional and carry no identifier, so they need no consent (§ 25 TDDDG). Adding an entry is a
# deliberate decision that must update docs/privacy-annex.md — this list is what makes that a red test.
# `qee-ai-noticed` is the once-per-session flag for the EU AI Act Art. 50 first-contact disclosure —
# strictly functional (it exists so the legally required notice is shown, without repeating forever).
ALLOWED_STORAGE_KEYS = {"qee-announced:", "qee-launcher-pos", "qee-ai-noticed"}


# ── Q22.2: the annex stays in sync with the code ──────────────────────────────────────────────────
def test_privacy_annex_names_both_storage_keys() -> None:
    text = ANNEX.read_text(encoding="utf-8")
    for key in ALLOWED_STORAGE_KEYS:
        assert key in text, f"privacy-annex.md must name the storage key {key!r}"
    assert "TDDDG" in text and ("DPA" in text or "AVV" in text)  # device-storage + processor sections


def test_privacy_annex_has_de_and_en_sections() -> None:
    text = ANNEX.read_text(encoding="utf-8")
    assert "## English" in text and "## Deutsch" in text
    assert "not legal advice" in text and "keine Rechtsberatung" in text


# ── Q22.4: freeze the consent-free state ──────────────────────────────────────────────────────────
def test_widget_browser_storage_inventory() -> None:
    """Every localStorage/sessionStorage access in the widget references one of the two allowlisted
    keys, and no other client storage API is used at all. A new device-storage feature goes red here."""
    key_call = re.compile(r"(?:local|session)Storage\.(?:get|set|remove)Item\(\s*\"([^\"]+)\"")
    forbidden = ("document.cookie", "indexedDB", "window.name", "openDatabase")
    for js in WIDGET_JS:
        src = js.read_text(encoding="utf-8")
        for banned in forbidden:
            assert banned not in src, f"{js.name} uses forbidden client storage {banned!r}"
        for literal in key_call.findall(src):
            # `qee-announced:` is used as a prefix ("qee-announced:" + page); match on the prefix.
            assert any(literal.startswith(k) for k in ALLOWED_STORAGE_KEYS), \
                f"{js.name} touches an un-allowlisted storage key {literal!r}"


def test_no_identifiers_in_storage_values() -> None:
    """The written values are the constants `\"1\"` and `{side, top}` — no random token or id. Pins
    'identifier-free' so a future value carrying a session id turns this red."""
    chat = (STATIC / "qee-chat.js").read_text(encoding="utf-8")
    assert 'setItem("qee-announced:" + this._page, "1")' in chat
    assert 'setItem("qee-launcher-pos", JSON.stringify({ side, top }))' in chat
    assert 'setItem("qee-ai-noticed", "1")' in chat


def test_feedback_vote_state_not_persisted() -> None:
    """The one-vote lock lives in the DOM, never in browser storage (Q16). The feedback code path
    only fetches — it must not read or write localStorage/sessionStorage/cookies."""
    core = (STATIC / "qee-core.js").read_text(encoding="utf-8")
    # isolate the feedback() method body and assert it stores nothing client-side
    start = core.index("feedback(")
    body = core[start:start + 600]
    assert "fetch(" in body
    for storage in ("localStorage", "sessionStorage", "document.cookie"):
        assert storage not in body, f"feedback() must not touch {storage}"


def test_queue_schema_stays_identity_free() -> None:
    """The queue's columns are a fixed allowlist — none is an IP / user-agent / fingerprint. A new
    identity column turns this red and forces the annex + a legal-basis rethink."""
    from thinqee.api.queue import _COLS

    allowed = {
        "id", "question_text", "verdict", "lane", "contact_email", "created_at", "resolved_at",
        "note_path", "email_sent_at", "promoted", "answer_key", "hits",
        # QD1: whether the logged question was the resolved form of a rewritten follow-up. A single
        # boolean review-diagnostic — not an identity, not a fingerprint. Still on the allowlist so a
        # future identity column trips the guard.
        "rewritten",
    }
    assert set(_COLS) == allowed, f"queue schema changed: {set(_COLS) ^ allowed}"
    banned = re.compile(r"ip|addr|user.?agent|\bua\b|fingerprint|device", re.IGNORECASE)
    assert not [c for c in _COLS if banned.search(c)]
