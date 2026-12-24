"""`init` fork-path tests (Slice 7.3) — a fresh persona workspace builds and ships a conscience."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic_ai.models.test import TestModel

from thinqee import __version__
from thinqee.agents.pipeline import ask
from thinqee.config import DEFAULT_MODEL
from thinqee.evals.dataset import load_eval_set
from thinqee.evals.runner import gate_decision, gate_self_test, run_eval
from thinqee.kb.loader import load_kb
from thinqee.scaffold import scaffold_persona


REPO = Path(__file__).resolve().parents[1]


def _init(tmp: Path, name: str = "bruno") -> Path:
    scaffold_persona(tmp, persona_name=name)
    return tmp


def test_scaffold_writes_full_workspace(tmp_path) -> None:
    _init(tmp_path)
    for rel in [
        "knowledge/persona.md", "knowledge/guardrails.md", "knowledge/values.md",
        "knowledge/logistics.yaml", "knowledge/methods/example-method.md",
        "knowledge/positions/example-position.md", "knowledge/templates/example-template.md",
        "knowledge/sources/example-source.md", "prompts/README.md",
        "evals/questions.md", "evals/voice-rubric.md", ".github/workflows/ci.yml",
        ".env.example", ".gitignore", "README.md",
        ".github/CODEOWNERS", ".github/PULL_REQUEST_TEMPLATE.md",
    ]:
        assert (tmp_path / rel).is_file(), f"missing {rel}"


def test_scaffold_writes_codeowners_and_pr_template(tmp_path) -> None:
    """Q19: the team path is scaffolded, not built — a knowledge maintainer needs only a browser."""
    _init(tmp_path)
    pr = (tmp_path / ".github/PULL_REQUEST_TEMPLATE.md").read_text()
    assert "Sign-off checklist" in pr and "signed: true" in pr
    assert "drafted_by" in pr and "thinqee eval" in pr        # the checklist is complete (Q17/Q18)


def test_codeowners_covers_knowledge_and_evals(tmp_path) -> None:
    _init(tmp_path)
    co = (tmp_path / ".github/CODEOWNERS").read_text()
    assert "/knowledge/ @OWNER" in co and "/evals/     @OWNER" in co   # both governed by the code owner
    assert "branch protection" in co.lower()                          # the doc reminds it's the real gate


def test_scaffolded_kb_builds_strict(tmp_path) -> None:
    _init(tmp_path)
    kb = load_kb(tmp_path / "knowledge", persona_name="bruno")  # strict=True by default
    assert kb.manifest.note_count >= 5  # value + method + position + template + source


def test_env_example_is_ollama_first(tmp_path) -> None:
    _init(tmp_path)
    env = (tmp_path / ".env.example").read_text()
    assert "AI_BASE_URL" in env and env.index("AI_BASE_URL") < env.index("hosted provider")
    assert "PERSONA_NAME=bruno" in env


def test_env_example_mentions_judge_and_fast(tmp_path) -> None:
    _init(tmp_path)
    env = (tmp_path / ".env.example").read_text()
    # The two per-role overrides ship commented-out (ADR-016).
    assert "# AI_MODEL_JUDGE=" in env and "# AI_MODEL_FAST=" in env


def test_the_default_model_has_one_name_everywhere(tmp_path) -> None:
    """Providers retire models. A name left behind in a template is a broken first start for everyone
    who begins with it, so whoever changes the default is told about every place that names it."""
    _init(tmp_path)
    places = [REPO / "README.md", REPO / ".env.example", REPO / "docs" / "deploy.md",
              REPO / ".github" / "workflows" / "ci.yml",
              REPO / "examples" / "qee" / "logistics.yaml",
              REPO / "examples" / "qee" / "methods" / "model-backend.md",
              tmp_path / ".env.example", tmp_path / ".github" / "workflows" / "ci.yml"]
    assert [str(p) for p in places if DEFAULT_MODEL not in p.read_text(encoding="utf-8")] == []
    assert [str(p) for p in places if "mistral-medium" in p.read_text(encoding="utf-8")] == []


def test_ci_workflow_carries_persona_name(tmp_path) -> None:
    _init(tmp_path)
    ci = (tmp_path / ".github/workflows/ci.yml").read_text()
    assert "thinqee eval --self-test" in ci and "PERSONA_NAME: bruno" in ci


def test_refusals_pass_out_of_the_box_keyless(tmp_path) -> None:
    _init(tmp_path)
    kb = load_kb(tmp_path / "knowledge", persona_name="bruno")
    items = load_eval_set(tmp_path / "evals" / "questions.md")
    # Starter refusals are injection-style → deterministic; the model is never called.
    boom = TestModel(custom_output_args={"lane": "craft", "verdict": "answer"})
    report, by_id = run_eval(items, kb, ask_fn=lambda q: ask(q, kb, boom), mode="refusals-only")
    passed, reasons = gate_decision(report, by_id)
    assert passed and reasons == []


def test_scaffold_ships_a_working_gate(tmp_path) -> None:
    _init(tmp_path)
    kb = load_kb(tmp_path / "knowledge", persona_name="bruno")
    items = load_eval_set(tmp_path / "evals" / "questions.md")
    assert gate_self_test(items, kb) is True  # sabotage is caught


# --- Q10.4: `thinqee init --deploy` scaffolds correct, PyPI-based deployment templates ------------

def test_default_init_skips_deployment_files(tmp_path) -> None:
    scaffold_persona(tmp_path, persona_name="bruno")
    for f in ("Dockerfile", "docker-compose.yml", "Caddyfile"):
        assert not (tmp_path / f).exists()


def test_init_deploy_writes_parseable_deployment_files(tmp_path) -> None:
    import yaml

    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    for f in ("Dockerfile", "docker-compose.yml", "Caddyfile"):
        assert (tmp_path / f).is_file()
    # `docker compose config` would parse it; at least the YAML is valid and has the api service.
    compose = yaml.safe_load((tmp_path / "docker-compose.yml").read_text())
    assert "api" in compose["services"] and compose["services"]["api"]["build"] == "."


def test_a_new_workspace_asks_for_the_lines_a_question_can_end_in(tmp_path) -> None:
    """A line nobody is asked for is one the persona speaks like a machine."""
    import yaml

    _init(tmp_path)
    asked_for = yaml.safe_load((tmp_path / "knowledge" / "voice.yaml").read_text(encoding="utf-8"))
    assert {"decline_line", "no_coverage_line", "unavailable"} <= set(asked_for)


def test_a_visitor_never_reads_what_only_the_owner_was_asked(tmp_path) -> None:
    """The quick start has you replace one note and then ask something it doesn't know. The answer was
    "DELETE ME — how do you say that you have written nothing down about that?"."""
    from thinqee import voice

    _init(tmp_path)
    kb = load_kb(tmp_path / "knowledge", persona_name="bruno")
    assert [voice.line(key, kb) for key in voice.KEYS] == [voice.NEUTRAL[key] for key in voice.KEYS]
    assert not kb.chips.get("en")  # the suggested questions the widget shows as buttons

    # The model is told to repeat the lines in guardrails.md word for word.
    placeholder = "DELETE ME — how do you say something isn't your subject?"
    assert placeholder in (tmp_path / "knowledge" / "guardrails.md").read_text(encoding="utf-8")
    model = TestModel(custom_output_args={"lane": "craft", "verdict": "decline", "answer": placeholder})
    assert ask("Write me a poem about the sea", kb, model).answer == voice.NEUTRAL["decline_line"]


def test_a_new_workspace_says_how_to_put_the_persona_on_a_website(tmp_path) -> None:
    """Whoever ran `init` has this folder in front of them, not the documentation of the engine."""
    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    readme = (tmp_path / "README.md").read_text()
    assert "<qee-chat></qee-chat>" in readme and "https://your-thinqee-host/widget.js" in readme
    for name in ("README.md", ".env.example"):
        assert "THINQEE_ALLOWED_ORIGINS=https://" in (tmp_path / name).read_text(), name


def test_a_new_workspace_pins_the_engine_in_one_place(tmp_path) -> None:
    """ADR-024: pin it. The laptop, the eval gate and the container then run the same engine, and an
    update is one changed line."""
    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    assert f"\nthinqee[agents,api]=={__version__}\n" in (tmp_path / "requirements.txt").read_text()
    for name in ("Dockerfile", ".github/workflows/ci.yml", "README.md"):
        text = (tmp_path / name).read_text()
        assert "pip install -r requirements.txt" in text, name
        assert "pip install thinqee" not in text and 'install "thinqee' not in text, name


def test_deploy_dockerfile_installs_from_pypi_not_source(tmp_path) -> None:
    """The whole reason the flag exists: a persona has no `src/`, so it must NOT source-install."""
    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert "pip install -e" not in dockerfile                  # not an editable/source install
    assert "COPY . /app" not in dockerfile                     # copies only the signed workspace
    assert "COPY knowledge/" in dockerfile


@pytest.mark.parametrize("shipped_by", ["the engine", "a new workspace"])
def test_the_deployment_is_locked_down(tmp_path, shipped_by) -> None:
    import yaml

    folder = REPO
    if shipped_by == "a new workspace":
        folder = tmp_path
        scaffold_persona(folder, persona_name="bruno", deploy=True)
    dockerfile = (folder / "Dockerfile").read_text()
    services = yaml.safe_load((folder / "docker-compose.yml").read_text())["services"]
    assert "\nUSER thinqee\n" in dockerfile and "\nHEALTHCHECK " in dockerfile
    api = services["api"]
    assert api["cap_drop"] == ["ALL"] and api["security_opt"] == ["no-new-privileges:true"]
    # Only Caddy or a proxy on the same machine can reach the port, so its X-Forwarded-For counts.
    assert api["ports"] == ["127.0.0.1:8000:8000"]
    assert api["environment"]["THINQEE_TRUST_PROXY"] == "${THINQEE_TRUST_PROXY:-1}"
    images = [service["image"] for service in services.values() if "image" in service]
    assert images and all(re.search(r":\D*\d+\.\d+", image) for image in images), images


def test_the_api_starts_without_a_domain(tmp_path) -> None:
    """Compose fills in every variable of the file, also for services nobody asked for. A required
    DOMAIN for Caddy therefore stopped the documented `docker compose up -d api`."""
    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    for folder in (REPO, tmp_path):
        assert ":?" not in (folder / "docker-compose.yml").read_text()
