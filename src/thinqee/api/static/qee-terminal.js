/* qee-terminal.js — the terminal skin as a Shadow-DOM custom element. It consumes the shared core ONLY
   through the QeeCore interface (protocol + mountFace + localize + fill + marked). All DOM is scoped to
   this.shadowRoot; nothing leaks in or out. The face block is injected between the markers below by
   `thinqee face build-widget`. */
(function () {
  const { protocol, mountFace, localize, fill, marked } = QeeCore;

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
  --_radius: var(--qee-radius, 12px);        /* of the panel; command elements stay squarer (terminal look) */
  --_space-1: var(--qee-space-1, 8px); --_space-2: var(--qee-space-2, 14px); --_space-3: var(--qee-space-3, 20px);
  --_face-size: var(--qee-face-size, 56px);  /* the face in the header */
  display: block; color: var(--_fg); font-family: var(--_font);
  background: var(--_bg); border: 1px solid var(--_border);
  border-radius: var(--_radius); overflow: hidden;
}
/* The face has no defaults of its own here: it wears what the widget around it wears. */
.qee-face { --qee-accent: var(--_accent); --qee-pupil: var(--_pupil); --qee-bg: var(--_bg); }
* { box-sizing: border-box; }
.qee-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.wrap { max-width: 640px; margin: 0 auto; display: flex; flex-direction: column; }
/* the terminal title bar: face · name · tagline, with three small square window marks */
.bar { display: flex; align-items: center; gap: var(--_space-2);
  padding: 12px var(--_space-3); border-bottom: 1px solid var(--_border); }
.bar .qee-face { width: var(--_face-size); height: auto; max-height: 46px; flex: 0 0 auto; }
.htext { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }
h1 { font-size: 14px; margin: 0; font-weight: 600; letter-spacing: .3px; }
.sub { color: var(--_dim); font-size: 11px; }
.dots { display: flex; gap: 5px; flex: 0 0 auto; }
.dots i { width: 8px; height: 8px; background: var(--_border); display: block; }
.body { display: flex; flex-direction: column; gap: var(--_space-2); padding: var(--_space-3); }
.chips { display: flex; flex-wrap: wrap; gap: var(--_space-1); }
.chip, .send { font: inherit; cursor: pointer; }
/* chips read as suggested commands: a leading caret, squared, never pills */
.chip { background: transparent; color: var(--_fg); border: 1px solid var(--_border);
  border-radius: 6px; padding: 8px 12px 8px 10px; font-size: 13px; line-height: 1.2; min-height: 38px; }
.chip::before { content: "> "; color: var(--_accent); }
.chip:hover { border-color: var(--_accent); }
form { display: flex; gap: var(--_space-1); }
form[hidden] { display: none; }
/* the prompt line: a real command line with a caret; the input is borderless inside it */
.prompt { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px;
  background: var(--_bg); border: 1px solid var(--_border); border-radius: 6px; padding: 0 12px; }
.prompt::before { content: ">"; color: var(--_accent); font-weight: 700; flex: 0 0 auto; }
.prompt:focus-within { border-color: var(--_accent); outline: 2px solid transparent; }  /* drawn in forced colors */
input[type=text] { flex: 1; min-width: 0; background: transparent; color: var(--_fg);
  border: 0; padding: 12px 0; font: inherit; font-size: 15px; }
input[type=text]:focus-visible { outline: none; }
::placeholder { color: var(--_dim); opacity: 1; }
/* the send is a compact enter key — the accent stays on Qee + links, not a big filled block */
.send { flex: 0 0 auto; width: 46px; display: grid; place-items: center;
  background: var(--_surface); color: var(--_accent); border: 1px solid var(--_border);
  border-radius: 6px; font-size: 17px; }
.send:hover { border-color: var(--_accent); }
:focus-visible { outline: 2px solid var(--_accent); outline-offset: 2px; }
/* the question, echoed like a command that has just been run */
.asked { color: var(--_dim); font-size: 13px; margin-bottom: var(--_space-1); overflow-wrap: anywhere; }
.asked::before { content: "> "; color: var(--_accent); }
/* the answer is an output block on an accent rail; the verdict is a mono [tag] */
.card { background: var(--_msg-bg); color: var(--_msg-fg); border: 1px solid var(--_border);
  border-left: 2px solid var(--_accent); border-radius: 6px; padding: var(--_space-2) 16px;
  overflow-wrap: anywhere; }  /* a long address or compound would be cut off at the edge */
.badge { font-family: var(--qee-font-mono); font-size: 11px; letter-spacing: .3px; color: var(--_dim); }
/* the cache tag (Q24): a cached answer says so — same instant answer, now with a reason + a wink */
.cache { font-family: var(--qee-font-mono); font-size: 11px; color: var(--_dim); margin-left: 8px; }
.answer { margin: 8px 0 0; white-space: pre-wrap; line-height: 1.5; font-size: 15px; }
.meta { margin-top: 12px; color: var(--_dim); font-size: 12px;
  border-top: 1px dashed var(--_border); padding-top: 10px; }
.meta:empty { display: none; }
.meta a, .src { color: var(--_accent); } a.src { cursor: pointer; }
.mailto { color: var(--_accent); text-decoration: none; display: inline-block; padding: 5px 0; }
.privacy { color: var(--_dim); font-size: 11px; margin: 0; }
.privacy[hidden] { display: none; }
/* EU AI Act Art. 50 first-contact disclosure — shown before the first interaction, once per
   browsing session (sessionStorage "qee-ai-noticed"). Same muted chrome as .privacy. */
.ai-note { color: var(--_dim); font-size: 11px; margin: 0 0 6px; }
.ai-note[hidden] { display: none; }
.thinking::after { content: "▍"; animation: qee-cursor 1s steps(2) infinite; }
@keyframes qee-cursor { 50% { opacity: 0; } }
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
pre.mermaid { background: var(--_bg); padding: 10px; border-radius: 6px; overflow-x: auto; }
@media (pointer: coarse) {  /* room for a finger; into smaller text than 16px iOS zooms the page */
  .chip, .send, input[type=text] { min-height: 44px; }
  input[type=text] { font-size: 16px; }
  .fb-b { width: 44px; height: 44px; }
}
@media (prefers-reduced-motion: reduce) { .thinking::after { animation: none; } }
`;

  // The face block (svg + qee-CSS + #qee-spec) is baked in here from faces.json — never hand-edited.
  const FACE = `<!-- qee:begin --><!-- qee:end -->`;

  const HTML = `<style>${CSS}</style>
<div class="wrap">
  <div class="bar">${FACE}
    <span class="htext"><h1 class="name">…</h1><span class="sub"></span></span>
    <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span></div>
  <div class="body">
    <p class="ai-note" hidden></p>
    <div class="chips" role="group" aria-label="suggested questions" data-qee-label="suggested"></div>
    <form autocomplete="off">
      <label class="qee-sr" for="qee-q" data-qee-label="question">Your question</label>
      <span class="prompt"><input id="qee-q" type="text" maxlength="500" placeholder="ask a question…" /></span>
      <button class="send" type="submit" aria-label="send" data-qee-label="send"><span aria-hidden="true">↵</span></button>
    </form>
    <div class="out" role="log" aria-live="polite" aria-atomic="false"></div>
    <p class="privacy"></p>
  </div>
</div>`;

  // English is the only built-in string set — an offline fallback. Every other language (including
  // German) arrives from /api/config `strings`, keyed by language code; the engine JS carries no
  // German copy any more (Q20). A language the server does not know for falls back to this.
  const T = {
    en: { thinking: "thinking", err: "Connection hiccup — try again.",
      ask: "ask the real human →", srcs: "sources", ph: "ask a question…",
      helpful: "helpful", unhelpful: "not helpful", thanks: "Thanks!", noted: "Noted — this goes to the owner.",
      fb_prompt: "Was this helpful?",
      cached: "cache ✓", tagline: "answers only from verified notes",
      ai_notice: "You're talking to an AI — answers come only from signed notes." },
  };
  const esc = (s) => String(s).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  class QeeTerminal extends HTMLElement {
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
      // Sources render as file paths by default here (the technical terminal look); an embedder may set
      // sources-display="links" (human titles) or "none" (hide the line) instead (Q4 Addendum A / Q5.1).
      this._srcMode = (this.getAttribute("sources-display") || "paths").toLowerCase();
      this._freetext = this.getAttribute("freetext") !== "false";   // Q5.1: chips-only parity with the chat
      this._tagline = this.getAttribute("tagline");                  // Q5.1: per-embed tagline override
      this._privacy = this.getAttribute("privacy");                  // Q5.2: per-embed privacy note (""=hide)
      this.face = mountFace(root);
      root.querySelector("form").addEventListener("submit", (e) => {
        e.preventDefault();
        const input = root.querySelector("#qee-q"), v = input.value.trim();
        if (v) { input.value = ""; this._submit(v); }
      });
      // Delegated, interceptable source clicks (only fires in sources-display="links" mode).
      root.addEventListener("click", (e) => {
        const a = e.target.closest("a[data-qee-src]");
        if (!a) return;
        e.preventDefault();
        const handled = !this.dispatchEvent(new CustomEvent("qee:source",
          { detail: { href: a.href, title: a.textContent }, bubbles: true, composed: true, cancelable: true }));
        if (!handled) window.open(a.href, "_blank", "noopener");
      });
      this._boot();
    }

    disconnectedCallback() {
      // Release the face's window pointermove listener + its rAF loop when the element is removed —
      // the chat skin already does this; without it a removed <qee-terminal> leaks both (Q6 review).
      if (this.face) this.face.destroy();
    }

    async _boot() {
      const root = this._root, cfg = await protocol.config();
      this._cfg = cfg;
      // Pick the language from what the server actually speaks; merge its strings over the English
      // fallback so a missing key never renders blank.
      this._lang = (cfg.strings && cfg.strings[this._langPref]) ? this._langPref : "en";
      this._t = Object.assign({}, T.en, (cfg.strings && cfg.strings[this._lang]) || {});
      localize(root, this._t, this._lang);
      root.querySelector(".name").textContent = cfg.persona_name;
      root.querySelector(".sub").textContent = this._tagline || this._t.tagline;
      // Art. 50 first-contact AI disclosure: visible before the first interaction, once per browsing
      // session. The terminal is inline-visible on load, so rendering it counts as first contact.
      let aiSeen = null;
      try { aiSeen = sessionStorage.getItem("qee-ai-noticed"); } catch { /* private mode */ }
      if (!aiSeen) {
        const an = root.querySelector(".ai-note");
        an.textContent = this._t.ai_notice; an.hidden = false;
        try { sessionStorage.setItem("qee-ai-noticed", "1"); } catch { /* ignore */ }
      }
      root.querySelector("#qee-q").placeholder = this._t.ph;
      const priv = root.querySelector(".privacy");
      const note = this._privacy != null ? this._privacy : (this._t.privacy ?? cfg.privacy_note);
      priv.textContent = note; priv.hidden = !note;
      if (!this._freetext) root.querySelector("form").hidden = true;  // chips-only mode
      const chips = (cfg.chips && cfg.chips[this._lang]) || (cfg.chips && cfg.chips.en) || [];
      const box = root.querySelector(".chips");
      chips.forEach((c) => {
        const b = document.createElement("button");
        b.className = "chip"; b.type = "button"; b.textContent = c;
        b.addEventListener("click", () => this._submit(c));
        box.appendChild(b);
      });
    }

    async _submit(question) {
      const t = this._t, out = this._root.querySelector(".out");
      const asked = `<div class="asked">${esc(question)}</div>`;
      const turn = this._turn = (this._turn || 0) + 1;
      out.innerHTML = `${asked}<div class="card"><span class="answer thinking">${esc(t.thinking)}</span></div>`;
      this.face.state("thinking");
      const data = await protocol.ask({ question, lang: this._lang }).catch(() => null);
      if (turn !== this._turn) return;  // asked again meanwhile, and there is room for one answer
      out.innerHTML = asked + this._card(data || { answer: t.err, verdict: "error" });
      if (!data) { this.face.state("error"); return; }
      this.face.reactToVerdict(data);
      this._wireFeedback(out, question);
    }

    // One feedback bit per answered card (Q16). Stroke glyphs only, no free-text; one vote then dead.
    _wireFeedback(scope, question) {
      const row = scope.querySelector("[data-qee-fb]");
      if (!row) return;
      let voted = false;
      const vote = (signal) => {
        if (voted) return;
        voted = true;
        // Not `disabled`: whoever pressed it with the keyboard would lose their place on the page.
        row.querySelectorAll(".fb-b").forEach((b) => b.setAttribute("aria-disabled", "true"));
        protocol.feedback({ question, signal, lang: this._lang });
        row.querySelector("[data-fb-msg]").textContent = signal === "up" ? this._t.thanks : this._t.noted;
        signal === "up" ? this.face.happy() : this.face.acknowledge();
      };
      row.querySelectorAll(".fb-b").forEach(
        (b) => b.addEventListener("click", () => vote(b.getAttribute("data-fb"))));
    }

    _card(d) {
      // A cache hit is not hidden, it's explained: the same question gets the same instant answer,
      // and the tag (+ the wink the core plays) says why (Q24).
      const badge = `<span class="badge">[${esc(this._t[d.verdict] || d.verdict)}]</span>`
        + (d.cached ? `<span class="cache">${esc(this._t.cached)}</span>` : "");
      let meta = "";
      if (this._srcMode !== "none" && d.sources && d.sources.length) {
        // "paths" (default) = technical file paths. "links" = human titles, clickable only when the signed
        // frontmatter carried an href; href-less → plain text (never dead). "none" hides the line entirely.
        const inner = this._srcMode === "links"
          ? d.sources.map((s) => s.href
              ? `<a class="src" data-qee-src href="${esc(s.href)}">${esc(s.title)}</a>`
              : `<span class="src">${esc(s.title)}</span>`).join(", ")
          : d.sources.map((s) => esc(s.path)).join(", ");
        meta += `${esc(this._t.srcs)}: ${inner}<br>`;
      }
      const mailto = this._cfg && this._cfg.mailto
        ? `<a class="mailto" href="mailto:${esc(this._cfg.mailto)}">${esc(this._t.ask)}</a>` : "";
      // A feedback row only on a real answer — never on a decline/no_coverage/error (those are honest
      // outcomes, not a quality miss). Two stroke chevrons, wired in _wireFeedback (no inline handlers).
      const fb = d.verdict === "answer" ? `<div class="fb" data-qee-fb>
        <span class="fb-q">${esc(this._t.fb_prompt)}</span>
        <button type="button" class="fb-b" data-fb="up" aria-label="${esc(this._t.helpful)}"><i class="fb-i up"></i></button>
        <button type="button" class="fb-b" data-fb="down" aria-label="${esc(this._t.unhelpful)}"><i class="fb-i down"></i></button>
        <span class="fb-msg" data-fb-msg></span></div>` : "";
      return `<div class="card">${badge}
        <div class="answer" lang="${esc(d.language || this._lang)}">${marked(d, this._body(d.answer))}</div>
        <div class="meta">${meta}${mailto}</div>${fb}</div>`;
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

  if (!customElements.get("qee-terminal")) customElements.define("qee-terminal", QeeTerminal);
})();
