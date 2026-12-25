/* qee-face-designer.js — the ONE shared face-design module: a live, dependency-free JS
   mirror of face/svg.py, so geometry edits render instantly. Consumed BOTH by the owner `studio.html`
   (Face tab) and by the fork `qee-playground.html` — the slider/faceSVG logic lives here and nowhere
   else (an anti-drift grep test guards against a second inline copy). The authoritative bake is still
   Python (`thinqee face build-widget`); this is the design loop that writes faces.json. Vanilla only:
   a plain global `QeeFaceDesigner.mount(root, opts)`, no build step. */
(function () {
  const STATES = ["idle", "thinking", "answered", "attention", "declined", "no_coverage", "resting", "error", "happy", "wink"];
  const PRESETS = { up: [0, -1], up_right: [0.7, -0.7], right: [1, 0], down_right: [0.7, 0.7],
    down: [0, 1], down_left: [-0.7, 0.7], left: [-1, 0], up_left: [-0.7, -0.7] };
  const SCAN = [{ g: [-0.85, 0.15], brow: "left" }, { g: [0.85, 0.15], brow: "right" }];
  const scanPhase = () => SCAN[Math.floor(performance.now() / 650) % SCAN.length];
  const REACH = 40;  // viewBox units over which gaze grows 0→max — bigger = gentler
  const SLIDERS = [
    ["eye gap",        ["geometry", "eye", "gap"],            4, 40, 1],
    ["cursor width",   ["geometry", "pupil", "w"],            2, 14, 1],
    ["declined lid",   ["expressions", "declined", "lids", 0], 0, 1, 0.05],
    ["brow tilt",      ["geometry", "brow", "tilt"],          0, 16, 1],
    ["r_max ratio",    ["geometry", "pupil", "r_max_ratio"],  0.1, 0.5, 0.02],
    ["blink min (ms)", ["geometry", "pupil", "blink_ms", 0],  1500, 9000, 250],
  ];

  // People pass faces on, and these strings go into the page as markup. The same patterns as in
  // face/schema.py, which checks the file again before the widget wears it.
  const only = (pattern) => (value) => new RegExp(`^(?:${pattern})$`).test(value);
  const isName = only(String.raw`[\w-]+`), isPath = only(String.raw`[MmLlHhVvCcSsQqTtAaZzEe\d\s.,+-]+`),
    isShapes = only(String.raw`(?:\s*</?(?:g|path|circle|ellipse|rect|line|polyline|polygon)(?:\s+(?:d|cx|cy|r|rx|ry|x|y|x1|y1|x2|y2|width|height|points|transform|fill|stroke|stroke-width|opacity)="[\w\s.,#%()+-]*")*\s*/?>)*\s*`);
  function check(F) {
    const { mouths } = F.geometry, hats = F.hats || {}, bad = (what) => { throw new Error(what); };
    [...Object.keys(mouths), ...Object.keys(hats)].forEach((k) => isName(k) || bad(`the name ${k}`));
    Object.entries(mouths).forEach(([k, v]) => isPath(v) || bad(`mouths.${k} is no path`));
    Object.entries(hats).forEach(([k, v]) => isShapes(v) || bad(`hats.${k} is more than plain shapes`));
    STATES.forEach((s) => (F.expressions[s] && F.cli[s]) || bad(`the expression ${s} is missing`));
    SLIDERS.forEach(([label, path]) => Number.isFinite(getPath(F, path)) || bad(`${label} is no number`));
    ["blink", "wink"].forEach((k) => Number.isFinite(F.overlays[k].ms) || bad(`overlays.${k}.ms is no number`));
    STATES.forEach((s) => faceSVG(F, s, [0, 0], [0, 0], null, null));
  }
  const esc = (text) => String(text).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

  const n = (v) => (Math.round(v * 100) / 100).toString();
  const getPath = (o, p) => p.reduce((a, k) => a[k], o);
  const setPath = (o, p, v) => { let a = o; for (let i = 0; i < p.length - 1; i++) a = a[p[i]]; a[p[p.length - 1]] = v; };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi));
  const kao = (F, s) => (Array.isArray(F.cli[s]) ? F.cli[s].join(" ↔ ") : F.cli[s]);

  // --- pure geometry (a JS mirror of face/svg.py; each takes F, no external mutable state) ---
  function eyeBoxes(F) {
    const g = F.geometry, cx = F.meta.grid[0] / 2, e = g.eye, top = e.cy - e.h / 2;
    return [cx, [cx - e.gap / 2 - e.w, top, e.w, e.h], [cx + e.gap / 2, top, e.w, e.h]];
  }
  function parenPaths(F) {
    const p = F.geometry.paren, w = F.meta.grid[0], lx = p.margin, rx = w - p.margin, my = (p.top + p.bottom) / 2;
    return [`M${n(lx)} ${n(p.top)} Q${n(lx - p.curve)} ${n(my)} ${n(lx)} ${n(p.bottom)}`,
      `M${n(rx)} ${n(p.top)} Q${n(rx + p.curve)} ${n(my)} ${n(rx)} ${n(p.bottom)}`];
  }
  function pupilRect(F, ap, gaze, scale) {
    const [x, y, w, h] = ap, pu = F.geometry.pupil, pw = pu.w * scale, ph = pu.h * scale;
    const rmax = F.geometry.eye.w * pu.r_max_ratio;
    const cx = clamp(x + w / 2 + gaze[0] * rmax, x + pw / 2 + 1, x + w - pw / 2 - 1);
    const cy = clamp(y + h / 2 + gaze[1] * rmax, y + ph / 2 + 1, y + h - ph / 2 - 1);
    return `<rect x="${n(cx - pw / 2)}" y="${n(cy - ph / 2)}" width="${n(pw)}" height="${n(ph)}" rx="${n(Math.min(pw, ph) / 3)}" fill="var(--qee-pupil)"/>`;
  }
  function eyeGroup(F, box, { cross, lidOpen, pupil, gaze, scale, stroke }) {
    const [x, y, w, h] = box, e = F.geometry.eye;
    if (cross) return `<path d="M${n(x)} ${n(y)} L${n(x + w)} ${n(y + h)} M${n(x + w)} ${n(y)} L${n(x)} ${n(y + h)}" fill="none" ${stroke}/>`;
    const screen = `fill="var(--qee-accent)"`, dashH = F.tokens.stroke_w, openH = lidOpen * h;
    if (openH < dashH) { const dy = y + (h - dashH) / 2;   // closed → a filled dash
      return `<rect x="${n(x)}" y="${n(dy)}" width="${n(w)}" height="${n(dashH)}" rx="${n(dashH / 2)}" ${screen}/>`; }
    const ey = y + (h - openH), rx = Math.min(e.rx, openH / 2, w / 2), ap = [x, ey, w, openH];
    let s = `<rect x="${n(x)}" y="${n(ey)}" width="${n(w)}" height="${n(openH)}" rx="${n(rx)}" ${screen}/>`;
    if (pupil) s += pupilRect(F, ap, gaze, scale);
    return s;
  }
  function scaleBox(b, f) { const [x, y, w, h] = b; const nw = w * f, nh = h * f; return [x + (w - nw) / 2, y + (h - nh) / 2, nw, nh]; }
  function browPath(F, box, stroke, style) {
    const [x, y, w] = box, b = F.geometry.brow;
    if (style === "skeptical") { const y0 = y - b.touch_gap;
      return `<path d="M${n(x)} ${n(y0 - b.tilt)} Q${n(x + b.len / 2)} ${n(y0 - b.lift)} ${n(x + b.len)} ${n(y0)}" fill="none" stroke-width="${n(b.w)}" ${stroke}/>`; }
    const bx = x + (w - b.len) / 2, y0 = y - b.touch_gap - b.raise_gap;
    return `<path d="M${n(bx)} ${n(y0)} Q${n(bx + b.len / 2)} ${n(y0 - b.lift)} ${n(bx + b.len)} ${n(y0)}" fill="none" stroke-width="${n(b.w)}" ${stroke}/>`;
  }
  function hatGroup(F, hat) {
    if (!hat || !F.hats || !F.hats[hat]) return "";
    return `<g fill="none" stroke="var(--qee-accent)" stroke-width="${n(F.tokens.stroke_w)}" stroke-linecap="round" stroke-linejoin="round">${F.hats[hat]}</g>`;
  }
  // The tight content view — mirrors svg.py `_view_box` so the designer frames the face exactly like the
  // bake (crops the empty margin; a hat extends the top to y=0). Returns [vx, vy, vw, vh].
  function viewBox(F, hat) {
    const g = F.geometry, sw = F.tokens.stroke_w, w = F.meta.grid[0];
    const browTop = g.eye.cy - g.eye.h / 2 - g.brow.touch_gap - g.brow.raise_gap - g.brow.lift;
    const top = Math.min(browTop, g.paren.top) - sw / 2 - 2;
    const bottom = g.paren.bottom + sw / 2 + 4;
    const left = Math.max(0, g.paren.margin - g.paren.curve * 0.6 - sw / 2 - 2);
    const vw = w - 2 * left;
    return hat ? [left, 0, vw, bottom] : [left, top, vw, bottom - top];
  }
  function faceSVG(F, exprName, gazeL, gazeR, overlay, hatName) {
    const expr = F.expressions[exprName];
    const stroke = `stroke="var(--qee-accent)" stroke-width="${n(F.tokens.stroke_w)}" stroke-linecap="round" stroke-linejoin="round"`;
    const cross = expr.eyes === "cross";
    const pupils = expr.eyes === "screen" && expr.gaze !== "none";
    const scale = expr.pupil_scale || 1;
    let brow = overlay && "brow" in overlay ? overlay.brow : expr.brow;
    const style = expr.brow_style || "raised";
    const lids = (overlay && overlay.lids) || expr.lids;
    if (expr.gaze === "scan") brow = scanPhase().brow;
    let [, lb, rb] = eyeBoxes(F); const [lp, rp] = parenPaths(F);
    if (expr.eye_scale && expr.eye_scale !== 1) { lb = scaleBox(lb, expr.eye_scale); rb = scaleBox(rb, expr.eye_scale); }
    let body = `<path d="${lp}" fill="none" ${stroke}/><path d="${rp}" fill="none" ${stroke}/>`;
    if (expr.eyes === "arc") {  // happy (v3): closed smiling arcs — no screen, no pupil
      const arc = (b) => { const [x, y, w, h] = b;
        return `<path d="M${n(x)} ${n(y + h * 0.62)} Q${n(x + w / 2)} ${n(y + h * 0.08)} ${n(x + w)} ${n(y + h * 0.62)}" fill="none" ${stroke}/>`; };
      body += arc(lb) + arc(rb);
    } else {
      body += eyeGroup(F, lb, { cross, lidOpen: lids[0], pupil: pupils, gaze: gazeL, scale, stroke });
      body += eyeGroup(F, rb, { cross, lidOpen: lids[1], pupil: pupils, gaze: gazeR, scale, stroke });
    }
    if (brow === "left" || brow === "both") body += browPath(F, lb, stroke, style);
    if (brow === "right" || brow === "both") body += browPath(F, rb, stroke, style);
    body += `<path d="${F.geometry.mouths[expr.mouth]}" fill="none" ${stroke}/>`;
    const hatMarkup = hatGroup(F, hatName); body += hatMarkup;
    const vb = viewBox(F, !!hatMarkup);
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${n(vb[0])} ${n(vb[1])} ${n(vb[2])} ${n(vb[3])}" role="img" aria-label="qee ${exprName}">${body}</svg>`;
  }
  // Per-eye gaze (displacement over REACH, capped at r_max): centres on hover, crosses only when the
  // cursor is between the eyes, parallel far away.
  function eyeVectors(F, exprName, el, ptr, presetVec, hatName) {
    const expr = F.expressions[exprName];
    if (expr.gaze === "scan") { const g = scanPhase().g; return [g, g]; }
    if (expr.gaze !== "cursor") return [[0, 0], [0, 0]];
    if (presetVec) return [presetVec, presetVec];
    if (!ptr) return [[0, 0], [0, 0]];
    const rect = el.getBoundingClientRect();
    if (!rect.width) return [[0, 0], [0, 0]];
    const [, lb, rb] = eyeBoxes(F);
    const hasHat = !!(hatName && F.hats && F.hats[hatName]);
    const [vbX, vbY, vbW, vbH] = viewBox(F, hasHat);
    const gazeFor = (b) => {
      const ecx = rect.left + ((b[0] + b[2] / 2 - vbX) / vbW) * rect.width;
      const ecy = rect.top + ((b[1] + b[3] / 2 - vbY) / vbH) * rect.height;
      let gx = ((ptr.x - ecx) * (vbW / rect.width)) / REACH;
      let gy = ((ptr.y - ecy) * (vbH / rect.height)) / REACH;
      const m = Math.hypot(gx, gy); if (m > 1) { gx /= m; gy /= m; }
      return [gx, gy];
    };
    return [gazeFor(lb), gazeFor(rb)];
  }

  const STYLE = `
.qfd { --qee-accent:#e8873c; --qee-pupil:#141210;
  --qfd-bg:#1c1917; --qfd-page:#141210; --qfd-fg:#e8e2d9; --qfd-dim:#97907f; --qfd-line:#2b2723;
  --qfd-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--qfd-fg); font-family: var(--qfd-mono); }
.qfd * { box-sizing: border-box; }
.qfd .qfd-bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }
.qfd button, .qfd label.qfd-file { background: var(--qfd-bg); color: var(--qfd-fg); border: 1px solid var(--qfd-line);
  border-radius: 8px; padding: 8px 12px; font: inherit; font-size: 13px; cursor: pointer; }
.qfd button:hover { border-color: var(--qee-accent); }
.qfd .qfd-status { color: var(--qfd-dim); font-size: 12px; }
.qfd .qfd-hatlabel { color: var(--qfd-dim); font-size: 12px; }
.qfd button.on { border-color: var(--qee-accent); color: var(--qee-accent); }
.qfd .qfd-sliders { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px;
  background: var(--qfd-bg); border: 1px solid var(--qfd-line); border-radius: 10px; padding: 14px; margin-bottom: 18px; }
.qfd .qfd-slider { display: block; font-size: 12px; color: var(--qfd-dim); }
.qfd .qfd-slider input { width: 100%; }
.qfd .qfd-slider b { color: var(--qfd-fg); }
.qfd .qfd-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 14px; margin-bottom: 24px; }
.qfd .qfd-tile { background: var(--qfd-bg); border: 1px solid var(--qfd-line); border-radius: 10px; padding: 10px;
  text-align: center; cursor: pointer; }
.qfd .qfd-tile:hover { border-color: var(--qee-accent); }
.qfd .qfd-tile svg { width: 100%; height: auto; max-height: 130px; }
.qfd .qfd-tile .qfd-name { font-size: 12px; margin-top: 6px; }
.qfd .qfd-tile .qfd-kao { color: var(--qee-accent); font-size: 13px; margin-top: 2px; }
.qfd .qfd-gaze { display: flex; gap: 24px; flex-wrap: wrap; align-items: center;
  background: var(--qfd-bg); border: 1px solid var(--qfd-line); border-radius: 10px; padding: 18px; }
.qfd .qfd-wheel { position: relative; width: 180px; height: 180px; flex: 0 0 auto; }
.qfd .qfd-wheel .qfd-center { position: absolute; left: 50%; top: 50%; width: 96px; height: 100px; transform: translate(-50%, -50%); }
.qfd .qfd-wheel .qfd-center svg { width: 100%; height: 100%; }
.qfd .qfd-wheel button { position: absolute; width: 30px; height: 30px; padding: 0; border-radius: 50%; transform: translate(-50%, -50%); }
.qfd .qfd-track { flex: 1 1 260px; min-height: 130px; border: 1px dashed var(--qfd-line); border-radius: 10px;
  display: flex; align-items: center; justify-content: center; color: var(--qfd-dim); font-size: 12px; padding: 10px; }
.qfd .qfd-track svg { width: 90px; height: 96px; }
.qfd .qfd-h2 { font-size: 13px; color: var(--qfd-dim); text-transform: uppercase; letter-spacing: .5px; margin: 0 0 10px; }`;

  const MARKUP = `
<div class="qfd-bar">
  <button class="qfd-export" type="button">⭳ Export faces.json</button>
  <label class="qfd-file">Load faces.json <input class="qfd-load" type="file" accept=".json" hidden /></label>
  <button class="qfd-reset" type="button">Reset</button>
  <span class="qfd-status">loading…</span>
</div>
<div class="qfd-bar">
  <span class="qfd-hatlabel">occasion hat (overlay — not a state):</span>
  <span class="qfd-hats"></span>
</div>
<div class="qfd-sliders"></div>
<h2 class="qfd-h2">Expressions</h2>
<div class="qfd-grid"></div>
<h2 class="qfd-h2">Gaze — 8 presets + free cursor tracking (move your mouse anywhere)</h2>
<div class="qfd-gaze">
  <div class="qfd-wheel"><div class="qfd-center"></div></div>
  <div class="qfd-track"><span>move the mouse over this page — the pupils follow</span></div>
</div>`;

  let styleInjected = false;
  function injectStyle(doc) {
    if (styleInjected) return;
    const el = doc.createElement("style"); el.textContent = STYLE; doc.head.appendChild(el);
    styleInjected = true;
  }

  // Mount a designer into `root`. opts: { faces?, facesUrl='./faces.json', onChange?(faces) }.
  // Returns { getFaces, setFaces, destroy }.
  function mount(root, opts = {}) {
    const doc = root.ownerDocument || document;
    injectStyle(doc);
    root.classList.add("qfd");
    root.innerHTML = MARKUP;
    const q = (sel) => root.querySelector(sel);

    let F = null, PRISTINE = null, currentHat = null;
    let pointer = null, presetVec = null, winkUntil = 0, blinkUntil = 0, nextBlink = 0, raf = 0;
    const onChange = typeof opts.onChange === "function" ? opts.onChange : () => {};

    function activeOverlay(s) {
      const now = performance.now();
      if (s !== "idle" && s !== "answered") return null;
      if (now < winkUntil) { const w = F.overlays.wink;
        return { lids: w.lid === "right" ? [1, 0] : [0, 1], brow: w.brow }; }
      if (now < blinkUntil) return { lids: [0, 0] };
      return null;
    }
    function paint(host, exprName, overlay) {
      const [gl, gr] = eyeVectors(F, exprName, host, pointer, presetVec, currentHat);
      const svg = faceSVG(F, exprName, gl, gr, overlay, currentHat);
      if (host.__q !== svg) { host.__q = svg; host.innerHTML = svg; }  // no DOM write unless changed
    }
    function renderLive() {
      STATES.forEach((s) => { const host = root.querySelector(`[data-face="${s}"]`); if (host) paint(host, s, activeOverlay(s)); });
      paint(q(".qfd-center"), "idle", activeOverlay("idle"));
      paint(q(".qfd-track"), "idle", null);
    }
    function tick() {
      const now = performance.now();
      if (now > nextBlink) { blinkUntil = now + (F ? F.overlays.blink.ms : 120);
        const [lo, hi] = F ? F.geometry.pupil.blink_ms : [4000, 7000];
        nextBlink = now + lo + Math.random() * (hi - lo); }
      if (F && !doc.hidden) renderLive();   // a hidden tab paints nothing (the loop stays cheap)
      raf = requestAnimationFrame(tick);
    }
    function renderTiles() {
      q(".qfd-grid").innerHTML = STATES.map((s) =>
        `<div class="qfd-tile" data-s="${s}"><div class="qfd-svg" data-face="${s}"></div>
         <div class="qfd-name">${s}</div><div class="qfd-kao">${esc(kao(F, s))}</div></div>`).join("");
      q(".qfd-grid").querySelectorAll(".qfd-tile").forEach((t) =>
        (t.onclick = () => { winkUntil = performance.now() + F.overlays.wink.ms; }));
    }
    function renderSliders() {
      q(".qfd-sliders").innerHTML = SLIDERS.map(([label, path, min, max, step], i) => {
        const val = getPath(F, path);
        return `<label class="qfd-slider">${label}: <b data-sv="${i}">${n(val)}</b>
          <input type="range" min="${min}" max="${max}" step="${step}" value="${val}" data-i="${i}"></label>`;
      }).join("");
      q(".qfd-sliders").querySelectorAll("input").forEach((inp) => (inp.oninput = () => {
        const i = +inp.dataset.i, val = +inp.value;
        setPath(F, SLIDERS[i][1], val); root.querySelector(`[data-sv="${i}"]`).textContent = n(val);
        onChange(F);
      }));
    }
    function renderHats() {
      const names = ["none", ...Object.keys(F.hats || {})];
      q(".qfd-hats").innerHTML = names.map((h) =>
        `<button type="button" data-hat="${h}" class="${(currentHat || "none") === h ? "on" : ""}">${h}</button>`).join(" ");
      q(".qfd-hats").querySelectorAll("button").forEach((b) => (b.onclick = () => {
        currentHat = b.dataset.hat === "none" ? null : b.dataset.hat;
        q(".qfd-hats").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
      }));
    }
    function placePresets() {
      const R = 74, cx = 90, cy = 90, wheel = q(".qfd-wheel");
      Object.entries(PRESETS).forEach(([name, [dx, dy]]) => {
        const b = doc.createElement("button"); b.type = "button"; b.textContent = "•"; b.title = name;
        b.style.left = (cx + dx * R) + "px"; b.style.top = (cy + dy * R) + "px";
        b.onclick = () => { presetVec = [dx, dy]; pointer = null; };
        wheel.appendChild(b);
      });
    }
    function apply(faces) {
      check(faces);  // the face on the page stays if this one is not right
      F = faces; PRISTINE = PRISTINE || JSON.parse(JSON.stringify(faces));
      renderSliders(); renderTiles(); renderHats();
      q(".qfd-status").textContent = `loaded · ${F.meta.character} v${F.meta.version}`;
      onChange(F);
    }

    const onPointer = (e) => { pointer = { x: e.clientX, y: e.clientY }; presetVec = null; };
    addEventListener("pointermove", onPointer, { passive: true });

    q(".qfd-export").onclick = () => {
      const blob = new Blob([JSON.stringify(F, null, 2) + "\n"], { type: "application/json" });
      const a = doc.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "faces.json"; a.click();
    };
    q(".qfd-load").onchange = (e) => {
      const file = e.target.files[0]; if (!file) return;
      e.target.value = "";  // or the same file, corrected, would be no change
      file.text().then((t) => apply(JSON.parse(t))).catch((err) => {
        q(".qfd-status").textContent = `${file.name} was not loaded: ${err.message}`; });
    };
    q(".qfd-reset").onclick = () => { if (PRISTINE) apply(JSON.parse(JSON.stringify(PRISTINE))); };

    placePresets();
    raf = requestAnimationFrame(tick);

    if (opts.faces) {
      apply(JSON.parse(JSON.stringify(opts.faces)));
    } else {
      // Auto-load the sibling faces.json (served by `thinqee face preview`); file:// falls back to Load.
      fetch(opts.facesUrl || "./faces.json").then((r) => r.json()).then(apply).catch(() => {
        q(".qfd-status").textContent = "couldn't auto-load faces.json — use “Load faces.json” (or run `thinqee face preview`).";
      });
    }

    return {
      getFaces: () => F,
      setFaces: (faces) => apply(faces),
      destroy: () => { cancelAnimationFrame(raf); removeEventListener("pointermove", onPointer); },
    };
  }

  const api = { mount, faceSVG, eyeVectors, STATES };
  if (typeof window !== "undefined") window.QeeFaceDesigner = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
