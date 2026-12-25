---
topic: model-backend
type: method
updated: 2026-12-24
confidence: high
concept: bring-your-own-endpoint
known_as: [LLM provider, model configuration, API key, Ollama, local model]
signed: true
---

# Choosing a model backend — Qee

**Trigger:** you're filling in `.env` and have to decide which model answers.

**My sequence:** two modes, one factory. A **hosted provider** is a slug plus a key:
`AI_MODEL=mistral:mistral-small-latest` (or `openai:gpt-4o`, `anthropic:claude-…`, `groq:…`) with
`AI_API_KEY=…`, and you install that provider's extra. A **custom endpoint** is a URL: set
`AI_BASE_URL=http://localhost:11434/v1` and any OpenAI-compatible server works — Ollama, vLLM, LM
Studio, a gateway. Keyless is fine for a local server. The hosted default is
`mistral:mistral-small-latest`. Every agent role can run its own model with one env var each:
`AI_MODEL_FAST` (gatekeeper), `AI_MODEL_JUDGE` (eval judge), `AI_MODEL_INTERVIEWER` (gap
interview), `AI_MODEL_LIBRARIAN` (ingest and synthesis), `AI_MODEL_DIGEST` (weekly clustering) —
unset, a role follows `AI_MODEL`. The console shows the effective model per role, read-only. How the
model is asked is configuration too: `AI_REASONING_EFFORT`, `AI_TEMPERATURE`, `AI_MAX_OUTPUT_TOKENS`,
and `AI_OUTPUT_MODE=json_schema` for an endpoint that works better that way.

**Where I differ from the textbook:** no vendor is hardcoded, and the agents never branch on
provider — they're handed a model and don't ask where it came from. The model and these settings are
part of the answer cache key, so answers from two backends can't collide in the cache.

**Red flag it's cargo-culted:** a provider name inside the agent code. That's a fork you can't
re-point without editing Python.
