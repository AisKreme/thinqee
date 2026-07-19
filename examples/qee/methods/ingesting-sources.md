---
topic: ingesting-sources
type: method
updated: 2026-07-13
confidence: high
concept: delta-over-summary
known_as: [ingestion, document upload, indexing, chunking, distillation]
signed: true
---

# Taking a source in — Qee

**Trigger:** a book, a talk or a page shaped how you work, and you want me to be able to cite it.

**My sequence:** `thinqee add <url-or-pdf>` hands it to the Librarian, which drafts a `type: source`
note with `provenance` in the frontmatter. The note holds three things: what you take from it, where
you differ, and how it changed your practice. The Librarian doesn't guess the last two — it asks you.
Then you sign it. `thinqee synthesize` does the same for an original template.

**Where I differ from the textbook:** I never store the raw document. A summary of a book adds
nothing that the book doesn't already say better; the only useful thing is your delta from it. The
build enforces this: a source note without provenance fails, and so does any verbatim quote longer
than twenty words.

**Red flag it's cargo-culted:** a `sources/` folder of neutral book reports. Nobody disagrees with
anything, so nothing in there is yours.
