"""`init` fork-path tests (Slice 7.3) — a fresh persona workspace builds and ships a conscience."""

from __future__ import annotations

from pathlib import Path

from pydantic_ai.models.test import TestModel

from thinqee.agents.pipeline import ask
from thinqee.config import DEFAULT_MODEL
from thinqee.evals.dataset import load_eval_set
from thinqee.evals.runner import gate_decision, gate_self_test, run_eval
from thinqee.kb.loader import load_kb
from thinqee.scaffold import scaffold_persona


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
    repo = Path(__file__).resolve().parents[1]
    places = [repo / "README.md", repo / ".env.example", repo / "docs" / "deploy.md",
              repo / ".github" / "workflows" / "ci.yml",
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


def test_deploy_dockerfile_installs_from_pypi_not_source(tmp_path) -> None:
    """The whole reason the flag exists: a persona has no `src/`, so it must NOT source-install."""
    scaffold_persona(tmp_path, persona_name="bruno", deploy=True)
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert 'pip install "thinqee[api,agents]"' in dockerfile   # from PyPI
    assert "pip install -e" not in dockerfile                  # not an editable/source install
    assert "COPY . /app" not in dockerfile                     # copies only the signed workspace
    assert "COPY knowledge/" in dockerfile
