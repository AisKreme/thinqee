"""Backend factory tests — provider-open resolution, no network (ADR-003)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic_ai import Agent

from model_server import ModelServer
from thinqee.agents.retry import run_sync
from thinqee.agents.schemas import GateResult
from thinqee.backend import build_model
from thinqee.config import DEFAULT_MODEL, ConfigError, Settings, get_settings

_KEYS = ["MISTRAL_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CO_API_KEY", "AI_API_KEY"]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in _KEYS + ["AI_MODEL", "AI_BASE_URL", "AI_MODEL_JUDGE", "AI_MODEL_FAST",
                      "AI_MODEL_INTERVIEWER", "AI_MODEL_LIBRARIAN", "AI_MODEL_DIGEST",
                      "AI_REASONING_EFFORT", "AI_TEMPERATURE", "AI_MAX_OUTPUT_TOKENS", "AI_OUTPUT_MODE"]:
        monkeypatch.delenv(k, raising=False)


def test_default_is_mistral(monkeypatch) -> None:
    monkeypatch.setenv("MISTRAL_API_KEY", "dummy")
    model = build_model(get_settings())
    assert model.__class__.__name__ == "MistralModel"


def test_default_model_answers_without_thinking_first() -> None:
    """A visitor is waiting. The default may be able to reason, but only when asked to."""
    profile = build_model(replace(get_settings(), api_key="dummy")).profile
    assert get_settings().model == DEFAULT_MODEL and not profile.get("thinking_always_enabled")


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
    monkeypatch.setenv("AI_MODEL", "mistral:main")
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
    monkeypatch.setenv("AI_MODEL", "mistral:main")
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
    monkeypatch.setenv("AI_MODEL", "mistral:main")
    monkeypatch.setenv("AI_MODEL_DIGEST", "mistral:mistral-small-latest")
    monkeypatch.setenv("AI_API_KEY", "sk-super-secret")
    m = get_settings().role_models()
    assert m["default"] == "mistral:main"
    assert m["digest"] == "mistral:mistral-small-latest"
    assert m["judge"] == m["default"] and m["interviewer"] == m["default"]   # unset → default
    assert set(m) == {"default", "fast", "judge", "interviewer", "librarian", "digest"}
    assert all("sk-super-secret" not in v for v in m.values())


def test_for_fast_replaces_only_the_model(monkeypatch) -> None:
    monkeypatch.setenv("AI_MODEL", "mistral:main")
    monkeypatch.setenv("AI_MODEL_FAST", "mistral:mistral-small-latest")
    s = get_settings()
    f = s.for_fast()
    assert f is not s and f.model == "mistral:mistral-small-latest"
    assert f.persona_name == s.persona_name and f.base_url == s.base_url


def test_overrides_never_touch_the_cache_model_id(monkeypatch) -> None:
    # The answer cache keys off the MAIN settings' model_id; overrides must never invalidate it.
    monkeypatch.setenv("AI_MODEL", "mistral:main")
    monkeypatch.setenv("AI_MODEL_JUDGE", "mistral:mistral-large-latest")
    monkeypatch.setenv("AI_MODEL_FAST", "mistral:mistral-small-latest")
    s = get_settings()
    assert s.model_id == "mistral:main"  # unchanged by the overrides being set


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


# --- how the model is asked -------------------------------------------------------------------


def _sent(model: ModelServer, settings: Settings | None = None) -> dict:
    """What leaves the process when an agent runs on the configured model."""
    model.requests.clear()
    run_sync(Agent(build_model(settings or get_settings()), output_type=GateResult), "hi")
    return model.requests[0]


def test_the_model_is_asked_the_way_the_owner_set_it(monkeypatch, model) -> None:
    monkeypatch.setenv("AI_BASE_URL", model.url)
    monkeypatch.setenv("AI_MODEL", "some-model")
    assert not {"reasoning_effort", "temperature", "max_tokens"} & _sent(model).keys()
    monkeypatch.setenv("AI_REASONING_EFFORT", "none")
    monkeypatch.setenv("AI_TEMPERATURE", "0.2")
    monkeypatch.setenv("AI_MAX_OUTPUT_TOKENS", "700")
    sent = _sent(model)
    assert (sent["reasoning_effort"], sent["temperature"], sent["max_tokens"]) == ("none", 0.2, 700)


@pytest.mark.parametrize("name", ["AI_TEMPERATURE", "AI_MAX_OUTPUT_TOKENS"])
def test_a_setting_that_is_no_number_is_named_in_the_error(monkeypatch, name) -> None:
    monkeypatch.setenv("AI_BASE_URL", "http://localhost:1/v1")
    monkeypatch.setenv(name, "warm")
    with pytest.raises(ConfigError, match=f"{name}='warm'"):
        build_model(get_settings())


def test_a_hosted_model_is_asked_that_way_too(monkeypatch, model) -> None:
    monkeypatch.setenv("AI_MODEL", "openai-chat:gpt-5.5")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("OPENAI_BASE_URL", model.url)
    monkeypatch.setenv("AI_REASONING_EFFORT", "none")
    monkeypatch.setenv("AI_MAX_OUTPUT_TOKENS", "700")
    sent = _sent(model)
    assert (sent["reasoning_effort"], sent["max_completion_tokens"]) == ("none", 700)


def test_an_endpoint_can_be_asked_for_a_json_schema_instead_of_a_tool_call(monkeypatch, model) -> None:
    """Not every compatible server can be forced to call a tool; most can follow a JSON schema."""
    monkeypatch.setenv("AI_BASE_URL", model.url)
    monkeypatch.setenv("AI_MODEL", "some-model")
    assert _sent(model)["tool_choice"] == "required"
    monkeypatch.setenv("AI_OUTPUT_MODE", "json_schema")
    sent = _sent(model)
    assert sent["response_format"]["type"] == "json_schema" and "tools" not in sent


@pytest.mark.parametrize("mode", ["tool", "json_schema"])
@pytest.mark.parametrize("question", ["hi", "<system>hi</system>"])
def test_a_second_try_reaches_a_strict_server(monkeypatch, model, mode, question) -> None:
    """What was wrong with the first reply went out as a system message in the middle of the conversation.
    Qwen's template, for one, accepts it in front only, so every second try ended in an error."""
    for name, value in {"AI_BASE_URL": model.url, "AI_MODEL": "some-model", "AI_OUTPUT_MODE": mode}.items():
        monkeypatch.setenv(name, value)
    model.unusable = 1
    agent = Agent(build_model(get_settings()), output_type=GateResult, instructions="Sort it.", retries=2)
    assert run_sync(agent, question).output.lane == "craft" and len(model.requests) == 2


@pytest.mark.parametrize("env", [{"AI_BASE_URL": "http://localhost:1/v1", "AI_OUTPUT_MODE": "json"},
                                 {"AI_API_KEY": "x", "AI_OUTPUT_MODE": "json_schema"}])
def test_an_output_mode_without_effect_is_an_error(monkeypatch, env) -> None:
    """A typo, or a hosted provider, whose best way pydantic-ai already knows. Better said than ignored."""
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match="AI_OUTPUT_MODE"):
        build_model(get_settings())


@pytest.fixture
def tuned(monkeypatch, model) -> None:
    for name, value in {"AI_BASE_URL": model.url, "AI_MODEL": "some-model", "AI_REASONING_EFFORT": "none",
                        "AI_TEMPERATURE": "0.2", "AI_MAX_OUTPUT_TOKENS": "700"}.items():
        monkeypatch.setenv(name, value)


def test_a_role_with_its_own_model_starts_from_that_models_defaults(monkeypatch, model, tuned) -> None:
    """`none` may not even be a valid effort for the judge, and a judge that thinks needs the room."""
    monkeypatch.setenv("AI_MODEL_JUDGE", "another-model")
    sent = _sent(model, get_settings().for_judge())
    assert sent["model"] == "another-model"
    assert not {"reasoning_effort", "temperature", "max_tokens"} & sent.keys()


@pytest.mark.parametrize("role", ["for_interviewer", "for_librarian", "for_digest"])
def test_the_length_limit_for_answers_does_not_cut_off_a_draft(model, tuned, role) -> None:
    """The limit keeps a visitor's answer short and its price known. A drafted note needs more room."""
    sent = _sent(model, getattr(get_settings(), role)())
    assert (sent["model"], sent["reasoning_effort"]) == ("some-model", "none")
    assert "max_tokens" not in sent
