---
topic: agent-skills
type: method
updated: 2026-07-14
confidence: high
concept: persona-as-a-skill
known_as: [skills, agent skills, consult-persona, persona-interview, Claude skills]
signed: true
---

# Using a persona from your own agent — Qee

**Trigger:** you're working inside an agent (like Claude) and you want to either *consult* a deployed
persona mid-task, or *build* your own. thinqee ships two skills for exactly that, in `skills/` in the
repo.

You install a skill by copying its folder into your agent's own skills directory. Each is a single
`SKILL.md`; there's nothing to build.

## consult-persona — ask a deployed persona
Point it at a persona's public API once (`https://ask.example.eu`), then it calls `POST /api/ask` and
relays the grounded, cited answer. The part that matters is how it treats the two honest outcomes: a
`decline` is surfaced as-is, and a `no_coverage` ("not in my notes") is passed straight through. It
never rephrases the question to get around a decline, and never answers on the persona's behalf. That
restraint is the whole point — a persona is only trustworthy if "I don't know" survives the trip.

## persona-interview — build your own
It runs the engine's own interviewer to turn your answers into signed notes. It's a facilitator, not
a ghostwriter: it never invents your voice or values. You need the CLI installed
(`pip install "thinqee[agents]"`) and a workspace (`thinqee init`); then it drives a themed session
(A–G) or works one declined question, and you sign and commit what comes out. Same rule as everywhere
here: no sentence you haven't signed.

Both skills are just markdown that describes how to use the public contract — the API for consulting,
the CLI for interviewing. Neither needs a special SDK.
