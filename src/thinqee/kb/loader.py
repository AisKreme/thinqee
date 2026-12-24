# SPDX-License-Identifier: Apache-2.0
"""Load and hard-validate a knowledge base into typed notes grouped by lane.

Failure is loud by design: the build must fail on ``signed: false``
content, missing/invalid frontmatter, or an unknown note type — with a clear message.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from thinqee.kb.models import Lane, Note, NoteFrontmatter
from thinqee.text import printable

# persona.md and guardrails.md are always-on *core* context (voice spec + decline lines),
# not lane-scoped notes — they carry no NoteType, so they are loaded raw.
CORE_FILES = ("persona.md", "guardrails.md")
# Directories whose every .md must be a fully-valid, signed note.
NOTE_DIRS = ("methods", "positions", "templates", "sources", "values", "site")
# Top-level single-file notes.
TOPLEVEL_NOTES = ("values.md",)
LOGISTICS_FILE = "logistics.yaml"
# The suggested questions the widget offers. Persona content — the questions only make sense for
# the person answering them — so they live in the knowledge base, never in the engine.
CHIPS_FILE = "chips.yaml"
# The short lines a deployment speaks AS the persona (the injection refusal, the rate-limit and
# budget lines). Voice, therefore persona data — the engine only keeps neutral system copy. See
# thinqee/voice.py.
VOICE_FILE = "voice.yaml"
# Extra languages a persona registers (markers + optional deterministic injection patterns). The
# engine ships DE/EN built-in; this file adds any further language WITHOUT an engine change. See
# thinqee/lang.py; its regexes are validated at load so a bad pattern is caught here, not at runtime.
LANGUAGES_FILE = "languages.yaml"

_FRONTMATTER_FENCE = re.compile(r"^---[ \t]*$", re.MULTILINE)


# `thinqee init` marks with this what only the owner can fill in. A sentence about it is no mark.
UNFINISHED = re.compile(r"DELETE ME —|DELETE-ME:")


def unfinished_files(root: Path) -> list[str]:
    """The files in a knowledge base that still hold something `thinqee init` wrote as an example."""
    found = [f for f in root.rglob("*") if f.suffix in (".md", ".yaml")
             and UNFINISHED.search(f.read_text(encoding="utf-8"))]
    return sorted(str(f.relative_to(root)) for f in found)


def _filled_in(value: Any) -> Any:
    """``value`` without the entries the owner has not filled in yet, as if they were not there."""
    def unfinished(entry: Any) -> bool:
        return isinstance(entry, str) and bool(UNFINISHED.search(entry))

    if isinstance(value, dict):
        return {key: _filled_in(entry) for key, entry in value.items() if not unfinished(entry)}
    if isinstance(value, list):
        return [_filled_in(entry) for entry in value if not unfinished(entry)]
    return value


def _read(path: Path, label: str, errors: list[str]) -> str:
    """The text of one file. ``-sig``: some Windows editors put a byte order mark in front of UTF-8.

    Characters nobody can see are left out. A model reads them, so a note could tell it something its
    owner never saw and never signed."""
    try:
        return printable(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        errors.append(f"{label}: is not saved as UTF-8")
        return ""


def _yaml_mapping(path: Path, label: str, errors: list[str]) -> dict:
    """Load one optional side-car YAML mapping (logistics / chips / voice). Absent → empty."""
    if not path.is_file():
        return {}
    try:
        loaded = yaml.safe_load(_read(path, label, errors)) or {}
    except yaml.YAMLError as exc:
        errors.append(f"{label}: invalid YAML — {exc}")
        return {}
    if not isinstance(loaded, dict):
        errors.append(f"{label}: must be a YAML mapping")
        return {}
    return loaded


class KBValidationError(Exception):
    """Aggregates every validation problem found in one load so all are surfaced at once."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        joined = "\n".join(f"  - {e}" for e in errors)
        super().__init__(f"Knowledge base failed validation ({len(errors)} problem(s)):\n{joined}")


class KBManifest(BaseModel):
    persona_name: str
    kb_commit_sha: str
    note_count: int
    token_estimate: int
    prompt_version: str


def _norm_source(src: str) -> str:
    """Normalize a cited source path: drop a leading ``facts:``/``facts/`` prefix (the logistics facts
    block, which the model cites in either form) and surrounding whitespace. Shared by the runtime
    grounding invariant and the eval judge so a ``facts/`` cite is not spuriously rejected (ADR-029)."""
    s = src.strip()
    for prefix in ("facts:", "facts/"):
        if s.startswith(prefix):
            return s[len(prefix):].strip()
    return s


class KnowledgeBase(BaseModel):
    """A loaded, validated knowledge base ready for context assembly."""

    model_config = {"arbitrary_types_allowed": True}

    persona: str
    guardrails: str
    logistics: dict
    chips: dict = {}     # {"en": [...], "de": [...], "site": {"/page": {...}}} — all optional
    voice: dict = {}     # {"decline_line": ..., "rate_limited": ..., "budget_exhausted": ..., "ui": {...}}
    languages: dict = {} # {"fr": {"markers": [...], "manipulation_patterns": [...]}} — see thinqee/lang.py
    notes: list[Note]
    manifest: KBManifest

    def fingerprint(self) -> str:
        """Changes exactly when something an answer can draw on changes.

        The git commit cannot tell: a container has none, an uncommitted edit does not move it, and a
        commit to any other file in the repository does. Chips only suggest questions, so they stay out."""
        content = self.model_dump_json(exclude={"chips", "manifest"})
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def by_lane(self, lane: Lane) -> list[Note]:
        return [n for n in self.notes if n.lane is lane]

    def lanes(self) -> dict[Lane, list[Note]]:
        grouped: dict[Lane, list[Note]] = defaultdict(list)
        for note in self.notes:
            grouped[note.lane].append(note)
        return dict(grouped)

    def citable_source(self, src: str) -> bool:
        """Whether a cited source is real, signed, and citable — the runtime grounding check (ADR-029),
        shared with the eval judge. The logistics facts block (cited as ``logistics.yaml``, ``facts:…``
        or ``facts/…``) counts as valid when the KB actually has logistics facts."""
        s = _norm_source(src)
        if s in ("logistics.yaml", "logistics"):
            return bool(self.logistics)
        note = next((n for n in self.notes if n.path == s), None)
        return note is not None and note.frontmatter.signed and note.frontmatter.citable


def _split_frontmatter(text: str) -> tuple[dict, str]:
    """Return (frontmatter_dict, body). Raises ValueError when no frontmatter fence exists."""
    # Split on the fence, a line of its own: ['', <yaml>, <body...>]
    parts = _FRONTMATTER_FENCE.split(text.lstrip(), 2)
    if parts[0] or len(parts) == 1:
        raise ValueError("missing frontmatter block (file must start with a '---' fence)")
    if len(parts) < 3:
        raise ValueError("unterminated frontmatter block (no closing '---')")
    raw_yaml, body = parts[1], parts[2]
    try:
        data = yaml.safe_load(raw_yaml) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML in the frontmatter — {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("frontmatter is not a mapping")
    return data, body.strip()


def _parse_note(path: Path, rel: str, *, strict: bool, errors: list[str]) -> Note | None:
    text = _read(path, rel, errors)
    try:
        data, body = _split_frontmatter(text)
    except ValueError as exc:
        errors.append(f"{rel}: {exc}")
        return None

    try:
        fm = NoteFrontmatter.model_validate(data)
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(p) for p in err["loc"]) or "<root>"
            errors.append(f"{rel}: frontmatter field '{loc}' — {err['msg']}")
        return None

    if strict and not fm.signed:
        errors.append(f"{rel}: signed: false — only signed notes are served. Set `signed: true` once you "
                      "stand by every line.")
        return None

    return Note(path=rel, frontmatter=fm, body=body)


def _git_sha(kb_path: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(kb_path), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "uncommitted"


def load_kb(
    kb_path: str | Path,
    *,
    persona_name: str = "unnamed",
    prompt_version: str = "v1",
    strict: bool = True,
) -> KnowledgeBase:
    """Load, validate, and assemble the knowledge base at ``kb_path``.

    ``strict=True`` (build/runtime) fails on any unsigned content; drafting flows off-main
    pass ``strict=False`` to allow ``signed: false`` work in progress.
    """
    root = Path(kb_path)
    if not root.is_dir():
        raise KBValidationError([f"knowledge path {root} does not exist or is not a directory"])

    errors: list[str] = []

    persona_file = root / "persona.md"
    if not persona_file.is_file():
        errors.append("persona.md is required (the voice spec) but was not found")
    persona = _read(persona_file, "persona.md", errors).strip() if persona_file.is_file() else ""

    guardrails_file = root / "guardrails.md"
    guardrails = _read(guardrails_file, "guardrails.md", errors).strip() if guardrails_file.is_file() else ""
    # The model repeats the decline lines in here word for word, so it must not see an unfinished one.
    guardrails = "\n".join(ln for ln in guardrails.splitlines() if not UNFINISHED.search(ln))

    logistics = _yaml_mapping(root / LOGISTICS_FILE, LOGISTICS_FILE, errors)
    chips = _filled_in(_yaml_mapping(root / CHIPS_FILE, CHIPS_FILE, errors))
    voice = _filled_in(_yaml_mapping(root / VOICE_FILE, VOICE_FILE, errors))
    languages = _yaml_mapping(root / LANGUAGES_FILE, LANGUAGES_FILE, errors)
    # A persona's language regexes are compiled here so a malformed pattern is a loud build/boot
    # failure, never a runtime 500 on the first hostile request (thinqee/lang.py).
    from thinqee.lang import validate_kb_languages

    validate_kb_languages(languages, errors)

    notes: list[Note] = []
    note_files: list[tuple[Path, str]] = []
    for name in TOPLEVEL_NOTES:
        f = root / name
        if f.is_file():
            note_files.append((f, name))
    for dirname in NOTE_DIRS:
        d = root / dirname
        if d.is_dir():
            for f in sorted(d.rglob("*.md")):
                if f.name.upper() in {"INVENTORY.MD", "SEEDLIST.MD", "README.MD"}:
                    continue  # scaffolding index files, not notes
                note_files.append((f, str(f.relative_to(root))))

    for f, rel in note_files:
        note = _parse_note(f, rel, strict=strict, errors=errors)
        if note is not None:
            notes.append(note)

    if errors:
        raise KBValidationError(errors)

    manifest = KBManifest(
        persona_name=persona_name,
        kb_commit_sha=_git_sha(root),
        note_count=len(notes),
        token_estimate=sum(n.estimate_tokens() for n in notes),
        prompt_version=prompt_version,
    )

    return KnowledgeBase(
        persona=persona,
        guardrails=guardrails,
        logistics=logistics,
        chips=chips,
        voice=voice,
        languages=languages,
        notes=notes,
        manifest=manifest,
    )
