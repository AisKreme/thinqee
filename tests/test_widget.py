"""Slice Q2/Q4.0 — the served widget bundle: generated, in sync, a geometry-free & skin-free core,
budgeted, accessible, and its embed snippet dogfooded by the docs."""

from __future__ import annotations

import gzip
import re
from pathlib import Path

import pytest

from thinqee.face.schema import STATES
from thinqee.face.svg import render_widget_svg
from thinqee.face.widget import (
    CHAT_JS,
    CORE_JS,
    EMBED_SNIPPET,
    EMBED_SNIPPET_CHAT,
    MARK_BEGIN,
    TERMINAL_JS,
    WIDGET_JS,
    build_bundle,
    check_widget_sync,
)

ROOT = Path(__file__).resolve().parents[1]
CORE = CORE_JS.read_text(encoding="utf-8")
TERMINAL = TERMINAL_JS.read_text(encoding="utf-8")
CHAT = CHAT_JS.read_text(encoding="utf-8")


def test_widget_svg_has_all_states_and_elements() -> None:
    svg, css = render_widget_svg()
    for cls in ("qee-eye-l", "qee-eye-r", "qee-pupil", "qee-lid", "qee-cross-l",
                "qee-brow-rl", "qee-brow-sl", "qee-mouth-smile", "qee-mouth-wave"):
        assert cls in svg, cls
    for state in STATES:
        assert f'data-expression="{state}"' in css, state


def test_bundle_is_in_sync_with_the_generator() -> None:
    """Fails if faces.json / the widget sources changed without `thinqee face build-widget`."""
    assert check_widget_sync(), "qee-widget.js is stale — run: thinqee face build-widget"
    assert WIDGET_JS.read_text(encoding="utf-8") == build_bundle()


def test_core_is_geometry_free() -> None:
    """The core only flips data-* and sets --qee-g*; all geometry comes from #qee-spec."""
    assert "<path" not in CORE and " d=" not in CORE and "viewBox" not in CORE
    assert 'querySelector("#qee-spec")' in CORE
    for ref in ("spec.eyes", "spec.rMax", "spec.reach", "spec.grid"):
        assert ref in CORE, ref
    for out in ("data-expression", "data-overlay", "--qee-glx", "--qee-grx"):
        assert out in CORE, out


def test_core_is_skin_free() -> None:
    """No skin-specific code lives in the shared core (the seam is clean for Q4.4's <qee-chat>)."""
    for word in ("terminal", "chat"):
        assert not re.search(rf"\b{word}\b", CORE, re.IGNORECASE), f"core mentions {word!r}"


def test_skins_have_double_registration_guard() -> None:
    for src, tag in ((TERMINAL, "qee-terminal"), (CHAT, "qee-chat")):
        assert f'customElements.get("{tag}")' in src
        assert f'customElements.define("{tag}"' in src


def test_chat_consumes_only_the_core_seam() -> None:
    """<qee-chat> is built purely on QeeCore — the Q4.4 seam. It never re-implements the face or protocol."""
    assert "QeeCore" in CHAT
    assert "<path" not in CHAT and "viewBox" not in CHAT  # no second SVG source; uses the injected block
    assert 'customElements.define("qee-chat"' in CHAT
    # both faces (launcher + header) are driven through the shared mountFace, not a private renderer
    assert CHAT.count("mountFace(") == 2


def test_bundle_registers_both_skins() -> None:
    bundle = build_bundle()
    assert 'customElements.define("qee-terminal"' in bundle
    assert 'customElements.define("qee-chat"' in bundle


def test_bundle_budget() -> None:
    """Gzip is the transfer size that matters (Caddy gzips): the whole bundle — core + both skins + face.
    Budget = measured reality + a small deliberate buffer, set on purpose here rather than nudged up per
    feature (Q9.5). Measured 12 414 B after Q9 (per-language voice touches no JS; Q9.3's rAF idle
    short-circuit + Q9.4's theme-aware Mermaid add a few hundred bytes). Q16's feedback bit measured
    13 430 B → budget 14 000 B. Q24 (faces v3) added the happy/wink/curious states, the cache tag, and
    focus→curious wiring → budget 16 000 B. Later the `noted` and `curious` faces were removed and the
    feedback row gained a visible "Was this helpful?" prompt (net smaller). Budget stays 16 000 B —
    headroom, not a target. One justified rise per feature; over it the feature gets trimmed, not the budget."""
    gz = len(gzip.compress(WIDGET_JS.read_bytes()))
    assert gz <= 16000, f"widget bundle gzipped budget exceeded: {gz} B"


def test_chat_skin_uncompressed_budget() -> None:
    """The chat skin's stripped source (what the bundle carries): base chat + note-launcher/morph
    (Addendum B) + mobile hardening (C) + tilt/fold + draggable chat-head (D) + Q9.4 Mermaid theme +
    Q16's feedback glyph row. Re-measured 31 284 B after the Art. 50 first-contact notice (which also
    absorbed the Q24 cache tag + fb_prompt growth the last measure predated); budget 32 KiB (~1.5 KiB
    headroom). Crossing it is a prompt to re-measure, not nudge."""
    from thinqee.face.widget import _strip_js

    size = len(_strip_js(CHAT).encode("utf-8"))
    assert size <= 32 * 1024, f"chat skin uncompressed budget exceeded: {size} B"


def test_the_widget_names_no_other_server() -> None:
    """Whoever embeds the bundle trusts the server it came from and nobody else. A diagram in an answer
    used to make it load a library from a CDN into that page. What starts with schema.org is a term of that
    vocabulary, not an address to fetch."""
    for name, src in (("core", CORE), ("terminal", TERMINAL), ("chat", CHAT)):
        assert not re.findall(r"https?://(?!schema\.org/)[^\s\"'`)]+|\bimport\(", src), name


def test_code_and_bold_in_an_answer_are_shown_as_such() -> None:
    """Notes are Markdown, and a model repeats what it reads. Everything is escaped first, so an answer brings
    no tag of its own. A link stays text: it could lead anywhere, and the sources have theirs."""
    assert "const prose = (text) => styled(esc(text));" in CORE
    [(marks, shown)] = re.findall(r"const MARKS = /(.+)/g;\n(.+?)\n  const prose", CORE, re.DOTALL)
    assert set(re.findall(r"<[^>]*>", shown)) == {f"<{end}{tag}>" for tag in ("pre", "code", "strong") for end in ("", "/")}
    for text, block, code, bold in (
        ("Install:\n\n```bash\npip install x\n```\n\nDone.", "pip install x\n", "", ""),
        ("Run `pip install x`.", "", "pip install x", ""),
        ("Pass ``**kwargs``.", "", "**kwargs", ""),
        ("Do it **`now`**.", "", "", "`now`"),
    ):
        assert re.findall(marks, text) == [(block, code, bold)], text
    for text in ("2 ** 3 ** 4", "one ` alone", "```bash\nnever closed", "[here](https://evil.example)", "* a\n* b"):
        assert not re.search(marks, text), text
    for name, skin in (("terminal", TERMINAL), ("chat", CHAT)):
        assert "${marked(d, prose(d.answer))}" in skin and "const esc" not in skin, name


def test_there_is_no_line_under_an_answer_with_nothing_below_it() -> None:
    """A refusal has no sources, and without THINQEE_CONTACT_EMAIL no address either."""
    for name, skin in (("terminal", TERMINAL), ("chat", CHAT)):
        assert ".meta:empty { display: none; }" in skin, name
        assert re.search(r'<div class="meta">\$\{[^<>]*\}</div>', skin), f"{name}: a blank inside is not :empty"


def test_a_page_with_a_strict_policy_need_not_allow_inline_styles() -> None:
    """A Content-Security-Policy refuses a <style> and a style attribute, in a shadow root as well. A sheet
    made by a script is exempt."""
    from thinqee.face.schema import load_faces
    from thinqee.face.svg import render_widget_svg

    assert "adoptedStyleSheets" in CORE
    for name, skin in (("terminal", TERMINAL), ("chat", CHAT)):
        assert "fill(root, HTML);" in skin and "root.innerHTML" not in skin, name
        assert not re.findall(r"""\bstyle=["'$]|setAttribute\(["']style""", skin), name
    assert "style=" not in render_widget_svg(load_faces())[0]


def test_the_widget_asks_the_server_it_was_loaded_from() -> None:
    """Embedded on another site, a bare "/api/ask" asks that site's server, which knows nothing about it.
    Every address therefore starts from the bundle's own, and the bundle has to be a module for that."""
    bundle = build_bundle()
    called = re.findall(r"fetch\(([^,)]+)", bundle)
    assert called and not [url for url in called if url.lstrip().startswith(('"', "'", "`"))], called
    # As text, not as a URL object: the studio's offline preview tells its own calls apart by their text.
    assert "import.meta.url).href" in bundle
    for doc in ("README.md", "EMBEDDING.md", "docs/deploy.md"):
        for tag in re.findall(r"<script[^>]*widget\.js[^>]*>", (ROOT / doc).read_text(encoding="utf-8")):
            assert 'type="module"' in tag, f"{doc}: {tag}"


def test_cache_hit_is_explained_in_both_skins() -> None:
    """Q24: a cached answer is not a mystery — the core plays a wink on `data.cached`, and both skins
    put a small cache tag next to the verdict badge. Same instant identical answer, now with a reason."""
    assert "data.cached" in CORE                    # reactToVerdict winks on a cache hit
    for name, src in (("terminal", TERMINAL), ("chat", CHAT)):
        assert "d.cached" in src, f"{name}: the card must branch on the cached flag"
        assert "cache ✓" in src, f"{name}: the cache tag copy is the shared fallback string"


def test_praise_flashes_happy_and_downvote_acknowledges() -> None:
    """Praise (up-vote) flashes `happy` (arc eyes + grin); a down-vote gets a short friendly nod on
    the existing `answered` state via `acknowledge` (flash-then-idle, same mechanic as happy). Neither
    the removed `curious` (focus) nor `noted` face survives — the anti-Clippy `attention` rule stands
    and Qee never changes face merely because the input gained focus."""
    for name, src in (("terminal", TERMINAL), ("chat", CHAT)):
        assert "face.happy()" in src, f"{name}: praise must flash happy"
        assert "face.acknowledge()" in src, f"{name}: down-vote must acknowledge"
        assert "curious" not in src and "face.noted()" not in src, f"{name}: removed faces must be gone"
    assert 'state("answered")' in CORE and 'setTimeout(() => state("idle"), 2500)' in CORE  # acknowledge
    assert "happy" in CORE and "curious" not in CORE and 'state("noted")' not in CORE


def test_faces_v3_states_are_baked_into_the_bundle() -> None:
    """The served bundle carries the v3 social states: the arc-eye variant (happy) and the CSS for
    each expression — so the widget can show them without any extra request. The dropped `noted`
    and `curious` states carry no baked CSS."""
    bundle = WIDGET_JS.read_text(encoding="utf-8")
    assert "qee-arc" in bundle                                   # the happy arc eyes exist as elements
    for state in ("happy", "wink"):
        assert f'data-expression=\\"{state}\\"' in bundle or f'data-expression="{state}"' in bundle, state
    for gone in ("noted", "curious"):
        assert f'data-expression="{gone}"' not in bundle and f'data-expression=\\"{gone}\\"' not in bundle, gone


def test_attention_has_exactly_one_trigger() -> None:
    """Anti-Clippy privacy boundary as code (Q4.5): `attention` is lit ONLY by a curated, signed
    site-chips `announce` — once per session — never derived from the visitor's typing/scrolling/focus.
    The terminal never fires it at all."""
    assert "attention" not in TERMINAL, "the terminal skin must never fire `attention`"
    assert CHAT.count('state("attention")') == 1, "attention must have exactly one trigger site"
    # ...and that one site is inside _maybeAnnounce, reached only under a truthy `announce` flag.
    start = CHAT.index("_maybeAnnounce() {")
    body = CHAT[start:CHAT.index("\n    }", start)]
    assert 'state("attention")' in body, "the sole attention trigger must live in _maybeAnnounce"
    assert "if (entry && entry.announce) this._maybeAnnounce()" in CHAT


def test_tokens_are_overridable() -> None:
    _, css = render_widget_svg()
    assert "var(--qee-accent," in css and "var(--qee-pupil," in css and "var(--qee-bg," in css
    assert ".qee{--qee-accent" not in css  # never hard-set on the face; an ancestor token must win


def test_accessibility_markers_present() -> None:
    for marker in ('role="log"', "aria-live", "<button", 'for="qee-q"', ":focus-visible"):
        assert marker in TERMINAL, marker


def test_chat_accessibility_markers_present() -> None:
    for marker in ('role="dialog"', 'aria-modal="true"', 'role="log"', "aria-live", "<button",
                   'for="qee-cq"', ":focus-visible", "Escape"):
        assert marker in CHAT, marker


@pytest.mark.parametrize("skin", [TERMINAL, CHAT], ids=["terminal", "chat"])
def test_every_name_a_screen_reader_says_exists_in_the_visitors_language(skin) -> None:
    """They were English on every page, because nobody who can see the widget ever reads them."""
    from thinqee.voice import UI_STRINGS

    html = skin[skin.index("const HTML = `"):skin.index("</div>`;")]
    tags = re.findall(r"<(?:label|[a-z]+[^<>]*\baria-label)\b[^<>]*>", html)
    keys = [re.search(r'data-qee-label="(\w+)"', tag) for tag in tags]
    assert len(tags) >= 3 and all(keys), tags
    for key in keys:
        assert key and all(key[1] in strings for strings in UI_STRINGS.values()), key
    assert "localize(root, this._t, this._lang)" in skin


@pytest.mark.parametrize("skin", [TERMINAL, CHAT], ids=["terminal", "chat"])
def test_no_delivered_text_reaches_the_page_as_markup(skin) -> None:
    """Labels and lines come from the server's configuration. A `<` in one of them is a character."""
    assert not re.findall(r"\$\{\s*(?:this\._)?t\.\w+", skin)
    assert "innerHTML = esc(" not in skin


def test_every_verdict_has_a_tag_in_words() -> None:
    """`no_coverage` is what the API calls it. A visitor reads "no note" or "keine Notiz"."""
    from thinqee.agents.schemas import Verdict
    from thinqee.api.app import _STATUS_FOR_VERDICT
    from thinqee.voice import UI_STRINGS

    for strings in UI_STRINGS.values():
        for verdict in (*Verdict.ALL, *_STATUS_FOR_VERDICT, "budget", "error"):
            assert strings.get(verdict) and "_" not in strings[verdict], verdict
    for skin in (TERMINAL, CHAT):
        assert "esc(this._t[d.verdict] || d.verdict)" in skin


def test_a_reply_without_an_answer_is_an_error_not_undefined() -> None:
    ask = CORE[CORE.index("async ask(opts)"):CORE.index("feedback(opts)")]
    assert 'typeof data.answer !== "string"' in ask


def test_the_widget_keeps_to_the_limits_of_the_api() -> None:
    """Over one of them the server turns the request away, and the conversation is stuck from there on."""
    from thinqee.agents.schemas import MAX_TURN_A_CHARS, MAX_TURN_Q_CHARS
    from thinqee.api.schemas import MAX_HISTORY_TURNS, MAX_QUESTION_CHARS, AskRequest

    page = next(m.max_length for m in AskRequest.model_fields["page"].metadata if hasattr(m, "max_length"))
    assert f".slice(0, {page})" in CORE and "page: short(opts.page)" in CORE
    assert f"question).slice(0, {MAX_TURN_Q_CHARS})" in CHAT
    assert f"data.answer.slice(0, {MAX_TURN_A_CHARS})" in CHAT
    assert f"this._history.length > {MAX_HISTORY_TURNS}" in CHAT
    for skin in (TERMINAL, CHAT):
        assert f'maxlength="{MAX_QUESTION_CHARS}"' in skin


def test_only_a_turn_that_took_place_is_remembered() -> None:
    assert '["answer", "decline", "no_coverage"].includes(data.verdict)' in CHAT


def test_the_terminal_shows_the_answer_to_the_last_question() -> None:
    """It has room for one. A slow answer to an earlier question used to overwrite it."""
    assert "if (turn !== this._turn) return;" in TERMINAL


def test_the_chat_follows_a_site_that_changes_pages_without_reloading() -> None:
    assert 'get _page() { return this.getAttribute("page") || location.pathname; }' in CHAT
    opened = CHAT[CHAT.index("    _open() {"):CHAT.index("    _close() {")]
    assert "this._renderChips()" in opened


def test_chat_sources_and_link_delegation() -> None:
    """Addendum A conditions: links default, href-less title stays plain text, clicks are interceptable."""
    assert 'this.getAttribute("sources-display") || "links"' in CHAT   # chat defaults to links
    assert 'this.getAttribute("sources-display") || "paths"' in TERMINAL  # terminal defaults to paths
    assert "data-qee-src" in CHAT and "qee:source" in CHAT            # delegated, cancelable event
    assert 's.href' in CHAT and 'span class="src"' in CHAT            # href-less → plain <span>, never <a>


def test_chat_note_launcher_and_side_are_token_driven() -> None:
    """Addendum B/C: the `note` launcher + `side` are read as attributes and styled purely through tokens;
    the note surface never hard-codes a persona colour (repo stays persona-free)."""
    assert '"launcher"' in CHAT and '"note"' in CHAT and '"side"' in CHAT
    assert "--qee-launcher-tilt" in CHAT and "--qee-launcher-surface" in CHAT
    assert ".launcher.note" in CHAT and ".side-left" in CHAT
    # the note surface defaults to the neutral --qee-surface token, not a baked colour
    assert "var(--qee-launcher-surface, var(--_surface))" in CHAT


def test_chat_morph_is_a_lightweight_fade_rise() -> None:
    """Q5.4: the open/close morph is a short fade + rise/scale from the anchored corner (transform + opacity
    only → GPU, no content distortion) — NOT the old FLIP that scaled the whole panel from the launcher rect
    (which distorted the text = jank)."""
    assert "_mapPanelTo" not in CHAT                                 # the distorting FLIP is gone
    assert "PANEL_OFF" in CHAT and "translateY(12px) scale(.96)" in CHAT
    assert "transform-origin: bottom right" in CHAT
    assert ".panel.side-left { transform-origin: bottom left" in CHAT   # rises from the correct corner
    assert "transition: transform" in CHAT                          # scoped to .panel.animating
    assert "prefers-reduced-motion" in CHAT
    # transform/opacity only — no janky layout animation on the panel
    assert "transition: width" not in CHAT and "transition: height" not in CHAT
    assert "transition: opacity .18s" in CHAT                       # the launcher crossfades with the panel


def test_chat_is_paper_not_form() -> None:
    """One radius everywhere (no 999px pills on chips/badge), chips transparent, a compact
    icon send button (accent belongs to Qee + links, not a big send surface), dashed inset dividers, a soft
    panel-shadow token, and a header subline instead of a floating tag."""
    # one radius: chips + verdict badge inherit --qee-radius, no leftover pills (the round launcher/dot are ok)
    import re as _re
    assert ".chip { background: transparent" in CHAT
    for sel in (".chip {", ".badge-v {"):
        rule = _re.search(_re.escape(sel) + r"[^}]*}", CHAT)
        assert rule and "999px" not in rule.group(0), f"{sel} still uses a 999px pill"
        assert rule and "var(--_radius)" in rule.group(0), f"{sel} must inherit --qee-radius"
    # dashed inset dividers + panel-shadow tokens
    assert "--qee-divider" in CHAT and "--qee-panel-shadow" in CHAT
    assert "box-shadow: var(--_panel-shadow)" in CHAT
    assert ".phead::after" in CHAT and ".send" in CHAT
    # send is a compact icon button with a label for a11y, not a word label
    assert 'aria-label="send"' in CHAT and "↑" in CHAT
    # header carries a subline, the floating "· cite or abstain" tag is gone
    assert 'class="subline"' in CHAT and "cite or abstain" not in CHAT


def test_chat_drag_snaps_from_release_point() -> None:
    """Addendum D2 smoothness: the snap FLIP measures the resting rect AFTER clearing the drag transform,
    so it animates from where the finger let go (releaseLeft/Top) — not from the drag start."""
    assert "releaseLeft" in CHAT and "releaseTop" in CHAT
    # the drag transform is cleared before measuring the resting rect
    i = CHAT.index("_snap(")
    body = CHAT[i:CHAT.index("_savePos(side, top)", i)]
    assert 'transform = ""' in body, "the drag transform must be cleared before measuring the resting rect"


def test_panel_has_no_steady_state_transition_flicker_guard() -> None:
    """No-flicker guard: the panel carries NO permanent transition (that churns the shadow layer on child
    hover) — the morph transition lives only on `.panel.animating`, and the panel rests on its own
    compositing layer (translateZ) so a hover repaint never re-rasters the rounded clip + shadow."""
    assert ".panel.animating" in CHAT and "transition: transform" in CHAT  # morph transition is scoped
    assert "translateZ(0)" in CHAT                       # panel stays composited at rest
    # the base .panel rule must not declare its own (steady-state) transition
    import re as _re
    base = _re.search(r"\.panel \{[^}]*\}", CHAT)
    assert base and "transition:" not in base.group(0), "the base .panel must have no steady-state transition"


def test_chat_launcher_paper_tokens_and_fold() -> None:
    """Addendum B/D1 + Q5: the note launcher is token-driven paper — crisp radius default, downward shadow
    token, a face that fills most of the width, and an optional dog-ear on any of the four corners."""
    assert "--qee-launcher-radius" in CHAT and "--qee-launcher-shadow" in CHAT
    assert "var(--qee-launcher-radius" in CHAT and "var(--qee-launcher-shadow" in CHAT
    assert '"corner-fold"' in CHAT
    for corner in ("top-left", "top-right", "bottom-left", "bottom-right"):
        assert f".launcher.fold-{corner}" in CHAT, corner
    # the face is the content: ONE face-size token drives both launcher shapes (circle + note) identically
    assert ".launcher .qee-face { width: min(var(--_launcher-face-size" in CHAT
    assert "--qee-launcher-face-size" in CHAT


def test_chat_badge_corner_and_conflict_dodge() -> None:
    """Q5: the announce dot is placed by `badge-corner` (discrete → attribute) at a stepless
    `--qee-badge-offset` (token). If it would land on the `corner-fold` corner it dodges to the
    horizontally opposite corner — an auto-move that is documented in EMBEDDING.md."""
    assert '"badge-corner"' in CHAT and "--qee-badge-offset" in CHAT
    for corner in ("top-left", "top-right", "bottom-left", "bottom-right"):
        assert f".badge.bc-{corner}" in CHAT, corner
    # the conflict rule: same corner as the fold ⇒ the horizontally opposite corner (OPPOSITE_H map)
    assert "OPPOSITE_H" in CHAT and 'this._fold === bc ? OPPOSITE_H[bc] : bc' in CHAT
    assert '"top-left": "top-right"' in CHAT and '"bottom-right": "bottom-left"' in CHAT
    # …and the rule is spelled out for embedders in EMBEDDING.md (auto-magic must be documented)
    md = (ROOT / "EMBEDDING.md").read_text(encoding="utf-8")
    assert "conflict rule" in md and "horizontally opposite corner" in md


def test_chat_draggable_is_progressive_and_persisted() -> None:
    """Addendum D2: drag is opt-in, uses a click-vs-drag threshold, is transform-only, and persists the
    position in localStorage (a UI preference, wrapped in try/catch)."""
    assert 'this.getAttribute("draggable") === "true"' in CHAT
    assert "setPointerCapture" in CHAT and "_wasDrag" in CHAT      # click-vs-drag disambiguation
    assert "> 8" in CHAT and "250" in CHAT                          # the movement / hold thresholds
    assert "localStorage.setItem" in CHAT and "qee-launcher-pos" in CHAT
    assert "prefers-reduced-motion" in CHAT                          # reduced-motion path exists


def test_chat_mobile_hardening_present() -> None:
    """Addendum C1: VisualViewport is feature-detected; scroll-lock is restored; safe-area is respected."""
    assert "window.visualViewport" in CHAT           # feature-detected, WebView-safe
    assert "documentElement.style.overflow" in CHAT  # scroll-lock…
    assert "_unlockScroll" in CHAT                    # …with a restore path
    assert "env(safe-area-inset" in CHAT


def test_native_clients_doc_exists_and_is_persona_free() -> None:
    doc = ROOT / "native-clients.md"
    assert doc.is_file(), "native-clients.md missing"
    text = doc.read_text(encoding="utf-8")
    assert "POST /api/ask" in text and "WebView" in text
    for pat in (re.compile(r"\bmaik\b", re.IGNORECASE), re.compile(r"\banna\b", re.IGNORECASE)):
        assert not pat.search(text), pat.pattern


def test_face_designer_logic_lives_in_one_shared_module() -> None:
    """Slice Q5 / Auflage 4 (anti-drift): the slider + faceSVG render logic lives ONCE — in
    ``qee-face-designer.js`` — and is never re-inlined into an HTML tool. Any face/*.html that loads the
    module (studio + the fork playground) must consume it, not carry a second copy of the render code."""
    face_dir = CORE_JS.resolve().parents[2] / "face"
    module = face_dir / "qee-face-designer.js"
    text = module.read_text(encoding="utf-8")
    for marker in ("function faceSVG", "function eyeVectors", "function renderSliders", "const SLIDERS ="):
        assert marker in text, f"{marker} must live in qee-face-designer.js"
    # exactly one definition of the render core across all face JS (the shared module)
    js_defs = sum("function faceSVG" in p.read_text(encoding="utf-8") for p in face_dir.glob("*.js"))
    assert js_defs == 1, "faceSVG render logic must be defined in exactly one JS module"
    # every HTML tool that loads the designer must NOT re-inline the render logic
    for html in face_dir.glob("*.html"):
        src = html.read_text(encoding="utf-8")
        if "qee-face-designer.js" in src:
            assert "function faceSVG" not in src and "const SLIDERS =" not in src, \
                f"{html.name} re-inlines the shared face-designer logic (drift)"


def test_studio_page_structure_shim_and_version_snippet() -> None:
    """Slice Q5: the owner studio previews both skins live, carries the face-block + version markers
    (build-widget injects them), keeps the fetch-shim (offline) OUT of the widget, exports a versioned
    embed snippet, and stays persona-free."""
    studio = (CORE_JS.resolve().parents[2] / "face" / "studio.html").read_text(encoding="utf-8")
    assert "qee-terminal" in studio and "qee-chat" in studio           # both skins are previewable
    assert MARK_BEGIN in studio and "<!-- qee-version:begin -->" in studio
    # the fetch-shim lives ONLY in the studio page (inside the preview iframe), never in a shipped widget
    assert "__qeeShim" in studio and "/api/config" in studio and "/api/ask" in studio
    for src in (CORE, TERMINAL, CHAT):
        assert "__qeeShim" not in src, "the fetch-shim must never leak into the widget"
    assert "<!-- qee-widget " in studio                                # versioned snippet export
    # The snippet is pasted into another site, so it names the server; and it says what to allow there.
    export = studio[studio.index('$("snippet").value ='):][:400]
    assert 'src="/widget.js"' not in export and "/widget.js" in export
    assert "THINQEE_ALLOWED_ORIGINS" in studio
    # Q5.1 studio UX: a device-framed single-skin preview (iframe), the WCAG contrast guard, the
    # announce/badge provoke, and the live face reuses the ONE shared designer render (no second path).
    assert 'id="stage"' in studio and "srcdoc" in studio              # the iframe device stage
    assert "provokeAnnounce" in studio and 'removeItem("qee-announced' in studio
    # Q5.2: the buggy live-face injection was removed — the stage shows the REAL animated widget face,
    # and the Face-tab designer (mounted, geometry-free reuse) is the live geometry/hat surface.
    assert "QeeFaceDesigner.mount" in studio and "injectPreviewFace" not in studio
    assert "ratio(" in studio and "4.5" in studio                    # the WCAG AA contrast guard
    for pat in (re.compile(r"\bmaik\b", re.IGNORECASE), re.compile(r"\banna\b", re.IGNORECASE)):
        assert not pat.search(studio), pat.pattern


def test_studio_v2_features_present() -> None:
    """Q25 (Studio v2): the mockup's additions are wired in — undo history, the five theme presets,
    the three style variants — and the studio wears the shared app navbar (ADR-022): the same
    `.qsh-*` header the console renders from the shell, so console links live in the nav (no separate
    Inbox tab — the nav already goes there, and the queue has one implementation, never a studio
    duplicate)."""
    studio = (CORE_JS.resolve().parents[2] / "face" / "studio.html").read_text(encoding="utf-8")
    assert 'id="undoBtn"' in studio and "hist.length > 30" in studio   # 30-snapshot undo
    for preset in ("moss", "paper", "lilac", "terminal", "light"):
        assert f'data-preset="{preset}"' in studio, preset
    for v in ("classic", "soft", "sharp"):
        assert f'data-variant="{v}"' in studio, v
    assert 'class="qsh-top"' in studio and 'class="qsh-nav"' in studio  # the shared shell navbar
    assert 'href="/console"' in studio                                 # the nav links to the console
    assert "Inbox" not in studio and "inboxRows" not in studio         # no Inbox clutter, no duplicate
    assert 'id="qsh-bye"' in studio                                    # sign-out, like the console
    assert "localStorage" in studio                                    # persistence survives a reload


def test_studio_and_designer_make_no_external_requests() -> None:
    """CSP honesty (Q25): neither the studio page nor the shared designer module names any external
    origin — every asset and endpoint is same-origin ('self')."""
    face_dir = CORE_JS.resolve().parents[2] / "face"
    for name in ("studio.html", "qee-face-designer.js"):
        text = (face_dir / name).read_text(encoding="utf-8")
        for url in re.findall(r"https?://[^\s\"'`)]+", text):
            assert url.startswith("http://www.w3.org/"), f"{name}: unexpected external URL {url!r}"


def test_designer_tiles_cover_all_v3_states() -> None:
    """Q25: the designer's tile list is exactly the schema's STATES — one tile per canonical state
    (10 after `noted` and `curious` were removed), no more, no fewer."""
    face_dir = CORE_JS.resolve().parents[2] / "face"
    designer = (face_dir / "qee-face-designer.js").read_text(encoding="utf-8")
    m = re.search(r"const STATES = \[([^\]]+)\]", designer)
    assert m, "designer STATES list missing"
    listed = set(re.findall(r'"([a-z_]+)"', m.group(1)))
    assert listed == set(STATES), f"designer tiles {listed} != schema states {set(STATES)}"


def test_tagline_is_unified_and_overridable() -> None:
    """Q5.1: both skins carry ONE tagline default (no hardcoded 'cite or abstain') and honour a
    per-embed `tagline` attribute. Since Q20 the built-in default is the English fallback only — the
    German tagline (and every other language) arrives from the server, not the JS."""
    for src in (TERMINAL, CHAT):
        assert "cite or abstain" not in src, "the weird hardcoded tagline must be gone"
        assert 'this.getAttribute("tagline")' in src
        assert "tagline:" in src            # the English fallback default lives in the T table
        assert "answers only from verified notes" in src   # the English fallback
        assert "geprüften Notizen" not in src              # German is server-delivered now (Q20)


def test_sources_display_none_and_terminal_freetext() -> None:
    """Q5.1: `sources-display="none"` hides the sources line on both skins; the terminal now honours
    `freetext="false"` (chips-only parity with the chat)."""
    assert 'this._srcMode !== "none"' in TERMINAL and 'this._srcMode === "none"' in CHAT
    assert 'this.getAttribute("freetext") !== "false"' in TERMINAL   # terminal chips-only parity


def test_terminal_reads_as_a_terminal() -> None:
    """Q5.1: the terminal skin has a genuine terminal identity — a command prompt caret, command-style
    chips (no pills), and a compact key send (the accent is not a big filled block)."""
    assert ".prompt::before { content: \">\"" in TERMINAL             # the command-line caret
    assert 'content: "> "' in TERMINAL                                # chips read as commands
    assert "999px" not in TERMINAL                                    # no pills anywhere
    assert "↵" in TERMINAL                                            # the compact enter-key send


def test_face_size_is_tokenized() -> None:
    """Q5.1: face size is a token on both skins, and the note launcher gets its own face-size token."""
    for src in (TERMINAL, CHAT):
        assert "--qee-face-size" in src
    assert "--qee-launcher-face-size" in CHAT


def test_privacy_is_an_attribute() -> None:
    """Q5.2: both skins honour a per-embed `privacy` attribute (overrides the config note; ""=hide)."""
    for src in (TERMINAL, CHAT):
        assert 'this.getAttribute("privacy")' in src
        assert "this._privacy != null" in src   # present-but-empty hides the line


def test_glyph_fill_view_box_and_gaze() -> None:
    """Q5.2: the widget spec carries a cropped content `view` box so the glyph fills its box, and the core
    maps the gaze through it (still geometry-free — the numbers come from the spec)."""
    from thinqee.face.svg import widget_spec

    spec = widget_spec()
    _vx, _vy, vw, vh = spec["view"]
    assert vh < spec["grid"][1] and vw <= spec["grid"][0]     # the view is tighter than the full grid
    assert "spec.view" in CORE                                # the core reads the view for the gaze map
    # the face box aspect follows the view (no hardcoded 14/15 left on the skin face rules)
    for src in (TERMINAL, CHAT):
        assert "aspect-ratio: 14 / 15" not in src
    # the header face is clamped so a big --qee-face-size can't balloon the row
    assert "max-height" in TERMINAL and "max-height" in CHAT


def test_embedding_md_has_the_snippets_verbatim() -> None:
    md = (ROOT / "EMBEDDING.md").read_text(encoding="utf-8")
    assert EMBED_SNIPPET in md
    assert EMBED_SNIPPET_CHAT in md


def test_the_guides_embed_the_widget_and_never_frame_the_instance() -> None:
    """Most pages live on another address than their thinqee server, so that case is spelled out. And `/`
    is the owner's door: a visitor who gets it in a frame reads "Sign in to manage this persona"."""
    md = (ROOT / "EMBEDDING.md").read_text(encoding="utf-8")
    assert re.search(r'<script type="module" src="https://[^"/]+/widget\.js"></script>', md)
    assert "THINQEE_ALLOWED_ORIGINS=" in md and "Content-Security-Policy" in md
    for doc in ("README.md", "EMBEDDING.md", "native-clients.md", "docs/deploy.md"):
        text = (ROOT / doc).read_text(encoding="utf-8")
        assert not re.search(r'<iframe[^>]*src="https?://[^"/]+/?"', text), f"{doc} frames the instance"
        assert "terminal at `/`" not in text and "the served page" not in text, doc


def test_no_persona_names_in_widget_sources() -> None:
    forbidden = [re.compile(rf"\b{n}\b", re.IGNORECASE) for n in ("maik", "anna")]
    for text in (CORE, TERMINAL, CHAT):
        for pat in forbidden:
            assert not pat.search(text), pat.pattern


def test_both_skins_release_the_face_on_disconnect() -> None:
    """A removed element must free the face's window pointermove listener + rAF loop. Both skins
    declare a disconnectedCallback that calls face.destroy() — the terminal used to leak (Q6 review)."""
    for name, src in (("terminal", TERMINAL), ("chat", CHAT)):
        assert "disconnectedCallback()" in src, f"{name} skin has no disconnectedCallback"
        assert re.search(r"disconnectedCallback\(\)\s*\{[^}]*\.destroy\(\)", src), \
            f"{name} skin's disconnectedCallback does not destroy the face"


def _contrast(one: str, other: str) -> float:
    """WCAG 2.2, 1.4.3."""
    def luminance(colour: str) -> float:
        rgb = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _themes() -> dict[str, dict[str, str]]:
    """Every theme somebody may take as it is: the default, the studio's presets, the one in the guide, and
    what a new workspace looks like."""
    from thinqee.face.neutral import neutral_faces
    from thinqee.face.schema import load_faces
    from thinqee.face.widget import STUDIO_HTML

    studio = STUDIO_HTML.read_text(encoding="utf-8")
    guide = (ROOT / "EMBEDDING.md").read_text(encoding="utf-8")
    colours = re.compile(r"(--qee-\w+)\W{1,4}(#[0-9a-fA-F]{6})\b")
    face, new = load_faces().tokens.model_dump(), neutral_faces()["tokens"]
    default = dict(colours.findall(TERMINAL[:TERMINAL.index("--qee-radius")]))
    default |= {"--qee-accent": face["accent"], "--qee-pupil": face["pupil"]}
    presets = studio[studio.index("const PRESETS"):studio.index("const VARIANTS")]
    named = {name: dict(colours.findall(body)) for name, body in re.findall(r"(\w+): \{(.*?)\}", presets, re.S)}
    named["new workspace"] = {"--qee-accent": new["accent"], "--qee-pupil": new["pupil"]}
    named["guide"] = dict(colours.findall(guide[guide.index("**`warm`**"):guide.index("The accent is deliberately")]))
    return {name: {**default, **own} for name, own in named.items()}


@pytest.mark.parametrize("name", _themes())
def test_every_theme_on_offer_is_readable(name) -> None:
    from thinqee.face.widget import STUDIO_HTML

    theme = _themes()[name]
    assert len(theme) >= 7, theme
    pale = {f"{text} on {ground}": round(_contrast(theme[f"--qee-{text}"], theme[f"--qee-{ground}"]), 2)
            for text in ("fg", "dim", "accent") for ground in ("bg", "surface")}
    assert {pair: ratio for pair, ratio in pale.items() if ratio < 4.5} == {}
    studio = STUDIO_HTML.read_text(encoding="utf-8")  # and it says so for the colours somebody picks there
    checked = studio[studio.index("function renderContrast()"):studio.index("// ---------- range + select")]
    assert all(f'"--qee-{text}","--qee-{ground}"' in checked for text in ("fg", "dim", "accent") for ground in ("bg", "surface"))


def test_the_studio_hands_out_working_markup() -> None:
    """A tagline may have quotes in it. In the snippet they ended the attribute."""
    from thinqee.face.widget import STUDIO_HTML

    snippet = STUDIO_HTML.read_text(encoding="utf-8").split("function renderSnippet()")[1].split("$(\"copySnippet\")")[0]
    assert '` ${k}="${attr(v)}"`' in snippet and 'style="${attr(style)}"' in snippet


@pytest.mark.parametrize("skin", [TERMINAL, CHAT], ids=["terminal", "chat"])
def test_the_placeholder_takes_a_colour_of_the_theme(skin) -> None:
    """The browser's own grey is too pale on the dark default."""
    assert "::placeholder { color: var(--_dim); opacity: 1; }" in skin


@pytest.mark.parametrize("skin", [TERMINAL, CHAT], ids=["terminal", "chat"])
def test_a_finger_hits_every_button(skin) -> None:
    """native-clients.md promises 44 px. Into a field with text below 16 px, iOS zooms the whole page."""
    touch = re.sub(r"/\*.*?\*/", "", skin.split("@media (pointer: coarse) {")[1].split("\n}")[0])
    rules = dict(re.findall(r"^\s*([^{}]+?) \{ ([^}]*) \}", touch, re.M))
    assert "min-height: 44px" in rules[".chip, .send, input[type=text]"]
    assert "font-size: 16px" in rules["input[type=text]"]
    assert "width: 44px; height: 44px" in rules[".fb-b"]


# --- Q16: the feedback bit (glyph row + reactions), statically guarded ------------------------

def test_feedback_glyphs_only_after_answers() -> None:
    """Both skins gate the feedback row on a real answer — never on a decline/no_coverage/error."""
    for skin in (TERMINAL, CHAT):
        assert "data-qee-fb" in skin
        assert 'd.verdict === "answer" ?' in skin        # the row is behind the answer-only ternary


def test_feedback_row_carries_a_visible_prompt() -> None:
    """The bare up/down chevrons are illegible on their own, so the row leads with a visible localized
    question. Both skins render `this._t.fb_prompt`, carry the English offline fallback, and the string
    is a registered UI key served (DE + EN) via /api/config."""
    from thinqee.voice import UI_KEYS, UI_STRINGS

    assert "fb_prompt" in UI_KEYS
    assert UI_STRINGS["en"]["fb_prompt"] == "Was this helpful?"
    assert UI_STRINGS["de"]["fb_prompt"] == "War das hilfreich?"
    for name, skin in (("terminal", TERMINAL), ("chat", CHAT)):
        markup = skin[skin.index('class="fb" data-qee-fb'):]
        fb = markup[:markup.index("</div>") + 6]
        assert "this._t.fb_prompt" in fb, f"{name}: feedback row must render the prompt"
        assert "fb-q" in fb, f"{name}: the prompt span must precede the chevrons"
        assert 'fb_prompt: "Was this helpful?"' in skin, f"{name}: English offline fallback missing"


def test_feedback_posts_signal_only_no_free_text() -> None:
    """The feedback contract is one bit, not a comment box: the POST body is signal + the identifying
    question + context, and there is no free-text input anywhere in the feedback flow."""
    # The single feedback POST lives in the core; its body names no free-text field.
    body = CORE[CORE.index("feedback(opts)"):CORE.index("feedback(opts)") + 400]
    assert "signal: opts.signal" in body
    for forbidden in ("comment", "textarea", "free", "note:"):
        assert forbidden not in body
    for skin in (TERMINAL, CHAT):
        assert "protocol.feedback(" in skin
        # the feedback row carries no text input — the only <textarea>/comment box, if any, is elsewhere
        fb = skin[skin.index("data-qee-fb"):skin.index("data-qee-fb") + 400]
        assert "textarea" not in fb and "comment" not in fb


def test_one_vote_per_card() -> None:
    """After a vote both glyph buttons are dead — one bit per answered card. They stay focusable: a
    button that disables itself drops the keyboard out of the chat, and Escape no longer closes it."""
    for skin in (TERMINAL, CHAT):
        assert "if (voted) return;" in skin and 'b.setAttribute("aria-disabled", "true")' in skin
        assert ".disabled = true" not in skin


def test_downvote_acknowledges_without_a_dedicated_face() -> None:
    """A down-vote is feedback-driven, never verdict-driven: no verdict maps to `answered` via feedback
    (STATE_FOR_VERDICT is untouched), and the skins reach the nod only via face.acknowledge() on a
    down-vote. The removed `noted` state leaves no trace in the verdict map or the skins."""
    vmap = CORE[CORE.index("STATE_FOR_VERDICT = {"):CORE.index("STATE_FOR_VERDICT = {") + 200]
    assert "noted" not in vmap
    for skin in (TERMINAL, CHAT):
        assert "face.acknowledge()" in skin
        assert "face.noted()" not in skin


def test_qd1b_chat_carries_conversation_context() -> None:
    """QD1b: the corner chat holds the last few turns and sends them for follow-up resolution, renders
    the 'understood as' transparency line only on a rewrite, and forwards the resolved question + bit on
    feedback. The core protocol forwards both fields; the terminal skin stays single-shot."""
    # core protocol forwards history (ask) and the rewritten bit (feedback)
    assert "opts.history" in CORE and "rewritten: !!opts.rewritten" in CORE
    # chat skin: tracks history, caps it, sends it, and renders the transparency line gated on rewrite
    assert "this._history = []" in CHAT
    assert "history: this._history" in CHAT
    assert "this._history.length > 3" in CHAT           # capped at 3 turns
    assert "understood:" in CHAT                          # T-table fallback label
    assert "d.rewritten && d.resolved_question" in CHAT  # line only shows on an actual rewrite
    assert "resolved_question || d.question" in CHAT     # feedback rides the resolved question
    # the full-panel terminal is single-shot — no conversation state, no history on the wire
    assert "this._history" not in TERMINAL


def test_qd1b_understood_string_is_a_builtin_ui_key() -> None:
    """QD1b: the transparency label is engine chrome — a whitelisted UI key with EN + DE built-ins, so
    it localizes via /api/config like every other widget string (a persona may override it)."""
    from thinqee import voice

    assert "understood" in voice.UI_KEYS
    assert voice.UI_STRINGS["en"]["understood"] and voice.UI_STRINGS["de"]["understood"]


def test_every_verdict_the_api_can_send_has_a_face() -> None:
    """An unmapped verdict falls back to the `answered` smile, which is the wrong face for bad news."""
    from thinqee.agents.schemas import Verdict
    from thinqee.api.app import _STATUS_FOR_VERDICT

    start = CORE.index("STATE_FOR_VERDICT = {")
    mapped = set(re.findall(r"(\w+):", CORE[start:CORE.index("}", start)]))
    assert {*Verdict.ALL, "budget", *_STATUS_FOR_VERDICT} <= mapped


# An embedder's `--qee-font: var(--qee-font-sans)` needs them on the element, so the widget declares them.
FONT_STACKS = {"--qee-font-mono", "--qee-font-sans"}


@pytest.mark.parametrize("skin", [TERMINAL, CHAT], ids=["terminal", "chat"])
def test_a_token_can_be_set_on_the_whole_site(skin) -> None:
    """`:root{--qee-accent:…}` never reached the widget: what `:host` declares wins over what it inherits."""
    host = re.search(r":host \{(.*?)\n\}", skin, re.S)
    assert host and set(re.findall(r"(--qee-[a-z0-9-]+)\s*:", host.group(1))) == FONT_STACKS
    rules = skin[host.end():skin.index("`;", host.end())]  # these know the token or its default by now
    assert set(re.findall(r"var\((--qee-[a-z0-9-]+)", rules)) <= FONT_STACKS | {"--qee-vvh"}  # the widget's own


def test_every_documented_token_is_read() -> None:
    guide = (ROOT / "EMBEDDING.md").read_text(encoding="utf-8")
    documented = {token for row in re.findall(r"^\| (`--qee-.*?) \|", guide, re.M)
                  for token in re.findall(r"--qee-[a-z0-9-]*[a-z0-9]", row.replace("/2/3", ""))}
    assert len(documented) > 15
    assert [token for token in sorted(documented) if f"var({token}," not in TERMINAL + CHAT] == sorted(FONT_STACKS)


def test_the_widget_takes_the_colours_of_its_face() -> None:
    """The neutral face is grey, "never Qee's orange". On a page the whole widget was orange."""
    from thinqee.face.neutral import neutral_faces
    from thinqee.face.schema import Faces
    from thinqee.face.widget import build_bundle

    neutral = Faces.model_validate(neutral_faces())
    bundle = build_bundle(neutral)
    assert neutral.tokens.accent in bundle and "#e8873c" not in bundle
