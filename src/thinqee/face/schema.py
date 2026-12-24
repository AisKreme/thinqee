# SPDX-License-Identifier: Apache-2.0
"""Typed schema for ``faces.json`` — Qee's single source of truth (Slice Q1 §4).

The face is a **three-channel model**: an expression (lid heights, mouth, brow) composed with an
independent gaze vector and optional overlays. Nothing here is artwork — every shape is a parameter,
so the Web renderer, the CLI kaomoji echo, and the static identity assets all read one file.

State names are **Qee vocabulary, not thinqee vocabulary** (every assistant has idle/thinking/…),
which is what makes the later ``qee-ui`` extraction possible.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

from thinqee.text import VisitorText, printable

# The canonical states + the two overlays. Fixed vocabulary — a persona re-skins, never renames.
# `attention` ("ich hätte da etwas") is generic and curated-source-triggered (Q1 addendum); it lives
# in the alphabet here even though thinqee's own terminal never fires it (first consumer is the Q4 launcher).
STATES: tuple[str, ...] = (
    "idle", "thinking", "answered", "attention", "declined", "no_coverage", "resting", "error",
    # Q24 (schema v3): the two social states from the Studio-v2 design.
    "happy",    # arc eyes + grin — a praise reaction, never an answer verdict
    "wink",     # the overlay's look as a nameable state (studio tiles, CLI); cache hits still overlay
)
_GAZE_MODES = {"cursor", "scan", "center", "none"}
_EYE_MODES = {"screen", "cross", "arc"}  # screen = filled orange "little screen"; cross = error ×; arc = happy ^^
_BROW_SIDES = {None, "left", "right", "both"}
_BROW_STYLES = {"raised", "skeptical"}  # raised = attentive arch up; skeptical = declined's inward tilt

_FACES_PATH = Path(__file__).parent / "faces.json"

# People pass faces on, and these strings go as they are into the page of everybody who shows the widget.
# So no quote, bracket or address gets in that could end a shape and start a script. The designer checks a
# file it loads with the same patterns (qee-face-designer.js, a test compares them).
NAME = re.compile(r"[\w-]+", re.ASCII)
PATH = re.compile(r"[MmLlHhVvCcSsQqTtAaZzEe\d\s.,+-]+", re.ASCII)
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}|[a-zA-Z]+|(?:rgb|hsl|hwb|lab|lch|oklab|oklch)a?\([\w\s.,%/+-]*\)", re.ASCII)
SHAPES = re.compile(
    r'(?:\s*</?(?:g|path|circle|ellipse|rect|line|polyline|polygon)'
    r'(?:\s+(?:d|cx|cy|r|rx|ry|x|y|x1|y1|x2|y2|width|height|points|transform|fill|stroke|stroke-width|opacity)'
    r'="[\w\s.,#%()+-]*")*\s*/?>)*\s*', re.ASCII)


def _only(pattern: re.Pattern[str], what: str) -> AfterValidator:
    def check(value: str) -> str:
        if not pattern.fullmatch(value):
            raise ValueError(f"expected {what}, got {value[:80]!r}")
        return value

    return AfterValidator(check)


_Name = Annotated[str, _only(NAME, "letters, digits and dashes")]
_Colour = Annotated[str, _only(COLOUR, "a colour such as #e8873c")]
_Path = Annotated[str, _only(PATH, "the commands and numbers of an SVG path")]
_Shapes = Annotated[str, _only(SHAPES, "plain SVG shapes")]
_Kaomoji = VisitorText | list[VisitorText]  # a terminal would obey a control character in it


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    character: VisitorText
    grid: tuple[int, int]


class Tokens(BaseModel):
    """Concrete colour defaults; the Web renderer overrides these with CSS custom properties."""

    model_config = ConfigDict(extra="forbid")
    accent: _Colour
    pupil: _Colour
    bg: _Colour
    stroke_w: float


class Paren(BaseModel):
    model_config = ConfigDict(extra="forbid")
    margin: float
    curve: float
    top: float
    bottom: float
    w: float


class Eye(BaseModel):
    model_config = ConfigDict(extra="forbid")
    w: float
    h: float
    rx: float
    gap: float
    cy: float


class Pupil(BaseModel):
    model_config = ConfigDict(extra="forbid")
    w: float
    h: float
    r_max_ratio: float
    blink_ms: tuple[int, int]


class Brow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    len: float
    lift: float
    tilt: float          # skeptical asymmetry (declined)
    touch_gap: float
    raise_gap: float     # how far a *raised* brow floats clear above the eye
    w: float


class Geometry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paren: Paren
    eye: Eye
    pupil: Pupil
    brow: Brow
    mouths: dict[_Name, _Path]  # name → SVG path ``d`` — the one place a mouth shape is defined


class Expression(BaseModel):
    """One state as a composition of geometry building blocks — never its own coordinates."""

    model_config = ConfigDict(extra="forbid")
    eyes: str = "screen"
    lids: tuple[float, float]
    brow: str | None = None
    brow_style: str = "raised"
    mouth: str
    pupil_blink: bool = False
    gaze: str = "center"
    pupil_scale: float = 1.0
    eye_scale: float = 1.0  # widens both screens for alert states (kept ≤1.15 — dry, never cartoonish)

    @model_validator(mode="after")
    def _check_enums(self) -> Expression:
        if self.eyes not in _EYE_MODES:
            raise ValueError(f"eyes must be one of {_EYE_MODES}, got {self.eyes!r}")
        if self.brow not in _BROW_SIDES:
            raise ValueError(f"brow must be one of {_BROW_SIDES}, got {self.brow!r}")
        if self.brow_style not in _BROW_STYLES:
            raise ValueError(f"brow_style must be one of {_BROW_STYLES}, got {self.brow_style!r}")
        if self.gaze not in _GAZE_MODES:
            raise ValueError(f"gaze must be one of {_GAZE_MODES}, got {self.gaze!r}")
        if not all(0.0 <= v <= 1.0 for v in self.lids):
            raise ValueError(f"lids openness must be within [0,1], got {self.lids}")
        return self


class Blink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ms: int = 120


class Wink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ms: int = 250
    lid: Literal["left", "right"] = "right"
    brow: Literal["left", "right", "both"] | None = "left"


class Overlays(BaseModel):
    model_config = ConfigDict(extra="forbid")
    blink: Blink = Blink()
    wink: Wink = Wink()


class Cli(BaseModel):
    """The kaomoji echo — an *derivation* of the same spec, one glyph family per state.

    Extra keys hold the per-state kaomoji (a str, or a 2-frame list for thinking) plus ``wink``;
    ``ascii_fallback`` mirrors them for terminals that cannot render ``ô``/``‿``.
    """

    model_config = ConfigDict(extra="allow")
    __pydantic_extra__: dict[str, _Kaomoji] = Field(init=False)  # pyright: ignore[reportIncompatibleVariableOverride]
    ascii_fallback: dict[str, _Kaomoji]


class Faces(BaseModel):
    model_config = ConfigDict(extra="forbid")
    meta: Meta
    tokens: Tokens
    geometry: Geometry
    expressions: dict[str, Expression]
    gaze_presets: dict[str, tuple[float, float]]
    overlays: Overlays
    # Optional occasion overlays (top hat, party, santa…). NEVER part of a state — a hat is decoration
    # with a trigger (a release, a season), applied by the embedder, never by the pipeline. Empty = none.
    hats: dict[_Name, _Shapes] = Field(default_factory=dict)
    cli: Cli

    @model_validator(mode="after")
    def _cross_check(self) -> Faces:
        if self.meta.version != 3:
            raise ValueError(f"faces.json must be schema version 3, got {self.meta.version}")

        # Exactly the canonical states in STATES — no more, no fewer.
        got = set(self.expressions)
        if got != set(STATES):
            raise ValueError(f"expressions must be exactly {set(STATES)}, got {got}")

        # Every expression references only geometry that exists (no orphan / duplicated shapes).
        mouths = set(self.geometry.mouths)
        for name, expr in self.expressions.items():
            if expr.mouth not in mouths:
                raise ValueError(f"{name}: mouth {expr.mouth!r} is not in geometry.mouths {mouths}")

        # Gaze presets cover centre + the eight named directions the scan/fallback keyframes need.
        need = {"center", "up", "up_right", "right", "down_right",
                "down", "down_left", "left", "up_left"}
        missing = need - set(self.gaze_presets)
        if missing:
            raise ValueError(f"gaze_presets missing {missing}")

        # The CLI echo and its ASCII fallback are complete for every state (+ the wink overlay).
        cli = self.cli.model_dump()
        for state in (*STATES, "wink"):
            if state not in cli:
                raise ValueError(f"cli block missing {state!r}")
            if state not in self.cli.ascii_fallback:
                raise ValueError(f"cli.ascii_fallback missing {state!r}")
        return self


def resolve_faces_path(path: str | Path | None = None, *, kb_path: str | Path | None = None) -> Path:
    """Where the face spec comes from, in order: an explicit arg > ``THINQEE_FACES`` env > the
    persona's own ``faces.json`` (so a KB pointed elsewhere doesn't borrow the packaged brow) > a
    workspace ``./faces.json`` > the packaged default. Lets a fork ship its own face with no code
    change, and stops a KB pointed elsewhere from silently wearing that character."""
    import os

    if path is not None:
        return Path(path)
    env = os.environ.get("THINQEE_FACES")
    if env:
        return Path(env)
    if kb_path is not None:
        # The persona's faces.json sits either inside the KB dir itself or as a sibling of it (a
        # `thinqee init` fork puts it at the workspace root, next to knowledge/ — the same convention
        # as prompts_dir). Check both, so resolution never depends on the process cwd.
        for candidate in (Path(kb_path) / "faces.json", Path(kb_path).parent / "faces.json"):
            if candidate.is_file():
                return candidate
    cwd = Path("faces.json")
    if cwd.is_file():
        return cwd
    return _FACES_PATH


def load_faces(path: str | Path | None = None, *, kb_path: str | Path | None = None) -> Faces:
    """Load and validate a ``faces.json`` (resolved via :func:`resolve_faces_path`)."""
    from thinqee.config import ConfigError

    resolved = resolve_faces_path(path, kb_path=kb_path)
    try:
        return Faces.model_validate_json(resolved.read_bytes())
    except OSError as exc:
        raise ConfigError(f"Cannot read the face {resolved}: {exc.strerror}.") from exc
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, error['loc']))}: {error['msg']}".lstrip(": ")
                             for error in exc.errors()[:3])
        raise ConfigError(printable(f"The face {resolved} is not valid. {problems}")) from exc
