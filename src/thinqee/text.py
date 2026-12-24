# SPDX-License-Identifier: Apache-2.0
"""Text somebody else typed. A model reads it, the owner's terminal shows it, the owner's agent works with it."""

from __future__ import annotations

import unicodedata
from typing import Annotated, Any

from pydantic import BeforeValidator

# Line breaks, and the joiners and marks that Persian, Hindi, Arabic, Hebrew and family emoji are written with.
_NEEDED = "\n\t\u200c\u200d\u200e\u200f"
_UNSEEN = ("Cc", "Cf", "Cs")  # control characters, format characters, half characters


def printable(text: str) -> str:
    """``text`` without the characters that act instead of showing. A terminal obeys control characters, a
    direction override turns a line back to front, and tag characters are a message only a model can read."""
    def shown(c: str) -> str:
        if c in _NEEDED or unicodedata.category(c) not in _UNSEEN:
            return c
        return " " if c.isspace() else ""  # a carriage return still separates two words

    return "".join(map(shown, text))


def _clean(value: Any) -> Any:
    return printable(value) if isinstance(value, str) else value


VisitorText = Annotated[str, BeforeValidator(_clean)]
