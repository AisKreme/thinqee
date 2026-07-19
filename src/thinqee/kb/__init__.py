# SPDX-License-Identifier: Apache-2.0
"""Knowledge-base loading, validation, and context assembly.

The knowledge base *is* the product. This package parses the
signed markdown notes, enforces the frontmatter schema hard, and groups notes by
lane for retrieval rung v1 (stuff-the-context).
"""

from thinqee.kb.models import Confidence, Lane, Note, NoteFrontmatter, NoteType, Provenance
from thinqee.kb.loader import KBValidationError, KnowledgeBase, load_kb
from thinqee.kb.lint import copyright_lint, ladder_watch

__all__ = [
    "Confidence",
    "Lane",
    "Note",
    "NoteFrontmatter",
    "NoteType",
    "Provenance",
    "KBValidationError",
    "KnowledgeBase",
    "load_kb",
    "copyright_lint",
    "ladder_watch",
]
