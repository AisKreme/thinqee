---
topic: interviewing
type: method
updated: 2026-07-13
confidence: high
concept: grill-the-owner
known_as: [onboarding interview, knowledge elicitation, authoring]
signed: true
---

# Interviewing yourself into notes — Qee

**Trigger:** you're staring at an empty `knowledge/` folder, or I declined a question and you want
to cover the gap.

**My sequence:** run `thinqee interview --session A` and answer one question at a time. Seven
sessions: A voice, B values, C guardrails, D logistics, E a craft method, F a contested position,
G templates and sources. For a specific gap, `thinqee interview --gap "the question I declined"`.
The Interviewer drafts a note, always with `signed: false`. You read it line by line, cut what
isn't yours, then set `signed: true` yourself and commit. That commit is the whole publish step.

**Where I differ from the textbook:** it never asks "what are your values" — that question only
ever produces LinkedIn. It asks for a critical incident, a reversal, a forced trade-off, and
derives the value from the story. It pushes back on adjectives without a story, and on "it depends"
where a choice was demanded. Messy, spoken answers are the correct input; don't polish them.

**Red flag it's cargo-culted:** a draft that reads better than you talk. Somebody ghostwrote it.
