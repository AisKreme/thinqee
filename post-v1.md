# Post-v1 parking lot

thinqee has a deliberate feature freeze on the core (do a few things well). Ideas that would add
scope go here for discussion, not into the code, until v1.0 ships and is proven by a real fork.

## Candidates
- ~~**MCP server**~~ — **shipped in 0.8.0** (`ask` / `perspective` over stdio + remote HTTP via
  `THINQEE_MCP=1`, ADR-009). Kept here only as a pointer; further MCP tools stay frozen (two sharp
  tools beat five vague ones).
- **KB editor in the console (git-backed CMS path)** — Q15 added a *read-only* KB inspector to
  `/console`; the natural pull is "let me also edit a note here". That stays frozen on purpose: the
  server must never write under `THINQEE_KB_PATH` (a container write is lost on redeploy and bypasses
  the sign-off gate — ADR-015). The only acceptable write path is **git-backed**: the browser edit
  produces a commit/PR against the repo (e.g. via a host API or a checked-out clone the owner controls),
  a human still signs, and CI's eval gate still guards it. Design that flow — not a server-side
  filesystem write — if the read-only inspector proves it's wanted.
- **Retrieval rung v2** — static precomputed embeddings, triggered only when a KB outgrows
  stuff-the-context (`build` already warns near the threshold).
- **More adapters** — additional agent harnesses beyond the two shipped skills.
- **Streaming answers** in the web terminal.
- **In-browser (WebLLM) easter egg** — a clearly-labeled, keyless demo path.
- **`interview --session` depth** — richer, framework-file-driven full sessions (v1 ships a generic
  version).
- ~~**More languages** for the deterministic injection screen~~ — **delivered by Slice Q20**
  (language registry, 2026-07-17): detection markers and per-language screen patterns are now data in
  one registry (`lang.py` + optional `knowledge/languages.yaml`), chips/voice/widget-chrome key off
  the same set, and a fork adds a language (end-to-end) without touching engine code (ADR-021).
- **`must_mention` synthesis nuggets** — model-judged key-fact coverage per answer item, on top of
  the deterministic source-set check (Slice Q17). Deferred by the owner (2026-07-15): ship the
  cheap deterministic check first; revisit only if live synthesis probes show missed facts
  *within* cited notes rather than missed notes. Study material: TREC RAG AutoNuggetizer
  (vital/okay nuggets), RAGAS context recall (claim decomposition — and its documented
  decomposition-drift weakness, which is why the deterministic check ships first).
- **Qee: PNG favicon fallback** — the SVG favicon covers modern browsers; a rasterised PNG would need
  an SVG rasteriser dependency (heavier than the feature). Add only if a real target needs it.
- **Qee: product overlays & aging face** — a Tamagotchi-style face that ages with the KB, product-specific
  overlays. Wait for a second real Qee *engine* consumer (the `qee-ui` extraction trigger, ADR-010/011).
  (The chat-skin itself **shipped** in Q4.4 as `<qee-chat>` — a second *skin*, not a second engine, so the
  rule-of-two extraction still waits.)
- **Qee: corner-chat addenda (Q4) — shipped, with two follow-ups** — Addendum B (`launcher:"note"` + morph),
  C1 (mobile: VisualViewport sheet height, scroll-lock, `side` token), and C3 (`native-clients.md`, repo
  root) all landed. Two things remain:
  - *Real-device WebView run* (Addendum C2): a physical WKWebView (iOS) + Android-WebView pass — the widget
    is already WebView-ready (feature-detected APIs; `qee:source` link delegation), but the on-device
    verification is a manual maintainer sign-off, not code.
  - *Single-element morph refinement* (Addendum B): the note→panel morph is currently a scale/fade (the
    launcher fades as the panel grows from the corner). The addendum's ideal is one persistent DOM element;
    that needs unifying the launcher and panel into one morphing shell — a bigger change to the proven
    circle mode, deferred until a real instance wants the tighter effect.
- **Qee: face internal proportions (playground / faces.json)** — the parens sit too close to the eyes with
  empty space outside, so the face reads smaller than its bounding box (visible in the launcher and panel
  header). This is a `faces.json` geometry tune done in the studio / fork playground (the shared
  `qee-face-designer.js`), not a widget CSS change — the widget already sizes the face box to ~78% of the
  launcher. Do it in a dedicated face pass.
- **Gatekeeper routing stability — largely shipped (Slice QR / ADR-018).** Q17's synthesis check
  exposed that the model gatekeeper occasionally routed a craft question to the wrong lane. QR added a
  **deterministic, KB-grounded lane prior** (matches the question against each note's `known_as`/topic
  before trusting the model), which fixes the unambiguous cases, plus a `Lane routing: k/n` health
  metric. What remains (smaller, still open): (1) **cross-language routing** — the prior is lexical, so
  a DE question against an EN knowledge base gets no prior and falls back to the model (still the main
  residual in the routing metric); a fork with DE `known_as` would benefit, or a language-aware prior
  could help. (2) The deeper **note-level retrieval across lanes ("rung v2")** would make lane routing
  moot entirely and also help the `craft-agents` blending — the bigger, separate direction below.
- **Grounding hardening for enumerated notes (Q13 follow-up)** — Q13 raised the hosted default to a
  mid-tier model (ADR-016). The voice half of the regression it surfaced (second person / dropped
  citation on how-to answers) was fixed in-slice by a targeted end-of-answer reminder in the answerer
  contract (eval back to 93% answer / 18-of-18 refusals). What remains is a *grounding* failure a
  prompt reminder does not fix: a capable model confabulates the items of an enumerated note (e.g. the
  five agent names/roles) even when the note is unambiguous — it keeps a couple and invents the rest
  from general knowledge. The follow-up is a grounding-reinforcement pass (prompt structure and/or a
  light post-hoc name-check against the cited note), validated on the demo persona's `craft-agents`
  items. A stronger *separate* judge is not the lever (it over-rejects; see ADR-016).
- **Qee: microphone dictation** — deliberately no mic button in the chat skin: the Web Speech API sends
  audio to a third-party server in Chrome and is unsupported in Firefox (conflicts with the EU/privacy
  stance). Revisit only as an explicit opt-in with a privacy notice, or on-device. Mobile OS-keyboard
  dictation already works in the input for free.

### From the QD1/Slice-1 reviews (2026-07-19) — turn two guarantees from discipline into code
- **Cite-or-abstain as a RUNTIME invariant (high value — "before the first productive downstream KB").**
  Today grounding is guaranteed by the persona prompt + the eval gate; the serving path would still render
  a hallucinated/unsigned source. Fix in `agents/pipeline.py` (`ask` + `_perspective`, after
  `run_answerer`): extract `evals/judge._valid_source` → a shared `KnowledgeBase.citable_source(src)` and
  reuse it in both. **Strip invalid/unsigned citations and keep the answer when ≥1 valid signed note
  remains; downgrade to `no_coverage` only when none remain** (owner's chosen behavior). Bonus: this also
  strips the occasional `concept aliases` over-citation at runtime. This is the old "Slice 2".
- ~~**Security-refusal screen coverage as a red test (small).**~~ — **shipped 2026-07-19** (ADR-027
  amendment): `coverage_check` now flags any `binary_class: security` item whose question isn't caught by
  `deterministic_screen`, so the invariant is a build gap, not human discipline
  (`test_qee_security_items_are_all_screened`).
- **Live-eval smoke path in CI.** CI runs ruff+pytest+pyright; the release workflow gates on the live
  eval (needs a key). A tiny mocked/recorded-answer harness would give the model-dependent half of the
  gate *some* automated exercise on every PR, not only at release.
- **QD2b — a widget `context` attribute (parked, ADR-028).** The engine already accepts a free-form
  `context` on `POST /api/ask` (QD2a/ADR-028) that the condense step uses to sharpen a question; the
  stock widget does not set it. QD2b would add `<qee-chat context="…">` (or a JS property the host sets)
  that fills it from the page. Held until a concrete embedder needs it — the contract is the deliverable,
  and custom/native clients already set `context` directly. Same guardrail: context sharpens the
  question, never grounds the answer; no PII (EMBEDDING.md).
- **Synthesis under-citing (before the first productive downstream KB).** Multi-note answer items
  occasionally cite only one of two required notes; the deterministic set-completeness check catches it
  but the model wobbles. Prompt-completeness nudges caused over-citation and item-rewordings backfired
  (2026-07-19), so the real fix is likely architectural — a cheap post-answer citation-completeness pass
  (a sibling of the ADR-029 runtime grounding invariant, which only validates *which* cites are real,
  not whether *all* required ones are present). Synthesis grows more common as a KB grows, so revisit
  before real content ships.

## Explicitly out of scope (by design)
Fine-tuning · auto-learned memory · redistributing third-party templates · runtime template
generation for askers · accounts/payments/SaaS mechanics · a vector database at this scale ·
voice/avatar · personas of other people.
