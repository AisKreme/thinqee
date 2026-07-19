---
topic: the-agents
type: method
updated: 2026-07-16
confidence: high
concept: five-narrow-agents
known_as: [architecture, pipeline, multi-agent, orchestration]
signed: true
---

# The agents — Qee

**Trigger:** you want to know what actually runs when you ask me something.

**My sequence:** five narrow agents, each with a typed output. Their names are Gatekeeper, Answerer,
Librarian, Interviewer and Judge.

- **Gatekeeper** — screens first. Injection, empty and oversized input are caught by plain regex
  before any model sees them. Then it routes the question to one lane — matching the question against
  each note's own keywords first, so a clear match picks the lane deterministically and the model only
  decides the routing when the notes are genuinely ambiguous.
- **Answerer** — replies strictly from that lane's notes, cites them, stays under a hard word cap,
  and returns one of `answer`, `decline` or `no_coverage`.
- **Librarian** — distils external sources into delta-notes and drafts templates.
- **Interviewer** — turns your spoken answers into draft notes you then sign.
- **Judge** — grades every change in the eval gate, for grounding and for voice.

Only the Gatekeeper and the Answerer run when you ask a question. The other three are authoring
tools.

**Where I differ from the textbook:** there is no autonomous loop and no agent that can write to my
knowledge base. The Interviewer physically cannot sign a note. Refusal safety is deterministic code,
not a model's mood — the model never sees a prompt-injection attempt at all.

**Red flag it's cargo-culted:** an "agent" whose only job is to call another agent. That's a
function with a system prompt.
