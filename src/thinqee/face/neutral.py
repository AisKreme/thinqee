# SPDX-License-Identifier: Apache-2.0
"""The neutral fork default (Slice Q3.4). A fresh ``thinqee init`` ships this faces.json so a fork has a
working face immediately — same mechanics and states as Qee, but **none of Qee's signature**: no brow,
symmetric lids, a grey palette, and the plain ``(o‿o)`` kaomoji family. Fork owners then design their own
in the playground (``qee-playground.html`` → the shared ``qee-face-designer.js``). Derived from the
packaged spec so it can never drift structurally."""

from __future__ import annotations

import json

from thinqee.face.schema import _FACES_PATH, Faces

# The neutral kaomoji family — no circumflex brow accents; ascii_fallback is plain ASCII.
_NEUTRAL_CLI = {
    "idle": "(o_o)",
    "thinking": ["(o.o)", "(o.o)"],
    "answered": "(o‿o)",
    "attention": "(o.o)!",
    "declined": "(o_o)",
    "no_coverage": "(o.o)?",
    "resting": "(-_-)",
    "error": "(x_x)",
    "happy": "(^_^)",
    "wink": "(o_-)",
    "ascii_fallback": {
        "idle": "(o_o)", "thinking": ["(o.o)", "(o.o)"], "answered": "(o_o)",
        "attention": "(o.o)!", "declined": "(o_o)", "no_coverage": "(o.o)?",
        "resting": "(-_-)", "error": "(x_x)", "happy": "(^_^)",
        "wink": "(o_-)",
    },
}


def neutral_faces() -> dict:
    """The neutral face as a validated ``faces.json`` dict — Qee's mechanics without Qee's signature."""
    data = json.loads(_FACES_PATH.read_text(encoding="utf-8"))
    data["meta"]["character"] = "neutral"
    data["tokens"]["accent"] = "#9aa4b0"          # grey — never Qee's orange
    for expr in data["expressions"].values():
        expr["brow"] = None                       # no brow anywhere (Qee's skepsis is the studio mark)
    data["expressions"]["declined"]["lids"] = [0.6, 0.6]  # symmetric lid, not Qee's asymmetric squint
    data["hats"] = {}                             # a fork starts bare-headed
    data["cli"] = _NEUTRAL_CLI
    Faces.model_validate(data)                    # guard: the neutral variant is still a valid spec
    return data


def neutral_faces_json() -> str:
    """Pretty ``faces.json`` text for the scaffold."""
    return json.dumps(neutral_faces(), indent=2, ensure_ascii=False) + "\n"
