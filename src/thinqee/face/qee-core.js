/* qee-core.js — the skin-free shared core. The ONLY thing a skin may touch is the QeeCore interface
   below: the /api protocol client, the face renderer, and the verdict→state map. A skin consumes it;
   the core never names or knows a skin.
   GEOMETRY-FREE face renderer: it only flips data-expression / data-overlay and sets the --qee-g* gaze
   vars; every shape and number comes from the injected #qee-spec (generated from faces.json).
   Grep contract: no coordinates/paths here, and no skin words. */
const QeeCore = (function () {
  const STATE_FOR_VERDICT = { answer: "answered", decline: "declined", no_coverage: "no_coverage",
    budget: "resting", rate_limited: "resting", unavailable: "error" };

  // The server this bundle came from. On another site, a bare "/api/ask" would ask that site instead.
  const at = (path) => new URL(path, import.meta.url).href;
  // The server takes 512 characters of an address. A longer one must not cost the visitor the answer.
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
          // QD1: prior turns for follow-up resolution — sent only when present, so a first turn stays
          // byte-identical on the wire. Client-held, ephemeral, identity-free.
          ...(opts.history && opts.history.length ? { history: opts.history } : {}),
        }),
      });
      const data = await res.json();
      if (typeof data.answer !== "string") throw new Error("no answer: " + res.status);
      return data;
    },
    // One feedback bit on an answered question (Q16). No free-text field — signal + the question that
    // identifies the cached answer. Fire-and-forget: the visitor's UI never waits on or shows a result.
    feedback(opts) {
      try {
        fetch(at("/api/feedback"), {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: opts.question, signal: opts.signal, lang: opts.lang || null,
            mode: opts.mode || "qa", page: short(opts.page),
            // QD1: for a rewritten follow-up the caller passes the RESOLVED question here (so the key
            // matches the cache) plus this bit, letting the queue tell a bad answer from a bad resolve.
            rewritten: !!opts.rewritten,
          }),
        }).catch(() => {});
      } catch (e) { /* feedback is best-effort; never break the page over it */ }
    },
    // The curated chips per page. A file the embedder names is theirs, so it is relative to their page.
    async siteChips(file) {
      try { return await (await fetch(file || at("/site-chips.json"))).json(); }
      catch { return {}; }
    },
  };

  // What assistive technology reads: the names nobody sees, and the language to read everything in.
  function localize(root, t, lang) {
    for (const el of root.children) el.lang = lang;
    for (const el of root.querySelectorAll("[data-qee-label]")) {
      const text = t[el.getAttribute("data-qee-label")];
      if (text) el.tagName === "LABEL" ? el.textContent = text : el.setAttribute("aria-label", text);
    }
  }

  // Put a skin's markup into its shadow root. A page with a Content-Security-Policy refuses a <style>, but not a
  // sheet a script has made, so nobody has to loosen theirs. Browsers older than March 2023 keep the <style>.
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

  const esc = (s) => String(s).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // Notes are Markdown, and a model repeats what it reads. Code and bold are shown as such, once all of it is
  // escaped. The rest stays text, a link too: it could lead anywhere, and the sources have their own. A diagram
  // shows as its source, because drawing it would take another project's code in the page.
  const MARKS = /\n*```[^\n`]*\n([\s\S]+?)```\n*|`+([^`\n]+)`+|\*\*(?=\S)([^*\n]+)\*\*/g;
  const styled = (html) => html.replace(MARKS, (_, block, code, bold) => block ? `<pre>${block}</pre>`
    : code ? `<code>${code}</code>` : `<strong>${styled(bold)}</strong>`);
  const prose = (text) => styled(esc(text));

  // EU AI Act Art. 50(2): what a model wrote says so to machines too, in the terms of schema.org. A person wrote
  // the other lines. `html` is the skin's, already escaped.
  function marked(d, html) {
    if (d.verdict !== "answer") return html;
    return '<div itemscope itemtype="https://schema.org/Answer"><link itemprop="digitalSourceType"'
      + ' href="https://schema.org/TrainedAlgorithmicMediaDigitalSource">'
      + `<div itemprop="text">${html}</div></div>`;
  }

  // Mount the face inside a root (a ShadowRoot or Document). Returns a per-instance controller. The face
  // is decoration: whatever it expresses also stands next to it as text.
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
    // `acknowledge`: a short friendly nod after a "not helpful" bit — Qee re-affirms its `answered`
    // smile, then settles back to idle. Same flash-then-idle mechanic as `happy`.
    const acknowledge = () => { state("answered"); clearTimeout(idleTimer); idleTimer = setTimeout(() => state("idle"), 2500); };
    // `happy` (Q24): a short beam after praise — same flash-then-idle mechanic as `acknowledge`.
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
          // Map the cursor through the SVG's actual view box (cropped content), falling back to the full
          // grid. Every number still comes from the spec — the core stays geometry-free.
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
        // Idle (no pointer / non-tracking state): recentre once, then idle frames do no rect reads or
        // CSS writes — the rAF keeps ticking so tracking resumes the moment the pointer/state returns.
        setGaze(0, 0, 0, 0);
        centered = true;
      }
      requestAnimationFrame(frame);
    })();

    // The lifecycle → face reaction the answer text already drives (one source of truth).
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

  return { protocol, mountFace, localize, fill, esc, prose, marked, STATE_FOR_VERDICT };
})();
