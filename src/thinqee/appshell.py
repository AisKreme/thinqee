# SPDX-License-Identifier: Apache-2.0
"""The shared app chrome (Q23, ADR-022): design tokens, base styles, and the header markup.

This is the ONE source of the admin navbar — the CSS and the header builders that the console, the
door on `/`, and the studio all wear, so they can't drift and read as one application. It holds
nothing but presentation strings and has **no internal imports**: it sits below both the page layer
(`api/pages/`) and the widget/face layer (`face/`), and both import it downward. Keep it dependency-
free so that stays true.

`api/pages/shell.py` assembles full admin HTML pages from this chrome; `face/widget.py` bakes the
same header into the studio. Neither this module nor its callers phone an external origin — the
CSP's `default-src 'self'` allows none, and the font is the system mono stack, never a webfont.
"""

from __future__ import annotations

# Design tokens + base + header. `qsh-` prefixes everything so page-local CSS can't collide.
#
# One header, no drift (ADR-022): every admin page (console, studio, the door on `/`) inlines this
# exact block, so the navbar is defined ONCE and renders identically. That includes BOTH brand-glyph
# variants — the console/door serve `/favicon.svg` as a 28px `<img class=qsh-face>`, the studio bakes
# an inline SVG `.qee-face` (offline-safe); the `.qsh-brand .qee-face` rule pins that variant to the
# same 28px so the two headers are the same height. Navigation is a plain full-page load — no
# view-transition: both pages fill their body via JS after load, so a cross-fade would dissolve
# through an empty page. With the header identical, a plain reload doesn't jump. Pure CSS — CSP-safe
# (`default-src 'self'`), no JS, no webfont.
SHELL_CSS = """
  :root{
    color-scheme:dark;
    --qsh-bg:#141210; --qsh-surface:#1c1917; --qsh-border:#2b2723;
    --qsh-accent:#e8873c; --qsh-fg:#e8e2d9; --qsh-muted:#97907f;
    --qsh-bad:#e07a5f; --qsh-warn:#e0a24f;
    --qsh-font:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  }
  html,body{margin:0;min-height:100dvh;background:var(--qsh-bg)}
  body{color:var(--qsh-fg);font-family:var(--qsh-font);font-size:14px}
  a{color:inherit}
  .qsh-top{display:flex;align-items:center;gap:18px;padding:12px 20px;flex-wrap:wrap;
    border-bottom:1px solid var(--qsh-border);background:var(--qsh-bg);
    position:sticky;top:0;z-index:10}
  .qsh-brand{display:flex;align-items:center;gap:10px;text-decoration:none;min-width:0}
  .qsh-face{width:28px;height:auto;display:block}
  .qsh-brand .qee-face{width:28px;height:auto;flex:0 0 auto}
  .qsh-brand b{color:var(--qsh-accent);font-weight:600;white-space:nowrap;overflow:hidden;
    text-overflow:ellipsis}
  .qsh-nav{display:flex;gap:14px}
  .qsh-nav a{color:var(--qsh-muted);text-decoration:none;font-size:13px;padding:3px 0;
    border-bottom:1px solid transparent}
  .qsh-nav a:hover{color:var(--qsh-fg)}
  .qsh-nav a.on{color:var(--qsh-fg);border-bottom-color:var(--qsh-accent)}
  .qsh-sp{flex:1}
  .qsh-top button{color:var(--qsh-muted);background:none;border:0;font:inherit;font-size:13px;
    cursor:pointer;padding:0}
  .qsh-top button:hover{color:var(--qsh-fg)}
  @media (max-width:480px){.qsh-top{gap:12px;padding:12px 14px}}
"""


# The brand face. The console/door serve `/favicon.svg` (the rendered idle face), so they use the
# lightweight img. The studio bakes its face as an inline SVG instead — it is also served offline by
# `thinqee face preview`, a static file server with no `/favicon.svg` route — via `studio_header()`.
_FACE_IMG = '<img class="qsh-face" src="/favicon.svg" alt="">'


def shell_header(active: str, *, face_html: str = _FACE_IMG, extra: str = "") -> str:
    """The shared header — the ONE definition every admin page wears. ``active`` names the page
    ("console" | "studio") for the nav underline; the brand name is filled by page JS from
    `/api/owner/status` (`#qsh-name`) and the sign-out button (`#qsh-bye`) is wired by page JS — the
    shell is markup only. ``face_html`` swaps the brand glyph (see ``studio_header``); ``extra`` drops
    page-local controls in just before sign-out (the studio's status line + undo button)."""
    def nav(href: str, label: str) -> str:
        cls = ' class="on" aria-current="page"' if label == active else ""
        return f'<a href="{href}"{cls}>{label}</a>'

    return (
        '<header class="qsh-top">'
        '<a class="qsh-brand" href="/console">'
        f'{face_html} <b id="qsh-name">…</b></a>'
        f'<nav class="qsh-nav">{nav("/console", "console")}{nav("/studio", "studio")}</nav>'
        '<span class="qsh-sp"></span>'
        f'{extra}'
        '<button type="button" id="qsh-bye">sign out</button>'
        "</header>"
    )


# The studio wears the SAME header — same structure, classes and CSS — so it can't drift from the
# console. Two studio-only differences ride the seams: the brand glyph is an inline SVG (empty
# `qee:begin/end` markers the widget bake fills with the resolved face, so it renders offline too),
# and the `extra` slot carries the live status line, the undo button, and the hidden version marker
# (`qee-version:begin/end`) the bake stamps and the export snippet reads.
def studio_header() -> str:
    return shell_header(
        "studio",
        face_html='<span class="qee-face"><!-- qee:begin --><!-- qee:end --></span>',
        extra=(
            '<span class="qsh-status" id="status"></span>'
            '<button type="button" id="undoBtn">undo (0)</button>'
            '<span id="qeeVersion" hidden><!-- qee-version:begin -->v0<!-- qee-version:end --></span>'
        ),
    )


__all__ = ["SHELL_CSS", "shell_header", "studio_header"]
