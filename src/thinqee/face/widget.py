# SPDX-License-Identifier: Apache-2.0
"""Bake Qee into the widget bundle (Slice Q2/Q4.0/Q4.4). The multi-state SVG + scoped CSS + gaze spec are
generated from ``faces.json`` and injected between markers into each skin source (``<qee-terminal>`` and
``<qee-chat>``); the skin-free ``qee-core.js`` + both components are assembled into one served
``qee-widget.js`` bundle. The face renderer lives in the core (not in the block). ``check_widget_sync``
fails a test if the committed bundle has drifted from the generator (edit faces.json/sources →
``thinqee face build-widget``)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from thinqee.appshell import SHELL_CSS, studio_header  # the shared navbar, imported downward
from thinqee.face.schema import Faces, load_faces, resolve_faces_path
from thinqee.face.svg import render_widget_svg, widget_spec

MARK_BEGIN = "<!-- qee:begin -->"
MARK_END = "<!-- qee:end -->"
VER_BEGIN = "<!-- qee-version:begin -->"
VER_END = "<!-- qee-version:end -->"
# The shared navbar seams the bake fills from thinqee.appshell (ADR-022): one header, no drift.
NAVCSS_BEGIN = "/* qsh-css:begin */"
NAVCSS_END = "/* qsh-css:end */"
HDR_BEGIN = "<!-- qsh-header:begin -->"
HDR_END = "<!-- qsh-header:end -->"

_STATIC = Path(__file__).resolve().parents[1] / "api" / "static"
CORE_JS = _STATIC / "qee-core.js"          # the skin-free shared core (source)
TERMINAL_JS = _STATIC / "qee-terminal.js"  # the <qee-terminal> skin (source, carries the face markers)
CHAT_JS = _STATIC / "qee-chat.js"          # the <qee-chat> corner-chat skin (source, its own face markers)
WIDGET_JS = _STATIC / "qee-widget.js"      # the generated, served bundle (core + both skins + face block)
_FACE_DIR = Path(__file__).resolve().parent
STUDIO_HTML = _FACE_DIR / "studio.html"    # the Q5 owner studio — carries the face block + version marker
FACE_BUNDLE = _FACE_DIR / "widget.js"      # offline copy of the bundle, served at /widget.js by `face preview`
FACE_DESIGNER_JS = _FACE_DIR / "qee-face-designer.js"  # the ONE shared designer module (studio + fork)
CORE_COPY = _FACE_DIR / "qee-core.js"      # a copy the harness can load under `thinqee face preview`

# The short embed snippets, for a page on the server's own address. EMBEDDING.md has them verbatim.
EMBED_SNIPPET = ('<qee-terminal></qee-terminal>\n'
                 '<script type="module" src="/widget.js"></script>')
EMBED_SNIPPET_CHAT = ('<qee-chat></qee-chat>\n'
                      '<script type="module" src="/widget.js"></script>')


def _strip_js(js: str) -> str:
    """Light minify safe for template literals: drop /* */ + whole-line // comments and blank lines,
    but keep each line's content (so CSS/HTML inside backticks stays intact). gzip does the rest."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    js = re.sub(r"(?m)^\s*//.*$", "", js)
    return "\n".join(ln for ln in js.splitlines() if ln.strip())


def _inject(text: str, block: str) -> str:
    i = text.index(MARK_BEGIN) + len(MARK_BEGIN)
    j = text.index(MARK_END)
    return text[:i] + block + text[j:]


def _inject_between(text: str, begin: str, end: str, block: str) -> str:
    i = text.index(begin) + len(begin)
    j = text.index(end)
    return text[:i] + block + text[j:]


def studio_version() -> str:
    """The ``v<major>.<minor>`` string baked into the studio's version marker + snippet export comment."""
    from thinqee import __version__

    major, minor, *_ = __version__.split(".")
    return f"v{major}.{minor}"


def current_block(text: str) -> str:
    i = text.index(MARK_BEGIN) + len(MARK_BEGIN)
    j = text.index(MARK_END)
    return text[i:j]


def widget_block(faces: Faces | None = None) -> str:
    """The injected face block: SVG + scoped CSS + the #qee-spec gaze data. No renderer — the core mounts."""
    faces = faces if faces is not None else load_faces()
    svg, css = render_widget_svg(faces)
    spec = json.dumps(widget_spec(faces), separators=(",", ":")).replace("<", "\\u003c")
    return (f'<span class="qee-face">{svg}</span>'
            f"<style>{css}</style>"
            f'<script type="application/json" id="qee-spec">{spec}</script>')


def _in_template(html: str) -> str:
    """``html`` as it has to be written inside the template literal that holds it in the skins. The schema lets
    nothing through that needs this. It is here for the day somebody adds a field and forgets."""
    return html.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")


def build_bundle(faces: Faces | None = None) -> str:
    """Assemble the served bundle: the core + both skins (each with the face block injected), wrapped in
    one IIFE. Each skin carries its own double-registration guard (safe to include twice). The face block
    is injected into every skin from the ONE builder — no second SVG path."""
    block = _in_template(widget_block(faces))
    core = _strip_js(CORE_JS.read_text(encoding="utf-8"))
    terminal = _strip_js(_inject(TERMINAL_JS.read_text(encoding="utf-8"), block))
    chat = _strip_js(_inject(CHAT_JS.read_text(encoding="utf-8"), block))
    return f"(function(){{\n{core}\n{terminal}\n{chat}\n}})();\n"


def bake_studio(text: str, faces: Faces | None = None) -> str:
    """Fill studio.html's baked seams and return the result — the ONE studio assembler, shared by the
    offline bake (writes the file) and the live `/studio` route (re-themes a fork's face at serve
    time). Four seams, all idempotent: the shared navbar CSS + header come from `thinqee.appshell` so
    console and studio can't drift (ADR-022); the resolved face fills the header's qee markers; the
    version marker stamps the export snippet."""
    text = _inject_between(text, NAVCSS_BEGIN, NAVCSS_END, SHELL_CSS)
    text = _inject_between(text, HDR_BEGIN, HDR_END, studio_header())
    text = _inject(text, widget_block(faces))  # fills qee:begin/end INSIDE the just-injected header
    return _inject_between(text, VER_BEGIN, VER_END, studio_version())


def build_widget(faces: Faces | None = None) -> str:
    """Regenerate the served bundle + refresh the harness/studio blocks, the core + offline bundle copies.
    Returns the bundle. The studio is re-baked (navbar + face + version) so its offline copy and its
    exported snippet carry the right header and ``<!-- qee-widget vX.Y -->`` comment."""
    bundle = build_bundle(faces)
    WIDGET_JS.write_text(bundle, encoding="utf-8")
    FACE_BUNDLE.write_text(bundle, encoding="utf-8")  # offline: `face preview` serves this at /widget.js
    CORE_COPY.write_text(CORE_JS.read_text(encoding="utf-8"), encoding="utf-8")
    STUDIO_HTML.write_text(bake_studio(STUDIO_HTML.read_text(encoding="utf-8"), faces), encoding="utf-8")
    return bundle


def rendered_bundle(faces: Faces | None = None) -> str:
    """The bundle assembled from the resolved faces.json — for serve-time theming (a fork's workspace
    faces.json themes its own widget). Same builder as the CLI bake; no second SVG path."""
    return build_bundle(faces)


def write_preview(directory: Path) -> None:
    """The offline studio as a folder of files, wearing the face of the workspace."""
    faces = load_faces()
    shutil.copytree(_FACE_DIR, directory, ignore=shutil.ignore_patterns("*.py", "__pycache__"), dirs_exist_ok=True)
    studio = bake_studio(STUDIO_HTML.read_text(encoding="utf-8"), faces)
    (directory / "faces.json").write_bytes(resolve_faces_path().read_bytes())
    (directory / "widget.js").write_text(build_bundle(faces), encoding="utf-8")
    (directory / "studio.html").write_text(studio, encoding="utf-8")


def bundle_etag(bundle: str) -> str:
    """A new face and a new version each change the bundle, and with it the browser's copy."""
    return '"' + hashlib.sha256(bundle.encode("utf-8")).hexdigest()[:16] + '"'


def check_widget_sync() -> bool:
    """True iff the committed bundle == a fresh assembly, the harness block matches, and the core copy
    is in sync (no drift). Fails after any faces.json/source change until `build-widget` is re-run."""
    fresh = build_bundle()
    if WIDGET_JS.read_text(encoding="utf-8") != fresh:
        return False
    if FACE_BUNDLE.read_text(encoding="utf-8") != fresh:
        return False
    # A re-bake must be a no-op: catches a stale face block AND navbar drift (shell.py changed but the
    # studio was not re-baked) in one comparison.
    studio = STUDIO_HTML.read_text(encoding="utf-8")
    if bake_studio(studio) != studio:
        return False
    return CORE_COPY.read_text(encoding="utf-8") == CORE_JS.read_text(encoding="utf-8")
