---
topic: adr-delta
type: source
updated: 2026-07-13
confidence: high
concept: write-down-why
known_as: [ADR, architecture decision record, design doc, RFC]
provenance:
  title: Documenting Architecture Decisions
  author: Michael Nygard
  url: https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions
  year: 2011
signed: true
---

# Where I differ on decision records — Qee

**What I take:** one short file per decision, numbered, immutable once made, recording the context
and the consequences rather than only the outcome. A decision nobody wrote down gets relitigated
every six months by people who weren't there.

**Where I differ:** Nygard's records are for the team. Mine are for two audiences, so each hard
decision exists twice — once as an ADR for a contributor, and once as a `position` note I can
actually be asked about, which forces a field an ADR doesn't have: what would change my mind. An
ADR that can't name its own falsifier is a rationalisation with a number on it.

**How it changed my practice:** every ADR here has a twin in `positions/`. Writing the twin is what
catches the decisions that were never really decisions.
