# SPDX-License-Identifier: Apache-2.0
"""Qee — thinqee's face. One spec (``faces.json``), two renderers (Web SVG, CLI kaomoji).

The character is a three-channel model (expression · gaze · overlay) built entirely from parameters,
so nothing here is hand-drawn artwork. See ``schema.py`` for the spec and ``svg.py`` for the
parametric Master-SVG generator.
"""

from __future__ import annotations

from thinqee.face.schema import STATES, Faces, load_faces
from thinqee.face.svg import render_svg

__all__ = ["STATES", "Faces", "load_faces", "render_svg"]
