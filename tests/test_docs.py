"""What somebody reads who has never spoken to the maintainer: the published guides, and the files
`thinqee init` puts into their workspace."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from thinqee.scaffold import scaffold_persona

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ("README.md", "EMBEDDING.md", "BRAND.md", "SECURITY.md", "native-clients.md", "docs/deploy.md",
          "docs/collaboration.md", "docs/privacy-annex.md", ".env.example", "docker-compose.yml", "Dockerfile",
          "Caddyfile")
# Numbers and names from planning notes that are not in this repository.
UNPUBLISHED = re.compile(r"\bADR-\d+|\badr/\d+|\bQD?\d+(?:\.\d+)?\b|\b[Aa]xiom \d|\bSlice \w|masterplan"
                         r"|architecture\.md")
OWN_FILE = re.compile(r"https://github\.com/AisKreme/thinqee/(?:blob|tree)/main/([\w./-]*[\w/])")


@pytest.fixture
def texts(tmp_path) -> dict[str, str]:
    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in GUIDES}
    for file in tmp_path.rglob("*"):
        if file.is_file() and file.name != "faces.json":  # drawing commands such as "Q70 104" are no numbers
            texts[f"init: {file.relative_to(tmp_path)}"] = file.read_text(encoding="utf-8")
    return texts


def test_no_guide_refers_to_something_unpublished(texts) -> None:
    found = [f"{name}: {m.group()}" for name, text in texts.items() for m in UNPUBLISHED.finditer(text)]
    assert found == []


def test_every_link_to_a_file_of_the_engine_leads_there(texts) -> None:
    """The README is the project page on PyPI too, and a new workspace has no `docs/` folder. A path is
    a dead end in both."""
    links = re.findall(r"\]\(([^)\s]+)\)", texts["README.md"])
    assert [link for link in links if not link.startswith(("https://", "#"))] == []
    for name, text in texts.items():
        assert [p for p in OWN_FILE.findall(text) if not (ROOT / p).exists()] == [], name
        if name.startswith("init: "):
            assert re.findall(r"(?<!main/)\bdocs/[\w-]+\.md|(?<!main/)\b(?:EMBEDDING|BRAND)\.md", text) == [], name
