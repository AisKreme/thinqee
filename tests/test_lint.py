"""Copyright-lint and ladder-watch tests (Slice 3.8)."""

from __future__ import annotations

from pathlib import Path

from thinqee.kb.lint import copyright_lint, ladder_watch
from thinqee.kb.loader import load_kb

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"

_LONG_QUOTE = " ".join(f"word{i}" for i in range(50))  # 50 words, well over the 20-word limit

_SOURCE_TEMPLATE = """\
---
topic: scrum-guide
type: source
updated: 2026-01-01
confidence: high
{provenance}signed: true
---

# scrum-guide

I take the timeboxing idea; I reject the open format.
{body}
"""

_PROVENANCE = "provenance:\n  title: Scrum Guide\n  url: https://scrumguides.org\n"


def _write_source_kb(tmp: Path, *, provenance: bool, body: str) -> Path:
    (tmp / "persona.md").write_text("# persona", encoding="utf-8")
    (tmp / "sources").mkdir()
    (tmp / "sources" / "s.md").write_text(
        _SOURCE_TEMPLATE.format(provenance=(_PROVENANCE if provenance else ""), body=body),
        encoding="utf-8",
    )
    return tmp


def test_clean_source_passes(tmp_path: Path) -> None:
    kb = load_kb(_write_source_kb(tmp_path, provenance=True, body="A short paraphrase."))
    assert copyright_lint(kb) == []


def test_long_verbatim_quote_fails(tmp_path: Path) -> None:
    kb = load_kb(_write_source_kb(tmp_path, provenance=True, body=f"> {_LONG_QUOTE}"))
    errors = copyright_lint(kb)
    assert any("50 words" in e or "exceeds" in e for e in errors)


def test_inline_long_quote_fails(tmp_path: Path) -> None:
    kb = load_kb(_write_source_kb(tmp_path, provenance=True, body=f'She wrote "{_LONG_QUOTE}" once.'))
    assert copyright_lint(kb) != []


def test_missing_provenance_fails(tmp_path: Path) -> None:
    kb = load_kb(_write_source_kb(tmp_path, provenance=False, body="A short paraphrase."))
    assert any("provenance" in e for e in copyright_lint(kb))


def test_fixture_source_note_passes_lint() -> None:
    # The fixture's distilled source note carries provenance and no long verbatim quotes.
    kb = load_kb(FIXTURE, persona_name="qee")
    assert copyright_lint(kb) == []


def test_ladder_watch_warns_past_trigger() -> None:
    kb = load_kb(FIXTURE, persona_name="qee")
    [warning] = ladder_watch(kb, note_trigger=2)        # 3 >= 0.8*2
    assert f"{kb.manifest.note_count} notes" in warning and "ADR" not in warning
    assert ladder_watch(kb, note_trigger=1000) == []    # well below trigger
