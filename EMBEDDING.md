# Embedding the thinqee widget

`thinqee serve` publishes the widget as **two custom elements** — `<qee-terminal>` (a full-panel Q&A
surface) and `<qee-chat>` (a floating corner chat) — plus a single script bundle (`/widget.js`) that
registers both. The bundle is self-contained — the Qee face (SVG + CSS) is baked inline from
`faces.json` — and the widget contacts the server its script came from and **nobody else**. Everything
renders in a **Shadow DOM**, so the widget's styles never leak into your page and yours never leak in — you theme
it only through the documented CSS custom properties below. Both skins hit the same `/api/ask`, the same
cache and the same guardrails, so they give the **identical** cited answer to the same question.

**Your server hosts `/widget.js` — there is no npm package and no CDN.** That is a supply-chain
decision, not a gap: the bundle you serve is the bundle you deployed, versioned with your instance
(the ETag covers face + code), with no third party able to change what runs on your page.

**Browser support, honestly:** the widget sticks to baseline standards — custom elements, Shadow DOM,
CSS custom properties — available in all evergreen browsers (Chrome/Edge, Firefox, Safari ≈ 2021+),
and feature-detects newer APIs (`visualViewport`) so their absence degrades gracefully. It was last tried
in Chromium, Firefox and WebKit with 0.10.0rc1; no support for IE or legacy Edge.

## Put it on your page

Place the element where the widget belongs and load the bundle from your thinqee server:

```html
<qee-terminal></qee-terminal>
<script type="module" src="https://your-thinqee-host/widget.js"></script>
```

The widget sends its questions to the server the script came from. If your page has another address than
that server, and most do, name the address of the page in the server's environment:

```
THINQEE_ALLOWED_ORIGINS=https://your-site.eu   # scheme and host; separate several with commas
```

Without it the browser refuses to load the script. Restart the server after changing it.

The bundle registers each element once, so including the script twice is safe. Theme the widget by setting
the tokens below on the element or any ancestor: custom properties inherit **through** the Shadow DOM.

**Your page and the server share one address,** for instance behind one reverse proxy? Then the short form
does, and nothing has to be allowed:

```html
<qee-terminal></qee-terminal>
<script type="module" src="/widget.js"></script>
```

**Your site sends a `Content-Security-Policy`?** Add your thinqee host to `script-src` and `connect-src`,
nothing else. A browser older than March 2023 shows the widget unstyled then, unless `style-src` allows
`'unsafe-inline'`.

**Your site builder takes iframes but no scripts?** Put the widget on a small page of your own and frame
that page. Never frame the instance itself: its `/` is the owner's sign-in, not a page for visitors.

## React and Next.js

React renders both elements like any other tag, but TypeScript has to be told that they exist, for instance in
`thinqee.d.ts`:

```ts
import "react";

declare module "react" {
  interface QeeAttributes extends HTMLAttributes<HTMLElement> {
    freetext?: "false";
    [attribute: string]: unknown;
  }
  namespace JSX {
    interface IntrinsicElements {
      "qee-chat": QeeAttributes;
      "qee-terminal": QeeAttributes;
    }
  }
}
```

In Next.js the corner chat goes into the root layout. When a visitor moves on to another page it stays, and the
conversation with it:

```tsx
import Script from "next/script";
import type { ReactNode } from "react";

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <qee-chat />
        <Script type="module" crossOrigin="anonymous" src="https://your-thinqee-host/widget.js" />
      </body>
    </html>
  );
}
```

- Without `crossOrigin` the browser loads the script twice.
- Write values as text. React leaves out what is `{false}`, so `freetext={false}` would keep the input. The type
  above refuses it.
- Attributes are read once, when the element appears. If one can change, as `lang` does with a language switch,
  make it the `key` as well: `<qee-chat key={lang} lang={lang} />`. The conversation then starts over.
- Your own computer is another address, so name both while you develop:
  `THINQEE_ALLOWED_ORIGINS=https://your-site.eu,http://localhost:3000`.

Tried with Next.js 16 and React 19. In a React app without Next.js, the script tag from above goes into
`index.html`.

## The token API

Set any of these on `<qee-terminal>`, or on an element around it such as `:root` for the whole site. Unset
tokens fall back to the `terminal` defaults, so the widget always renders.

| Token | What it controls | `terminal` default |
|---|---|---|
| `--qee-accent` | the face, the send button, focus rings, active chips | the accent of your `faces.json`, for Qee `#e8873c` |
| `--qee-fg` | primary text | `#d7e0ea` |
| `--qee-dim` | secondary text, source line | `#7d8b9c` |
| `--qee-bg` | widget background, Qee's cursor slit | `#0b0f14` |
| `--qee-surface` | chips, input, answer card | `#121821` |
| `--qee-border` | borders and dividers | `#223042` |
| `--qee-pupil` | the block-cursor pupil | the pupil of your `faces.json`, for Qee `#0b0f14` |
| `--qee-msg-bg` / `--qee-msg-fg` | answer-card surface / text | `--qee-surface` / `--qee-fg` |
| `--qee-radius` | panel/card radius (the terminal keeps its command elements squarer for a console look) | `12px` / `10px` (chat) |
| `--qee-face-size` | the size of Qee's face in the header (both skins) — bump it to make Qee bigger | `56px` / `52px` (chat) |
| `--qee-launcher-face-size` | the size of Qee's face inside the corner-chat launcher (circle and `note`) | `52px` |
| `--qee-space-1/2/3` | spacing scale | `8/14/20px` |
| `--qee-font-mono` / `--qee-font-sans` | the two font stacks; these two only on the widget itself | mono / system sans |
| `--qee-font` | which stack the chrome uses | `var(--qee-font-mono)` |
| `--qee-divider` | the dashed hairline between header / messages / input (corner chat) | `1px dashed var(--qee-border)` |
| `--qee-panel-shadow` | the corner chat's drop shadow (soften + offset it for paper) | `0 12px 40px …` |

## Two reference themes (tokens only — no widget code)

**`terminal`** (the default — square, mono, dark): no overrides needed.

**`warm`** (paper, Sans, one colour family) — proves full styleability purely through tokens. Shown on the
corner chat with the note launcher (the same tokens work on `<qee-terminal>`):

```html
<qee-chat launcher="note" corner-fold="bottom-right" style="
  --qee-accent:#B0512A; --qee-fg:#3D2E24; --qee-dim:#7F6A59;
  --qee-bg:#FAF3E7; --qee-surface:#FFFBF2; --qee-border:#E9DCC6; --qee-pupil:#3D2E24;
  --qee-font:var(--qee-font-sans); --qee-radius:10px;
  --qee-launcher-surface:#FFFBF2; --qee-divider:1px dashed #D8C3A8;
  --qee-panel-shadow:0 16px 44px rgba(61,46,36,.18);
  --qee-launcher-shadow:3px 8px 16px rgba(61,46,36,.2);
"></qee-chat>
<script type="module" src="/widget.js"></script>
```

The accent is deliberately reserved for Qee's face and the source links; the send button is a compact icon,
not a big filled surface — the panel reads as a note, not a form.

## The corner chat — `<qee-chat>`

Same engine, a different face: a launcher button (Qee's face, 68 px by default — `--qee-launcher-size`)
that opens a floating panel bottom right (a full-width bottom-sheet on mobile). Drop it on any page — it uses the same bundle and the same
token API:

```html
<qee-chat></qee-chat>
<script type="module" src="/widget.js"></script>
```

Configure it per embedding with attributes (behaviour) — theme it with the same tokens as above (they
pierce this Shadow DOM too, so the `warm` set gives the corner chat the same warm look).

**The grammar: a discrete choice is an attribute, a stepless value is a CSS token.** So
`badge-corner` (one of four corners) is an attribute, while `--qee-badge-offset` (how far the dot sits
from it) is a token. This rule — not per-feature taste — decides how any new option is exposed.

| Attribute / token | What it does | Default |
|---|---|---|
| `lang` | the widget's language — chips, labels, the privacy line, and the server's lines about itself (rate limit, budget, outage). An answer or a refusal comes in the language of the question; this one decides where a question does not tell ("Prices?"). `en` and `de` are built in, a persona can add more; works on both skins | browser language |
| `page` | the one context field sent to `/api/ask` — nudges retrieval toward the matching site-note (no referrer, no history, no identity) | the current `location.pathname`, also on a single-page site |
| `freetext` | `false` hides the input row → **chips-only** mode: only curated, pre-warmed answers, zero model risk (flip to free text after your eval is green) — works on both skins | free text on |
| `sources-display` | `links` shows human titles (clickable only when the note carried a signed link), `paths` shows file paths, `none` hides the sources line — works on both skins | `links` (`<qee-terminal>` defaults to `paths`) |
| `tagline` | the small line under Qee's name (both skins) — set your own, or leave it for the localized default (`answers only from verified notes`) | localized default |
| `privacy` | the small privacy line under the input (both skins) — set your own, or `privacy=""` to hide it; otherwise the deployment's `THINQEE_PRIVACY_NOTE`, or the `privacy` line per language from `voice.yaml` | `Questions may be logged anonymously.` / `Fragen können anonym gespeichert werden.` |
| `site-chips` | URL of the per-page chips file (below) | `/site-chips.json` |
| `launcher` | `circle` = a round face button; `note` = a crisp post-it that morphs open into the panel | `circle` |
| `side` | which corner the launcher/panel sit in — `right` or `left` | `right` |
| `corner-fold` | dog-ear one corner of the `note` launcher — `top-left`, `top-right`, `bottom-left`, `bottom-right`, or `none` | `none` |
| `badge-corner` | which corner the announce dot sits in — `top-left`, `top-right`, `bottom-left`, `bottom-right` | `top-right` |
| `draggable` | `"true"` lets the visitor drag the launcher; it snaps to the nearer edge and its position persists | off |
| `--qee-launcher-inset-x` / `-y` | distance of launcher/panel from the corner (tokens) | `20px` / `20px` |
| `--qee-launcher-tilt` | tilt of the `note` launcher — any degrees (`0deg` = straight, positive = right) | `-3deg` |
| `--qee-launcher-surface` / `--qee-launcher-radius` | background and corner radius of the `note` launcher | `--qee-surface` / `4px` (crisp) |
| `--qee-launcher-shadow` | drop shadow under the launcher (offset it downward for a paper feel) | `0 6px 20px …` |
| `--qee-badge-offset` | distance of the announce dot from its corner (stepless) | `4px` |
| `--qee-launcher-size` | the launcher button itself (same for `circle` and `note`; never below 48 px hit area) | `68px` |
| `--qee-panel-w` / `--qee-panel-h` | the open panel's size on desktop (the host sizes it; visitors don't resize) — the height is always capped to the visible viewport; mobile is always a full-width bottom-sheet | `384px` / `600px` |

**Badge vs. fold — the conflict rule.** The announce dot and the dog-ear both claim a corner. If you
set `badge-corner` to the **same** corner as `corner-fold`, the badge would land on the fold — so it
automatically moves to the horizontally opposite corner on the same edge (e.g. `corner-fold="top-right"`
with `badge-corner="top-right"` puts the dot at `top-left`). Pick different corners to avoid the dodge.

**Chips live in the knowledge base.** A suggested question is persona content — it only makes sense
for the persona answering it — so the engine ships none of its own. They come from `chips.yaml` next
to your notes: `en` and `de` are the terminal's opening chips, and `site` maps a page path to up to
three curated questions plus an announce flag. `announce: true` is the **only** thing that lights
Qee's `attention` face + a badge dot, and only once per browser session:

```yaml
# knowledge/chips.yaml
en:
  - "How do you run refinement?"
  - "What are you like to work with?"
site:
  "/pricing":
    chips: ["What does the plan include?", "Is there a free tier?"]
    announce: true
  "/contact":
    chips: ["How do I book a call?"]
    announce: false
```

Pick chips your notes actually cover — a chip that leads to "not in my notes" is a broken promise on
the front page. A deployment can override the terminal chips with `THINQEE_CHIPS_EN` / `THINQEE_CHIPS_DE`
(comma-separated), or point `THINQEE_SITE_CHIPS` at its own JSON file. A persona with no chips gets a
plain free-text box, which is the honest fallback.

A curated `announce: true` is the **only** thing that makes Qee wave (`attention` + badge), and only once
per session. Qee is strictly reactive: it **never** watches what a visitor types or scrolls on the page,
and never pipes page behaviour into an expression — an anti-Clippy privacy boundary, not a missing
feature. `announce: false` still shows the page's chips, just without the entrance.

**Cached answers say so.** The same question gets the same instant answer from the server's cache; the
widget marks it with a small `cache ✓` tag next to the verdict badge and Qee plays a wink — so the
instant repeat reads as a feature, not a glitch. The tag's copy is themable per language via the
persona's `voice.yaml` `ui:` key `cached`. A "helpful" vote flashes `happy` (arc eyes + grin).

**Follow-ups keep context (`<qee-chat>`).** The corner chat carries the last **3** turns of the
conversation with each question, so a follow-up that only makes sense in context — "why?", "and on a
site I don't control?", "what about that one?" — is resolved to a standalone question on the server
before it is routed and answered. The transcript lives **only in the browser tab's memory**: it is
sent with the request, never stored, never an identity (it is cleared on reload, and it is *not* one of
the two persisted values below). It is used only to reformulate the question — an answer is still
grounded in signed notes and cited, exactly as a first turn. When a follow-up **is** rewritten, the
panel shows a small `understood as: <the standalone question>` line so a wrong resolution is visible,
not silent (its label is the `understood` `ui:` key, themable per language via `voice.yaml`). The
full-panel `<qee-terminal>` is single-shot and sends no history.

**App context — `context` (custom & native embedders).** `POST /api/ask` accepts an optional
`context` string: free-form "where the user is" (the doc section, the app screen or state, the selected
thing). Like `history`, it is used **only to sharpen the question** before it is routed — it is *never*
a fact the answer may draw on, so cite-or-abstain from signed notes is unchanged. It differs from
`page`: `page` nudges retrieval toward a matching site-note; `context` feeds the follow-up resolver.
Two consequences to know: a request **with** `context` costs one extra (cheap) resolver call — it is
opt-in, not on by default; and two requests with **different** `context` get **separate** cache entries
(different context is a different intent). **⚠️ Do not put personal data in `context`.** It is sent to
your configured model endpoint as background for the rewriter; the engine treats it as opaque, keeps no
session, and stores nothing — but *what you place in it is your responsibility*. Keep it to
non-personal app state (a page id, a screen name, a public entity), never a user's identity or private
details. The stock widget does not set `context` today (an attribute for it is parked); custom
pages and native clients set it directly on the contract (see [`native-clients.md`](native-clients.md)).

**Source links are interceptable.** A click on a source link is delegated on the element and dispatches a
cancelable `qee:source` event (`detail: {href, title}`) before opening — a host app (e.g. a WebView) can
`preventDefault()` it and route the link itself; in a normal browser it opens in a new tab.

**Dictation:** there is deliberately **no** microphone button — the Web Speech API sends audio to a
third-party server in Chrome and is unsupported in Firefox. On mobile, use your keyboard's built-in
dictation (the mic on the on-screen keyboard) — it is free, private, and works in the input like any text.

## Notes

- **Accessibility:** the answer area is a `role="log"` live region; chips are real `<button>`s; the input
  has a label and visible focus rings. The face is `aria-hidden`: whatever it expresses also stands in the
  tag above the answer. Labels, tags and names come in the widget's language, and an answer is marked with
  its own, so a screen reader pronounces it right. The corner chat's panel is a `role="dialog" aria-modal`
  with a focus trap; `Escape` closes it and focus returns to the launcher. Every theme on this page and in
  the studio keeps text at 4.5:1 or better; if you pick your own colours, the studio shows you theirs.
- **Motion:** `prefers-reduced-motion` disables the face's transitions and gaze, and collapses the corner
  chat's open/close morph to a short fade (no scale travel); states still change.
- **Mobile:** the corner chat opens as a full-width bottom-sheet — safe-area aware, height bound to the
  visible viewport so the on-screen keyboard never hides the input, with the page behind it scroll-locked.
- **Formatting:** code and bold text from your notes look like that in an answer. Everything else stays text.
  That includes a link, because the model could make up where it leads. Put yours in the `href` of the note, and
  the source under the answer leads there (`sources-display="links"`). A Mermaid diagram shows as its source,
  because drawing it would take another project's code in your page.
- **Native / WebView apps:** embed the widget in a WebView, or build a native client against the same
  `POST /api/ask` contract — see [`native-clients.md`](native-clients.md).
- **Draggable launcher:** with `draggable="true"`, the launcher's position is stored locally
  (`localStorage`) as a UI preference only — no personal data, never sent to the server.
- **AI disclosure (EU AI Act Art. 50):** before the first interaction both skins show a small notice
  line — *"You're talking to an AI — answers come only from signed notes."* (DE built-in too; the
  widget's language decides). It appears once per browsing session: the terminal shows it on load, the
  corner chat at the top of the thread when the panel first opens. It is **default-active and never
  silent** — a deployment may reword it (`voice.yaml ui: → ai_notice`, or `THINQEE_AI_NOTICE`), but an
  empty override falls back to the engine copy. It inherits the muted chrome styling (`--qee-dim`).
  "Are you a real person?" gets the same line for an answer. Every answer the model wrote is also marked for
  machines, with `digitalSourceType` from schema.org.
- **Local storage, in full:** the only three things the widget stores are that launcher position
  (`localStorage`, above), a per-page "already announced this session" marker (`sessionStorage`,
  key `qee-announced:<page>`) so a curated page waves at most once per session, and the AI-disclosure
  marker (`sessionStorage`, key `qee-ai-noticed`) so the legally required notice shows once per session
  instead of on every page. None of them is personal data and none is sent to the server.
- **Regenerating:** the face is generated from `faces.json`. After changing it (or the widget sources),
  run `thinqee face build-widget` to re-assemble the bundle (a test fails if it is stale). The served
  `/widget.js` carries an ETag over both the face and the bundle, so a face change or a deploy busts caches.
