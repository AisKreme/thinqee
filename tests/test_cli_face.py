"""Slice Q3.1 — the CLI kaomoji echo: encoding fallback, and the ask contract (--json/--plain/face)."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from thinqee.face.schema import load_faces
from thinqee.face.terminal import STATE_FOR_VERDICT, kaomoji, scan_frames, use_ascii

runner = CliRunner()
ENV = {"PERSONA_NAME": "Qee"}


def test_use_ascii_detection() -> None:
    assert use_ascii("utf-8") is False
    assert use_ascii("ascii") is True
    assert use_ascii(None) is True


def test_kaomoji_and_ascii_fallback() -> None:
    f = load_faces()
    assert kaomoji(f, "declined") == "(ô_o)"
    assert kaomoji(f, "declined", ascii_only=True) == "(o_o)"
    assert scan_frames(f) == ["(ô.o)", "(o.ô)"]
    assert all(frame.isascii() for frame in scan_frames(f, ascii_only=True))


def test_state_for_verdict() -> None:
    assert STATE_FOR_VERDICT == {"answer": "answered", "decline": "declined",
                                 "no_coverage": "no_coverage"}


@pytest.fixture
def faked(monkeypatch):
    """A fake pipeline + model so the CLI runs with no backend."""
    import thinqee.agents.pipeline as pipeline
    import thinqee.backend as backend
    from thinqee.agents.schemas import AskResult

    result = AskResult(question="q", verdict="answer", answer="I run timeboxed retros.",
                       sources=["methods/retros.md"], language="en")
    monkeypatch.setattr(pipeline, "ask", lambda *a, **k: result)
    monkeypatch.setattr(backend, "build_model", lambda settings: object())
    return result


def test_json_output_is_clean(faked) -> None:
    from thinqee.cli.main import app

    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee", "--json"], env=ENV)
    assert r.exit_code == 0
    data = json.loads(r.stdout)
    assert data["verdict"] == "answer" and data["answer"] == faked.answer
    assert "(o" not in r.stdout  # no face / panel decor in machine output


def test_plain_output_is_text_only(faked) -> None:
    from thinqee.cli.main import app

    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee", "--plain"], env=ENV)
    assert r.exit_code == 0
    assert r.stdout.strip() == faked.answer and "(o" not in r.stdout


def test_default_shows_the_face_and_sources(faked, monkeypatch) -> None:
    import thinqee.cli.main as cli
    from thinqee.cli.main import app

    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)  # a CliRunner is never a real TTY
    r = runner.invoke(app, ["ask", "q", "--kb", "examples/qee"], env=ENV)
    assert r.exit_code == 0
    assert "(o‿o)" in r.stdout or "(o_o)" in r.stdout   # answered face (unicode or ascii)
    assert "sources: methods/retros.md" in r.stdout
