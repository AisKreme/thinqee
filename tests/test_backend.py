"""Backend factory tests — provider-open resolution, no network (ADR-003)."""

from __future__ import annotations

import pytest

from thinqee.backend import build_model
from thinqee.config import ConfigError, get_settings

_KEYS = ["MISTRAL_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CO_API_KEY", "AI_API_KEY"]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in _KEYS + ["AI_MODEL", "AI_BASE_URL", "AI_MODEL_JUDGE", "AI_MODEL_FAST",
                      "AI_MODEL_INTERVIEWER", "AI_MODEL_LIBRARIAN", "AI_MODEL_DIGEST"]:
        monkeypatch.delenv(k, raising=False)


def test_default_is_mistral(monkeypatch) -> None:
    monkeypatch.setenv("MISTRAL_API_KEY", "dummy")
    model = build_model(get_settings())
    assert model.__class__.__name__ == "MistralModel"


def test_default_model_is_medium(monkeypatch) -> None:
    # The hosted default rose to medium (ADR-016); small stays only for local Option A.
    assert get_settings().model == "mistral:mistral-medium-latest"


# --- Q13.1: per-role model overrides as derived Settings copies (ADR-016) ----------------------

def test_settings_reads_judge_and_fast_model(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL_JUDGE", "mistral:mistral-large-latest")
    monkeypatch.setenv("AI_MODEL_FAST", "mistral:mistral-small-latest")
    s = get_settings()
    assert s.judge_model == "mistral:mistral-large-latest"
    assert s.fast_model == "mistral:mistral-small-latest"


def test_for_judge_is_identity_when_unset() -> None:
    s = get_settings()
    assert s.judge_model is None
    assert s.for_judge() is s  # identity → caller can skip a second build_model


def test_for_fast_is_identity_when_unset() -> None:
    s = get_settings()
    assert s.for_fast() is s


def test_for_judge_replaces_only_the_model(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-medium-latest")
    monkeypatch.setenv("AI_MODEL_JUDGE", "mistral:mistral-large-latest")
    s = get_settings()
    j = s.for_judge()
    assert j is not s
    assert j.model == "mistral:mistral-large-latest"
    # Everything else is carried over verbatim (shares base_url/api_key by design).
    assert (j.persona_name, j.kb_path, j.base_url, j.api_key, j.prompt_version) == (
        s.persona_name, s.kb_path, s.base_url, s.api_key, s.prompt_version)


def test_remaining_roles_follow_the_same_pattern(monkeypatch) -> None:
    """Q26 completes ADR-016: interviewer / librarian / digest — identity when unset, one swapped
    model (shared base_url/api_key) when set."""
    s = get_settings()
    assert s.for_interviewer() is s and s.for_librarian() is s and s.for_digest() is s
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-medium-latest")
    monkeypatch.setenv("AI_MODEL_INTERVIEWER", "mistral:mistral-large-latest")
    monkeypatch.setenv("AI_MODEL_LIBRARIAN", "openai:gpt-4o")
    monkeypatch.setenv("AI_MODEL_DIGEST", "mistral:mistral-small-latest")
    s = get_settings()
    assert s.for_interviewer().model == "mistral:mistral-large-latest"
    assert s.for_librarian().model == "openai:gpt-4o"
    assert s.for_digest().model == "mistral:mistral-small-latest"
    for derived in (s.for_interviewer(), s.for_librarian(), s.for_digest()):
        assert derived is not s
        assert (derived.base_url, derived.api_key) == (s.base_url, s.api_key)


def test_role_models_reports_effective_slugs_only(monkeypatch) -> None:
    """`role_models()` feeds the console's read-only card: every role's effective slug, an unset role
    showing the default — and never a key or URL in any value."""
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-medium-latest")
    monkeypatch.setenv("AI_MODEL_DIGEST", "mistral:mistral-small-latest")
    monkeypatch.setenv("AI_API_KEY", "sk-super-secret")
    m = get_settings().role_models()
    assert m["default"] == "mistral:mistral-medium-latest"
    assert m["digest"] == "mistral:mistral-small-latest"
    assert m["judge"] == m["default"] and m["interviewer"] == m["default"]   # unset → default
    assert set(m) == {"default", "fast", "judge", "interviewer", "librarian", "digest"}
    assert all("sk-super-secret" not in v for v in m.values())


def test_for_fast_replaces_only_the_model(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-medium-latest")
    monkeypatch.setenv("AI_MODEL_FAST", "mistral:mistral-small-latest")
    s = get_settings()
    f = s.for_fast()
    assert f is not s and f.model == "mistral:mistral-small-latest"
    assert f.persona_name == s.persona_name and f.base_url == s.base_url


def test_overrides_never_touch_the_cache_model_id(monkeypatch) -> None:
    # The answer cache keys off the MAIN settings' model_id; overrides must never invalidate it.
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-medium-latest")
    monkeypatch.setenv("AI_MODEL_JUDGE", "mistral:mistral-large-latest")
    monkeypatch.setenv("AI_MODEL_FAST", "mistral:mistral-small-latest")
    s = get_settings()
    assert s.model_id == "mistral:mistral-medium-latest"  # unchanged by the overrides being set


def test_hosted_provider_switch_openai(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL", "openai:gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    model = build_model(get_settings())
    assert "OpenAI" in model.__class__.__name__


def test_single_ai_api_key_stands_in_for_provider(monkeypatch) -> None:
    # No MISTRAL_API_KEY — only the generic AI_API_KEY — must still work.
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-small-latest")
    monkeypatch.setenv("AI_API_KEY", "generic-key")
    model = build_model(get_settings())
    assert model.__class__.__name__ == "MistralModel"


def test_building_a_model_never_exports_the_key(monkeypatch) -> None:
    """The key goes to the provider object, not into the environment: every child process would
    inherit an exported copy, and it used to leak from one test into the next."""
    import os

    monkeypatch.setenv("AI_MODEL", "mistral:mistral-small-latest")
    monkeypatch.setenv("AI_API_KEY", "generic-key")
    before = dict(os.environ)
    build_model(get_settings())
    assert dict(os.environ) == before


def test_a_provider_specific_key_still_wins(monkeypatch) -> None:
    """Someone who sets both keeps the more specific one, as before."""
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-small-latest")
    monkeypatch.setenv("AI_API_KEY", "generic-key")
    monkeypatch.setenv("MISTRAL_API_KEY", "specific-key")
    model = build_model(get_settings())
    assert _key_of(model) == "specific-key"


def _key_of(model) -> str:
    """The credential the client will really send — asked of the client, not of our own code."""
    return model.client.sdk_configuration.security.api_key


def test_custom_endpoint_needs_no_key(monkeypatch) -> None:
    monkeypatch.setenv("AI_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("AI_MODEL", "mistral-small")
    model = build_model(get_settings())
    assert model.__class__.__name__ == "OpenAIChatModel"


def test_hosted_without_key_fails_clearly(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-small-latest")
    with pytest.raises(ConfigError, match="AI_API_KEY"):
        build_model(get_settings())


def test_missing_provider_package_gives_install_hint(monkeypatch) -> None:
    # cohere's package isn't installed in the test env → actionable ConfigError.
    monkeypatch.setenv("AI_MODEL", "cohere:command-r")
    monkeypatch.setenv("CO_API_KEY", "dummy")
    with pytest.raises(ConfigError, match="pydantic-ai-slim"):
        build_model(get_settings())


def test_model_id_composition(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL", "mistral:mistral-small-latest")
    assert get_settings().model_id == "mistral:mistral-small-latest"


def test_model_id_custom_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("AI_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("AI_MODEL", "mistral-small")
    assert get_settings().model_id == "custom:http://localhost:11434/v1:mistral-small"
