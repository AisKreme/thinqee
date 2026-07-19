# SPDX-License-Identifier: Apache-2.0
"""The KB as one serializable payload: notes grouped by lane + the concept alias map + the manifest.

This used to be written to a ``dist/context.json`` artifact by a ``build`` command — but nothing ever
read it back (retrieval rung v1 stuffs the lane straight from the loaded KB, see
``agents/answerer.assemble_context``), so the artifact was write-only and the "build before ask" step
it implied was a fiction. The command is gone; this shape survives as the canonical way to inspect or
export a whole KB in one dict.
"""

from __future__ import annotations

from thinqee.kb.loader import KnowledgeBase


def build_context(kb: KnowledgeBase) -> dict:
    """Serialize the KB into the runtime context payload."""
    lanes: dict[str, list[dict]] = {}
    alias_map: list[dict] = []
    for note in kb.notes:
        lanes.setdefault(note.lane.value, []).append(
            {
                "path": note.path,
                "topic": note.frontmatter.topic,
                "type": note.frontmatter.type.value,
                "confidence": note.frontmatter.confidence.value,
                "citable": note.frontmatter.citable,
                "concept": note.frontmatter.concept,
                "known_as": note.frontmatter.known_as,
                "body": note.body,
            }
        )
        # Concept translation (axiom 8): map formal terms → the owner's concept → note.
        if note.frontmatter.concept:
            for term in [note.frontmatter.concept, *note.frontmatter.known_as]:
                alias_map.append(
                    {"term": term, "concept": note.frontmatter.concept, "path": note.path}
                )

    return {
        "manifest": kb.manifest.model_dump(),
        "persona": kb.persona,
        "guardrails": kb.guardrails,
        "logistics": kb.logistics,
        "lanes": lanes,
        "alias_map": alias_map,
    }
