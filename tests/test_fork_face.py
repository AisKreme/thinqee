"""Slice Q3.4 — the neutral fork default: valid & bare, resolved from the workspace, served in CLI+web."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from thinqee.face.neutral import neutral_faces
from thinqee.face.schema import Faces, load_faces, resolve_faces_path
from thinqee.face.svg import render_svg

ROOT = Path(__file__).resolve().parents[1]


def test_neutral_is_valid_and_bare() -> None:
    nf = neutral_faces()
    Faces.model_validate(nf)  # still a valid spec
    assert all(e["brow"] is None for e in nf["expressions"].values())          # no brow
    assert nf["tokens"]["accent"] == "#9aa4b0" != "#e8873c"                     # grey, not Qee orange
    assert nf["expressions"]["declined"]["lids"] == [0.6, 0.6]                  # symmetric
    assert nf["cli"]["answered"] == "(o‿o)" and "ô" not in json.dumps(nf["cli"], ensure_ascii=False)


def test_load_faces_resolution(tmp_path, monkeypatch) -> None:
    (tmp_path / "faces.json").write_text(json.dumps(neutral_faces()), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert resolve_faces_path() == Path("faces.json")                          # cwd wins over packaged
    assert load_faces().meta.character == "neutral"
    other = tmp_path / "custom.json"
    other.write_text(json.dumps(neutral_faces()), encoding="utf-8")
    monkeypatch.setenv("THINQEE_FACES", str(other))
    assert resolve_faces_path() == other                                       # env wins over cwd


def test_kb_path_face_wins_over_cwd_and_packaged(tmp_path, monkeypatch) -> None:
    """Q6.5: a KB's own faces.json is resolved from the KB path — pointing --kb elsewhere must not
    borrow the packaged character. Order: arg > THINQEE_FACES > <kb>/faces.json > ./faces.json."""
    monkeypatch.delenv("THINQEE_FACES", raising=False)
    kb = tmp_path / "somekb"
    kb.mkdir()
    (kb / "faces.json").write_text(json.dumps(neutral_faces()), encoding="utf-8")
    monkeypatch.chdir(tmp_path)  # no ./faces.json here → the KB face is what's left before packaged
    assert resolve_faces_path(kb_path=kb) == kb / "faces.json"
    assert load_faces(kb_path=kb).meta.character == "neutral"
    # An explicit THINQEE_FACES still outranks the KB face.
    monkeypatch.setenv("THINQEE_FACES", str(ROOT / "src/thinqee/face/faces.json"))
    assert resolve_faces_path(kb_path=kb) == ROOT / "src/thinqee/face/faces.json"


def test_face_resolution_trio(monkeypatch, tmp_path) -> None:
    """The committed test trio: qee=Qee-face, anna=neutral, a fresh fork=neutral."""
    from thinqee.scaffold import scaffold_persona

    monkeypatch.delenv("THINQEE_FACES", raising=False)
    monkeypatch.chdir(tmp_path)  # keep any repo-root ./faces.json out of the resolution
    assert load_faces(kb_path=ROOT / "examples/qee").meta.character == "qee"      # Qee stays Qee
    assert load_faces(kb_path=ROOT / "examples/anna").meta.character == "neutral"  # Anna isn't Qee

    fork = tmp_path / "fork"
    scaffold_persona(fork, persona_name="Bruno")
    # The scaffold puts faces.json at the workspace ROOT (sibling of knowledge/), so resolution must
    # find it via kb_path.parent — NOT via a ./faces.json cwd fallback. chdir somewhere else to prove
    # the fork face resolves regardless of the process's working directory.
    monkeypatch.chdir(tmp_path)
    assert load_faces(kb_path=fork / "knowledge").meta.character == "neutral"


def test_scaffold_ships_neutral_face_and_playground(tmp_path) -> None:
    from thinqee.scaffold import scaffold_persona

    scaffold_persona(tmp_path, persona_name="Bruno")
    faces_json, playground = tmp_path / "faces.json", tmp_path / "qee-playground.html"
    designer = tmp_path / "qee-face-designer.js"
    assert faces_json.is_file() and playground.is_file() and designer.is_file()
    assert json.loads(faces_json.read_text())["meta"]["character"] == "neutral"
    assert "#e8873c" not in faces_json.read_text()  # Qee's signature orange never in the scaffold
    # Q5: the slim playground consumes the ONE shared designer module (no inline slider/faceSVG logic)
    assert 'src="./qee-face-designer.js"' in playground.read_text()
    assert "QeeFaceDesigner" in designer.read_text()


def test_app_serves_baked_face_with_etag() -> None:
    from fastapi.testclient import TestClient

    from thinqee.api.app import create_app
    from thinqee.kb.loader import load_kb

    kb = load_kb("examples/qee", persona_name="qee")
    app = create_app(kb=kb, ask_fn=lambda q, mode="qa", page=None: {
        "answer": "x", "verdict": "answer", "sources": [], "template_refs": [],
        "lane": None, "language": "en"})
    client = TestClient(app)
    # ADR-022: no demo page on `/` — the custom element ships in the served bundle itself.
    w = client.get("/widget.js")
    assert 'customElements.define("qee-terminal"' in w.text
    assert 'class="qee"' in w.text and w.headers.get("etag")
    assert client.get("/widget.js", headers={"if-none-match": w.headers["etag"]}).status_code == 304
    fav = client.get("/favicon.svg")
    assert fav.status_code == 200 and fav.headers["content-type"].startswith("image/svg")


def _client_of(workspace: Path, monkeypatch):
    from fastapi.testclient import TestClient

    from thinqee.api.app import create_app

    monkeypatch.setenv("THINQEE_KB_PATH", str(workspace / "knowledge"))
    monkeypatch.setenv("THINQEE_DATA_DIR", str(workspace / "data"))
    return TestClient(create_app(ask_fn=lambda *a, **k: None))


@pytest.fixture
def workspace(tmp_path) -> Path:
    """A persona somewhere else than in the folder the server is started in."""
    shutil.copytree(ROOT / "examples/qee", tmp_path / "knowledge")
    face = neutral_faces()
    face["tokens"]["accent"] = "#123456"
    (tmp_path / "faces.json").write_text(json.dumps(face), encoding="utf-8")
    return tmp_path


def test_the_server_wears_the_face_of_its_persona(workspace, monkeypatch) -> None:
    client = _client_of(workspace, monkeypatch)
    for path in ("/widget.js", "/favicon.svg", "/studio", "/faces.json"):
        assert "#123456" in client.get(path).text, path


def test_a_broken_face_costs_the_widget_and_says_why(workspace, monkeypatch, caplog) -> None:
    (workspace / "faces.json").write_text('{"meta": {', encoding="utf-8")
    client = _client_of(workspace, monkeypatch)
    assert client.get("/healthz").status_code == 200
    assert client.get("/widget.js").status_code == 404
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name == "thinqee")
    assert str(workspace / "faces.json") in logged and "/widget.js" in logged


def test_corner_chat_is_tried_in_the_studio_not_on_a_mock_page() -> None:
    """Q12: the standalone /demo page is gone — a whole public route whose only job was to be a mock
    site. The studio's preview stage already embeds <qee-chat> on "/" against the REAL endpoints, so
    that is where you try it. What must survive is the mechanism: /site-chips.json still serves the
    curated per-page chips and the announce flag that make the launcher wave."""
    from fastapi.testclient import TestClient

    from thinqee.api.app import create_app
    from thinqee.kb.loader import load_kb

    kb = load_kb("examples/qee", persona_name="qee")
    app = create_app(kb=kb, ask_fn=lambda q, mode="qa", page=None: {
        "answer": "x", "verdict": "answer", "sources": [], "template_refs": [],
        "lane": None, "language": "en"})
    client = TestClient(app)
    assert client.get("/demo").status_code == 404

    sc = client.get("/site-chips.json")
    assert sc.status_code == 200 and sc.headers["content-type"].startswith("application/json")
    entry = sc.json()["/"]  # the page the studio stage previews the corner chat on
    assert entry["announce"] is True and 1 <= len(entry["chips"]) <= 3

    studio = client.get("/studio").text
    assert "qee-chat" in studio and 'a.page = "/"' in studio  # the stage embeds it on that same page


def test_studio_route_serves_both_skins_and_assets() -> None:
    """Q5: /studio serves the owner studio (both skins + a real version), plus the assets it loads
    (/faces.json, /qee-face-designer.js). Offline the same page is served by `thinqee face preview`."""
    from fastapi.testclient import TestClient

    from thinqee.api.app import create_app
    from thinqee.kb.loader import load_kb

    kb = load_kb("examples/qee", persona_name="qee")
    app = create_app(kb=kb, ask_fn=lambda q, mode="qa", page=None: {
        "answer": "x", "verdict": "answer", "sources": [], "template_refs": [],
        "lane": None, "language": "en"})
    client = TestClient(app)
    studio = client.get("/studio")
    assert studio.status_code == 200
    assert "qee-terminal" in studio.text and "qee-chat" in studio.text
    assert "v0." in studio.text and "v0.0" not in studio.text  # version marker resolved, placeholder gone
    fj = client.get("/faces.json")
    assert fj.status_code == 200 and fj.headers["content-type"].startswith("application/json")
    dj = client.get("/qee-face-designer.js")
    assert dj.status_code == 200 and "QeeFaceDesigner" in dj.text


def test_readme_asset_is_the_generated_idle_face() -> None:
    """The committed README asset must equal the generator's flattened idle SVG (no drift)."""
    f = load_faces()
    flat = render_svg(f, "idle")
    for var, val in (("--qee-accent", f.tokens.accent), ("--qee-pupil", f.tokens.pupil),
                     ("--qee-bg", f.tokens.bg)):
        flat = flat.replace(f"var({var},{val})", val)
    committed = (ROOT / "assets" / "qee-idle.svg").read_text(encoding="utf-8").strip()
    assert committed == flat.strip(), "assets/qee-idle.svg is stale — regenerate it"


def test_no_persona_names_in_q3_files() -> None:
    forbidden = [re.compile(rf"\b{n}\b", re.IGNORECASE) for n in ("maik", "anna")]
    for rel in ("BRAND.md", "assets/qee-idle.svg",
                "src/thinqee/face/terminal.py", "src/thinqee/face/neutral.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for pat in forbidden:
            assert not pat.search(text), f"{rel}: {pat.pattern}"
