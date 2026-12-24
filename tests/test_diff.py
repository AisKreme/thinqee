"""Q21 — `thinqee diff`: the diffable persona. All model-touching paths use stubbed ask functions;
the git paths use a real throwaway fixture repo. No network, no API key."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from thinqee.evals.diff import (
    DiffAnswer,
    DiffError,
    RunCounter,
    build_questions,
    cached_ask,
    classify_change,
    exit_code,
    render_json,
    resolve_workspace,
    run_diff,
    worktree,
)


# ── fixtures ────────────────────────────────────────────────────────────────────────────────────
def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A workspace with two commits: a note changes between HEAD~1 and HEAD."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t.t")
    _git(tmp_path, "config", "user.name", "t")
    note = tmp_path / "note.md"
    note.write_text("first version\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "one")
    note.write_text("second version\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "two")
    return tmp_path


class _KB:
    def __init__(self, chips: dict) -> None:
        self.chips = chips


class _Item:
    def __init__(self, question: str, _id: str) -> None:
        self.question = question
        self.id = _id


# ── question set ────────────────────────────────────────────────────────────────────────────────
def test_build_questions_merges_evals_and_chips_deduped() -> None:
    kb = _KB({"en": ["How do you work?", "how do you WORK?"], "de": ["Wie arbeitest du?"],
              "site": {"/p": {"chips": ["ignored site chip"]}}})
    items = [_Item("What is this?", "a"), _Item("How do you work?", "b")]
    qs = build_questions(kb, items)
    # eval questions first, then chips; the duplicate "how do you WORK?" and the site chip are dropped
    assert qs == ["What is this?", "How do you work?", "Wie arbeitest du?"]


# ── classification ladder ─────────────────────────────────────────────────────────────────────────
def test_classification_ladder_prefers_the_strongest_rung() -> None:
    base = DiffAnswer("answer", ("methods/x.md",), "hello")
    # verdict wins even when sources and text also differ
    assert classify_change(DiffAnswer("decline", ("methods/y.md",), "bye"), base) == "verdict_changed"
    # sources win over text
    assert classify_change(DiffAnswer("answer", ("methods/y.md",), "bye"), base) == "sources_changed"
    assert classify_change(DiffAnswer("answer", ("methods/x.md",), "bye"), base) == "text_changed"
    # trailing punctuation / case is noise, not a text change
    assert classify_change(DiffAnswer("answer", ("methods/x.md",), "Hello."), base) == "unchanged"


# ── run_diff over stubs ─────────────────────────────────────────────────────────────────────────
def test_diff_detects_changed_answer_via_stubbed_ask() -> None:
    cur = {"q1": DiffAnswer("answer", ("a.md",), "new"), "q2": DiffAnswer("answer", ("b.md",), "same")}
    old = {"q1": DiffAnswer("decline", (), ""), "q2": DiffAnswer("answer", ("b.md",), "same")}
    report = run_diff(["q1", "q2"], lambda q: cur[q], lambda q: old[q], ids={"q1": "id1"})
    changed = report.changed()
    assert [r.question for r in changed] == ["q1"]
    assert changed[0].change == "verdict_changed" and changed[0].id == "id1"
    assert report.counts() == {"unchanged": 1, "verdict_changed": 1, "sources_changed": 0, "text_changed": 0}


def test_source_delta_is_reported() -> None:
    cur = DiffAnswer("answer", ("a.md", "c.md"), "x")
    old = DiffAnswer("answer", ("a.md", "b.md"), "x")
    report = run_diff(["q"], lambda _q: cur, lambda _q: old)
    row = report.changed()[0]
    assert row.change == "sources_changed"
    assert row.sources_added == ("c.md",) and row.sources_removed == ("b.md",)


# ── exit codes / --fail-on ────────────────────────────────────────────────────────────────────────
def test_exit_codes_respect_fail_on_threshold() -> None:
    text_only = run_diff(["q"], lambda _q: DiffAnswer("answer", ("a.md",), "new"),
                         lambda _q: DiffAnswer("answer", ("a.md",), "old"))
    assert exit_code(text_only, "verdict") == 0   # a wording change does not trip the default
    assert exit_code(text_only, "sources") == 0
    assert exit_code(text_only, "text") == 2
    verdict = run_diff(["q"], lambda _q: DiffAnswer("decline", (), ""),
                       lambda _q: DiffAnswer("answer", ("a.md",), "x"))
    assert exit_code(verdict, "verdict") == 2
    none = run_diff(["q"], lambda _q: DiffAnswer("answer", ("a.md",), "x"),
                    lambda _q: DiffAnswer("answer", ("a.md",), "x"))
    assert exit_code(none, "text") == 0


# ── json byte-stability ───────────────────────────────────────────────────────────────────────────
def test_json_is_byte_stable() -> None:
    cur = {"b": DiffAnswer("answer", ("a.md",), "new-b"), "a": DiffAnswer("decline", (), "")}
    old = {"b": DiffAnswer("answer", ("a.md",), "old-b"), "a": DiffAnswer("answer", ("z.md",), "x")}
    kw = dict(ref_old="HEAD~1", ref_new="worktree", sha_old="s1", sha_new="s2", model_id="m")
    r1 = run_diff(["b", "a"], lambda q: cur[q], lambda q: old[q])
    r2 = run_diff(["b", "a"], lambda q: cur[q], lambda q: old[q])
    j1, j2 = render_json(r1, **kw), render_json(r2, **kw)
    assert j1 == j2
    # changes are sorted by normalized question (a before b), independent of iteration order
    assert j1.index('"question": "a"') < j1.index('"question": "b"')


# ── cache read vs compute ─────────────────────────────────────────────────────────────────────────
class _FakeCache:
    def __init__(self, store: dict) -> None:
        self._store = store

    def get(self, key: str):
        return self._store.get(key)


def test_cached_side_makes_no_compute_call() -> None:
    payload = {"verdict": "answer", "answer": "cached", "sources": [{"path": "a.md", "title": "A"}]}
    cache = _FakeCache({"q@this-kb": payload})
    counter = RunCounter()
    calls: list[str] = []

    def compute(q: str) -> DiffAnswer:
        calls.append(q)
        return DiffAnswer("answer", (), "computed")

    hit = cached_ask("q", cache=cache, key="{}@this-kb".format, compute=compute, counter=counter)
    assert hit == DiffAnswer("answer", ("a.md",), "cached")
    assert calls == [] and counter.misses == 0
    # another knowledge base misses → compute runs, counted
    miss = cached_ask("q", cache=cache, key="{}@other-kb".format, compute=compute, counter=counter)
    assert miss.text == "computed" and calls == ["q"] and counter.misses == 1


def test_two_sides_with_the_same_notes_ask_once() -> None:
    """A commit that touched no note was asked twice, and a model rewords: a change where there is none."""
    texts = iter(["Said once.", "Said differently."])
    counter = RunCounter()

    def ask(q: str) -> DiffAnswer:
        return cached_ask(q, cache=_FakeCache({}), key="{}@same-kb".format, counter=counter,
                          compute=lambda _: DiffAnswer("answer", (), next(texts)))

    assert run_diff(["q"], ask, ask).changed() == [] and counter.misses == 1


# ── git materialization ───────────────────────────────────────────────────────────────────────────
def test_resolve_workspace_outside_repo_raises_clear_error(tmp_path: Path) -> None:
    with pytest.raises(DiffError) as e:
        resolve_workspace(tmp_path)
    assert "not a git repository" in str(e.value)


def test_worktree_materializes_and_cleans_up(repo: Path) -> None:
    seen_content = None
    with worktree(repo, "HEAD~1") as tree:
        seen_content = (tree / "note.md").read_text(encoding="utf-8")
        assert tree.exists()
        parent = tree.parent
    assert seen_content == "first version\n"      # the OLD state was checked out
    assert not parent.exists()                     # worktree + temp dir cleaned up
    # no worktree left registered
    out = subprocess.run(["git", "-C", str(repo), "worktree", "list"],
                         capture_output=True, text=True).stdout
    assert "thinqee-diff-" not in out


def test_worktree_unknown_ref_fails_fast_and_cleans_up(repo: Path) -> None:
    with pytest.raises(DiffError) as e:
        with worktree(repo, "no-such-ref"):
            pass
    assert "no-such-ref" in str(e.value)
    out = subprocess.run(["git", "-C", str(repo), "worktree", "list"],
                         capture_output=True, text=True).stdout
    assert "thinqee-diff-" not in out


def test_resolve_workspace_returns_relative_kb_path(repo: Path) -> None:
    sub = repo / "persona"
    sub.mkdir()
    top, rel = resolve_workspace(sub)
    assert top == repo.resolve() and rel == Path("persona")
