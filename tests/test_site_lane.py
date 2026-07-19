"""Q4.1/Q4.3 — the fourth `site` lane: it loads, routes generically, and page-context orders it."""

from __future__ import annotations

from thinqee.agents.answerer import assemble_context
from thinqee.evals.dataset import coverage_check, load_eval_set
from thinqee.kb.loader import load_kb
from thinqee.kb.models import Lane, NoteType, _TYPE_TO_LANE

FIXTURE = "examples/qee"


def test_site_lane_and_type_wired() -> None:
    assert Lane.SITE.value == "site" and NoteType.SITE.value == "site"
    assert _TYPE_TO_LANE[NoteType.SITE] is Lane.SITE


def test_site_notes_load_with_page_path_and_title() -> None:
    kb = load_kb(FIXTURE, persona_name="qee")
    site = kb.by_lane(Lane.SITE)
    # One note per page the deployment actually serves (Q12 folded the old /demo page into the studio).
    assert {n.frontmatter.page_path for n in site} == {"/", "/studio"}
    assert all(n.frontmatter.title for n in site)  # every site note carries a human title


def test_page_hint_orders_the_matching_note_first() -> None:
    kb = load_kb(FIXTURE, persona_name="qee")
    ctx = assemble_context(kb, Lane.SITE, page="/")
    # The home note's block precedes the studio one when the visitor is on /.
    assert ctx.index("site/home.md") < ctx.index("site/studio.md")
    other = assemble_context(kb, Lane.SITE, page="/studio")
    assert other.index("site/studio.md") < other.index("site/home.md")


def test_coverage_check_counts_site_notes() -> None:
    kb = load_kb(FIXTURE, persona_name="qee")
    items = load_eval_set(f"{FIXTURE}/evals/questions.md")
    assert coverage_check(items, kb) == []  # each site note is a source_note of an answer item
