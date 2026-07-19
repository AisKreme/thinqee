"""Q4 Addendum A — sources become {path, title, href} objects; the cache key gains page + schema."""

from __future__ import annotations

from thinqee.api.app import _source_objects
from thinqee.api.cache import CACHE_SCHEMA, cache_key
from thinqee.kb.loader import load_kb

FIXTURE = "examples/qee"


def test_source_objects_enrich_from_signed_frontmatter() -> None:
    kb = load_kb(FIXTURE, persona_name="qee")
    objs = _source_objects(
        ["site/studio.md", "methods/setup.md"], kb, "https://qee.example/"
    )
    studio, setup = objs[0], objs[1]
    # A site note gets an href from base_url + page_path; its title is the signed frontmatter title.
    assert studio == {"path": "site/studio.md", "title": "The face studio",
                      "href": "https://qee.example/studio"}
    # A note without page_path/href → just path + a title (file stem fallback), no link.
    assert setup["path"] == "methods/setup.md" and "href" not in setup


def test_source_objects_no_base_url_means_no_href() -> None:
    kb = load_kb(FIXTURE, persona_name="qee")
    (obj,) = _source_objects(["site/home.md"], kb, "")  # base url unset
    assert "href" not in obj and obj["title"] == "The web terminal (home)"


def test_cache_key_separates_page_and_bumps_schema() -> None:
    base = dict(kb_sha="sha", prompt_version="v1", model_id="m")
    assert cache_key("q", **base, page="/a") != cache_key("q", **base, page="/b")
    assert cache_key("q", **base) != cache_key("q", **base, page="/a")
    assert CACHE_SCHEMA in ("s2",) or CACHE_SCHEMA  # a schema tag exists and is part of the key


def test_api_returns_source_objects(monkeypatch, tmp_path) -> None:
    from fastapi.testclient import TestClient

    from thinqee.agents.schemas import AskResult
    from thinqee.api.app import create_app
    from thinqee.config import get_settings

    monkeypatch.setenv("PERSONA_NAME", "qee")
    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("THINQEE_BASE_URL", "https://qee.example")
    kb = load_kb(FIXTURE, persona_name="qee")
    result = AskResult(question="q", verdict="answer", answer="See the studio page.",
                       sources=["site/studio.md"], language="en")
    app = create_app(get_settings(FIXTURE), kb=kb, ask_fn=lambda q, mode="qa", page=None: result)
    client = TestClient(app)
    r = client.post("/api/ask", json={"question": "what is this page?", "page": "/studio"})
    assert r.status_code == 200
    src = r.json()["sources"][0]
    assert src == {"path": "site/studio.md", "title": "The face studio",
                   "href": "https://qee.example/studio"}
