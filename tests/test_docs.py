"""What somebody reads who has never spoken to the maintainer: the published guides, and the files
`thinqee init` puts into their workspace."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from thinqee.scaffold import scaffold_persona

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ("README.md", "EMBEDDING.md", "BRAND.md", "SECURITY.md", "CONTRIBUTING.md", "native-clients.md",
          "post-v1.md", "docs/deploy.md", "docs/configuration.md", "docs/collaboration.md", "docs/privacy-annex.md",
          ".env.example", "docker-compose.yml", "Dockerfile", "Caddyfile",
          ".github/PULL_REQUEST_TEMPLATE.md", ".github/ISSUE_TEMPLATE/bug.md",
          ".github/ISSUE_TEMPLATE/question-or-idea.md")
# Numbers and names from planning notes that are not in this repository.
UNPUBLISHED = re.compile(r"\bADR-\d+|\badr/\d+|\bQD?\d+(?:\.\d+)?\b|\b[Aa]xiom \d|\bSlice \w|masterplan"
                         r"|architecture\.md")
SETTING = re.compile(r"\b(?:(?:THINQEE|AI|SMTP|OTEL|PHOENIX)_[A-Z_]*[A-Z]|PERSONA_NAME|PROMPT_VERSION)\b")
OWN_FILE = re.compile(r"https://(?:github\.com/AisKreme/thinqee/(?:blob|tree)|raw\.githubusercontent\.com/AisKreme/thinqee)"
                      r"/main/([\w./-]*[\w/])")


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


@pytest.mark.parametrize("guide", ["README.md", ".env.example", "src/thinqee/scaffold.py"])
def test_whoever_is_sent_to_ollama_hears_about_its_context_length(guide) -> None:
    """Its default is 4096 tokens on most machines, and the demo needs more than twice that."""
    text = (ROOT / guide).read_text(encoding="utf-8")
    assert "localhost:11434" in text and "OLLAMA_CONTEXT_LENGTH" in text


def test_every_setting_is_explained() -> None:
    """Nobody finds a variable that only the code knows, and one that does nothing costs an evening."""
    code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.py"))
    rows = [line for line in (ROOT / "docs/configuration.md").read_text(encoding="utf-8").splitlines()
            if line.startswith("| `")]
    explained = {name for row in rows for name in SETTING.findall(row.split(" | ")[0])}
    chips = {"THINQEE_CHIPS_EN", "THINQEE_CHIPS_DE"}  # one per language, put together in the code
    assert chips <= explained and 'f"THINQEE_CHIPS_{' in code
    assert explained - chips == set(SETTING.findall(code)) - {"SMTP_SSL"}  # that one is a class of smtplib


def test_every_word_of_the_widget_is_listed() -> None:
    from thinqee.voice import UI_KEYS, UI_STRINGS

    guide = (ROOT / "docs/configuration.md").read_text(encoding="utf-8")
    for key in UI_KEYS:
        assert f"| `{key}` | {UI_STRINGS['en'][key]} | {UI_STRINGS['de'][key]} |" in guide, key


def test_the_recipe_for_another_language_works(tmp_path) -> None:
    from thinqee import voice
    from thinqee.api.app import _chips, _languages
    from thinqee.kb.loader import load_kb

    guide = (ROOT / "docs/configuration.md").read_text(encoding="utf-8").split("## Another language")[1]
    files = dict(re.findall(r"```yaml\n# knowledge/([\w.]+)\n(.*?)```", guide, re.S))
    assert len(files) == 3
    for name, text in {"persona.md": "# P\n", "guardrails.md": "Stay on topic.\n", **files}.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    kb = load_kb(tmp_path, strict=False)

    assert "fr" in _languages(kb) and voice.detect_language(_chips(kb, "fr")[0], kb) == "fr"
    assert voice.line("no_coverage_line", kb, lang="fr") == "Ce n'est pas dans mes notes."
    assert voice.ui_strings(kb, "fr")["ph"] == "posez une question…"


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


def test_no_message_refers_to_something_unpublished() -> None:
    """The help and the messages of the command line are read by the same people as the guides."""
    import ast

    found = []
    for file in (ROOT / "src/thinqee").rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        docs = {id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
                and isinstance(node.body[0], ast.Expr)
                and not any("command" in ast.unparse(d) for d in getattr(node, "decorator_list", []))}
        found += [f"{file.name}:{node.lineno}: {m.group()}" for node in ast.walk(tree)
                  if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
                  for line in node.value.splitlines() if not line.lstrip().startswith(("//", "/*", "*", "<!--"))
                  for m in UNPUBLISHED.finditer(line)]
    assert found == []
