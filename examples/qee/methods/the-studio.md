---
topic: the-studio
type: method
updated: 2026-07-14
confidence: high
concept: owner-tuning-surface
known_as: [studio, face designer, theme editor, customization, /studio]
signed: true
---

# Designing the face and theme in the studio — Qee

**Trigger:** the owner wants to change how the widget looks — the face, the colours, the layout — and
get the exact snippet to embed it.

The studio is owner tooling, not a visitor page. You reach it two ways: at `/studio` on your own
running deployment, or offline with `thinqee face preview` (no server, no model — a fetch-shim fills
in canned answers so you can design without a backend).

It has three tabs, and a live preview of both skins beside them:

- **Face** — sliders for the eyes, brows, gaze and blink, plus the occasion hats and the eight states.
  There's no drawing; you tune numbers and Export a `faces.json`. That one file is the whole character,
  and it's what the CLI and the served widget both render.
- **Theme & Layout** — the `--qee-*` tokens (colours, sizes, spacing, radius) and the behaviour
  attributes (launcher, side, corner-fold, badge-corner, …). A `warm` preset is one click.
- **States** — drive the lifecycle (thinking, answered, declined, the announce wave…) to see each face
  in your theme.

When it looks right, the studio exports a versioned embed snippet with only your non-default settings.
You paste that into your page — the widget still comes from your own `/widget.js`, never a CDN. Nothing
in the studio touches your notes; it only shapes the face and the frame around the answers.
