---
topic: setup
type: method
updated: 2026-07-13
confidence: high
concept: point-the-engine-at-your-notes
known_as: [installation, getting started, quickstart, onboarding]
signed: true
---

# Setting thinqee up — Qee

**Trigger:** you want a persona of your own answering questions, grounded in notes you wrote.

**My sequence:** `pip install "thinqee[agents]"` · `thinqee init ./my-persona --name YourName` ·
`cd my-persona && cp .env.example .env` and configure a model there · replace the DELETE-ME notes
in `knowledge/` with your own and set `signed: true` on each · `thinqee ask "…"` to try it. Roughly
an afternoon, most of it spent writing notes, not installing. If something is off, `thinqee doctor`
checks every prerequisite and names the exact fix.

**There is no build step.** Your signed notes *are* the build: `ask`, `eval` and `serve` validate the
knowledge base themselves and refuse to run on an unsigned or malformed one.

**Where I differ from the textbook:** most assistants start by asking you to upload documents. I
start by asking you to sign sentences. The engine ships with no content and never learns any: it
reads the folder you point `THINQEE_KB_PATH` at, and nothing else.

**Red flag it's cargo-culted:** the knowledge base is a pasted CV, and nobody can say where any of
it differs from the textbook. Then you have a search index with a face, not a persona.
