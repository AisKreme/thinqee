# SPDX-License-Identifier: Apache-2.0
"""The CLI kaomoji echo (Slice Q3.1) — the terminal renderer of the one spec. The kaomoji live in
``faces.json``'s ``cli`` block; this module only *reads* them and picks the ASCII fallback when the
terminal can't encode ``ô``/``‿``. It holds no faces of its own — the kaomoji are a derivation, not a
second definition. Rich display (Live scan animation, the Zettel panel) stays in ``cli/main.py``."""

from __future__ import annotations

from thinqee.face.schema import Faces

# Pipeline verdict → the face state to show. Everything else (idle/thinking/resting/error) is driven
# by the request lifecycle, not the verdict.
STATE_FOR_VERDICT = {"answer": "answered", "decline": "declined", "no_coverage": "no_coverage"}

_NON_ASCII_PROBE = "ô‿"  # the glyphs Qee's kaomoji rely on; if these don't encode, fall back


def use_ascii(encoding: str | None) -> bool:
    """True when the terminal can't render Qee's non-ASCII kaomoji, so the ``ascii_fallback`` applies."""
    if not encoding:
        return True
    try:
        _NON_ASCII_PROBE.encode(encoding)
        return False
    except (UnicodeEncodeError, LookupError):
        return True


def _block(faces: Faces, *, ascii_only: bool) -> dict:
    if ascii_only:
        return faces.cli.ascii_fallback
    return {k: v for k, v in faces.cli.model_dump().items() if k != "ascii_fallback"}


def kaomoji(faces: Faces, state: str, *, ascii_only: bool = False) -> str:
    """The kaomoji for a state (the first frame if it's an animated pair like ``thinking``)."""
    value = _block(faces, ascii_only=ascii_only)[state]
    return value[0] if isinstance(value, list) else value


def scan_frames(faces: Faces, *, ascii_only: bool = False) -> list[str]:
    """The two ``thinking`` scan frames (``(ô.o) ↔ (o.ô)``), for the Rich Live animation."""
    value = _block(faces, ascii_only=ascii_only)["thinking"]
    return list(value) if isinstance(value, list) else [value, value]
