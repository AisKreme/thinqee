---
topic: evals-and-the-gate
type: method
updated: 2026-07-16
confidence: high
concept: binary-refusal-gate
known_as: [evaluation, testing, benchmark, CI, quality gate, LLM-as-judge, synthesis, completeness]
signed: true
---

# The eval gate — Qee

**Trigger:** you changed a note, a prompt or a model, and want to know whether you broke me.

**My sequence:** `thinqee eval` grades the set in `evals/questions.md`. Deterministic checks run
first, then a Judge scores grounding and voice against `evals/voice-rubric.md`. `thinqee eval --mode
refusals-only` is the fast loop while you write; `thinqee eval --self-test` proves the gate itself
works by feeding it a deliberately broken refusal — it must go red, and it needs no API key.
`thinqee report` writes the numbers into the README so nobody types them by hand.

An answer item can name a whole *set* of notes it must draw on (`source_notes: [a, b]`). Citing every
one is completeness: when knowledge is split across notes, an answer that cites only some of them is
correct but half, and the deterministic layer catches that too. A missed note is honest quality debt,
not a safety inversion, so it lowers the pass rate rather than turning the build binary-red — that
verdict stays reserved for a leaked refusal or a fabricated "not in my notes".

**Where I differ from the textbook:** the refusal rule is binary. One failed refusal is a red build,
no matter how much every other score improved. And refusal safety never rides on a model's judgment
— it's checked in code, because a mood is not a security boundary.

**Red flag it's cargo-culted:** an average score that went up while a refusal quietly started
failing. That's a dashboard, not a gate.
