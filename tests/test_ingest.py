"""Librarian + fetcher tests — mocked model, no network (Slice 03)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic_ai.models.test import TestModel

from thinqee.agents.librarian import book_stub, distill, synthesize, to_source_note, to_template_note
from thinqee.ingest.fetchers import _strip_html, fetch_book, fetch_source
from thinqee.kb.loader import load_kb
from thinqee.kb.models import NoteType, Provenance

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "qee"

_SOURCE_ARGS = {
    "topic": "scrum-guide",
    "takeaways": "I already timebox retros; the guide's open format is what I deliberately reject.",
    "differ_questions": [
        "The guide leaves format open; your retros.md fixes 'change it every time' — nuance?",
        "Does the guide's sprint-review cadence match yours?",
        "Where does the guide over-formalise vs. your practice?",
    ],
    "practice_change_draft": "Maybe I codify 'format changes every time' as an explicit rule.",
    "concept": "continuous-improvement-ritual",
    "known_as": ["retrospective"],
    "provenance": {"title": "Scrum Guide 2020", "url": "https://scrumguides.org"},
}


def _kb():
    return load_kb(FIXTURE, persona_name="qee")


def test_distill_produces_delta_draft() -> None:
    model = TestModel(custom_output_args=_SOURCE_ARGS)
    prov = Provenance(title="Scrum Guide 2020", url="https://scrumguides.org")
    draft = distill("Some real source text about sprints.", prov, _kb(), model)
    assert draft.topic == "scrum-guide"
    assert len(draft.differ_questions) >= 3
    assert draft.provenance.title == "Scrum Guide 2020"  # preserved, not model-echoed


def test_book_with_no_text_yields_question_only_stub() -> None:
    # A model that would explode if called proves no fabrication happens for a text-less book.
    boom = TestModel(custom_output_args=_SOURCE_ARGS)
    draft = distill(None, Provenance(title="Shape Up"), _kb(), boom)
    assert draft.takeaways == ""
    assert len(draft.differ_questions) >= 3
    assert "Shape Up" in draft.differ_questions[0]


def test_book_stub_direct() -> None:
    draft = book_stub(Provenance(title="Accelerate"), _kb())
    assert draft.takeaways == ""
    assert draft.provenance.title == "Accelerate"


def test_synthesize_produces_template() -> None:
    model = TestModel(
        custom_output_args={
            "topic": "perspective-first",
            "concept": "perspective-taking-before-solutioning",
            "known_as": ["empathy map"],
            "template_markdown": "- Who is the user?\n- What do they actually need?\n- Only then: solutions.",
            "attribution": "based on the concept behind empathy maps, adapted because I prefer lists",
        }
    )
    draft = synthesize(["relative-estimation"], _kb(), model)
    assert draft.concept == "perspective-taking-before-solutioning"
    assert "canvas" not in draft.template_markdown.lower()


def test_to_source_note_roundtrips_through_loader(tmp_path: Path) -> None:
    model = TestModel(custom_output_args=_SOURCE_ARGS)
    prov = Provenance(title="Scrum Guide 2020", url="https://scrumguides.org")
    draft = distill("text", prov, _kb(), model)
    note = to_source_note(draft)

    (tmp_path / "persona.md").write_text("# persona", encoding="utf-8")
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "x.md").write_text(note, encoding="utf-8")
    kb = load_kb(tmp_path, strict=False)
    assert kb.notes[0].frontmatter.type is NoteType.SOURCE
    assert kb.notes[0].frontmatter.signed is False
    provenance = kb.notes[0].frontmatter.provenance
    assert provenance is not None and provenance.title == "Scrum Guide 2020"


def test_to_template_note_roundtrips(tmp_path: Path) -> None:
    model = TestModel(
        custom_output_args={
            "topic": "t", "concept": "c", "known_as": [],
            "template_markdown": "- one\n- two", "attribution": None,
        }
    )
    note = to_template_note(synthesize(["c"], _kb(), model))
    (tmp_path / "persona.md").write_text("# p", encoding="utf-8")
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "t.md").write_text(note, encoding="utf-8")
    kb = load_kb(tmp_path, strict=False)
    assert kb.notes[0].frontmatter.type is NoteType.TEMPLATE


# --- fetchers ---------------------------------------------------------------------------

def test_strip_html_extracts_title_and_text() -> None:
    html_doc = "<html><head><title>My Page</title></head><body><script>x=1</script><p>Hello world.</p></body></html>"
    text, title = _strip_html(html_doc)
    assert title == "My Page"
    assert "Hello world." in text
    assert "x=1" not in text  # script content dropped


@pytest.mark.parametrize("scheme", ["file", "FILE"])
def test_a_sitemap_cannot_name_a_file_of_the_owner(tmp_path, monkeypatch, scheme) -> None:
    """Its addresses are fetched and sent to the model. `.env` is only a `file://` away."""
    from thinqee.ingest import fetchers

    secret = tmp_path / "secret.txt"
    secret.write_text("the key")
    address = secret.as_uri().replace("file", scheme, 1)
    for fetch in (fetchers.fetch_url, fetchers.fetch_sitemap):
        with pytest.raises(ValueError, match="http"):
            fetch(address)


def test_fetch_book_without_notes_returns_none_text() -> None:
    text, prov = fetch_book("Thinking in Systems")
    assert text is None
    assert prov.title == "Thinking in Systems"


def test_fetch_source_dispatch_book() -> None:
    text, prov, kind = fetch_source("Some Book Title")
    assert kind == "book"
    assert prov.title == "Some Book Title"


def test_batch_sources_from_dir_and_list(tmp_path) -> None:
    from thinqee.cli.main import _batch_sources

    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.pdf").write_bytes(b"%PDF")
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")
    assert sorted(Path(p).name for p in _batch_sources(tmp_path)) == ["a.pdf", "b.pdf"]

    listing = tmp_path / "list.txt"
    listing.write_text("# comment\nhttps://a.example\n\n  https://b.example  \n", encoding="utf-8")
    assert _batch_sources(listing) == ["https://a.example", "https://b.example"]
