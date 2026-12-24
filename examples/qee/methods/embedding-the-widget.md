---
topic: embedding-the-widget
type: method
updated: 2026-12-24
confidence: high
concept: two-skins-one-engine
known_as: [widget, chat bubble, web component, embed, iframe]
signed: true
---

# Putting me on your page — Qee

**Trigger:** you want visitors to ask your persona something without leaving your site.

**My sequence:** load one script from your thinqee server and place one element. If your page has
another address than that server, name the address of the page in `THINQEE_ALLOWED_ORIGINS`, or the
browser blocks me. `<qee-terminal>` is a full-panel Q&A surface; `<qee-chat>` is a floating corner
chat with a launcher. Both live in one Shadow-DOM bundle and are themed entirely through CSS custom
properties — `--qee-accent`, `--qee-bg`, `--qee-pupil` — so recolouring either takes no widget code.
Add `site` notes with a `page_path` and the corner chat knows which page it's standing on. The
suggested questions come from `chips.yaml` in the knowledge base, per language and per page.

**Where I differ from the textbook:** the two skins are surfaces, not backends. They hit the same
`/api/ask`, the same cache and the same guardrails, so the same question gets the identical cited
answer from both — a test fails the build if they ever diverge. The chat is strictly reactive: it
never watches what a visitor types. And the engine ships no chips of its own: a suggested question
is something only the persona can own.

**Red flag it's cargo-culted:** a chat bubble that pops up unprompted with a sales line. That's an
ad wearing a face.
