# SPDX-License-Identifier: Apache-2.0
"""Digest: what did the machine miss, and which notes are worth writing next.

Reads the review queue for a period, splits verdicts, clusters the gaps with a single cheap model
call (label + count — no embeddings, principle 7), and ranks "next notes worth writing" by demand.
The digest exists to produce *next notes*, not pretty numbers — a boring week says so (principle 10).
"""

from __future__ import annotations
from thinqee.agents import retry as _retry

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from pydantic_ai.models import Model


def week_bounds(period: str | None = None) -> tuple[str, float, float]:
    """Resolve an ISO week ``YYYY-Www`` (default: the current week, UTC) to ``(label, start, end)``
    where start/end are epoch seconds for that week's [Monday 00:00, next Monday). The ``digest``
    command uses this to actually *scope* the queue to the period — the label alone never filtered.

    ISO year (``%G``) is paired with the ISO week (``%V``); mixing the calendar year (``%Y``) with an
    ISO week miscounts the days around New Year, so it is deliberately not used here."""
    label = period or datetime.now(timezone.utc).strftime("%G-W%V")
    start = datetime.strptime(f"{label}-1", "%G-W%V-%u").replace(tzinfo=timezone.utc)
    return label, start.timestamp(), (start + timedelta(days=7)).timestamp()


class Digest(BaseModel):
    period: str
    total: int
    verdict_split: dict[str, int]
    clusters: list[dict]  # [{label, count, examples}]


def summarize(rows: list[dict]) -> dict[str, int]:
    """Verdict split over queue rows — pure, no model. An `answered_unhelpful` row is weighted by its
    `hits` (Q16): three visitors rating the same answer count as three, not one. Pre-Q16 rows carry no
    `hits` and default to 1, so their count is unchanged."""
    split: dict[str, int] = {}
    for r in rows:
        split[r["verdict"]] = split.get(r["verdict"], 0) + int(r.get("hits", 1) or 1)
    return split


def _cluster(rows: list[dict], model: "Model") -> list[dict]:
    questions = [r["question_text"] for r in rows]
    if not questions:
        return []
    from pydantic_ai import Agent

    from thinqee.agents.schemas import Clustering

    agent = Agent(
        model,
        output_type=Clustering,
        instructions=(
            "Group these questions — declined, unanswered, or answered-but-rated-unhelpful — into a "
            "few labeled topic clusters. Use short human labels. Every question belongs to exactly "
            "one cluster."
        ),
        name="digest-clusterer",
        retries=2,
    )
    out = _retry.run_sync(agent, "\n".join(f"- {q}" for q in questions)).output
    clusters = [
        {"label": c.label, "count": len(c.questions), "examples": c.questions[:3]}
        for c in out.clusters
    ]
    clusters.sort(key=lambda c: c["count"], reverse=True)
    return clusters


def build_digest(
    rows: list[dict],
    model: "Model | None" = None,
    *,
    period: str | None = None,
) -> Digest:
    """Assemble a digest from the rows it is given (the caller scopes them to the period, e.g. via
    :func:`week_bounds`). With no model, clustering is skipped (stats only)."""
    period = period or week_bounds()[0]
    clusters = _cluster(rows, model) if model is not None else []
    return Digest(period=period, total=len(rows), verdict_split=summarize(rows), clusters=clusters)


def render_digest(digest: Digest) -> str:
    lines = [
        f"# Digest — {digest.period}",
        "",
        f"- Queue items this period: **{digest.total}**",
    ]
    for verdict, n in sorted(digest.verdict_split.items(), key=lambda kv: -kv[1]):
        lines.append(f"  - {verdict}: {n}")
    lines += ["", "## Next notes worth writing (ranked by demand)"]
    if not digest.clusters:
        lines.append("- Not clustered. `thinqee queue review` lists the questions." if digest.total else
                     "- Nothing actionable this period. (Honest numbers include the boring ones.)")
    for c in digest.clusters:
        ex = "; ".join(c["examples"])
        lines.append(f"- **{c['label']}** ({c['count']}) — e.g. {ex}")
    return "\n".join(lines) + "\n"


def write_digest(digest: Digest, *, out_dir: str | Path = "docs/digests") -> Path:
    out = Path(out_dir) / f"{digest.period}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_digest(digest), encoding="utf-8")
    return out
