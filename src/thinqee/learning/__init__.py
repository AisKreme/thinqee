# SPDX-License-Identifier: Apache-2.0
"""The learning loop: the machine's honest "not in my notes" moments become its roadmap.

Queue (write side, Slice 04) → digest (what's most-asked-and-missing) → review (gap interview →
signed note) → the same question now answers well. Real curiosity decides where the KB grows.
"""

from thinqee.learning.digest import build_digest, render_digest, summarize

__all__ = ["build_digest", "render_digest", "summarize"]
