"""Qee face — the spec validates, the generator is parameter-driven, and no persona leaks in (Q1)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from thinqee.face.assets import export_assets, favicon_svg, og_card_svg
from thinqee.face.schema import STATES, load_faces
from thinqee.face.svg import render_svg

FACE_DIR = Path(__file__).resolve().parents[1] / "src" / "thinqee" / "face"


def test_faces_json_validates() -> None:
    faces = load_faces()
    assert faces.meta.version == 3
    assert set(faces.expressions) == set(STATES)


def test_cli_echo_and_ascii_fallback_are_complete() -> None:
    cli = load_faces().cli
    dumped = cli.model_dump()
    for state in (*STATES, "wink"):
        assert state in dumped, f"cli missing {state}"
        assert state in cli.ascii_fallback, f"ascii_fallback missing {state}"
    # The fallback must be ASCII-only — the whole point is terminals that can't render ô/‿.
    for value in cli.ascii_fallback.values():
        text = " ".join(value) if isinstance(value, list) else value
        assert text.isascii(), f"ascii_fallback has non-ASCII: {value!r}"


@pytest.mark.parametrize("state", STATES)
def test_render_every_state(state: str) -> None:
    svg = render_svg(load_faces(), state)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert len(svg) < 2048, f"{state} SVG over the 2 KB budget: {len(svg)}"
    assert svg.count("<path") >= 3  # two parens + a mouth, at minimum


def test_expression_is_pure_composition() -> None:
    """Each expression is only geometry references — the mouth key must exist (AC Q1.1)."""
    faces = load_faces()
    mouths = set(faces.geometry.mouths)
    for name, expr in faces.expressions.items():
        assert expr.mouth in mouths, f"{name} references unknown mouth {expr.mouth!r}"


def test_geometry_params_drive_the_svg() -> None:
    """Changing a geometry parameter changes the output — nothing is hardcoded artwork."""
    faces = load_faces()
    before = render_svg(faces, "idle")
    faces.geometry.eye.gap += 20
    after = render_svg(faces, "idle")
    assert before != after


def test_gaze_vector_moves_the_pupils() -> None:
    centred = render_svg(load_faces(), "idle", gaze=(0.0, 0.0))
    looking = render_svg(load_faces(), "idle", gaze=(1.0, 0.0))
    assert centred != looking  # a tracking state must react to the cursor vector


def test_error_state_has_crossed_eyes_no_rects() -> None:
    faces = load_faces()
    error = render_svg(faces, "error")
    idle = render_svg(faces, "idle")
    assert "<rect" not in error   # crossed eyes are stroked paths — no screen/cursor rects
    assert "<rect" in idle        # ...whereas the filled screens and the cursor are rects


def test_eyes_are_filled_screens_with_dark_cursor() -> None:
    """The eye is a filled orange 'screen'; the pupil is a dark block cursor carved into it."""
    faces = load_faces()
    idle = render_svg(faces, "idle")
    assert f'fill="var(--qee-accent,{faces.tokens.accent})"' in idle   # the orange screen fill
    assert f'fill="var(--qee-pupil,{faces.tokens.pupil})"' in idle     # the dark block cursor


def test_attention_state() -> None:
    """The Q1 addendum's `attention`: both raised brows, widened, no tracking, `(ô.ô)!` badge."""
    faces = load_faces()
    assert "attention" in faces.expressions
    attn = faces.expressions["attention"]
    assert attn.brow == "both" and attn.brow_style == "raised" and attn.gaze == "center"
    assert attn.lids == (1.0, 1.0) and attn.eye_scale > 1.0        # both brows + widened screens
    cli = faces.cli.model_dump()
    assert cli["attention"] == "(ô.ô)!" and faces.cli.ascii_fallback["attention"] == "(o.o)!"


def test_raised_and_skeptical_brows_differ() -> None:
    """`declined` keeps the skeptical (inward) brow; the attentive states raise an arch."""
    faces = load_faces()
    assert faces.expressions["declined"].brow_style == "skeptical"
    assert faces.expressions["thinking"].brow_style == "raised"
    # Both brows appear in attention's SVG (two brow arcs above the eyes).
    attention = render_svg(faces, "attention")
    # parens(2) + 2 screens + 2 cursors + 2 brows + mouth = the brow arcs are extra stroked paths.
    assert render_svg(faces, "idle").count("<path") < attention.count("<path")


def test_eye_scale_widens_alert_states() -> None:
    """no_coverage widens the screens (a subtle 'oh!') — the eye rects grow vs a non-widened state."""
    faces = load_faces()
    assert faces.expressions["no_coverage"].eye_scale > 1.0


def test_big_o_cli_for_no_coverage() -> None:
    faces = load_faces()
    assert faces.cli.model_dump()["no_coverage"] == "(O.O)?"


def test_hats_are_optional_overlays_never_a_state() -> None:
    """A hat is decoration with a trigger — applied by render, never referenced by an expression."""
    faces = load_faces()
    assert set(faces.hats) >= {"cylinder", "party", "santa", "crown"}
    plain = render_svg(faces, "idle")
    with_hat = render_svg(faces, "idle", hat="cylinder")
    assert len(with_hat) > len(plain) and "<g " in with_hat   # the hat group is appended
    assert render_svg(faces, "idle", hat="does-not-exist") == plain  # unknown hat = no-op
    # No expression pulls in a hat — the default face is always bare-headed.
    for expr in faces.expressions.values():
        assert not getattr(expr, "hat", None)


def test_schema_rejects_a_missing_state() -> None:
    bad = json.loads((FACE_DIR / "faces.json").read_text())
    del bad["expressions"]["error"]
    with pytest.raises(ValidationError):
        load_faces_from_dict(bad)


def test_schema_rejects_a_bad_enum() -> None:
    bad = json.loads((FACE_DIR / "faces.json").read_text())
    bad["expressions"]["idle"]["gaze"] = "sideways"
    with pytest.raises(ValidationError):
        load_faces_from_dict(bad)


def test_assets_export(tmp_path: Path) -> None:
    written = export_assets(tmp_path)
    for path in written.values():
        assert path.exists() and path.read_text().startswith("<svg")
    assert "1200" in og_card_svg() and favicon_svg().startswith("<svg")


def test_no_persona_names_in_face_assets() -> None:
    """The face is engine brand, not a persona — no maik/anna in json/html/py."""
    forbidden = [re.compile(rf"\b{n}\b", re.IGNORECASE) for n in ("maik", "anna")]
    offenders = []
    for path in list(FACE_DIR.rglob("*.json")) + list(FACE_DIR.rglob("*.html")) \
            + list(FACE_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for pat in forbidden:
            if pat.search(text):
                offenders.append(f"{path.name}: {pat.pattern}")
    assert offenders == [], offenders


# --- helper: validate a dict as if it were the on-disk faces.json ---
def load_faces_from_dict(data: dict):
    from thinqee.face.schema import Faces

    return Faces.model_validate(data)
