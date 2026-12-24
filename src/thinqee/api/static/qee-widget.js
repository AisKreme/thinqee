(function(){
const QeeCore = (function () {
  const STATE_FOR_VERDICT = { answer: "answered", decline: "declined", no_coverage: "no_coverage",
    budget: "resting", rate_limited: "resting", unavailable: "error" };
  const at = (path) => new URL(path, import.meta.url).href;
  const short = (page) => (page || "").slice(0, 512) || null;
  const protocol = {
    async config() {
      try { return await (await fetch(at("/api/config"))).json(); }
      catch { return { persona_name: "thinqee", chips: {}, privacy_note: "" }; }
    },
    async ask(opts) {
      const res = await fetch(at("/api/ask"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: opts.question, mode: opts.mode || "qa", page: short(opts.page),
          lang: opts.lang || null, contact_email: opts.contactEmail || null,
          ...(opts.history && opts.history.length ? { history: opts.history } : {}),
        }),
      });
      const data = await res.json();
      if (typeof data.answer !== "string") throw new Error("no answer: " + res.status);
      return data;
    },
    feedback(opts) {
      try {
        fetch(at("/api/feedback"), {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: opts.question, signal: opts.signal, lang: opts.lang || null,
            mode: opts.mode || "qa", page: short(opts.page),
            rewritten: !!opts.rewritten,
          }),
        }).catch(() => {});
      } catch (e) {  }
    },
    async siteChips(file) {
      try { return await (await fetch(file || at("/site-chips.json"))).json(); }
      catch { return {}; }
    },
  };
  function localize(root, t, lang) {
    for (const el of root.children) el.lang = lang;
    for (const el of root.querySelectorAll("[data-qee-label]")) {
      const text = t[el.getAttribute("data-qee-label")];
      if (text) el.tagName === "LABEL" ? el.textContent = text : el.setAttribute("aria-label", text);
    }
  }
  function fill(root, html) {
    const box = document.createElement("template");
    box.innerHTML = html;
    if ("adoptedStyleSheets" in root) {
      root.adoptedStyleSheets = [...box.content.querySelectorAll("style")].map((style) => {
        const sheet = new CSSStyleSheet();
        sheet.replaceSync(style.textContent);
        style.remove();
        return sheet;
      });
    }
    root.append(box.content);
  }
  function marked(d, html) {
    if (d.verdict !== "answer") return html;
    return '<div itemscope itemtype="https://schema.org/Answer"><link itemprop="digitalSourceType"'
      + ' href="https://schema.org/TrainedAlgorithmicMediaDigitalSource">'
      + `<div itemprop="text">${html}</div></div>`;
  }
  function mountFace(root) {
    const svg = root.querySelector(".qee");
    const specEl = root.querySelector("#qee-spec");
    if (!svg || !specEl) return { state() {}, overlay() {}, wink() {}, acknowledge() {}, destroy() {} };
    const spec = JSON.parse(specEl.textContent);
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let current = "idle", running = true, idleTimer = 0;
    const state = (n) => { current = n; svg.setAttribute("data-expression", n); };
    const overlay = (n) => svg.setAttribute("data-overlay", n || "none");
    const wink = () => { if (reduce) return; overlay("wink"); setTimeout(() => overlay("none"), spec.winkDur); };
    const acknowledge = () => { state("answered"); clearTimeout(idleTimer); idleTimer = setTimeout(() => state("idle"), 2500); };
    const happy = () => { state("happy"); clearTimeout(idleTimer); idleTimer = setTimeout(() => state("idle"), 2500); };
    (function scheduleBlink() {
      const lo = spec.blinkMs[0], hi = spec.blinkMs[1];
      setTimeout(() => {
        if (running && !reduce && spec.trackStates.indexOf(current) >= 0
            && svg.getAttribute("data-overlay") === "none") {
          overlay("blink");
          setTimeout(() => { if (svg.getAttribute("data-overlay") === "blink") overlay("none"); }, spec.blinkDur);
        }
        if (running) scheduleBlink();
      }, lo + Math.random() * (hi - lo));
    })();
    let pointer = null;
    const onMove = (e) => { pointer = { x: e.clientX, y: e.clientY }; };
    addEventListener("pointermove", onMove, { passive: true });
    const setGaze = (a, b, c, d) => {
      const s = svg.style;
      s.setProperty("--qee-glx", a.toFixed(2) + "px"); s.setProperty("--qee-gly", b.toFixed(2) + "px");
      s.setProperty("--qee-grx", c.toFixed(2) + "px"); s.setProperty("--qee-gry", d.toFixed(2) + "px");
    };
    let centered = false;
    (function frame() {
      if (!running) return;
      if (!reduce && pointer && spec.trackStates.indexOf(current) >= 0) {
        const r = svg.getBoundingClientRect();
        if (r.width) {
          const V = spec.view || [0, 0, spec.grid[0], spec.grid[1]];
          const aim = (c) => {
            const ecx = r.left + ((c[0] - V[0]) / V[2]) * r.width, ecy = r.top + ((c[1] - V[1]) / V[3]) * r.height;
            let gx = ((pointer.x - ecx) * (V[2] / r.width)) / spec.reach;
            let gy = ((pointer.y - ecy) * (V[3] / r.height)) / spec.reach;
            const mag = Math.hypot(gx, gy); if (mag > 1) { gx /= mag; gy /= mag; }
            return [gx * spec.rMax, gy * spec.rMax];
          };
          const l = aim(spec.eyes.l), rr = aim(spec.eyes.r);
          setGaze(l[0], l[1], rr[0], rr[1]);
        }
        centered = false;
      } else if (!centered) {
        setGaze(0, 0, 0, 0);
        centered = true;
      }
      requestAnimationFrame(frame);
    })();
    const reactToVerdict = (data, o) => {
      o = o || {};
      state(STATE_FOR_VERDICT[data.verdict] || "answered");
      if (data.cached) wink();
      clearTimeout(idleTimer);
      idleTimer = setTimeout(() => state("idle"), o.idleAfter || 8000);
    };
    return {
      state, overlay, wink, acknowledge, happy, reactToVerdict,
      destroy() { running = false; clearTimeout(idleTimer); removeEventListener("pointermove", onMove); },
    };
  }
  return { protocol, mountFace, localize, fill, marked, STATE_FOR_VERDICT };
})();
(function () {
  const { protocol, mountFace, localize, fill, marked } = QeeCore;
  const CSS = `
:host {
  --qee-font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --qee-font-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --_accent: var(--qee-accent, var(--_face-accent)); --_pupil: var(--qee-pupil, var(--_face-pupil));
  --_fg: var(--qee-fg, #d7e0ea); --_dim: var(--qee-dim, #7d8b9c);
  --_bg: var(--qee-bg, #0b0f14); --_surface: var(--qee-surface, #121821); --_border: var(--qee-border, #223042);
  --_msg-bg: var(--qee-msg-bg, var(--_surface)); --_msg-fg: var(--qee-msg-fg, var(--_fg));
  --_font: var(--qee-font, var(--qee-font-mono));
  --_radius: var(--qee-radius, 12px);        
  --_space-1: var(--qee-space-1, 8px); --_space-2: var(--qee-space-2, 14px); --_space-3: var(--qee-space-3, 20px);
  --_face-size: var(--qee-face-size, 56px);  
  display: block; color: var(--_fg); font-family: var(--_font);
  background: var(--_bg); border: 1px solid var(--_border);
  border-radius: var(--_radius); overflow: hidden;
}
.qee-face { --qee-accent: var(--_accent); --qee-pupil: var(--_pupil); --qee-bg: var(--_bg); }
* { box-sizing: border-box; }
.qee-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.wrap { max-width: 640px; margin: 0 auto; display: flex; flex-direction: column; }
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
.chip { background: transparent; color: var(--_fg); border: 1px solid var(--_border);
  border-radius: 6px; padding: 8px 12px 8px 10px; font-size: 13px; line-height: 1.2; min-height: 38px; }
.chip::before { content: "> "; color: var(--_accent); }
.chip:hover { border-color: var(--_accent); }
form { display: flex; gap: var(--_space-1); }
form[hidden] { display: none; }
.prompt { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px;
  background: var(--_bg); border: 1px solid var(--_border); border-radius: 6px; padding: 0 12px; }
.prompt::before { content: ">"; color: var(--_accent); font-weight: 700; flex: 0 0 auto; }
.prompt:focus-within { border-color: var(--_accent); outline: 2px solid transparent; }  
input[type=text] { flex: 1; min-width: 0; background: transparent; color: var(--_fg);
  border: 0; padding: 12px 0; font: inherit; font-size: 15px; }
input[type=text]:focus-visible { outline: none; }
::placeholder { color: var(--_dim); opacity: 1; }
.send { flex: 0 0 auto; width: 46px; display: grid; place-items: center;
  background: var(--_surface); color: var(--_accent); border: 1px solid var(--_border);
  border-radius: 6px; font-size: 17px; }
.send:hover { border-color: var(--_accent); }
:focus-visible { outline: 2px solid var(--_accent); outline-offset: 2px; }
.asked { color: var(--_dim); font-size: 13px; margin-bottom: var(--_space-1); overflow-wrap: anywhere; }
.asked::before { content: "> "; color: var(--_accent); }
.card { background: var(--_msg-bg); color: var(--_msg-fg); border: 1px solid var(--_border);
  border-left: 2px solid var(--_accent); border-radius: 6px; padding: var(--_space-2) 16px;
  overflow-wrap: anywhere; }  
.badge { font-family: var(--qee-font-mono); font-size: 11px; letter-spacing: .3px; color: var(--_dim); }
.cache { font-family: var(--qee-font-mono); font-size: 11px; color: var(--_dim); margin-left: 8px; }
.answer { margin: 8px 0 0; white-space: pre-wrap; line-height: 1.5; font-size: 15px; }
.meta { margin-top: 12px; color: var(--_dim); font-size: 12px;
  border-top: 1px dashed var(--_border); padding-top: 10px; }
.meta:empty { display: none; }
.meta a, .src { color: var(--_accent); } a.src { cursor: pointer; }
.mailto { color: var(--_accent); text-decoration: none; display: inline-block; padding: 5px 0; }
.privacy { color: var(--_dim); font-size: 11px; margin: 0; }
.privacy[hidden] { display: none; }
.ai-note { color: var(--_dim); font-size: 11px; margin: 0 0 6px; }
.ai-note[hidden] { display: none; }
.thinking::after { content: "▍"; animation: qee-cursor 1s steps(2) infinite; }
@keyframes qee-cursor { 50% { opacity: 0; } }
.fb { margin-top: 4px; display: flex; align-items: center; gap: 2px; }
.fb-b { display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0;
  background: none; border: 0; cursor: pointer; color: var(--_dim); border-radius: 4px; }
.fb-b:not([aria-disabled]):hover { color: var(--_accent); }
.fb-b[aria-disabled] { opacity: .4; cursor: default; }
.fb-i { display: inline-block; width: 7px; height: 7px; border-right: 2px solid currentColor;
  border-bottom: 2px solid currentColor; }
.fb-i.up { transform: rotate(-135deg); margin-top: 3px; }
.fb-i.down { transform: rotate(45deg); margin-bottom: 3px; }
.fb-q { color: var(--_dim); font-size: 12px; margin-right: 6px; }
.fb-msg { color: var(--_dim); font-size: 12px; margin-left: 6px; }
pre.mermaid { background: var(--_bg); padding: 10px; border-radius: 6px; overflow-x: auto; }
@media (pointer: coarse) {  
  .chip, .send, input[type=text] { min-height: 44px; }
  input[type=text] { font-size: 16px; }
  .fb-b { width: 44px; height: 44px; }
}
@media (prefers-reduced-motion: reduce) { .thinking::after { animation: none; } }
`;
  const FACE = `<!-- qee:begin --><span class="qee-face"><svg class="qee" xmlns="http://www.w3.org/2000/svg" viewBox="8.95 25.75 122.1 85.5" data-expression="idle" data-overlay="none" aria-hidden="true"><path class="qee-paren" d="M22 48 Q9 76 22 104"/><path class="qee-paren" d="M118 48 Q131 76 118 104"/><g class="qee-eye qee-eye-l"><rect class="qee-screen" x="40" y="47" width="22" height="30" rx="7"/><rect class="qee-pupil" x="48.5" y="55" width="5" height="14" rx="1.67"/><rect class="qee-lid" x="39.4" y="46.4" width="23.2" height="0"/></g><g class="qee-eye qee-eye-r"><rect class="qee-screen" x="78" y="47" width="22" height="30" rx="7"/><rect class="qee-pupil" x="86.5" y="55" width="5" height="14" rx="1.67"/><rect class="qee-lid" x="77.4" y="46.4" width="23.2" height="0"/></g><path class="qee-cross qee-cross-l" d="M40 47 L62 77 M62 47 L40 77"/><path class="qee-cross qee-cross-r" d="M78 47 L100 77 M100 47 L78 77"/><path class="qee-arc qee-arc-l" d="M40 65.6 Q51 49.4 62 65.6"/><path class="qee-arc qee-arc-r" d="M78 65.6 Q89 49.4 100 65.6"/><path class="qee-brow qee-brow-rl" d="M42 36 Q51 31 60 36"/><path class="qee-brow qee-brow-rr" d="M80 36 Q89 31 98 36"/><path class="qee-brow qee-brow-sl" d="M40 37 Q49 38 58 43"/><path class="qee-brow qee-brow-sr" d="M78 37 Q87 38 96 43"/><path class="qee-mouth qee-mouth-line" d="M62 98 L78 98"/><path class="qee-mouth qee-mouth-smile" d="M62 97 Q70 104 78 97"/><path class="qee-mouth qee-mouth-open" d="M66 98 a4 4 0 1 0 8 0 a4 4 0 1 0 -8 0"/><path class="qee-mouth qee-mouth-wave" d="M61 98 q3 -3 6 0 q3 3 6 0 q3 -3 6 0"/><path class="qee-mouth qee-mouth-grin" d="M60 96 Q70 107 80 96"/><g class="qee-hat" aria-hidden="true"></g></svg></span><style>:host{--_face-accent:#e8873c;--_face-pupil:#0b0f14}.qee-face{display:inline-block;width:44px;aspect-ratio:122.1/85.5;flex:0 0 auto}.qee-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.qee{width:100%;height:100%;overflow:visible}.qee-paren,.qee-mouth,.qee-cross,.qee-arc{fill:none;stroke:var(--qee-accent,#e8873c);stroke-width:6.5;stroke-linecap:round;stroke-linejoin:round}.qee-brow{fill:none;stroke:var(--qee-accent,#e8873c);stroke-width:4;stroke-linecap:round;stroke-linejoin:round;opacity:0;transition:opacity .15s}.qee-screen{fill:var(--qee-accent,#e8873c)}.qee-pupil{fill:var(--qee-pupil,#0b0f14);transform-box:fill-box;transform-origin:center;transition:transform .12s}.qee-lid{fill:var(--qee-bg,#121821);transition:height .18s}.qee-eye{transition:transform .18s}.qee-eye-l{transform-origin:51px 62px}.qee-eye-r{transform-origin:89px 62px}.qee-eye-l .qee-pupil{transform:translate(var(--qee-glx,0px),var(--qee-gly,0px)) scale(var(--qee-ps,1))}.qee-eye-r .qee-pupil{transform:translate(var(--qee-grx,0px),var(--qee-gry,0px)) scale(var(--qee-ps,1))}.qee-mouth,.qee-cross,.qee-arc{opacity:0;transition:opacity .15s}.qee[data-expression="idle"] .qee-mouth-line{opacity:1}.qee[data-expression="thinking"] .qee-mouth-line{opacity:1}.qee[data-expression="answered"] .qee-mouth-smile{opacity:1}.qee[data-expression="attention"] .qee-mouth-line{opacity:1}.qee[data-expression="attention"] .qee-eye{transform:scale(1.1)}.qee[data-expression="attention"] .qee-brow-rl{opacity:1}.qee[data-expression="attention"] .qee-brow-rr{opacity:1}.qee[data-expression="declined"] .qee-mouth-line{opacity:1}.qee[data-expression="declined"] .qee-eye-l .qee-lid{height:12px}.qee[data-expression="declined"] .qee-brow-sl{opacity:1}.qee[data-expression="no_coverage"] .qee-mouth-open{opacity:1}.qee[data-expression="no_coverage"] .qee-eye{transform:scale(1.12)}.qee[data-expression="no_coverage"]{--qee-ps:1.15}.qee[data-expression="resting"] .qee-mouth-line{opacity:1}.qee[data-expression="resting"] .qee-eye-l .qee-lid{height:23.5px}.qee[data-expression="resting"] .qee-eye-r .qee-lid{height:23.5px}.qee[data-expression="resting"] .qee-pupil{opacity:0}.qee[data-expression="error"] .qee-mouth-wave{opacity:1}.qee[data-expression="error"] .qee-screen,.qee[data-expression="error"] .qee-lid,.qee[data-expression="error"] .qee-pupil{opacity:0}.qee[data-expression="error"] .qee-cross{opacity:1}.qee[data-expression="happy"] .qee-mouth-grin{opacity:1}.qee[data-expression="happy"] .qee-screen,.qee[data-expression="happy"] .qee-lid,.qee[data-expression="happy"] .qee-pupil{opacity:0}.qee[data-expression="happy"] .qee-arc{opacity:1}.qee[data-expression="wink"] .qee-mouth-smile{opacity:1}.qee[data-expression="wink"] .qee-eye-r .qee-lid{height:23.5px}.qee[data-expression="wink"] .qee-brow-rl{opacity:1}.qee[data-overlay="blink"] .qee-lid{height:23.5px}.qee[data-overlay="wink"] .qee-eye-r .qee-lid{height:23.5px}.qee[data-overlay="wink"] .qee-brow-rl{opacity:1}.qee[data-expression="thinking"] .qee-pupil{animation:qee-scan 1300ms steps(1) infinite}.qee[data-expression="thinking"] .qee-brow-rl{animation:qee-flick-l 1300ms steps(1) infinite}.qee[data-expression="thinking"] .qee-brow-rr{animation:qee-flick-r 1300ms steps(1) infinite}@keyframes qee-scan{0%,50%{transform:translateX(-3.39px)}50.01%,100%{transform:translateX(3.39px)}}@keyframes qee-flick-l{0%,50%{opacity:1}50.01%,100%{opacity:0}}@keyframes qee-flick-r{0%,50%{opacity:0}50.01%,100%{opacity:1}}@media (prefers-reduced-motion:reduce){.qee *{transition:none!important;animation:none!important}.qee[data-expression="thinking"] .qee-brow-rl{opacity:1}}</style><script type="application/json" id="qee-spec">{"grid":[140,150],"view":[8.95,25.75,122.1,85.5],"eyes":{"l":[51.0,62.0],"r":[89.0,62.0]},"rMax":4.84,"reach":40.0,"blinkMs":[4000,7000],"blinkDur":120,"winkDur":250,"trackStates":["idle","answered"]}</script><!-- qee:end -->`;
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
      this._langPref = (this.getAttribute("lang") || navigator.language || "en").toLowerCase().slice(0, 2);
      this._lang = this._langPref;
      this._t = T.en;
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
      if (this.face) this.face.destroy();
    }
    async _boot() {
      const root = this._root, cfg = await protocol.config();
      this._cfg = cfg;
      this._lang = (cfg.strings && cfg.strings[this._langPref]) ? this._langPref : "en";
      this._t = Object.assign({}, T.en, (cfg.strings && cfg.strings[this._lang]) || {});
      localize(root, this._t, this._lang);
      root.querySelector(".name").textContent = cfg.persona_name;
      root.querySelector(".sub").textContent = this._tagline || this._t.tagline;
      let aiSeen = null;
      try { aiSeen = sessionStorage.getItem("qee-ai-noticed"); } catch {  }
      if (!aiSeen) {
        const an = root.querySelector(".ai-note");
        an.textContent = this._t.ai_notice; an.hidden = false;
        try { sessionStorage.setItem("qee-ai-noticed", "1"); } catch {  }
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
    _wireFeedback(scope, question) {
      const row = scope.querySelector("[data-qee-fb]");
      if (!row) return;
      let voted = false;
      const vote = (signal) => {
        if (voted) return;
        voted = true;
        row.querySelectorAll(".fb-b").forEach((b) => b.setAttribute("aria-disabled", "true"));
        protocol.feedback({ question, signal, lang: this._lang });
        row.querySelector("[data-fb-msg]").textContent = signal === "up" ? this._t.thanks : this._t.noted;
        signal === "up" ? this.face.happy() : this.face.acknowledge();
      };
      row.querySelectorAll(".fb-b").forEach(
        (b) => b.addEventListener("click", () => vote(b.getAttribute("data-fb"))));
    }
    _card(d) {
      const badge = `<span class="badge">[${esc(this._t[d.verdict] || d.verdict)}]</span>`
        + (d.cached ? `<span class="cache">${esc(this._t.cached)}</span>` : "");
      let meta = "";
      if (this._srcMode !== "none" && d.sources && d.sources.length) {
        const inner = this._srcMode === "links"
          ? d.sources.map((s) => s.href
              ? `<a class="src" data-qee-src href="${esc(s.href)}">${esc(s.title)}</a>`
              : `<span class="src">${esc(s.title)}</span>`).join(", ")
          : d.sources.map((s) => esc(s.path)).join(", ");
        meta += `${esc(this._t.srcs)}: ${inner}<br>`;
      }
      const mailto = this._cfg && this._cfg.mailto
        ? `<a class="mailto" href="mailto:${esc(this._cfg.mailto)}">${esc(this._t.ask)}</a>` : "";
      const fb = d.verdict === "answer" ? `<div class="fb" data-qee-fb>
        <span class="fb-q">${esc(this._t.fb_prompt)}</span>
        <button type="button" class="fb-b" data-fb="up" aria-label="${esc(this._t.helpful)}"><i class="fb-i up"></i></button>
        <button type="button" class="fb-b" data-fb="down" aria-label="${esc(this._t.unhelpful)}"><i class="fb-i down"></i></button>
        <span class="fb-msg" data-fb-msg></span></div>` : "";
      return `<div class="card">${badge}
        <div class="answer" lang="${esc(d.language || this._lang)}">${marked(d, this._body(d.answer))}</div>
        <div class="meta">${meta}${mailto}</div>${fb}</div>`;
    }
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
(function () {
  const { protocol, mountFace, localize, fill, marked } = QeeCore;
  const PANEL_OFF = "translateY(12px) scale(.96)";   // the open/close morph's away-state (rise + slight scale)
  const CSS = `
:host {
  --qee-font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --qee-font-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --_accent: var(--qee-accent, var(--_face-accent)); --_pupil: var(--qee-pupil, var(--_face-pupil));
  --_fg: var(--qee-fg, #d7e0ea); --_dim: var(--qee-dim, #7d8b9c);
  --_bg: var(--qee-bg, #0b0f14); --_surface: var(--qee-surface, #121821); --_border: var(--qee-border, #223042);
  --_msg-bg: var(--qee-msg-bg, var(--_surface)); --_msg-fg: var(--qee-msg-fg, var(--_fg));
  --_font: var(--qee-font, var(--qee-font-mono));
  --_radius: var(--qee-radius, 10px);
  --_space-1: var(--qee-space-1, 8px); --_space-2: var(--qee-space-2, 12px); --_space-3: var(--qee-space-3, 18px);
  --_divider: var(--qee-divider, 1px dashed var(--_border));                 
  --_panel-shadow: var(--qee-panel-shadow, 0 12px 40px rgba(0,0,0,.4));      
  --_panel-w: var(--qee-panel-w, 384px); --_panel-h: var(--qee-panel-h, 600px);  
  --_face-size: var(--qee-face-size, 52px);                                  
  --_launcher-inset-x: var(--qee-launcher-inset-x, 20px); --_launcher-inset-y: var(--qee-launcher-inset-y, 20px);
  --_launcher-size: var(--qee-launcher-size, 68px);                          
  --_launcher-face-size: var(--qee-launcher-face-size, 52px);                
  --_launcher-surface: var(--qee-launcher-surface, var(--_surface));
  --_launcher-shadow: var(--qee-launcher-shadow, 0 6px 20px rgba(0,0,0,.28));
  --_launcher-tilt: var(--qee-launcher-tilt, -3deg);
  --_launcher-radius: var(--qee-launcher-radius, 4px);                       
  --_badge-offset: var(--qee-badge-offset, 4px);                             
  font-family: var(--_font); color: var(--_fg);
}
.qee-face { --qee-accent: var(--_accent); --qee-pupil: var(--_pupil); --qee-bg: var(--_bg); }
* { box-sizing: border-box; }
.qee-sr { position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap; }
.launcher { position: fixed; z-index: 2147483000;
  right: calc(var(--_launcher-inset-x) + env(safe-area-inset-right, 0px));
  bottom: calc(var(--_launcher-inset-y) + env(safe-area-inset-bottom, 0px));
  width: var(--_launcher-size); height: var(--_launcher-size);
  min-width: 48px; min-height: 48px; padding: 5px;
  border-radius: 999px; border: 1px solid var(--_border); background: var(--_surface);
  cursor: pointer; box-shadow: var(--_launcher-shadow); display: grid; place-items: center;
  touch-action: none; transition: opacity .18s ease; }   
.launcher:hover { border-color: var(--_accent); }
.launcher .qee-face { width: min(var(--_launcher-face-size), 86%); height: auto; }
.launcher.note { width: var(--_launcher-size); height: var(--_launcher-size); padding: 6px;
  border-radius: var(--_launcher-radius); background: var(--_launcher-surface);
  transform: rotate(var(--_launcher-tilt));
  box-shadow: var(--_launcher-shadow); }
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
.launcher.dragging { box-shadow: 0 14px 34px rgba(0,0,0,.4); cursor: grabbing; }
.launcher.side-left, .panel.side-left { right: auto;
  left: calc(var(--_launcher-inset-x) + env(safe-area-inset-left, 0px)); }
.badge { position: absolute; width: 12px; height: 12px; border-radius: 999px;
  background: var(--_accent); border: 2px solid var(--_surface); }
.badge.bc-top-left { top: var(--_badge-offset); left: var(--_badge-offset); }
.badge.bc-top-right { top: var(--_badge-offset); right: var(--_badge-offset); }
.badge.bc-bottom-left { bottom: var(--_badge-offset); left: var(--_badge-offset); }
.badge.bc-bottom-right { bottom: var(--_badge-offset); right: var(--_badge-offset); }
.badge[hidden] { display: none; }
.panel { position: fixed; z-index: 2147483000; display: flex; flex-direction: column;
  right: calc(var(--_launcher-inset-x) + env(safe-area-inset-right, 0px));
  bottom: calc(var(--_launcher-inset-y) + env(safe-area-inset-bottom, 0px));
  width: min(var(--_panel-w), calc(100vw - 32px));
  max-height: min(var(--_panel-h), calc(100vh - 40px));
  max-height: min(var(--_panel-h), calc(100dvh - 40px));
  background: var(--_bg); border: 1px solid var(--_border);
  border-radius: var(--_radius); box-shadow: var(--_panel-shadow); overflow: hidden;
  transform-origin: bottom right; transform: translateZ(0); }
.panel.side-left { transform-origin: bottom left; }
.panel.animating { transition: transform .22s cubic-bezier(.2,.8,.2,1), opacity .16s ease; }
.panel[hidden] { display: none; }
.phead { position: relative; display: flex; align-items: center; gap: var(--_space-2);
  padding: var(--_space-2) 16px; }
.phead::after { content: ""; position: absolute; left: 16px; right: 16px; bottom: 0;
  border-bottom: var(--_divider); }
.phead .qee-face { width: var(--_face-size); height: auto; max-height: 46px; flex: 0 0 auto; }
.htext { display: flex; flex-direction: column; gap: 1px; flex: 1; min-width: 0; }
.wordmark { font-size: 14px; font-weight: 600; letter-spacing: .3px; }
.subline { color: var(--_dim); font-size: 11px; line-height: 1.3; }
.close { margin-left: auto; background: none; border: 0; color: var(--_dim); cursor: pointer;
  font-size: 20px; line-height: 1; width: 32px; height: 32px; border-radius: var(--_radius); flex: 0 0 auto; }
.close:hover { color: var(--_fg); background: var(--_surface); }
.chips { display: flex; flex-wrap: wrap; gap: var(--_space-1); margin-bottom: var(--_space-1); }
.chips:empty { display: none; }
.chip, .send { font: inherit; cursor: pointer; }
.chip { background: transparent; color: var(--_fg); border: 1px solid var(--_border);
  border-radius: var(--_radius); padding: 7px 12px; font-size: 14px; line-height: 1.3; min-height: 36px; }
.chip:hover { border-color: var(--_accent); }
.msgs { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  padding: var(--_space-2) 16px; display: flex; flex-direction: column; gap: var(--_space-2);
  scrollbar-width: thin; scrollbar-color: var(--_border) transparent; }
.msgs::-webkit-scrollbar { width: 10px; }
.msgs::-webkit-scrollbar-thumb { background: var(--_border); border-radius: 999px;
  border: 3px solid transparent; background-clip: padding-box; }
.msgs::-webkit-scrollbar-thumb:hover { background: var(--_dim); }
.msgs::-webkit-scrollbar-track { background: transparent; }
.q, .card { overflow-wrap: anywhere; }  
.q { align-self: flex-end; background: var(--_surface); color: var(--_fg);
  border-radius: var(--_radius); padding: 8px 12px; font-size: 14px; max-width: 85%; }
.card { background: var(--_msg-bg); color: var(--_msg-fg); border: 1px solid var(--_border);
  border-radius: var(--_radius); padding: var(--_space-2) 14px; max-width: 95%; }
.badge-v { font-size: 11px; text-transform: uppercase; letter-spacing: .5px; padding: 2px 8px;
  border-radius: var(--_radius); border: 1px solid var(--_border); color: var(--_dim); }
.cache { font-size: 11px; color: var(--_dim); margin-left: 8px; }
.understood { margin: 8px 0 0; color: var(--_dim); font-size: 12px; font-style: italic; }
.answer { margin: 8px 0 0; white-space: pre-wrap; line-height: 1.5; font-size: 14px; }
.meta { margin-top: 10px; color: var(--_dim); font-size: 12px;
  border-top: var(--_divider); padding-top: 8px; }
.meta:empty { display: none; }
.meta a, .src { color: var(--_accent); }
a.src { cursor: pointer; }
.mailto { color: var(--_accent); text-decoration: none; display: inline-block; padding: 5px 0; }
.fb { margin-top: 4px; display: flex; align-items: center; gap: 2px; }
.fb-b { display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0;
  background: none; border: 0; cursor: pointer; color: var(--_dim); border-radius: 4px; }
.fb-b:not([aria-disabled]):hover { color: var(--_accent); }
.fb-b[aria-disabled] { opacity: .4; cursor: default; }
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
input[type=text] { flex: 1; min-width: 0; background: var(--_surface); color: var(--_fg);
  border: 1px solid var(--_border); border-radius: var(--_radius);
  padding: 9px 12px; font: inherit; font-size: 14px; min-height: 40px; }
::placeholder { color: var(--_dim); opacity: 1; }
.send { flex: 0 0 auto; width: 40px; height: 40px; display: grid; place-items: center;
  background: var(--_surface); color: var(--_accent); border: 1px solid var(--_border);
  border-radius: var(--_radius); font-size: 16px; line-height: 1; }
.send:hover { border-color: var(--_accent); }
.privacy { margin: 0; padding: 0 16px var(--_space-2); color: var(--_dim); font-size: 11px; }
.privacy[hidden] { display: none; }
.ai-note { margin: 0 0 var(--_space-2); color: var(--_dim); font-size: 11px; }
.ai-note[hidden] { display: none; }
:focus-visible { outline: 2px solid var(--_accent); outline-offset: 2px; }
input[type=text]:focus-visible { outline: 2px solid transparent; border-color: var(--_accent); }  
.thinking::after { content: "▍"; animation: qee-cursor 1s steps(2) infinite; }
@keyframes qee-cursor { 50% { opacity: 0; } }
pre.mermaid { background: var(--_bg); padding: 10px; border-radius: 8px; overflow-x: auto; }
@media (max-width: 480px) {
  .panel, .panel.side-left { right: 0; left: 0; bottom: 0; width: 100vw; max-width: 100vw;
    max-height: min(88dvh, var(--qee-vvh, 88dvh)); border-radius: var(--_radius) var(--_radius) 0 0;
    transform-origin: bottom center; }
}
@media (pointer: coarse) {  
  .chip, .send, input[type=text] { min-height: 44px; }
  input[type=text] { font-size: 16px; }
  .send, .close { width: 44px; height: 44px; }
  .fb-b { width: 44px; height: 44px; }
}
@media (prefers-reduced-motion: reduce) {
  .thinking::after { animation: none; }
  .panel.animating { transition: opacity .12s ease; }
  .launcher.dragging { transform: none; }
}
`;
  const FACE = `<!-- qee:begin --><span class="qee-face"><svg class="qee" xmlns="http://www.w3.org/2000/svg" viewBox="8.95 25.75 122.1 85.5" data-expression="idle" data-overlay="none" aria-hidden="true"><path class="qee-paren" d="M22 48 Q9 76 22 104"/><path class="qee-paren" d="M118 48 Q131 76 118 104"/><g class="qee-eye qee-eye-l"><rect class="qee-screen" x="40" y="47" width="22" height="30" rx="7"/><rect class="qee-pupil" x="48.5" y="55" width="5" height="14" rx="1.67"/><rect class="qee-lid" x="39.4" y="46.4" width="23.2" height="0"/></g><g class="qee-eye qee-eye-r"><rect class="qee-screen" x="78" y="47" width="22" height="30" rx="7"/><rect class="qee-pupil" x="86.5" y="55" width="5" height="14" rx="1.67"/><rect class="qee-lid" x="77.4" y="46.4" width="23.2" height="0"/></g><path class="qee-cross qee-cross-l" d="M40 47 L62 77 M62 47 L40 77"/><path class="qee-cross qee-cross-r" d="M78 47 L100 77 M100 47 L78 77"/><path class="qee-arc qee-arc-l" d="M40 65.6 Q51 49.4 62 65.6"/><path class="qee-arc qee-arc-r" d="M78 65.6 Q89 49.4 100 65.6"/><path class="qee-brow qee-brow-rl" d="M42 36 Q51 31 60 36"/><path class="qee-brow qee-brow-rr" d="M80 36 Q89 31 98 36"/><path class="qee-brow qee-brow-sl" d="M40 37 Q49 38 58 43"/><path class="qee-brow qee-brow-sr" d="M78 37 Q87 38 96 43"/><path class="qee-mouth qee-mouth-line" d="M62 98 L78 98"/><path class="qee-mouth qee-mouth-smile" d="M62 97 Q70 104 78 97"/><path class="qee-mouth qee-mouth-open" d="M66 98 a4 4 0 1 0 8 0 a4 4 0 1 0 -8 0"/><path class="qee-mouth qee-mouth-wave" d="M61 98 q3 -3 6 0 q3 3 6 0 q3 -3 6 0"/><path class="qee-mouth qee-mouth-grin" d="M60 96 Q70 107 80 96"/><g class="qee-hat" aria-hidden="true"></g></svg></span><style>:host{--_face-accent:#e8873c;--_face-pupil:#0b0f14}.qee-face{display:inline-block;width:44px;aspect-ratio:122.1/85.5;flex:0 0 auto}.qee-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.qee{width:100%;height:100%;overflow:visible}.qee-paren,.qee-mouth,.qee-cross,.qee-arc{fill:none;stroke:var(--qee-accent,#e8873c);stroke-width:6.5;stroke-linecap:round;stroke-linejoin:round}.qee-brow{fill:none;stroke:var(--qee-accent,#e8873c);stroke-width:4;stroke-linecap:round;stroke-linejoin:round;opacity:0;transition:opacity .15s}.qee-screen{fill:var(--qee-accent,#e8873c)}.qee-pupil{fill:var(--qee-pupil,#0b0f14);transform-box:fill-box;transform-origin:center;transition:transform .12s}.qee-lid{fill:var(--qee-bg,#121821);transition:height .18s}.qee-eye{transition:transform .18s}.qee-eye-l{transform-origin:51px 62px}.qee-eye-r{transform-origin:89px 62px}.qee-eye-l .qee-pupil{transform:translate(var(--qee-glx,0px),var(--qee-gly,0px)) scale(var(--qee-ps,1))}.qee-eye-r .qee-pupil{transform:translate(var(--qee-grx,0px),var(--qee-gry,0px)) scale(var(--qee-ps,1))}.qee-mouth,.qee-cross,.qee-arc{opacity:0;transition:opacity .15s}.qee[data-expression="idle"] .qee-mouth-line{opacity:1}.qee[data-expression="thinking"] .qee-mouth-line{opacity:1}.qee[data-expression="answered"] .qee-mouth-smile{opacity:1}.qee[data-expression="attention"] .qee-mouth-line{opacity:1}.qee[data-expression="attention"] .qee-eye{transform:scale(1.1)}.qee[data-expression="attention"] .qee-brow-rl{opacity:1}.qee[data-expression="attention"] .qee-brow-rr{opacity:1}.qee[data-expression="declined"] .qee-mouth-line{opacity:1}.qee[data-expression="declined"] .qee-eye-l .qee-lid{height:12px}.qee[data-expression="declined"] .qee-brow-sl{opacity:1}.qee[data-expression="no_coverage"] .qee-mouth-open{opacity:1}.qee[data-expression="no_coverage"] .qee-eye{transform:scale(1.12)}.qee[data-expression="no_coverage"]{--qee-ps:1.15}.qee[data-expression="resting"] .qee-mouth-line{opacity:1}.qee[data-expression="resting"] .qee-eye-l .qee-lid{height:23.5px}.qee[data-expression="resting"] .qee-eye-r .qee-lid{height:23.5px}.qee[data-expression="resting"] .qee-pupil{opacity:0}.qee[data-expression="error"] .qee-mouth-wave{opacity:1}.qee[data-expression="error"] .qee-screen,.qee[data-expression="error"] .qee-lid,.qee[data-expression="error"] .qee-pupil{opacity:0}.qee[data-expression="error"] .qee-cross{opacity:1}.qee[data-expression="happy"] .qee-mouth-grin{opacity:1}.qee[data-expression="happy"] .qee-screen,.qee[data-expression="happy"] .qee-lid,.qee[data-expression="happy"] .qee-pupil{opacity:0}.qee[data-expression="happy"] .qee-arc{opacity:1}.qee[data-expression="wink"] .qee-mouth-smile{opacity:1}.qee[data-expression="wink"] .qee-eye-r .qee-lid{height:23.5px}.qee[data-expression="wink"] .qee-brow-rl{opacity:1}.qee[data-overlay="blink"] .qee-lid{height:23.5px}.qee[data-overlay="wink"] .qee-eye-r .qee-lid{height:23.5px}.qee[data-overlay="wink"] .qee-brow-rl{opacity:1}.qee[data-expression="thinking"] .qee-pupil{animation:qee-scan 1300ms steps(1) infinite}.qee[data-expression="thinking"] .qee-brow-rl{animation:qee-flick-l 1300ms steps(1) infinite}.qee[data-expression="thinking"] .qee-brow-rr{animation:qee-flick-r 1300ms steps(1) infinite}@keyframes qee-scan{0%,50%{transform:translateX(-3.39px)}50.01%,100%{transform:translateX(3.39px)}}@keyframes qee-flick-l{0%,50%{opacity:1}50.01%,100%{opacity:0}}@keyframes qee-flick-r{0%,50%{opacity:0}50.01%,100%{opacity:1}}@media (prefers-reduced-motion:reduce){.qee *{transition:none!important;animation:none!important}.qee[data-expression="thinking"] .qee-brow-rl{opacity:1}}</style><script type="application/json" id="qee-spec">{"grid":[140,150],"view":[8.95,25.75,122.1,85.5],"eyes":{"l":[51.0,62.0],"r":[89.0,62.0]},"rMax":4.84,"reach":40.0,"blinkMs":[4000,7000],"blinkDur":120,"winkDur":250,"trackStates":["idle","answered"]}</script><!-- qee:end -->`;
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
  const CORNERS = new Set(["top-left", "top-right", "bottom-left", "bottom-right"]);
  const OPPOSITE_H = { "top-left": "top-right", "top-right": "top-left",
    "bottom-left": "bottom-right", "bottom-right": "bottom-left" };
  class QeeChat extends HTMLElement {
    get _page() { return this.getAttribute("page") || location.pathname; }
    connectedCallback() {
      if (this._up) return;
      this._up = true;
      const root = this.attachShadow({ mode: "open" });
      fill(root, HTML);
      this._root = root;
      this._langPref = (this.getAttribute("lang") || navigator.language || "en").toLowerCase().slice(0, 2);
      this._lang = this._langPref;
      this._t = T.en;
      this._history = [];
      this._freetext = this.getAttribute("freetext") !== "false";
      this._srcMode = (this.getAttribute("sources-display") || "links").toLowerCase();  // links|paths|none
      this._tagline = this.getAttribute("tagline");                    // Q5.1: per-embed tagline override
      this._privacy = this.getAttribute("privacy");                    // Q5.2: per-embed privacy note (""=hide)
      this._note = (this.getAttribute("launcher") || "circle").toLowerCase() === "note";
      this._left = (this.getAttribute("side") || "right").toLowerCase() === "left";
      this._fold = CORNERS.has(this.getAttribute("corner-fold")) ? this.getAttribute("corner-fold") : "none";
      let bc = this.getAttribute("badge-corner");
      bc = CORNERS.has(bc) ? bc : "top-right";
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
      this._panel.addEventListener("keydown", (e) => this._trap(e));
      root.addEventListener("click", (e) => this._onSourceClick(e));
      this._boot();
    }
    async _boot() {
      const root = this._root, cfg = await protocol.config();
      this._cfg = cfg;
      this._lang = (cfg.strings && cfg.strings[this._langPref]) ? this._langPref : "en";
      this._t = Object.assign({}, T.en, (cfg.strings && cfg.strings[this._lang]) || {});
      localize(root, this._t, this._lang);
      root.querySelector(".wordmark").textContent = cfg.persona_name;
      root.querySelector(".subline").textContent = this._tagline || this._t.tagline;
      let aiSeen = null;
      try { aiSeen = sessionStorage.getItem("qee-ai-noticed"); } catch {  }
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
    _maybeAnnounce() {
      let seen = null;
      try { seen = sessionStorage.getItem("qee-announced:" + this._page); } catch {  }
      if (seen) return;
      try { sessionStorage.setItem("qee-announced:" + this._page, "1"); } catch {  }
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
        try { sessionStorage.setItem("qee-ai-noticed", "1"); } catch {  }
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
        try { el.releasePointerCapture(e.pointerId); } catch {  }
        if (!dragging) return;                     // it was a tap → the click handler opens
        this._wasDrag = true;                      // suppress the synthetic click that follows a drag
        el.classList.remove("dragging");
        this._snap(base, dx, dy, reduce);
      };
      el.addEventListener("pointerdown", (e) => {
        if (e.button) return;
        startX = e.clientX; startY = e.clientY; downT = Date.now(); dragging = false; dx = dy = 0;
        try { el.setPointerCapture(e.pointerId); } catch {  }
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
      try { localStorage.setItem("qee-launcher-pos", JSON.stringify({ side, top })); } catch {  }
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
      if (["answer", "decline", "no_coverage"].includes(data.verdict)) {
        this._history.push({ q: (data.resolved_question || question).slice(0, 500), a: data.answer.slice(0, 2000) });
        if (this._history.length > 3) this._history.shift();
      }
      msgs.scrollTop = msgs.scrollHeight;
    }
    _wireFeedback(scope, d, page) {
      const row = scope.querySelector("[data-qee-fb]");
      if (!row) return;
      let voted = false;
      const vote = (signal) => {
        if (voted) return;
        voted = true;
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
      const badge = `<span class="badge-v">${esc(this._t[d.verdict] || d.verdict)}</span>`
        + (d.cached ? `<span class="cache">${esc(this._t.cached)}</span>` : "");
      const understood = d.rewritten && d.resolved_question
        ? `<div class="understood">${esc(this._t.understood)}: ${esc(d.resolved_question)}</div>` : "";
      const mailto = this._cfg && this._cfg.mailto
        ? `<a class="mailto" href="mailto:${esc(this._cfg.mailto)}">${esc(this._t.ask)}</a>` : "";
      const fb = d.verdict === "answer" ? `<div class="fb" data-qee-fb>
        <span class="fb-q">${esc(this._t.fb_prompt)}</span>
        <button type="button" class="fb-b" data-fb="up" aria-label="${esc(this._t.helpful)}"><i class="fb-i up"></i></button>
        <button type="button" class="fb-b" data-fb="down" aria-label="${esc(this._t.unhelpful)}"><i class="fb-i down"></i></button>
        <span class="fb-msg" data-fb-msg></span></div>` : "";
      return `${badge}${understood}<div class="answer" lang="${esc(d.language || this._lang)}">${marked(d, this._body(d.answer))}</div>
        <div class="meta">${this._sources(d)}${mailto}</div>${fb}`;
    }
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
})();
