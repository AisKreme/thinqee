# SPDX-License-Identifier: Apache-2.0
"""Identity assets from the one spec (Slice Q1.5) — favicon + OG-card rough, generated, never drawn.

Every asset is baked from ``faces.json`` via the same generator the widget uses, so the mark and the
product can never drift. The OG card here is the *Rohling* (the Zettel layout with a placeholder
line); Q3.2 fills it with a real signed sentence at launch. Output lands in ``dist/`` (gitignored).
"""

from __future__ import annotations

from pathlib import Path

from thinqee.face.schema import Faces, load_faces
from thinqee.face.svg import face_inner, render_svg


def favicon_svg(faces: Faces | None = None) -> str:
    """The idle face as a standalone favicon SVG."""
    return render_svg(faces if faces is not None else load_faces(), "idle")


def og_card_svg(
    faces: Faces | None = None,
    *,
    persona: str = "thinqee",
    sample: str = "I answer only from my own signed notes — or I say I don't know.",
    # A generic note path: the engine must not carry any persona's actual notes. Callers pass theirs.
    source: str = "→ sources: methods/example.md",
) -> str:
    """A 1200×630 OG card in the Zettel layout: Qee on top, one signed line, a source footer."""
    faces = faces if faces is not None else load_faces()
    fg, dim = faces.tokens.accent, "#7d8b9c"
    gw = faces.meta.grid[0]
    scale = 1.6
    # Centre Qee horizontally near the top of the card.
    fx, fy = 600 - (gw * scale) / 2, 70
    face = (f'<g transform="translate({fx:.0f} {fy}) scale({scale})">'
            + face_inner(faces, "idle") + "</g>")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630" '
        f'style="--qee-accent:{fg};--qee-pupil:{faces.tokens.pupil};--qee-bg:{faces.tokens.bg}">'
        f'<rect width="1200" height="630" fill="{faces.tokens.bg}"/>'
        f'{face}'
        f'<text x="600" y="360" text-anchor="middle" fill="{fg}" '
        'font-family="ui-monospace,Menlo,monospace" font-size="34" font-weight="700">'
        f'{_esc(persona)}</text>'
        # The Zettel: a 1-px square note holding one signed sentence + a source line.
        f'<rect x="180" y="410" width="840" height="150" fill="none" stroke="{dim}" rx="6"/>'
        f'<text x="210" y="470" fill="#d7e0ea" font-family="ui-monospace,Menlo,monospace" '
        f'font-size="24">{_esc(sample)}</text>'
        f'<text x="210" y="530" fill="{dim}" font-family="ui-monospace,Menlo,monospace" '
        f'font-size="18">{_esc(source)}</text>'
        "</svg>"
    )


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def export_assets(out_dir: str | Path, faces: Faces | None = None) -> dict[str, Path]:
    """Write favicon.svg + og.svg into ``out_dir``. Returns ``{name: path}``."""
    faces = faces if faces is not None else load_faces()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = {
        "favicon": out / "qee-favicon.svg",
        "og": out / "qee-og.svg",
    }
    written["favicon"].write_text(favicon_svg(faces), encoding="utf-8")
    written["og"].write_text(og_card_svg(faces, persona=faces.meta.character), encoding="utf-8")
    return written
