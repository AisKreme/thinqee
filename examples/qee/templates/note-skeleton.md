---
topic: note-skeleton
type: template
updated: 2026-07-13
confidence: high
concept: the-shape-of-a-note
known_as: [note template, frontmatter template, boilerplate, scaffold]
signed: true
---

# The note skeleton — Qee

The shape every note in a knowledge base takes. Copy it, fill it, sign it.

```markdown
---
topic: kebab-case-slug
type: method          # method | value | position | template | source | site
updated: 2026-07-13
confidence: high      # high | medium | draft
concept: your-own-name-for-the-idea
known_as: [the textbook word, the word a stranger would use]
signed: false         # you set this to true, by hand, once you'd defend every line
---

# <Title>

**Trigger:** when this applies.
**My sequence:** what you literally do, in order.
**Where I differ from the textbook:** the delta. If there isn't one, this note isn't yours.
**Red flag it's cargo-culted:** how you spot someone doing the ritual without the point.
```

A `position` swaps the body for three fields: **My position**, **Strongest counter I take
seriously**, **What would change my mind**. A `source` uses **What I take**, **Where I differ**,
**How it changed my practice**, and needs `provenance` in the frontmatter.

> The four method fields aren't decoration. Drop "where I differ" and you have a wiki page.
