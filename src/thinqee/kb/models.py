# SPDX-License-Identifier: Apache-2.0
"""Typed models for the knowledge base — the frontmatter schema."""

from __future__ import annotations

from datetime import date
from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


def frontmatter_block(data: dict) -> str:
    """Render a ``---`` YAML frontmatter block, dropping empty values. Shared by the note writers."""
    clean = {k: v for k, v in data.items() if v not in (None, [], "")}
    return "---\n" + yaml.safe_dump(clean, sort_keys=False, allow_unicode=True) + "---\n"


def draft_path(kb_path: Path, folder: str, topic: str) -> str:
    """Where a draft goes, relative to the knowledge base. Never where there already is a note."""
    name, number = f"{folder}/{topic}.md", 2
    while (kb_path / name).exists():
        name, number = f"{folder}/{topic}-{number}.md", number + 1
    return name


class NoteType(str, Enum):
    METHOD = "method"
    VALUE = "value"
    POSITION = "position"
    TEMPLATE = "template"
    LOGISTICS = "logistics"
    SOURCE = "source"
    SITE = "site"  # a factual note about one of the owner's OWN pages/products (Q4.1)


class Confidence(str, Enum):
    HIGH = "high"      # I'd defend this in an interview → citable freely
    MEDIUM = "medium"  # citable, but the Answerer hedges
    DRAFT = "draft"    # never cited at runtime


class Lane(str, Enum):
    """The open lanes; everything else is declined."""

    CRAFT = "craft"          # methods, templates, sources
    VALUES = "values"        # values, positions
    LOGISTICS = "logistics"  # exact facts: availability, location, terms
    SITE = "site"            # facts about the owner's own pages/products (Q4.1)


# Which lane a note type feeds into for retrieval.
_TYPE_TO_LANE: dict[NoteType, Lane] = {
    NoteType.METHOD: Lane.CRAFT,
    NoteType.TEMPLATE: Lane.CRAFT,
    NoteType.SOURCE: Lane.CRAFT,
    NoteType.VALUE: Lane.VALUES,
    NoteType.POSITION: Lane.VALUES,
    NoteType.LOGISTICS: Lane.LOGISTICS,
    NoteType.SITE: Lane.SITE,
}


class Provenance(BaseModel):
    """Where a distilled source came from (required on ``type: source`` notes)."""

    model_config = ConfigDict(extra="forbid")

    title: str
    author: str | None = None
    url: str | None = None
    year: int | None = None


class NoteFrontmatter(BaseModel):
    """The mandatory frontmatter on every note. Extra keys are rejected."""

    model_config = ConfigDict(extra="forbid")

    topic: str
    type: NoteType
    updated: date
    confidence: Confidence
    concept: str | None = None
    known_as: list[str] = Field(default_factory=list)
    # Provenance is mandatory for distilled sources (enforced by the copyright lint at build).
    provenance: Provenance | None = None
    # Human-readable citation (Q4 Addendum A): a display title, and a link. `href` and `page_path`
    # come only from signed frontmatter — a source link is never model-generated. `page_path` is the
    # site-relative path of a `type: site` note; the API derives its href from a base URL + this.
    title: str | None = None
    href: str | None = None
    page_path: str | None = None
    # Only the owner sets this true; the build fails on signed:false content on main.
    signed: bool = False
    # Provenance of an AI-drafted note (Q18): ``ai:<model_id>``. Survives signing on purpose — the diff
    # and git history keep the origin; signing means "checked and accepted", not "origin erased". This
    # is NOT the ``provenance`` object above (that is the source-material origin of a ``type: source`` note).
    drafted_by: str | None = None

    @property
    def lane(self) -> Lane:
        return _TYPE_TO_LANE[self.type]

    @property
    def citable(self) -> bool:
        """Confidence gates citation: high/medium citable, draft never."""
        return self.confidence in (Confidence.HIGH, Confidence.MEDIUM)


class Note(BaseModel):
    """A parsed note: validated frontmatter + body + provenance path."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    path: str            # repo-relative, e.g. "methods/retros.md"
    frontmatter: NoteFrontmatter
    body: str

    @property
    def lane(self) -> Lane:
        return self.frontmatter.lane

    def estimate_tokens(self) -> int:
        """Rough token estimate (~4 chars/token) for the retrieval-ladder-watch manifest."""
        return max(1, len(self.body) // 4)
