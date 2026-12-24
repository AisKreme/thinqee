# Native & mobile clients

thinqee has no native SDK, and that is deliberate. The **protocol contract** (`POST /api/ask`) plus
`faces.json` (a renderer-neutral character spec) **are** the "native SDK" — as documentation, not as code.
There are two supported paths for an app.

## Stage 1 — WebView with the finished widget (recommended)

Put `<qee-chat>` or `<qee-terminal>` on a page of your own and show that page in a system WebView —
`WKWebView` on iOS, `WebView` / Custom Tabs on Android. You get the whole widget — face, states, gaze,
theming, accessibility — with **zero new UI code**, and it stays in sync as the engine evolves.

- The widget is WebView-ready: it only uses feature-detected APIs (e.g. `visualViewport`), so a WebView
  without one degrades gracefully rather than breaking.
- **Link delegation:** a click on a source link is delegated on the element and dispatches a cancelable
  `qee:source` event (`detail: {href, title}`) before opening. Your host app can `preventDefault()` it and
  route the link itself (in-app browser vs. system browser); a normal browser opens a new tab by default.
- Mobile hardening is built in: safe-area insets, a `visualViewport`-bound bottom-sheet so the keyboard
  never hides the input, page scroll-lock behind the sheet, buttons of at least 44 px on a touch screen,
  and an input field that iOS doesn't zoom into.

Theme it to match your app entirely through the [token API](EMBEDDING.md) — no widget code changes.

## Stage 2 — a native client against the contract

If you want fully native UI, build it against the same contract the widgets use:

- **`POST /api/ask`** — request `{question, mode?, page?, lang?, history?, context?}`, response
  `{answer, verdict, sources[], lane, language, cached, rewritten, resolved_question}`. Same endpoint, same
  cache, same guardrails as the web skins — so a native client gives the identical cited answer.
  `"not in my notes"` (`no_coverage`) is a valid result to surface, not an error to retry around.
  The text of an `answer` was written by a model, that of every other verdict by a person. The widget marks
  the former for machines (schema.org's `digitalSourceType`) and says before the first question that this is
  an AI. A UI of your own needs both as well (EU AI Act Art. 50); the notice is `ai_notice` in `/api/config`.
  `answer` can hold Markdown, because notes do. The widget shows code and bold text and leaves the rest as it
  is. Whatever you show, make no link of an address in it: the model could have made it up.
  HTTP 429 (`rate_limited`) and 503 (`unavailable`, the model did not answer) carry the same body, with a
  line to show in `answer`.
  `history` (up to 3 prior `{q,a}` turns) and `context` (free-form app state) are
  optional and used **only to resolve a terse follow-up** into `resolved_question` — never to ground the
  answer; `rewritten` says whether that happened, so a native UI can show an "understood as …" line.
  **Put no personal data in `history`/`context`** — see [`EMBEDDING.md`](EMBEDDING.md).
  `contact_email` is optional too: one address of a visitor who asked to hear when a question the notes
  cannot answer yet has an answer. Say so next to the field, and see [`docs/deploy.md`](docs/deploy.md).
- **`POST /api/feedback`** — `{question, signal: "up" | "down", mode?, page?, lang?, context?, rewritten?}`,
  answered with `{ok}`. Send the same `mode`, `page`, `lang` and `context` as with the question, so that the
  server finds the answer it is about. After a rewritten follow-up, `question` is the `resolved_question`.
- **`faces.json`** — the character spec (a three-channel model: expression · gaze · overlay). A SwiftUI or
  Jetpack Compose renderer reads the same data the web renderer does; the model is deliberately
  renderer-neutral. See [`BRAND.md`](BRAND.md).

Because the contract is engine-agnostic, a native client written this way can also talk to a different
backend that satisfies the same response schema.

## Non-goals

No native SDKs, no React Native / Capacitor / Flutter package in the engine repo — the contract is the SDK.
Optional JS-bridge hooks (e.g. haptics on a state change) are parked in `post-v1.md`, to be added
only if a real app asks for them.
