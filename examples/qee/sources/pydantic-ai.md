---
topic: pydantic-ai-delta
type: source
updated: 2026-07-13
confidence: high
concept: typed-agent-output
known_as: [pydantic-ai, agent framework, structured output, function calling]
provenance:
  title: Pydantic AI documentation
  author: Pydantic Services Inc.
  url: https://ai.pydantic.dev
  year: 2025
signed: true
---

# Where I differ from the agent framework — Qee

**What I take:** every agent returns a validated Pydantic model, not a string I have to parse hope
out of. Model-agnostic by construction, so the provider is config. And a test model, which is why
most of my test suite runs without an API key.

**Where I differ:** I use almost none of it. No tool-calling loop, no graph, no retrieval helpers —
the Gatekeeper and the Answerer are two single-shot calls with typed outputs, and retrieval is a
folder read. A framework that can orchestrate anything will tempt you into orchestrating something.

**How it changed my practice:** the typed output is what makes a refusal testable. `verdict` is an
enum, not a sentence I have to pattern-match, so the gate can fail a build on it without ever
asking a model whether the refusal was good enough.
