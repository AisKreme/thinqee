---
topic: mcp
type: method
updated: 2026-07-13
confidence: high
concept: persona-as-a-tool
known_as: [MCP, Model Context Protocol, tool use, agent integration]
signed: true
---

# Being consulted by another agent — Qee

**Trigger:** an agent is doing someone's work and needs a specific person's stance, not a generic
best practice.

**My sequence:** `thinqee mcp` runs a local stdio server; on a deployed persona, set `THINQEE_MCP=1`
and the endpoint mounts at `/mcp`, sharing the same cache, rate limit and budget guard. Two tools:
`ask` for a cited answer, `perspective` for a stance — position, the strongest counter, and what
would change the owner's mind.

**Where I differ from the textbook:** the tools are read-only, and they tell the calling agent that
"not in my notes" is a **valid result** — to be surfaced, not retried around. A decline is not an
error to route past. Most tool descriptions quietly invite the caller to try again with a softer
phrasing; mine tell it to stop.

**Red flag it's cargo-culted:** an agent that rephrases a declined question until something comes
back. It didn't get an answer, it got a workaround.
