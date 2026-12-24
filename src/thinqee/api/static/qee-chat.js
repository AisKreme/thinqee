/* qee-chat.js — the corner-chat skin as a Shadow-DOM custom element. Like the terminal skin it consumes
   the shared core ONLY through the QeeCore interface (protocol + mountFace + localize + fill + marked); the core
   is never touched (the Q4.4 seam). All DOM is scoped to this.shadowRoot. The face block is injected
   between the markers below by `thinqee face build-widget` and reused twice (launcher + panel header). */
(function () {
  const { protocol, mountFace, localize, fill, marked } = QeeCore;
  const PANEL_OFF = "translateY(12px) scale(.96)";   // the open/close morph's away-state (rise + slight scale)

  const CSS = `
:host {
  /* The token API. The widget reads --qee-* and never sets it here: what :host declares wins over what it
     inherits, and a site that themes itself on :root would not reach the widget. So everything below reads
     --_*, which is the site's token or the default. The two font stacks are the exception: a site's
     --qee-font can point to one of them. */
  --qee-font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --qee-font-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --_accent: var(--qee-accent, var(--_face-accent)); --_pupil: var(--qee-pupil, var(--_face-pupil));
  --_fg: var(--qee-fg, #d7e0ea); --_dim: var(--qee-dim, #7d8b9c);
  --_bg: var(--qee-bg, #0b0f14); --_surface: var(--qee-surface, #121821); --_border: var(--qee-border, #223042);
  --_msg-bg: var(--qee-msg-bg, var(--_surface)); --_msg-fg: var(--qee-msg-fg, var(--_fg));
  --_font: var(--qee-font, var(--qee-font-mono));
  --_radius: var(--qee-radius, 10px);
  --_space-1: var(--qee-space-1, 8px); --_space-2: var(--qee-space-2, 12px); --_space-3: var(--qee-space-3, 18px);
  --_divider: var(--qee-divider, 1px dashed var(--_border));                 /* a hairline, inset from the sides */
  --_panel-shadow: var(--qee-panel-shadow, 0 12px 40px rgba(0,0,0,.4));      /* lifts the panel off the page */
  --_panel-w: var(--qee-panel-w, 384px); --_panel-h: var(--qee-panel-h, 600px);  /* capped to the viewport below */
  --_face-size: var(--qee-face-size, 52px);                                  /* the face in the panel header */
  /* corner placement and the look of the launcher */
  --_launcher-inset-x: var(--qee-launcher-inset-x, 20px); --_launcher-inset-y: var(--qee-launcher-inset-y, 20px);
  --_launcher-size: var(--qee-launcher-size, 68px);                          /* the same for circle and note */
  --_launcher-face-size: var(--qee-launcher-face-size, 52px);                /* the same for circle and note */
  --_launcher-surface: var(--qee-launcher-surface, var(--_surface));
  --_launcher-shadow: var(--qee-launcher-shadow, 0 6px 20px rgba(0,0,0,.28));
  --_launcher-tilt: var(--qee-launcher-tilt, -3deg);
  --_launcher-radius: var(--qee-launcher-radius, 4px);                       /* crisp paper */
  --_badge-offset: var(--qee-badge-offset, 4px);                             /* of the dot from its corner */
  font-family: var(--_font); color: var(--_fg);
}
/* The face has no defaults of its own here: it wears what the widget around it wears. */
.qee-face { --qee-accent: var(--_accent); --qee-pupil: var(--_pupil); --qee-bg: var(--_bg); }
* { box-sizing: border-box; }
.qee-sr { position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap; }

/* --- launcher (closed state): Qee's face as a round button, ~56px --- */
.launcher { position: fixed; z-index: 2147483000;
  right: calc(var(--_launcher-inset-x) + env(safe-area-inset-right, 0px));
  bottom: calc(var(--_launcher-inset-y) + env(safe-area-inset-bottom, 0px));
  width: var(--_launcher-size); height: var(--_launcher-size);
  min-width: 48px; min-height: 48px; padding: 5px;
  border-radius: 999px; border: 1px solid var(--_border); background: var(--_surface);
  cursor: pointer; box-shadow: var(--_launcher-shadow); display: grid; place-items: center;
  touch-action: none; transition: opacity .18s ease; }   /* crossfade with the panel morph */
.launcher:hover { border-color: var(--_accent); }
/* ONE face-size for both launcher shapes (a fixed length, capped so it never overflows a shrunk button) */
.launcher .qee-face { width: min(var(--_launcher-face-size), 86%); height: auto; }
/* Addendum B / Q5.1: the post-it "note" launcher — a crisp tilted rectangle; the face IS the content and
   fills most of it (~82%), so Qee reads clearly at launcher size. */
.launcher.note { width: var(--_launcher-size); height: var(--_launcher-size); padding: 6px;
  border-radius: var(--_launcher-radius); background: var(--_launcher-surface);
  transform: rotate(var(--_launcher-tilt));
  box-shadow: var(--_launcher-shadow); }
/* Addendum D1 / Q5: the dog-ear — a folded corner on any of the four corners of the note launcher
   (the "back" of the paper + its little inset shadow), corner-appropriate clip-path per class. */
.launcher.fold-top-left::after, .launcher.fold-top-right::after,
.launcher.fold-bottom-left::after, .launcher.fold-bottom-right::after { content: ""; position: absolute;
  width: 15px; height: 15px; background: var(--_bg); box-shadow: -1px -1px 2px rgba(0,0,0,.18) inset; }
.launcher.fold-top-left::after { top: 0; left: 0; clip-path: polygon(0 0, 100% 0, 0 100%);
  border-top-left-radius: var(--_launcher-radius); }
.launcher.fold-top-right::after { top: 0; right: 0; clip-path: polygon(0 0, 100% 0, 100% 100%);
  border-top-right-radius: var(--_launcher-radius); }
.launcher.fold-bottom-left::after { bottom: 0; left: 0; clip-path: polygon(0 0, 0 100%, 100% 100%);
  border-bottom-left-radius: var(--_launcher-radius); }
.launcher.fold-bottom-right::after { bottom: 0; right: 0; clip-path: polygon(100% 0, 0 100%, 100% 100%);
  border-bottom-right-radius: var(--_launcher-radius); }
/* Addendum D2: while dragging, the launcher lifts off the page (transform set inline, transform-only). */
.launcher.dragging { box-shadow: 0 14px 34px rgba(0,0,0,.4); cursor: grabbing; }
/* left-side placement (Addendum C1) — mirror the corner insets */
.launcher.side-left, .panel.side-left { right: auto;
  left: calc(var(--_launcher-inset-x) + env(safe-area-inset-left, 0px)); }
/* the announce dot — placed in one of four corners (badge-corner) at a stepless offset (token) */
.badge { position: absolute; width: 12px; height: 12px; border-radius: 999px;
  background: var(--_accent); border: 2px solid var(--_surface); }
.badge.bc-top-left { top: var(--_badge-offset); left: var(--_badge-offset); }
.badge.bc-top-right { top: var(--_badge-offset); right: var(--_badge-offset); }
.badge.bc-bottom-left { bottom: var(--_badge-offset); left: var(--_badge-offset); }
.badge.bc-bottom-right { bottom: var(--_badge-offset); right: var(--_badge-offset); }
.badge[hidden] { display: none; }

/* --- panel (open state): bottom-right card; mobile = full-width bottom-sheet --- */
.panel { position: fixed; z-index: 2147483000; display: flex; flex-direction: column;
  right: calc(var(--_launcher-inset-x) + env(safe-area-inset-right, 0px));
  bottom: calc(var(--_launcher-inset-y) + env(safe-area-inset-bottom, 0px));
  width: min(var(--_panel-w), calc(100vw - 32px));
  /* height is always capped to the visible viewport so a fixed px (host or studio slider) never overflows a
     short screen; dvh follows mobile browser-UI/keyboard changes, with a vh fallback (Q5.5, researched). */
  max-height: min(var(--_panel-h), calc(100vh - 40px));
  max-height: min(var(--_panel-h), calc(100dvh - 40px));
  background: var(--_bg); border: 1px solid var(--_border);
  border-radius: var(--_radius); box-shadow: var(--_panel-shadow); overflow: hidden;
  /* No-flicker: the panel rests on its OWN compositing layer (translateZ) so a child's hover repaint
     never re-rasters the rounded clip + shadow. The morph transition is applied ONLY while `.animating`
     (open/close) — no permanent transition to churn. The morph FLIP transform is set inline (see JS),
     the morph rises/fades from the anchored corner (transform-origin below). */
  transform-origin: bottom right; transform: translateZ(0); }
.panel.side-left { transform-origin: bottom left; }
.panel.animating { transition: transform .22s cubic-bezier(.2,.8,.2,1), opacity .16s ease; }
.panel[hidden] { display: none; }
.phead { position: relative; display: flex; align-items: center; gap: var(--_space-2);
  padding: var(--_space-2) 16px; }
/* dashed hairline with side margin (the "note" divider, not a full-width form rule) */
.phead::after { content: ""; position: absolute; left: 16px; right: 16px; bottom: 0;
  border-bottom: var(--_divider); }
.phead .qee-face { width: var(--_face-size); height: auto; max-height: 46px; flex: 0 0 auto; }
.htext { display: flex; flex-direction: column; gap: 1px; flex: 1; min-width: 0; }
.wordmark { font-size: 14px; font-weight: 600; letter-spacing: .3px; }
.subline { color: var(--_dim); font-size: 11px; line-height: 1.3; }
.close { margin-left: auto; background: none; border: 0; color: var(--_dim); cursor: pointer;
  font-size: 20px; line-height: 1; width: 32px; height: 32px; border-radius: var(--_radius); flex: 0 0 auto; }
.close:hover { color: var(--_fg); background: var(--_surface); }
/* the suggested-question chips live at the TOP of the scrollable message flow, so they scroll away as
   the conversation grows (Q5.4) — no fixed block squishing the reading area */
.chips { display: flex; flex-wrap: wrap; gap: var(--_space-1); margin-bottom: var(--_space-1); }
.chips:empty { display: none; }
.chip, .send { font: inherit; cursor: pointer; }
.chip { background: transparent; color: var(--_fg); border: 1px solid var(--_border);
  border-radius: var(--_radius); padding: 7px 12px; font-size: 14px; line-height: 1.3; min-height: 36px; }
.chip:hover { border-color: var(--_accent); }
.msgs { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  padding: var(--_space-2) 16px; display: flex; flex-direction: column; gap: var(--_space-2);
  scrollbar-width: thin; scrollbar-color: var(--_border) transparent; }
/* a native-feeling, theme-coloured scrollbar (not the white OS bar) — works in dark + warm */
.msgs::-webkit-scrollbar { width: 10px; }
.msgs::-webkit-scrollbar-thumb { background: var(--_border); border-radius: 999px;
  border: 3px solid transparent; background-clip: padding-box; }
.msgs::-webkit-scrollbar-thumb:hover { background: var(--_dim); }
.msgs::-webkit-scrollbar-track { background: transparent; }
.q, .card { overflow-wrap: anywhere; }  /* a long address or compound would be cut off at the edge */
.q { align-self: flex-end; background: var(--_surface); color: var(--_fg);
  border-radius: var(--_radius); padding: 8px 12px; font-size: 14px; max-width: 85%; }
.card { background: var(--_msg-bg); color: var(--_msg-fg); border: 1px solid var(--_border);
  border-radius: var(--_radius); padding: var(--_space-2) 14px; max-width: 95%; }
.badge-v { font-size: 11px; text-transform: uppercase; letter-spacing: .5px; padding: 2px 8px;
  border-radius: var(--_radius); border: 1px solid var(--_border); color: var(--_dim); }
/* the cache tag (Q24): a cached answer says so — same instant answer, now with a reason + a wink */
.cache { font-size: 11px; color: var(--_dim); margin-left: 8px; }
.understood { margin: 8px 0 0; color: var(--_dim); font-size: 12px; font-style: italic; }
.answer { margin: 8px 0 0; white-space: pre-wrap; line-height: 1.5; font-size: 14px; }
.meta { margin-top: 10px; color: var(--_dim); font-size: 12px;
  border-top: var(--_divider); padding-top: 8px; }
.meta:empty { display: none; }
.meta a, .src { color: var(--_accent); }
a.src { cursor: pointer; }
.mailto { color: var(--_accent); text-decoration: none; display: inline-block; padding: 5px 0; }
/* feedback (Q16): a discreet stroke-glyph row — a letter to the owner, not a score */
.fb { margin-top: 4px; display: flex; align-items: center; gap: 2px; }
.fb-b { display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0;
  background: none; border: 0; cursor: pointer; color: var(--_dim); border-radius: 4px; }
.fb-b:not([aria-disabled]):hover { color: var(--_accent); }
.fb-b[aria-disabled] { opacity: .4; cursor: default; }
/* a stroke chevron drawn with two borders (no SVG, no emoji): up = helpful, down = not helpful */
.fb-i { display: inline-block; width: 7px; height: 7px; border-right: 2px solid currentColor;
  border-bottom: 2px solid currentColor; }
.fb-i.up { transform: rotate(-135deg); margin-top: 3px; }
.fb-i.down { transform: rotate(45deg); margin-bottom: 3px; }
.fb-q { color: var(--_dim); font-size: 12px; margin-right: 6px; }
.fb-msg { color: var(--_dim); font-size: 12px; margin-left: 6px; }
form { position: relative; display: flex; gap: var(--_space-1); padding: var(--_space-2) 16px;
  padding-bottom: calc(var(--_space-2) + env(safe-area-inset-bottom, 0px)); }
form::before { content: ""; position: absolute; left: 16px; right: 16px; top: 0;
  border-top: var(--_divider); }
form[hidden] { display: none; }
/* the input text matches the message text (14px) for a consistent scale — not larger than the chat */
input[type=text] { flex: 1; min-width: 0; background: var(--_surface); color: var(--_fg);
  border: 1px solid var(--_border); border-radius: var(--_radius);
  padding: 9px 12px; font: inherit; font-size: 14px; min-height: 40px; }
::placeholder { color: var(--_dim); opacity: 1; }
/* compact square send: the accent belongs to Qee + source links, not this button's whole surface */
.send { flex: 0 0 auto; width: 40px; height: 40px; display: grid; place-items: center;
  background: var(--_surface); color: var(--_accent); border: 1px solid var(--_border);
  border-radius: var(--_radius); font-size: 16px; line-height: 1; }
.send:hover { border-color: var(--_accent); }
.privacy { margin: 0; padding: 0 16px var(--_space-2); color: var(--_dim); font-size: 11px; }
.privacy[hidden] { display: none; }
/* EU AI Act Art. 50 first-contact disclosure — first thing in the thread, once per browsing
   session (sessionStorage "qee-ai-noticed", marked seen when the panel first opens). */
.ai-note { margin: 0 0 var(--_space-2); color: var(--_dim); font-size: 11px; }
.ai-note[hidden] { display: none; }
:focus-visible { outline: 2px solid var(--_accent); outline-offset: 2px; }
input[type=text]:focus-visible { outline: 2px solid transparent; border-color: var(--_accent); }  /* drawn in forced colors */
.thinking::after { content: "▍"; animation: qee-cursor 1s steps(2) infinite; }
@keyframes qee-cursor { 50% { opacity: 0; } }
pre.mermaid { background: var(--_bg); padding: 10px; border-radius: 8px; overflow-x: auto; }
@media (max-width: 480px) {
  /* full-width bottom-sheet; height bound to the visible viewport so the keyboard can't hide the input.
     A bottom-sheet is edge-to-edge regardless of side — the .panel.side-left selector here matches the
     left-placement rule's specificity so the sheet never inherits a left inset (was offsetting it right). */
  .panel, .panel.side-left { right: 0; left: 0; bottom: 0; width: 100vw; max-width: 100vw;
    max-height: min(88dvh, var(--qee-vvh, 88dvh)); border-radius: var(--_radius) var(--_radius) 0 0;
    transform-origin: bottom center; }
}
@media (pointer: coarse) {  /* room for a finger; into smaller text than 16px iOS zooms the page */
  .chip, .send, input[type=text] { min-height: 44px; }
  input[type=text] { font-size: 16px; }
  .send, .close { width: 44px; height: 44px; }
  .fb-b { width: 44px; height: 44px; }
}
@media (prefers-reduced-motion: reduce) {
  .thinking::after { animation: none; }
  /* no scale travel — the morph collapses to a short fade; drag snaps without animation/lift */
  .panel.animating { transition: opacity .12s ease; }
  .launcher.dragging { transform: none; }
}
`;

  // The face block (svg + qee-CSS + #qee-spec) is baked in from faces.json — never hand-edited. It is
  // used TWICE below (launcher + header); mountFace scopes its queries to each container, so each half
  // drives its own copy with no core change.
  const FACE = `<!-- qee:begin --><!-- qee:end -->`;

  const HTML = `<style>${CSS}</style>
<button class="launcher" type="button" aria-haspopup="dialog" aria-expanded="false" aria-label="open chat" data-qee-label="open">
  ${FACE}<span class="badge" hidden></span>
</button>
<div class="panel" role="dialog" aria-modal="true" aria-labelledby="qee-name" hidden>
  <div class="phead"><span class="hface">${FACE}</span>
    <span class="htext"><span class="wordmark" id="qee-name">…</span><span class="subline"></span></span>
    <button class="close" type="button" aria-label="close chat" data-qee-label="close">&times;</button></div>
  <div class="msgs" role="log" aria-live="polite" aria-atomic="false">
    <p class="ai-note" hidden></p>
    <div class="chips" role="group" aria-label="suggested questions" data-qee-label="suggested"></div>
  </div>
  <form autocomplete="off">
    <label class="qee-sr" for="qee-cq" data-qee-label="question">Your question</label>
    <input id="qee-cq" type="text" maxlength="500" placeholder="ask a question…" />
    <button class="send" type="submit" aria-label="send" data-qee-label="send"><span aria-hidden="true">↑</span></button>
  </form>
  <p class="privacy"></p>
</div>`;

  // English is the only built-in string set — an offline fallback. Every other language (including
  // German) arrives from /api/config `strings`, keyed by language code; the engine JS carries no
  // German copy any more (Q20). A language the server does not know for falls back to this.
  const T = {
    en: { thinking: "thinking", err: "Connection hiccup — try again.",
      ask: "ask the real human →", send: "send", srcs: "sources", ph: "ask a question…",
      helpful: "helpful", unhelpful: "not helpful", thanks: "Thanks!", noted: "Noted — this goes to the owner.",
      fb_prompt: "Was this helpful?",
      cached: "cache ✓", tagline: "answers only from verified notes",
      understood: "understood as",
      ai_notice: "You're talking to an AI — answers come only from signed notes." },
  };
  const esc = (s) => String(s).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // The shared 4-corner vocabulary for `corner-fold` + `badge-corner`, and each corner's horizontal
  // twin (same top/bottom edge, flipped left/right) — used by the conflict rule.
  const CORNERS = new Set(["top-left", "top-right", "bottom-left", "bottom-right"]);
  const OPPOSITE_H = { "top-left": "top-right", "top-right": "top-left",
    "bottom-left": "bottom-right", "bottom-right": "bottom-left" };

  class QeeChat extends HTMLElement {
    // Asked for each time: a single-page site changes its address without loading the widget again.
    get _page() { return this.getAttribute("page") || location.pathname; }

    connectedCallback() {
      if (this._up) return;
      this._up = true;
      const root = this.attachShadow({ mode: "open" });
      fill(root, HTML);
      this._root = root;
      // language preference: an explicit `lang` attribute (host/studio) wins over the browser's
      // default, reduced to a 2-letter code. The actual language is chosen in _boot against the set
      // the server delivers; until then the built-in English fallback stands.
      this._langPref = (this.getAttribute("lang") || navigator.language || "en").toLowerCase().slice(0, 2);
      this._lang = this._langPref;
      this._t = T.en;
      // QD1: the last few (question, answer) turns, held in the browser only and sent with the next
      // ask so a follow-up ("why?", "and on mobile?") resolves. Never persisted, never an identity.
      this._history = [];
      this._freetext = this.getAttribute("freetext") !== "false";
      this._srcMode = (this.getAttribute("sources-display") || "links").toLowerCase();  // links|paths|none
      this._tagline = this.getAttribute("tagline");                    // Q5.1: per-embed tagline override
      this._privacy = this.getAttribute("privacy");                    // Q5.2: per-embed privacy note (""=hide)
      this._note = (this.getAttribute("launcher") || "circle").toLowerCase() === "note";
      this._left = (this.getAttribute("side") || "right").toLowerCase() === "left";
      // Q5: corner-fold + badge-corner share one 4-corner vocabulary (discrete → attribute).
      this._fold = CORNERS.has(this.getAttribute("corner-fold")) ? this.getAttribute("corner-fold") : "none";
      let bc = this.getAttribute("badge-corner");
      bc = CORNERS.has(bc) ? bc : "top-right";
      // Conflict rule: the badge must never sit on the folded corner — dodge to the horizontally
      // opposite corner (same edge). Documented in EMBEDDING.md so the auto-move never surprises.
      this._badgeCorner = this._fold === bc ? OPPOSITE_H[bc] : bc;
      this._draggable = this.getAttribute("draggable") === "true";                 // D2: chat-head drag
      if (this.hasAttribute("draggable")) this.draggable = false;                  // kill native DnD

      this._launcher = root.querySelector(".launcher");
      this._panel = root.querySelector(".panel");
      this._badge = root.querySelector(".badge");
      if (this._note) this._launcher.classList.add("note");            // Addendum B: post-it launcher
      if (this._fold !== "none") this._launcher.classList.add("fold-" + this._fold);
      this._badge.classList.add("bc-" + this._badgeCorner);            // Q5: placed corner + conflict-dodged
      this._applySide(this._left ? "left" : "right");
      // Two faces, one state fan: the launcher mirrors state while closed, the header while open.
      const lf = mountFace(root.querySelector(".launcher"));
      const hf = mountFace(root.querySelector(".hface"));
      const each = (fn) => [lf, hf].forEach(fn);
      this.face = {
        state: (n) => each((f) => f.state(n)),
        wink: () => each((f) => f.wink()),
        acknowledge: () => each((f) => f.acknowledge()),
        happy: () => each((f) => f.happy()),
        reactToVerdict: (d) => each((f) => f.reactToVerdict(d)),
        destroy: () => each((f) => f.destroy()),
      };

      this._launcher.addEventListener("click", () => { if (this._wasDrag) { this._wasDrag = false; return; } this._toggle(); });
      if (this._draggable) { this._restorePos(); this._setupDrag(); }
      root.querySelector(".close").addEventListener("click", () => this._close());
      root.querySelector("form").addEventListener("submit", (e) => {
        e.preventDefault();
        const v = root.querySelector("#qee-cq").value.trim();
        if (v) { root.querySelector("#qee-cq").value = ""; this._submit(v); }
      });
      // Focus trap + Escape while the dialog is open.
      this._panel.addEventListener("keydown", (e) => this._trap(e));
      // Delegated, interceptable source clicks (Addendum A cond.3 / WebView cond. Addendum C2).
      root.addEventListener("click", (e) => this._onSourceClick(e));

      this._boot();
    }

    async _boot() {
      const root = this._root, cfg = await protocol.config();
      this._cfg = cfg;
      // Pick the language from what the server actually speaks; merge its strings over the English
      // fallback so a missing key never renders blank.
      this._lang = (cfg.strings && cfg.strings[this._langPref]) ? this._langPref : "en";
      this._t = Object.assign({}, T.en, (cfg.strings && cfg.strings[this._lang]) || {});
      localize(root, this._t, this._lang);
      root.querySelector(".wordmark").textContent = cfg.persona_name;
      root.querySelector(".subline").textContent = this._tagline || this._t.tagline;
      // Art. 50 first-contact AI disclosure: rendered at the top of the thread so it is visible
      // before the first interaction; marked seen only when the panel actually opens (_open) —
      // a visitor who never opens the chat sees it on the next page instead.
      let aiSeen = null;
      try { aiSeen = sessionStorage.getItem("qee-ai-noticed"); } catch { /* private mode */ }
      if (!aiSeen) {
        const an = root.querySelector(".ai-note");
        an.textContent = this._t.ai_notice; an.hidden = false;
        this._aiNoticePending = true;
      }
      const priv = root.querySelector(".privacy");
      const note = this._privacy != null ? this._privacy : (this._t.privacy ?? cfg.privacy_note);
      priv.textContent = note; priv.hidden = !note;
      root.querySelector("#qee-cq").placeholder = this._t.ph;
      if (!this._freetext) root.querySelector("form").hidden = true;  // chips-only mode
      this._globalChips = (cfg.chips && cfg.chips[this._lang]) || (cfg.chips && cfg.chips.en) || [];
      await this._loadSiteChips();
      this._renderChips();
    }

    async _loadSiteChips() {
      this._siteChips = await protocol.siteChips(this.getAttribute("site-chips"));
      const entry = this._siteChips[this._page];
      if (entry && entry.announce) this._maybeAnnounce();
    }

    // The ONLY path that lights `attention`: a curated, signed site-chips entry, once per session.
    _maybeAnnounce() {
      let seen = null;
      try { seen = sessionStorage.getItem("qee-announced:" + this._page); } catch { /* private mode */ }
      if (seen) return;
      try { sessionStorage.setItem("qee-announced:" + this._page, "1"); } catch { /* ignore */ }
      this.face.state("attention");
      this._badge.hidden = false;
    }

    _renderChips() {
      const box = this._root.querySelector(".chips"), entry = (this._siteChips || {})[this._page];
      box.textContent = "";
      (entry && Array.isArray(entry.chips) ? entry.chips.slice(0, 3) : this._globalChips || []).forEach((c) => {
        const b = document.createElement("button");
        b.className = "chip"; b.type = "button"; b.textContent = c;
        b.addEventListener("click", () => { if (this._panel.hidden) this._open(); this._submit(c); });
        box.appendChild(b);
      });
    }

    _toggle() { this._panel.hidden ? this._open() : this._close(); }

    _reduce() { return matchMedia("(prefers-reduced-motion: reduce)").matches; }

    // Q5.4: a lightweight, fluid open/close — a short fade + rise/scale from the launcher corner
    // (transform-origin is set by CSS per side). Transform + opacity only → GPU, no layout, and (unlike the
    // old FLIP that scaled the whole panel from the tiny launcher rect) no content distortion / jank.
    _open() {
      clearTimeout(this._closeT);
      const p = this._panel;
      this._renderChips();  // the page may be another one by now
      p.hidden = false;
      this._launcher.style.opacity = "0";  // launcher crossfades out; the panel rises from its corner
      this._lockScroll();
      this._bindViewport();
      this._launcher.setAttribute("aria-expanded", "true");
      this._badge.hidden = true;
      this.face.state("idle");  // clear a pending `attention` once acknowledged
      if (this._aiNoticePending) {   // the disclosure is on screen now — that is the first contact
        this._aiNoticePending = false;
        try { sessionStorage.setItem("qee-ai-noticed", "1"); } catch { /* ignore */ }
      }
      if (this._reduce()) {
        p.style.transform = ""; p.style.opacity = "1";   // no travel — just fade in
      } else {
        p.style.transform = PANEL_OFF; p.style.opacity = "0";
        void p.offsetWidth;                              // flush the start state
        p.classList.add("animating");
        requestAnimationFrame(() => { p.style.transform = ""; p.style.opacity = "1"; });  // → rest (translateZ)
        this._closeT = setTimeout(() => {
          p.classList.remove("animating"); p.style.transition = ""; p.style.transform = ""; p.style.opacity = "";
        }, 240);
      }
      (this._freetext ? this._root.querySelector("#qee-cq")
        : this._root.querySelector(".close")).focus();
    }

    _close() {
      const p = this._panel;
      this._unbindViewport();
      this._unlockScroll();
      this._launcher.setAttribute("aria-expanded", "false");
      const finish = () => {
        p.hidden = true; p.classList.remove("animating");
        p.style.transition = ""; p.style.transform = ""; p.style.opacity = "";
        this._launcher.style.opacity = "";   // restore/crossfade the launcher back in
        this._launcher.focus();
      };
      clearTimeout(this._closeT);
      if (this._reduce()) {
        p.classList.add("animating"); p.style.opacity = "0";
        this._closeT = setTimeout(finish, 140);
        return;
      }
      p.classList.add("animating");
      requestAnimationFrame(() => { p.style.transform = PANEL_OFF; p.style.opacity = "0"; });  // fade + sink
      this._closeT = setTimeout(finish, 200);
    }

    // Addendum C1: keep the bottom-sheet inside the visible viewport when the on-screen keyboard opens.
    _bindViewport() {
      const vv = window.visualViewport;
      if (!vv) return;                                   // feature-detected — WebViews without it just skip
      this._vv = () => {
        this._panel.style.setProperty("--qee-vvh", vv.height + "px");
        const msgs = this._root.querySelector(".msgs");
        if (msgs) msgs.scrollTop = msgs.scrollHeight;
      };
      vv.addEventListener("resize", this._vv);
      vv.addEventListener("scroll", this._vv);
      this._vv();
    }

    _unbindViewport() {
      const vv = window.visualViewport;
      if (this._vv && vv) { vv.removeEventListener("resize", this._vv); vv.removeEventListener("scroll", this._vv); }
      this._vv = null;
      this._panel.style.removeProperty("--qee-vvh");
    }

    // Addendum C1: lock the page behind the open bottom-sheet (mobile only); restore on close/disconnect.
    _lockScroll() {
      if (!matchMedia("(max-width: 480px)").matches) return;
      this._htmlOverflow = document.documentElement.style.overflow;
      document.documentElement.style.overflow = "hidden";
    }

    _unlockScroll() {
      if (this._htmlOverflow === undefined) return;
      document.documentElement.style.overflow = this._htmlOverflow;
      this._htmlOverflow = undefined;
    }

    _applySide(side) {
      const left = side === "left";
      this._launcher.classList.toggle("side-left", left);
      this._panel.classList.toggle("side-left", left);
      this._side = side;
    }

    // Addendum D2: the "chat-head" drag. A tap still opens; a hold/drag moves the launcher and snaps it
    // to the nearer edge. Progressive enhancement — keyboard is unchanged; transform-only, no library.
    _setupDrag() {
      const el = this._launcher, reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
      let startX = 0, startY = 0, downT = 0, dragging = false, dx = 0, dy = 0, base = null;
      const onMove = (e) => {
        dx = e.clientX - startX; dy = e.clientY - startY;
        if (!dragging && (Math.hypot(dx, dy) > 8 || Date.now() - downT >= 250)) {
          dragging = true; base = el.getBoundingClientRect(); el.classList.add("dragging");
          if (!this._panel.hidden) this._close();
        }
        if (dragging) {
          el.style.transition = "none";
          el.style.transform = "translate(" + dx + "px," + dy + "px)" + (reduce ? "" : " scale(1.05)");
        }
      };
      const onUp = (e) => {
        el.removeEventListener("pointermove", onMove);
        try { el.releasePointerCapture(e.pointerId); } catch { /* already released */ }
        if (!dragging) return;                     // it was a tap → the click handler opens
        this._wasDrag = true;                      // suppress the synthetic click that follows a drag
        el.classList.remove("dragging");
        this._snap(base, dx, dy, reduce);
      };
      el.addEventListener("pointerdown", (e) => {
        if (e.button) return;
        startX = e.clientX; startY = e.clientY; downT = Date.now(); dragging = false; dx = dy = 0;
        try { el.setPointerCapture(e.pointerId); } catch { /* unsupported */ }
        el.addEventListener("pointermove", onMove);
        el.addEventListener("pointerup", onUp, { once: true });
      });
    }

    _setRestingPos(side, top) {
      const el = this._launcher, m = 12;         // keep a small margin inside the viewport (+ safe-area via CSS)
      const clamped = Math.max(m, Math.min(top, innerHeight - el.offsetHeight - m));
      el.style.bottom = "auto"; el.style.top = clamped + "px";
      if (side === "left") { el.style.left = ""; el.style.right = "auto"; }
      else { el.style.right = ""; el.style.left = "auto"; }
      this._applySide(side);
      return clamped;
    }

    _snap(base, dx, dy, reduce) {
      const el = this._launcher;
      const releaseLeft = base.left + dx, releaseTop = base.top + dy;   // where the finger let go
      const side = (releaseLeft + base.width / 2) < innerWidth / 2 ? "left" : "right";
      // Drop the drag transform BEFORE measuring, so the FLIP animates from the RELEASE point (not the
      // drag start). Commit the resting position, measure it clean, then translate back to the release
      // point and animate to zero.
      el.style.transition = "none";
      el.style.transform = "";
      const top = this._setRestingPos(side, releaseTop);
      this._savePos(side, top);
      const now = el.getBoundingClientRect();
      const cdx = releaseLeft - now.left, cdy = releaseTop - now.top;
      if (reduce) return;                                              // snap instantly
      el.style.transform = "translate(" + cdx.toFixed(1) + "px," + cdy.toFixed(1) + "px)";
      void el.offsetWidth;
      el.style.transition = "transform .2s ease";
      requestAnimationFrame(() => { el.style.transform = ""; });
      el.addEventListener("transitionend", () => { el.style.transition = ""; }, { once: true });
    }

    _savePos(side, top) {
      try { localStorage.setItem("qee-launcher-pos", JSON.stringify({ side, top })); } catch { /* ignore */ }
    }

    _restorePos() {
      let pos = null;
      try { pos = JSON.parse(localStorage.getItem("qee-launcher-pos") || "null"); } catch { pos = null; }
      if (pos && (pos.side === "left" || pos.side === "right")) this._setRestingPos(pos.side, pos.top);
    }

    disconnectedCallback() {
      this._unbindViewport();
      this._unlockScroll();
      if (this.face) this.face.destroy();
    }

    _trap(e) {
      if (e.key === "Escape") { e.stopPropagation(); this._close(); return; }
      if (e.key !== "Tab") return;
      const f = [...this._panel.querySelectorAll("button, [href], input, [tabindex]:not([tabindex='-1'])")]
        .filter((el) => !el.hidden && el.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1], active = this._root.activeElement;
      if (e.shiftKey && active === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
    }

    _onSourceClick(e) {
      const a = e.target.closest("a[data-qee-src]");
      if (!a) return;
      e.preventDefault();  // we control navigation, so a host (e.g. a WebView) can intercept it
      const handled = !this.dispatchEvent(new CustomEvent("qee:source",
        { detail: { href: a.href, title: a.textContent }, bubbles: true, composed: true, cancelable: true }));
      if (!handled) window.open(a.href, "_blank", "noopener");
    }

    async _submit(question) {
      const root = this._root, t = this._t, page = this._page, msgs = root.querySelector(".msgs");
      msgs.insertAdjacentHTML("beforeend", `<div class="q">${esc(question)}</div>`);
      const card = document.createElement("div");
      card.className = "card";
      card.innerHTML = `<span class="answer thinking">${esc(t.thinking)}</span>`;
      msgs.appendChild(card);
      msgs.scrollTop = msgs.scrollHeight;
      this.face.state("thinking");
      let data;
      try {
        // Send the PRIOR turns (not yet this one) so a follow-up resolves server-side.
        data = await protocol.ask({ question, page, lang: this._lang,
          history: this._history });
      } catch {
        card.innerHTML = this._cardBody({ answer: t.err, verdict: "error" });
        this.face.state("error");
        return;
      }
      card.innerHTML = this._cardBody(data);
      this.face.reactToVerdict(data);
      this._wireFeedback(card, data, page);
      // Remember this turn (capped at 3) for the next follow-up. Store the RESOLVED question so a
      // second-hop coreference has clean context; `resolved_question` == question when nothing changed.
      // "Too many requests" was no turn, and a longer one than the server takes would end the talk.
      if (["answer", "decline", "no_coverage"].includes(data.verdict)) {
        this._history.push({ q: (data.resolved_question || question).slice(0, 500), a: data.answer.slice(0, 2000) });
        if (this._history.length > 3) this._history.shift();
      }
      msgs.scrollTop = msgs.scrollHeight;
    }

    // One feedback bit per answered card (Q16). Stroke glyphs only, no free-text; one vote then dead.
    // `d` is the ask response: for a rewritten follow-up the feedback carries the RESOLVED question (so
    // the server's cache key matches) and the `rewritten` bit (QD1).
    _wireFeedback(scope, d, page) {
      const row = scope.querySelector("[data-qee-fb]");
      if (!row) return;
      let voted = false;
      const vote = (signal) => {
        if (voted) return;
        voted = true;
        // Not `disabled`: whoever pressed it with the keyboard would lose their place on the page.
        row.querySelectorAll(".fb-b").forEach((b) => b.setAttribute("aria-disabled", "true"));
        protocol.feedback({ question: d.resolved_question || d.question, signal,
          page, lang: this._lang, rewritten: !!d.rewritten });
        row.querySelector("[data-fb-msg]").textContent = signal === "up" ? this._t.thanks : this._t.noted;
        signal === "up" ? this.face.happy() : this.face.acknowledge();
      };
      row.querySelectorAll(".fb-b").forEach(
        (b) => b.addEventListener("click", () => vote(b.getAttribute("data-fb"))));
    }

    _cardBody(d) {
      // A cache hit is not hidden, it's explained: the same question gets the same instant answer,
      // and the tag (+ the wink the core plays) says why (Q24).
      const badge = `<span class="badge-v">${esc(this._t[d.verdict] || d.verdict)}</span>`
        + (d.cached ? `<span class="cache">${esc(this._t.cached)}</span>` : "");
      // QD1 transparency: when a follow-up was rewritten, show what it was understood as — so a wrong
      // resolution is visible, not silent. Only on a rewrite; escaped like all visitor-derived text.
      const understood = d.rewritten && d.resolved_question
        ? `<div class="understood">${esc(this._t.understood)}: ${esc(d.resolved_question)}</div>` : "";
      const mailto = this._cfg && this._cfg.mailto
        ? `<a class="mailto" href="mailto:${esc(this._cfg.mailto)}">${esc(this._t.ask)}</a>` : "";
      // A feedback row only on a real answer (not decline/no_coverage/error). Stroke chevrons, wired
      // in _wireFeedback (no inline handlers). The micro-copy is set via textContent, never innerHTML.
      const fb = d.verdict === "answer" ? `<div class="fb" data-qee-fb>
        <span class="fb-q">${esc(this._t.fb_prompt)}</span>
        <button type="button" class="fb-b" data-fb="up" aria-label="${esc(this._t.helpful)}"><i class="fb-i up"></i></button>
        <button type="button" class="fb-b" data-fb="down" aria-label="${esc(this._t.unhelpful)}"><i class="fb-i down"></i></button>
        <span class="fb-msg" data-fb-msg></span></div>` : "";
      return `${badge}${understood}<div class="answer" lang="${esc(d.language || this._lang)}">${marked(d, this._body(d.answer))}</div>
        <div class="meta">${this._sources(d)}${mailto}</div>${fb}`;
    }

    // Addendum A: links-mode shows human titles; a source WITHOUT href renders as plain text (never a
    // dead link). paths-mode keeps the technical file paths (terminal's default carried over here too).
    _sources(d) {
      if (this._srcMode === "none") return "";           // Q5.1: hide the sources line entirely
      if (!d.sources || !d.sources.length) return "";
      let inner;
      if (this._srcMode === "paths") {
        inner = d.sources.map((s) => esc(s.path)).join(", ");
      } else {
        inner = d.sources.map((s) => s.href
          ? `<a class="src" data-qee-src href="${esc(s.href)}">${esc(s.title)}</a>`
          : `<span class="src">${esc(s.title)}</span>`).join(", ");
      }
      return `${esc(this._t.srcs)}: ${inner}<br>`;
    }

    // A diagram in an answer shows as its source. Drawing it would take another project's code in the
    // page of whoever embeds the widget.
    _body(text) {
      const parts = String(text).split(/```mermaid\n?/);
      if (parts.length === 1) return esc(text);
      let html = esc(parts[0]);
      for (let i = 1; i < parts.length; i++) {
        const [code, ...rest] = parts[i].split("```");
        html += `<pre class="mermaid">${esc(code)}</pre>` + esc(rest.join("```"));
      }
      return html;
    }
  }

  if (!customElements.get("qee-chat")) customElements.define("qee-chat", QeeChat);
})();
