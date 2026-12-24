"""What somebody reads who has never spoken to the maintainer: the published guides, and the files
`thinqee init` puts into their workspace."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from thinqee.scaffold import scaffold_persona

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ("README.md", "EMBEDDING.md", "BRAND.md", "SECURITY.md", "native-clients.md", "docs/deploy.md",
          "docs/configuration.md", "docs/collaboration.md", "docs/privacy-annex.md", ".env.example",
          "docker-compose.yml", "Dockerfile", "Caddyfile")
# Numbers and names from planning notes that are not in this repository.
UNPUBLISHED = re.compile(r"\bADR-\d+|\badr/\d+|\bQD?\d+(?:\.\d+)?\b|\b[Aa]xiom \d|\bSlice \w|masterplan"
                         r"|architecture\.md")
SETTING = re.compile(r"\b(?:(?:THINQEE|AI|SMTP|OTEL|PHOENIX)_[A-Z_]*[A-Z]|PERSONA_NAME|PROMPT_VERSION)\b")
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


def test_every_setting_is_explained() -> None:
    """Nobody finds a variable that only the code knows, and one that does nothing costs an evening."""
    code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.py"))
    rows = [line for line in (ROOT / "docs/configuration.md").read_text(encoding="utf-8").splitlines()
            if line.startswith("| `")]
    explained = {name for row in rows for name in SETTING.findall(row.split(" | ")[0])}
    chips = {"THINQEE_CHIPS_EN", "THINQEE_CHIPS_DE"}  # one per language, put together in the code
    assert chips <= explained and 'f"THINQEE_CHIPS_{' in code
    assert explained - chips == set(SETTING.findall(code)) - {"SMTP_SSL"}  # that one is a class of smtplib


def test_the_annex_promises_what_the_server_does() -> None:
    """Whoever copies it into a privacy policy is bound by its numbers."""
    import inspect

    from thinqee.api.cache import Cache
    from thinqee.cli.main import serve

    annex = (ROOT / "docs/privacy-annex.md").read_text(encoding="utf-8")
    unresolved, resolved = (inspect.signature(serve).parameters[name].default.default
                            for name in ("unresolved_days", "resolved_days"))
    kept = inspect.signature(Cache).parameters["ttl_days"].default
    for text in (f"{unresolved} days", f"{resolved} days", f"{kept} days",
                 f"{unresolved} Tage", f"{resolved} Tage", f"{kept} Tage"):
        assert text in annex, text
