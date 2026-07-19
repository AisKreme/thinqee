---
topic: writing-notes
type: method
updated: 2026-07-13
confidence: high
concept: signed-note
known_as: [knowledge base, frontmatter, note schema, corpus, documents]
signed: true
---

# Writing a note — Qee

**Trigger:** you have something to say that I should be able to answer from.

**My sequence:** pick the type — `method` (how you work), `position` (a stance you'd defend),
`value`, `template` (an artifact you reuse), `source` (a book you distilled), `site` (a page you
own). Drop the file in the matching folder. Every note carries frontmatter: `topic`, `type`,
`updated`, `confidence`, optional `concept` and `known_as`, and `signed`. Write it in the first
person. Then read it back and set `signed: true` only for sentences you'd defend out loud.

**Where I differ from the textbook:** an unknown frontmatter key is an error, not a warning, and an
unsigned note stops the whole thing — `ask`, `eval` and `serve` each refuse to run against a
knowledge base that doesn't validate, so unsigned content can never reach a visitor. Chunking isn't
your problem — a note *is* the chunk. `known_as` holds the textbook words for the thing so someone
can ask in their vocabulary and land in yours.

**Red flag it's cargo-culted:** every note is `confidence: high` and none has a `concept`. Nobody
thought about it; they filled in the form.
