# SPDX-License-Identifier: Apache-2.0
"""``thinqee diff`` — which of a persona's bound answers a commit changes.

An answer is cached under everything it depends on: the question, the content of the notes and prompts,
and how the model is asked (``api/cache.py``). So given two KB commits we can render precisely which of the
*bound* questions (the eval set + the widget chips) now answer differently — verdict, sources, or
text. No other docs/persona tool can do that, and it is the governance payoff of the git-host team
layer (Q19): review what a knowledge PR *does* to answers before merging.

The engine core stays git-free: ``git`` is a subprocess used **only** here (to materialize an old
commit into a throwaway worktree). No ``gitpython``, no new dependency — ``difflib`` + ``git`` only.
"""

from __future__ import annotations

import difflib
import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from thinqee.api.cache import normalize_question


class DiffError(Exception):
    """A clean, actionable failure (not a git repo / unknown ref) — shown as an exit-1 message, never
    a traceback."""


# ── The bound question set ────────────────────────────────────────────────────────────────────────
def build_questions(kb, eval_items) -> list[str]:
    """The bound question set: the eval questions + the chips of every declared language (Q20),
    deduplicated by the cache's own normalization so the same thing is never asked twice."""
    seen: set[str] = set()
    out: list[str] = []

    def add(q: str) -> None:
        q = (q or "").strip()
        if not q:
            return
        norm = normalize_question(q)
        if norm not in seen:
            seen.add(norm)
            out.append(q)

    for item in eval_items:
        add(item.question)
    for code, chips in (kb.chips or {}).items():
        if code == "site":
            continue
        for chip in chips or []:
            add(str(chip))
    return out


# ── Answers + change classification ───────────────────────────────────────────────────────────────
# Severity ladder: a verdict flip is the strongest signal, a wording change the weakest.
_CHANGE_SEVERITY = {"unchanged": 0, "text_changed": 1, "sources_changed": 2, "verdict_changed": 3}
_FAIL_SEVERITY = {"text": 1, "sources": 2, "verdict": 3}


@dataclass(frozen=True)
class DiffAnswer:
    """The three things a diff compares, normalized away from the two source shapes (a pipeline
    ``AskResult`` whose ``sources`` are note paths, and a cached payload whose ``sources`` are
    ``{path,title,href}`` objects)."""

    verdict: str
    sources: tuple[str, ...]
    text: str

    @classmethod
    def from_result(cls, r) -> "DiffAnswer":
        return cls(verdict=str(r.verdict), sources=tuple(r.sources or []), text=r.answer or "")

    @classmethod
    def from_payload(cls, p: dict) -> "DiffAnswer":
        return cls(
            verdict=str(p.get("verdict", "")),
            sources=tuple(s["path"] for s in (p.get("sources") or [])),
            text=p.get("answer", "") or "",
        )


def classify_change(cur: DiffAnswer, old: DiffAnswer) -> str:
    """First matching rung: verdict > sources > text > unchanged."""
    if cur.verdict != old.verdict:
        return "verdict_changed"
    if sorted(cur.sources) != sorted(old.sources):
        return "sources_changed"
    if normalize_question(cur.text) != normalize_question(old.text):
        return "text_changed"
    return "unchanged"


@dataclass
class DiffRow:
    question: str
    change: str
    verdict_old: str
    verdict_new: str
    sources_added: tuple[str, ...]
    sources_removed: tuple[str, ...]
    text_old: str
    text_new: str
    id: str | None = None


@dataclass
class DiffReport:
    rows: list[DiffRow] = field(default_factory=list)
    uncached_runs: int = 0

    def changed(self) -> list[DiffRow]:
        return [r for r in self.rows if r.change != "unchanged"]

    def counts(self) -> dict[str, int]:
        c = {"unchanged": 0, "verdict_changed": 0, "sources_changed": 0, "text_changed": 0}
        for r in self.rows:
            c[r.change] += 1
        return c

    def max_severity(self) -> int:
        return max((_CHANGE_SEVERITY[r.change] for r in self.rows), default=0)


def run_diff(
    questions: list[str],
    ask_cur: Callable[[str], DiffAnswer],
    ask_old: Callable[[str], DiffAnswer],
    *,
    ids: dict[str, str] | None = None,
) -> DiffReport:
    """Ask both sides for every question and classify the change. ``ask_cur``/``ask_old`` are injected
    (``q -> DiffAnswer``), so the whole engine is testable with no network."""
    ids = ids or {}
    rows: list[DiffRow] = []
    for q in questions:
        cur, old = ask_cur(q), ask_old(q)
        cur_s, old_s = set(cur.sources), set(old.sources)
        rows.append(DiffRow(
            question=q,
            change=classify_change(cur, old),
            verdict_old=old.verdict,
            verdict_new=cur.verdict,
            sources_added=tuple(sorted(cur_s - old_s)),
            sources_removed=tuple(sorted(old_s - cur_s)),
            text_old=old.text,
            text_new=cur.text,
            id=ids.get(normalize_question(q)),
        ))
    return DiffReport(rows=rows)


def exit_code(report: DiffReport, fail_on: str) -> int:
    """0 = no change at/above the ``--fail-on`` threshold, 2 = change found. (1 is reserved for real
    errors, raised by the caller.)"""
    return 2 if report.max_severity() >= _FAIL_SEVERITY[fail_on] else 0


# ── Cache-read-or-compute ─────────────────────────────────────────────────────────────────────────
@dataclass
class RunCounter:
    misses: int = 0
    answers: dict[str, DiffAnswer] = field(default_factory=dict)  # by cache key, for this run only


def cached_ask(
    question: str,
    *,
    cache,
    key: Callable[[str], str],
    compute: Callable[[str], DiffAnswer],
    counter: RunCounter,
) -> DiffAnswer:
    """The answer visitors actually get: a **read-only** cache lookup by this side's ``key`` (see
    ``answer_keys``; a warmed side is free), falling back to ``compute`` (one model run, counted). Never
    writes the shared cache — a page-less write of a site-lane answer would corrupt live serving. The same
    key on both sides is the same answer: asked again, a model rewords, and that is no change."""
    this = key(question)
    if this not in counter.answers:
        hit = cache.get(this)
        if hit is None:
            counter.misses += 1
        counter.answers[this] = compute(question) if hit is None else DiffAnswer.from_payload(hit)
    return counter.answers[this]


# ── Rendering ─────────────────────────────────────────────────────────────────────────────────────
def _text_diff(old: str, new: str) -> str:
    """A compact unified diff (±2 context), header lines dropped."""
    ud = list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2))
    return "\n".join(ud[2:]) if len(ud) > 2 else ""


def render_markdown(report: DiffReport, *, ref_old: str, ref_new: str,
                    sha_old: str, sha_new: str, model_id: str) -> str:
    c = report.counts()
    out = [
        f"# thinqee diff · {ref_old} → {ref_new}",
        "",
        f"- old: `{ref_old}` (kb `{sha_old}`)",
        f"- new: `{ref_new}` (kb `{sha_new}`)",
        f"- model: `{model_id}` · uncached runs: {report.uncached_runs}",
        "- `diff` shows what *changed*; it does not judge quality — run `thinqee eval` for that.",
        "- Compares the answers visitors actually get (the cached answer); a cache-miss re-run may reword.",
        "",
        f"**{c['unchanged']} unchanged · {c['verdict_changed']} verdict · "
        f"{c['sources_changed']} sources · {c['text_changed']} text**",
        "",
    ]
    changed = report.changed()
    if not changed:
        out.append("_No changes._")
        return "\n".join(out) + "\n"
    for r in changed:
        out.append(f"## {r.question}")
        out.append(f"`{r.id}` · **{r.change}**" if r.id else f"**{r.change}**")
        if r.verdict_old != r.verdict_new:
            out.append(f"- verdict: `{r.verdict_old}` → `{r.verdict_new}`")
        if r.sources_added or r.sources_removed:
            delta = " ".join([f"+{s}" for s in r.sources_added]
                             + [f"−{s}" for s in r.sources_removed])
            out.append(f"- sources: {delta}")
        body = _text_diff(r.text_old, r.text_new)
        if body.strip():
            out.append("```diff")
            out.append(body)
            out.append("```")
        out.append("")
    return "\n".join(out) + "\n"


def render_json(report: DiffReport, *, ref_old: str, ref_new: str,
                sha_old: str, sha_new: str, model_id: str) -> str:
    """Machine-readable and **byte-stable** for identical input: changes sorted by normalized
    question, keys sorted, trailing newline."""
    payload = {
        "old": {"ref": ref_old, "kb_sha": sha_old},
        "new": {"ref": ref_new, "kb_sha": sha_new},
        "model_id": model_id,
        "uncached_runs": report.uncached_runs,
        "summary": report.counts(),
        "changes": [
            {
                "id": r.id,
                "question": r.question,
                "change": r.change,
                "verdict_old": r.verdict_old,
                "verdict_new": r.verdict_new,
                "sources_added": list(r.sources_added),
                "sources_removed": list(r.sources_removed),
            }
            for r in sorted(report.changed(), key=lambda r: normalize_question(r.question))
        ],
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


# ── Git materialization ───────────────────────────────────────────────────────────────────────────
def _git(cwd: Path, *args: str, error: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(cwd), *args],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except FileNotFoundError:
        raise DiffError("git is not installed or not on PATH.") from None
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip().splitlines()
        raise DiffError(f"{error}" + (f" — {detail[-1]}" if detail else "")) from None


def resolve_workspace(kb_path: Path) -> tuple[Path, Path]:
    """Return ``(git_toplevel, kb_path_relative_to_it)`` — so an old commit's KB is ``<worktree>/<rel>``
    whether the KB is a subdir (``examples/qee``) or the repo root (rel ``.``). Raises ``DiffError``
    when the KB is not inside a git repository."""
    kb_path = Path(kb_path).resolve()
    probe = kb_path if kb_path.is_dir() else kb_path.parent
    top = Path(_git(probe, "rev-parse", "--show-toplevel",
                    error="not a git repository")).resolve()
    return top, kb_path.relative_to(top)


@contextmanager
def worktree(workspace: Path, ref: str) -> Iterator[Path]:
    """Materialize ``ref`` into a throwaway detached worktree, cleaned up on the way out (even on
    error). An unknown ref is a clean ``DiffError``."""
    workspace = Path(workspace)
    parent = Path(tempfile.mkdtemp(prefix="thinqee-diff-"))
    tree = parent / "wt"
    try:
        _git(workspace, "worktree", "add", "--detach", str(tree), ref,
             error=f"could not check out ref {ref!r}")
        yield tree
    finally:
        subprocess.run(["git", "-C", str(workspace), "worktree", "remove", "--force", str(tree)],
                       capture_output=True, text=True)
        shutil.rmtree(parent, ignore_errors=True)
