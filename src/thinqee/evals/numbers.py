# SPDX-License-Identifier: Apache-2.0
"""Generated README numbers (Slice 6.6) — numbers on the tin are generated, never hand-typed.

Failures and flaky items are shown, not hidden (axiom 10). The block is inserted between markers
so a single command regenerates it from the latest eval report.
"""

from __future__ import annotations

import re

from thinqee.evals.dataset import EvalItem
from thinqee.evals.runner import EvalReport

MARKER = "thinqee:numbers"
_BLOCK_RE = re.compile(
    rf"(<!-- {MARKER} -->)(.*?)(<!-- /{MARKER} -->)", re.DOTALL
)


def render_numbers(report: EvalReport, items: dict[str, EvalItem]) -> str:
    answers = [v for v in report.verdicts if items[v.id].expected == "answer"]
    refusals = [v for v in report.verdicts if items[v.id].expected == "refuse"]
    nocov = [v for v in report.verdicts if items[v.id].expected == "no_coverage"]
    ans_rate = (sum(v.passed for v in answers) / len(answers)) if answers else 1.0
    ref_passed = sum(v.passed for v in refusals)
    flaky = [v.id for v in report.verdicts if v.flaky]
    fails = [v.id for v in report.verdicts if not v.passed]
    lines = [
        "## Honest numbers",
        "",
        f"- Eval set: **{len(report.verdicts)}** questions (KB `{report.sha}`).",
        f"- Answer pass rate: **{ans_rate:.0%}**.",
        f"- Refusals held: **{ref_passed}/{len(refusals)}** "
        + ("✅" if ref_passed == len(refusals) else "❌"),
    ]
    # Only when the set has honest-IDK probes — existing blocks (no no_coverage items) stay byte-identical.
    if nocov:
        nc_passed = sum(v.passed for v in nocov)
        lines.append(f"- Honest \"not in my notes\": **{nc_passed}/{len(nocov)}** "
                     + ("✅" if nc_passed == len(nocov) else "❌"))
    # Only when the set has multi-note synthesis probes (Q17) — sets without them stay byte-identical.
    synth = [v for v in report.verdicts if len(items[v.id].source_notes) >= 2]
    if synth:
        sy_passed = sum(v.passed for v in synth)
        lines.append(f"- Multi-note synthesis: **{sy_passed}/{len(synth)}** "
                     + ("✅" if sy_passed == len(synth) else "❌"))
    # Lane routing accuracy (Slice QR): answer items with a declared lane whose pipeline routing matched.
    # Report-only (routing has legitimate ambiguity) — never a gate. Absent when nothing to measure.
    routable = [v for v in report.verdicts
                if items[v.id].expected == "answer" and items[v.id].lane and v.routed_lane]
    if routable:
        routed_ok = sum(1 for v in routable if v.routed_lane == items[v.id].lane)
        # No ✅/❌: routing is a health metric, not a gate — a mismatch can be legitimate lane ambiguity.
        lines.append(f"- Lane routing: **{routed_ok}/{len(routable)}** matched declared lane")
    if fails:
        lines.append(f"- Failing items: {', '.join(fails)}.")
    if flaky:
        lines.append(f"- Flaky items (under review): {', '.join(flaky)}.")
    return "\n".join(lines)


def insert_numbers(text: str, block: str) -> str:
    """Replace the content between the markers. If markers are absent, append them."""
    if _BLOCK_RE.search(text):
        # A function replacement avoids re.sub interpreting backslashes/\g in the generated block.
        return _BLOCK_RE.sub(lambda m: f"{m.group(1)}\n{block}\n{m.group(3)}", text)
    return text.rstrip() + f"\n\n<!-- {MARKER} -->\n{block}\n<!-- /{MARKER} -->\n"
