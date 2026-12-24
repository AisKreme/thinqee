# SPDX-License-Identifier: Apache-2.0
"""Text somebody else typed. A model reads it, the owner's terminal shows it, the owner's agent works with it."""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import BeforeValidator

# One address and nothing around it. A mail server sends to everybody it finds in the header, and "=?" there
# starts an encoded text that can hide more of them. Otherwise this is what a browser accepts as an address.
ONE_ADDRESS = r"^[A-Za-z0-9.!#$%&'*+/^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$"

# Persian, Hindi, Arabic, Hebrew and emoji are written with these, though never with more than two in a row.
JOINERS = "\u200c-\u200f\ufe0e\ufe0f"
_UNSEEN = re.compile(
    "[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff"  # control characters except tab and line feed, half characters
    # and what Unicode calls "default ignorable": characters that never show
    "\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u202a-\u202e\u2060-\u206f\u3164"
    "\ufe00-\ufe0d\ufeff\uffa0\ufff0-\ufffb\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]"
    f"|(?<=[{JOINERS}]{{2}})[{JOINERS}]")


def printable(text: str) -> str:
    """``text`` without the characters that act instead of showing. A terminal obeys control characters, a
    direction override turns a line back to front, and tag characters are a message only a model can read."""
    return _UNSEEN.sub(lambda unseen: " " if unseen[0].isspace() else "", text)


def _clean(value: Any) -> Any:
    return printable(value) if isinstance(value, str) else value


VisitorText = Annotated[str, BeforeValidator(_clean)]
