# SPDX-License-Identifier: Apache-2.0
"""The admin page assembler (Q23, ADR-022): wraps the shared chrome into a full HTML document.

The chrome itself — design tokens, base styles and the header markup — lives one layer down in
`thinqee.appshell`, the single source the console, the door on `/`, and the studio (via the widget
bake) all share so they can't drift. This module only adds the page frame (doctype, viewport,
favicon) around that chrome; `SHELL_CSS` and `shell_header` are re-exported here so page modules keep
importing them from `thinqee.api.pages.shell`.
"""

from __future__ import annotations

from thinqee.appshell import SHELL_CSS, shell_header

__all__ = ["SHELL_CSS", "shell_header", "shell_page"]


def shell_page(*, title: str, body: str, extra_css: str = "") -> str:
    """A full admin page on the shell: tokens + base CSS, viewport, favicon — no external request."""
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>\n"
        '<meta name=viewport content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title><link rel=icon type=image/svg+xml href=/favicon.svg>\n"
        f"<style>{SHELL_CSS}{extra_css}</style></head><body>\n{body}\n</body></html>"
    )
