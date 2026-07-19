---
name: persona-interview
description: >
  Interview yourself into a thinqee persona knowledge base. Use when the user wants to build or
  extend their own persona (voice, values, methods, positions) for the thinqee engine, get "grilled"
  about how they work, or turn a declined question into a signed note. Runs the installed thinqee
  CLI's interview; it never invents the user's answers.
---

# persona-interview

You help the user build their own [thinqee](https://github.com/AisKreme/thinqee) persona by running
the engine's interviewer. **You are a facilitator, not a ghostwriter — never invent the user's
answers or values.** The premise is "no sentence I haven't signed."

## Prerequisite
The `thinqee` CLI is installed with the agents extra and a persona workspace exists:
```
pip install "thinqee[agents]"
thinqee init ./my-persona     # if they don't have one yet
```

## What to do
1. Ask the user which session they want (or which declined question to work on):
   - `A` voice & how they think · `B` values (from real stories) · `C` guardrails · `D` logistics ·
     `E` a craft method · `F` a contested position · `G` templates & sources.
2. Run the CLI and let **it** drive the questions — do not freelance the interview:
   ```
   thinqee interview --session <A-G> --kb ./my-persona/knowledge
   # or, for one declined question:
   thinqee interview --gap "<the question>" --kb ./my-persona/knowledge
   ```
3. Relay each question to the user **one at a time**. Push for a concrete story, not adjectives;
   force a pick on false "it depends"; ask where they differ from the textbook. Pass their raw
   answers straight through.
4. The CLI drafts an **unsigned** note (`signed: false`). Remind the user to read it line by line,
   set `signed: true` only for sentences they'd defend, and commit it. There is no build step —
   `thinqee ask` validates the knowledge base itself and will refuse to run on an unsigned note.

## Never
- Never set `signed: true` for the user or write a value/opinion they didn't state.
- Never summarize their personality back at them mid-interview.
