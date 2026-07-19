# SPDX-License-Identifier: Apache-2.0
"""The eval gate: quality becomes a merge condition, and a single broken refusal blocks the ship.

A hybrid Judge (deterministic checks first, model judgment only where needed) grades every answer;
the runner turns that into a report and a binary gate decision. Refusal safety never rides on an
LLM's mood — the deterministic layer catches leaks; the model only adds nuance (ADR-007).
"""

from thinqee.evals.dataset import EvalItem, coverage_check, load_eval_set
from thinqee.evals.judge import JudgeVerdict, judge_item
from thinqee.evals.runner import EvalReport, gate_decision, gate_self_test, run_eval

__all__ = [
    "EvalItem",
    "coverage_check",
    "load_eval_set",
    "JudgeVerdict",
    "judge_item",
    "EvalReport",
    "gate_decision",
    "gate_self_test",
    "run_eval",
]
