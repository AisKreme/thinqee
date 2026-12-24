# SPDX-License-Identifier: Apache-2.0
"""The Master-SVG generator — one parametric face, no hand-drawn artwork (Slice Q1.1).

``render_svg`` bakes a single expression into a small, self-contained SVG (< 2 KB) whose every
coordinate derives from ``faces.json`` parameters. It is used for the static identity assets
(favicon, OG card) and as the parity reference the tests grep against. The Web widget (Q2) reuses
the same geometry in JS to switch states live; the CLI (Q3) renders the kaomoji echo instead.

Pure stdlib string building — importing an SVG library would be heavier than the feature (Ponytail).
"""

from __future__ import annotations

from thinqee.face.schema import Faces, load_faces


def _n(value: float) -> str:
    """Compact number formatting — drop the trailing ``.0`` so the SVG stays under budget."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(value, hi))


def _scale_box(box: tuple, factor: float) -> tuple:
    """Grow (or shrink) a ``(x, y, w, h)`` box about its own centre."""
    x, y, w, h = box
    nw, nh = w * factor, h * factor
    return (x + (w - nw) / 2, y + (h - nh) / 2, nw, nh)


def _eye_boxes(faces: Faces) -> tuple[float, tuple, tuple]:
    """Return ``(cx, left_box, right_box)`` where a box is ``(x, y, w, h)``, from the eye params."""
    g = faces.geometry
    cx = faces.meta.grid[0] / 2
    e = g.eye
    top = e.cy - e.h / 2
    left = (cx - e.gap / 2 - e.w, top, e.w, e.h)
    right = (cx + e.gap / 2, top, e.w, e.h)
    return cx, left, right


def _paren_paths(faces: Faces) -> tuple[str, str]:
    p = faces.geometry.paren
    w = faces.meta.grid[0]
    lx = p.margin
    rx = w - p.margin
    left = f"M{_n(lx)} {_n(p.top)} Q{_n(lx - p.curve)} {_n((p.top + p.bottom) / 2)} {_n(lx)} {_n(p.bottom)}"
    right = f"M{_n(rx)} {_n(p.top)} Q{_n(rx + p.curve)} {_n((p.top + p.bottom) / 2)} {_n(rx)} {_n(p.bottom)}"
    return left, right


def _pupil_rect(faces: Faces, aperture: tuple, gaze: tuple[float, float], scale: float) -> str:
    """Draw the block-cursor pupil, clamped to stay inside the (possibly lidded) eye aperture."""
    x, y, w, h = aperture
    pu = faces.geometry.pupil
    pw, ph = pu.w * scale, pu.h * scale
    r_max = faces.geometry.eye.w * pu.r_max_ratio
    cx = _clamp(x + w / 2 + gaze[0] * r_max, x + pw / 2 + 1, x + w - pw / 2 - 1)
    cy = _clamp(y + h / 2 + gaze[1] * r_max, y + ph / 2 + 1, y + h - ph / 2 - 1)
    rx = min(pw, ph) / 3
    return (f'<rect x="{_n(cx - pw / 2)}" y="{_n(cy - ph / 2)}" width="{_n(pw)}" '
            f'height="{_n(ph)}" rx="{_n(rx)}" fill="var(--qee-pupil,{faces.tokens.pupil})"/>')


def _eye_group(faces: Faces, box: tuple, *, cross: bool, lid_open: float,
               pupil: bool, gaze: tuple[float, float], scale: float, stroke: str) -> str:
    """One eye: a filled orange *screen* with a dark block-cursor pupil carved into it.

    Openness lowers a lid, shrinking the screen from the top; at 0 the screen switches off to a
    short filled dash (the ``-_-`` resting look). ``error`` uses a stroked × instead of a screen.
    """
    x, y, w, h = box
    if cross:
        return (f'<path d="M{_n(x)} {_n(y)} L{_n(x + w)} {_n(y + h)} '
                f'M{_n(x + w)} {_n(y)} L{_n(x)} {_n(y + h)}" fill="none" {stroke}/>')
    screen = f'fill="var(--qee-accent,{faces.tokens.accent})"'
    dash_h = faces.tokens.stroke_w
    open_h = lid_open * h
    if open_h < dash_h:  # closed → the screen is off, a filled dash remains
        dy = y + (h - dash_h) / 2
        return (f'<rect x="{_n(x)}" y="{_n(dy)}" width="{_n(w)}" height="{_n(dash_h)}" '
                f'rx="{_n(dash_h / 2)}" {screen}/>')
    ey = y + (h - open_h)  # anchor the screen at the bottom; the lid comes down from the top
    rx = min(faces.geometry.eye.rx, open_h / 2, w / 2)
    parts = [f'<rect x="{_n(x)}" y="{_n(ey)}" width="{_n(w)}" height="{_n(open_h)}" '
             f'rx="{_n(rx)}" {screen}/>']
    if pupil:
        parts.append(_pupil_rect(faces, (x, ey, w, open_h), gaze, scale))
    return "".join(parts)


def _brow_d(faces: Faces, box: tuple, style: str) -> str:
    """The ``d`` for one brow. ``skeptical`` touches the eye and dips inward; ``raised`` arches clear."""
    x, y, w = box[0], box[1], box[2]
    b = faces.geometry.brow
    if style == "skeptical":
        y0 = y - b.touch_gap
        return (f"M{_n(x)} {_n(y0 - b.tilt)} Q{_n(x + b.len / 2)} {_n(y0 - b.lift)} "
                f"{_n(x + b.len)} {_n(y0)}")
    bx = x + (w - b.len) / 2
    y0 = y - b.touch_gap - b.raise_gap
    return f"M{_n(bx)} {_n(y0)} Q{_n(bx + b.len / 2)} {_n(y0 - b.lift)} {_n(bx + b.len)} {_n(y0)}"


def _cross_d(box: tuple) -> str:
    """The ``d`` for one crossed (×) eye, used by the ``error`` state."""
    x, y, w, h = box
    return f"M{_n(x)} {_n(y)} L{_n(x + w)} {_n(y + h)} M{_n(x + w)} {_n(y)} L{_n(x)} {_n(y + h)}"


def _arc_d(box: tuple) -> str:
    """The ``d`` for one smiling arc eye (^), used by the ``happy`` state (schema v3)."""
    x, y, w, h = box
    return f"M{_n(x)} {_n(y + h * 0.62)} Q{_n(x + w / 2)} {_n(y + h * 0.08)} {_n(x + w)} {_n(y + h * 0.62)}"


def _brow_path(faces: Faces, box: tuple, stroke: str, *, style: str) -> str:
    b = faces.geometry.brow
    return f'<path d="{_brow_d(faces, box, style)}" fill="none" stroke-width="{_n(b.w)}" {stroke}/>'


def face_inner(
    faces: Faces,
    expression: str = "idle",
    *,
    gaze: tuple[float, float] = (0.0, 0.0),
) -> str:
    """The face markup without the ``<svg>`` wrapper — for composing into larger canvases (OG card)."""
    expr = faces.expressions[expression]
    stroke = (f'stroke="var(--qee-accent,{faces.tokens.accent})" '
              f'stroke-width="{_n(faces.tokens.stroke_w)}" stroke-linecap="round" '
              f'stroke-linejoin="round"')

    # Only "cursor" tracks the pointer; "scan" (thinking) keeps the cursor centred and moves the brow
    # instead — a cursor that slides while the brow also moves reads as a head turn, not a brow raise.
    active_gaze = gaze if expr.gaze == "cursor" else (0.0, 0.0)
    pupils = expr.eyes == "screen" and expr.gaze != "none"

    _, left_box, right_box = _eye_boxes(faces)
    if expr.eye_scale != 1.0:  # widen both screens for alert states (attention, no_coverage)
        left_box, right_box = _scale_box(left_box, expr.eye_scale), _scale_box(right_box, expr.eye_scale)
    lp, rp = _paren_paths(faces)
    cross = expr.eyes == "cross"

    if expr.eyes == "arc":  # happy: both eyes are closed smiling arcs — no screen, no pupil
        eyes = [f'<path d="{_arc_d(left_box)}" fill="none" {stroke}/>',
                f'<path d="{_arc_d(right_box)}" fill="none" {stroke}/>']
    else:
        eyes = [
            _eye_group(faces, left_box, cross=cross, lid_open=expr.lids[0], pupil=pupils,
                       gaze=active_gaze, scale=expr.pupil_scale, stroke=stroke),
            _eye_group(faces, right_box, cross=cross, lid_open=expr.lids[1], pupil=pupils,
                       gaze=active_gaze, scale=expr.pupil_scale, stroke=stroke),
        ]
    body = [
        f'<path d="{lp}" fill="none" {stroke}/>',
        f'<path d="{rp}" fill="none" {stroke}/>',
        *eyes,
    ]
    if expr.brow in ("left", "both"):
        body.append(_brow_path(faces, left_box, stroke, style=expr.brow_style))
    if expr.brow in ("right", "both"):
        body.append(_brow_path(faces, right_box, stroke, style=expr.brow_style))
    body.append(f'<path d="{faces.geometry.mouths[expr.mouth]}" fill="none" {stroke}/>')
    return "".join(body)


def _hat_group(faces: Faces, hat: str) -> str:
    """Wrap an occasion hat's markup in the shared stroke style. Empty if the hat is unknown."""
    markup = faces.hats.get(hat)
    if not markup:
        return ""
    return (f'<g fill="none" stroke="var(--qee-accent,{faces.tokens.accent})" '
            f'stroke-width="{_n(faces.tokens.stroke_w)}" stroke-linecap="round" '
            f'stroke-linejoin="round">{markup}</g>')


# Distance (viewBox units) over which the gaze grows 0→max — mirrors the preview. Bigger = gentler.
REACH = 40.0
_TRACK_STATES = ("idle", "answered")  # the states whose pupils follow the cursor


def _view_box(faces: Faces, *, hat: bool = False) -> tuple[float, float, float, float]:
    """The tight content view — crops the empty margin so the glyph fills its box (Q5.2). Derived from the
    geometry (highest raised brow → below the parens/mouth, symmetric side margin), so it follows a fork's
    faces.json. When a hat is worn, extend the top up to y=0 so the hat never clips. The gaze spec exports
    this box; the renderer maps the cursor through it (``qee-core.js`` stays geometry-free)."""
    g = faces.geometry
    sw = faces.tokens.stroke_w
    w = faces.meta.grid[0]
    brow_top = g.eye.cy - g.eye.h / 2 - g.brow.touch_gap - g.brow.raise_gap - g.brow.lift
    top = min(brow_top, g.paren.top) - sw / 2 - 2
    bottom = g.paren.bottom + sw / 2 + 4
    left = max(0.0, g.paren.margin - g.paren.curve * 0.6 - sw / 2 - 2)
    vw = w - 2 * left
    vy, vh = (0.0, bottom) if hat else (top, bottom - top)
    return round(left, 2), round(vy, 2), round(vw, 2), round(vh, 2)
_BROW_CLASS = {("raised", "left"): "rl", ("raised", "right"): "rr",
               ("skeptical", "left"): "sl", ("skeptical", "right"): "sr"}


def _lid_height(faces: Faces, lid_open: float) -> float:
    """Bg-lid height that covers a filled screen from the top; a closed eye keeps a dash strip."""
    h, dash = faces.geometry.eye.h, faces.tokens.stroke_w
    return min((1 - lid_open) * h, h - dash)


def render_widget_svg(faces: Faces | None = None) -> tuple[str, str]:
    """Bake the multi-state widget SVG + scoped CSS (Q2). All variants are persistent elements; the CSS,
    keyed by ``data-expression``/``data-overlay`` on the root, toggles them and animates the transitions.
    ``qee-renderer.js`` only flips those attributes and sets ``--qee-g*`` — it holds no geometry.
    Returns ``(svg_markup, css)``. Every coordinate derives from ``faces.json``."""
    faces = faces if faces is not None else load_faces()
    w, h = faces.meta.grid
    _, lbox, rbox = _eye_boxes(faces)
    e, pu = faces.geometry.eye, faces.geometry.pupil
    lcx, lcy = lbox[0] + lbox[2] / 2, lbox[1] + lbox[3] / 2
    rcx, rcy = rbox[0] + rbox[2] / 2, rbox[1] + rbox[3] / 2
    prx = min(pu.w, pu.h) / 3
    lp, rp = _paren_paths(faces)

    def _eye_g(cls: str, box: tuple) -> str:
        x, y, bw, bh = box
        pcx, pcy = x + bw / 2, y + bh / 2
        return (
            f'<g class="qee-eye {cls}">'
            f'<rect class="qee-screen" x="{_n(x)}" y="{_n(y)}" width="{_n(bw)}" height="{_n(bh)}" rx="{_n(e.rx)}"/>'
            f'<rect class="qee-pupil" x="{_n(pcx - pu.w / 2)}" y="{_n(pcy - pu.h / 2)}" '
            f'width="{_n(pu.w)}" height="{_n(pu.h)}" rx="{_n(prx)}"/>'
            f'<rect class="qee-lid" x="{_n(x - 0.6)}" y="{_n(y - 0.6)}" width="{_n(bw + 1.2)}" height="0"/>'
            f"</g>"
        )

    vb = _view_box(faces)
    m = faces.geometry.mouths
    markup = (
        f'<svg class="qee" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{_n(vb[0])} {_n(vb[1])} {_n(vb[2])} {_n(vb[3])}" '
        f'data-expression="idle" data-overlay="none" aria-hidden="true">'
        f'<path class="qee-paren" d="{lp}"/><path class="qee-paren" d="{rp}"/>'
        f'{_eye_g("qee-eye-l", lbox)}{_eye_g("qee-eye-r", rbox)}'
        f'<path class="qee-cross qee-cross-l" d="{_cross_d(lbox)}"/>'
        f'<path class="qee-cross qee-cross-r" d="{_cross_d(rbox)}"/>'
        f'<path class="qee-arc qee-arc-l" d="{_arc_d(lbox)}"/>'
        f'<path class="qee-arc qee-arc-r" d="{_arc_d(rbox)}"/>'
        f'<path class="qee-brow qee-brow-rl" d="{_brow_d(faces, lbox, "raised")}"/>'
        f'<path class="qee-brow qee-brow-rr" d="{_brow_d(faces, rbox, "raised")}"/>'
        f'<path class="qee-brow qee-brow-sl" d="{_brow_d(faces, lbox, "skeptical")}"/>'
        f'<path class="qee-brow qee-brow-sr" d="{_brow_d(faces, rbox, "skeptical")}"/>'
        + "".join(f'<path class="qee-mouth qee-mouth-{name}" d="{d}"/>' for name, d in m.items())
        + '<g class="qee-hat" aria-hidden="true"></g></svg>'
    )

    css = _widget_css(faces, (lcx, lcy), (rcx, rcy))
    return markup, css


def _widget_css(faces: Faces, lc: tuple, rc: tuple) -> str:
    t, e = faces.tokens, faces.geometry.eye
    r_max = e.w * faces.geometry.pupil.r_max_ratio
    dash_lid = _n(_lid_height(faces, 0.0))  # both lids closed → dash
    amp = _n(r_max * 0.7)                    # thinking scan amplitude
    vb = _view_box(faces)                    # the face box aspect follows the cropped content view
    # Colours use var(--qee-*, <baked default>): an embedder overrides by setting --qee-accent on any
    # ancestor; the fallback hex applies otherwise. (Never declare the var on .qee — that would defeat
    # the override.) In the widget, the colours of the face are also the defaults of everything around it.
    acc, pup, bg = f"var(--qee-accent,{t.accent})", f"var(--qee-pupil,{t.pupil})", f"var(--qee-bg,{t.bg})"
    base = [
        f":host{{--_face-accent:{t.accent};--_face-pupil:{t.pupil}}}",
        f".qee-face{{display:inline-block;width:44px;aspect-ratio:{_n(vb[2])}/{_n(vb[3])};flex:0 0 auto}}",
        ".qee-sr{position:absolute;width:1px;height:1px;overflow:hidden;"
        "clip:rect(0 0 0 0);white-space:nowrap}",
        ".qee{width:100%;height:100%;overflow:visible}",
        f".qee-paren,.qee-mouth,.qee-cross,.qee-arc{{fill:none;stroke:{acc};"
        f"stroke-width:{_n(t.stroke_w)};stroke-linecap:round;stroke-linejoin:round}}",
        f".qee-brow{{fill:none;stroke:{acc};stroke-width:{_n(faces.geometry.brow.w)};"
        "stroke-linecap:round;stroke-linejoin:round;opacity:0;transition:opacity .15s}",
        f".qee-screen{{fill:{acc}}}",
        f".qee-pupil{{fill:{pup};transform-box:fill-box;transform-origin:center;"
        "transition:transform .12s}",
        f".qee-lid{{fill:{bg};transition:height .18s}}",
        ".qee-eye{transition:transform .18s}",
        f".qee-eye-l{{transform-origin:{_n(lc[0])}px {_n(lc[1])}px}}",
        f".qee-eye-r{{transform-origin:{_n(rc[0])}px {_n(rc[1])}px}}",
        ".qee-eye-l .qee-pupil{transform:translate(var(--qee-glx,0px),var(--qee-gly,0px)) "
        "scale(var(--qee-ps,1))}",
        ".qee-eye-r .qee-pupil{transform:translate(var(--qee-grx,0px),var(--qee-gry,0px)) "
        "scale(var(--qee-ps,1))}",
        ".qee-mouth,.qee-cross,.qee-arc{opacity:0;transition:opacity .15s}",
    ]
    rules: list[str] = []
    for name, expr in faces.expressions.items():
        sel = f'.qee[data-expression="{name}"]'
        rules.append(f"{sel} .qee-mouth-{expr.mouth}{{opacity:1}}")
        if expr.eye_scale != 1.0:
            rules.append(f"{sel} .qee-eye{{transform:scale({_n(expr.eye_scale)})}}")
        if expr.pupil_scale != 1.0:
            rules.append(f"{sel}{{--qee-ps:{_n(expr.pupil_scale)}}}")
        hl, hr = _lid_height(faces, expr.lids[0]), _lid_height(faces, expr.lids[1])
        if hl > 0.01:
            rules.append(f"{sel} .qee-eye-l .qee-lid{{height:{_n(hl)}px}}")
        if hr > 0.01:
            rules.append(f"{sel} .qee-eye-r .qee-lid{{height:{_n(hr)}px}}")
        if expr.eyes == "cross":
            rules.append(f"{sel} .qee-screen,{sel} .qee-lid,{sel} .qee-pupil{{opacity:0}}"
                         f"{sel} .qee-cross{{opacity:1}}")
        elif expr.eyes == "arc":
            rules.append(f"{sel} .qee-screen,{sel} .qee-lid,{sel} .qee-pupil{{opacity:0}}"
                         f"{sel} .qee-arc{{opacity:1}}")
        elif expr.gaze == "none":
            rules.append(f"{sel} .qee-pupil{{opacity:0}}")
        # Brows: thinking flickers (animation, below); the rest show statically.
        if name != "thinking" and expr.brow:
            sides = ("left", "right") if expr.brow == "both" else (expr.brow,)
            for side in sides:
                rules.append(f"{sel} .qee-brow-{_BROW_CLASS[(expr.brow_style, side)]}{{opacity:1}}")

    overlay = [
        f'.qee[data-overlay="blink"] .qee-lid{{height:{dash_lid}px}}',
        f'.qee[data-overlay="wink"] .qee-eye-r .qee-lid{{height:{dash_lid}px}}',
        '.qee[data-overlay="wink"] .qee-brow-rl{opacity:1}',
    ]
    scan = [
        '.qee[data-expression="thinking"] .qee-pupil{animation:qee-scan 1300ms steps(1) infinite}',
        '.qee[data-expression="thinking"] .qee-brow-rl{animation:qee-flick-l 1300ms steps(1) infinite}',
        '.qee[data-expression="thinking"] .qee-brow-rr{animation:qee-flick-r 1300ms steps(1) infinite}',
        f"@keyframes qee-scan{{0%,50%{{transform:translateX(-{amp}px)}}"
        f"50.01%,100%{{transform:translateX({amp}px)}}}}",
        "@keyframes qee-flick-l{0%,50%{opacity:1}50.01%,100%{opacity:0}}",
        "@keyframes qee-flick-r{0%,50%{opacity:0}50.01%,100%{opacity:1}}",
    ]
    reduced = [
        "@media (prefers-reduced-motion:reduce){",
        ".qee *{transition:none!important;animation:none!important}",
        '.qee[data-expression="thinking"] .qee-brow-rl{opacity:1}}',
    ]
    return "".join(base + rules + overlay + scan + reduced)


def widget_spec(faces: Faces | None = None) -> dict:
    """The minimal gaze/timing geometry ``qee-renderer.js`` reads (so it holds no literals of its own)."""
    faces = faces if faces is not None else load_faces()
    _, lbox, rbox = _eye_boxes(faces)
    e = faces.geometry.eye
    return {
        "grid": list(faces.meta.grid),
        "view": list(_view_box(faces)),   # [vx,vy,vw,vh] — the cropped content box the gaze maps through
        "eyes": {"l": [lbox[0] + lbox[2] / 2, lbox[1] + lbox[3] / 2],
                 "r": [rbox[0] + rbox[2] / 2, rbox[1] + rbox[3] / 2]},
        "rMax": e.w * faces.geometry.pupil.r_max_ratio,
        "reach": REACH,
        "blinkMs": list(faces.geometry.pupil.blink_ms),
        "blinkDur": faces.overlays.blink.ms,
        "winkDur": faces.overlays.wink.ms,
        "trackStates": list(_TRACK_STATES),
    }


def render_svg(
    faces: Faces | None = None,
    expression: str = "idle",
    *,
    gaze: tuple[float, float] = (0.0, 0.0),
    hat: str | None = None,
) -> str:
    """Bake one expression into a self-contained SVG string.

    ``gaze`` is a normalised ``(dx, dy)`` vector; it only applies to the cursor-tracking states.
    ``hat`` optionally draws an occasion overlay (e.g. ``"cylinder"``) — decoration with a trigger,
    never a state.
    """
    faces = faces if faces is not None else load_faces()
    hat_markup = _hat_group(faces, hat) if hat else ""
    # The tight content view crops the empty margin so the glyph fills its box; a worn hat extends the
    # view up to y=0 so it never clips (Q5.2).
    vx, vy, vw, vh = _view_box(faces, hat=bool(hat_markup))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="{_n(vx)} {_n(vy)} {_n(vw)} {_n(vh)}" '
            f'width="{_n(vw)}" height="{_n(vh)}" role="img" aria-label="qee {expression}">'
            + face_inner(faces, expression, gaze=gaze) + hat_markup + "</svg>")
