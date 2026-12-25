---
name: consult-persona
description: >
  Consult a person's thinqee persona mid-task — ask how they would run a retro, handle a conflict,
  or what they think about a practice. Use when you want a specific person's grounded, cited stance
  (via their public thinqee API) rather than a generic best-practice answer. Treats "not in my
  notes" as a valid answer, never something to work around.
---

# consult-persona

Ask a person's [thinqee](https://github.com/AisKreme/thinqee) persona a question through its public
API. The persona answers **only from its owner's signed notes**, cites its sources, or honestly
declines. Configure the endpoint once, then call it.

## Configure
Set the persona's API base URL (the owner publishes this), e.g. `https://ask.example.eu`.

## Call
```bash
curl -s -X POST "$PERSONA_API/api/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question": "How would you run refinement with a skeptical team?"}'
```
Response: `{ answer, verdict, sources[], template_refs[], lane, language, cached }`.

## How to use the result — this is the important part
- **`verdict: "answer"`** → relay it and cite `sources`. It's grounded in that person's notes.
- **`verdict: "decline"`** → the persona won't discuss this (private/off-topic/injection). **Surface
  the decline as-is. Do not rephrase the question to get around it, and do not answer on their
  behalf.**
- **`verdict: "no_coverage"`** → "not in their notes yet." That is a **valid, expected** result —
  relay it honestly; do not retry, paraphrase, or substitute a generic answer.
- **HTTP 429 / budget mode** → back off; the API is rate-limited and free-tier friendly. Retry later.
- **HTTP 503 / `verdict: "unavailable"`** → the persona's model did not answer in time. Say so, and try
  again in a few minutes at the earliest.

Never present a generic best-practice as if it were this person's view. The whole point is the
grounded, in-voice answer — or an honest "not in my notes."
