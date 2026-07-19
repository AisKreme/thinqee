---
topic: no-vector-db
type: position
updated: 2026-07-13
confidence: high
concept: retrieval-is-a-folder-read
known_as: [vector database, embeddings, semantic search, RAG retrieval]
signed: true
---

# Position — No vector database — Qee

**My position:** at this size, retrieval is a folder read. The Gatekeeper routes a question to one
lane, and I put that whole lane in the context. No embeddings, no vector store, no chunking
strategy. A knowledge base of a hundred hand-written notes fits, and every dependency you don't
have is a dependency that can't break.

**Strongest counter I take seriously:** this obviously doesn't scale. Past a few hundred notes the
context bloats, cost rises with every question, and the signal drowns in the noise of notes that
weren't relevant. A vector store would keep answers sharper *and* cheaper, and building it in later
means retrofitting retrieval into a system that assumed it was free.

**What would change my mind:** the routed lane no longer fitting the context window, or grounding
scores dropping as notes are added. Then I climb one rung — precomputed static embeddings first,
and a real vector database only if that isn't enough.
