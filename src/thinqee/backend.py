# SPDX-License-Identifier: Apache-2.0
"""Model backend factory — provider-open, the one place that knows about model wiring.

Agents stay backend-agnostic (ADR-003): they receive a ``pydantic_ai.models.Model`` and never
branch on the provider. Two modes:

- **Hosted provider:** ``AI_MODEL=provider:model`` (e.g. ``mistral:mistral-small-latest``,
  ``openai:gpt-4o``, ``anthropic:claude-...``). pydantic-ai resolves the provider and reads its
  standard env key (or ``AI_API_KEY``); the provider's optional dependency must be installed.
- **Custom endpoint:** ``AI_BASE_URL`` set → an OpenAI-compatible client (Ollama, vLLM,
  LM Studio, OpenRouter, any gateway). ``AI_API_KEY`` optional (defaults to a dummy for
  keyless local servers).

Importing this module requires the ``[agents]`` extra (``pydantic-ai-slim``). The engine never
downloads or installs a model — it only constructs a client for a configured endpoint.
"""

from __future__ import annotations

import os
from typing import Any, cast

from pydantic_ai.models import Model, infer_model
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers import infer_provider_class
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings, merge_model_settings

from thinqee.config import PROVIDER_ENV, ConfigError, Settings, number


class _WithSettings(WrapperModel):
    """A hosted model that is asked the owner's way; ``infer_model`` takes a name and nothing else."""

    def __init__(self, wrapped: Model, settings: ModelSettings) -> None:
        super().__init__(wrapped)
        self._own = settings

    @property
    def settings(self) -> ModelSettings | None:
        return merge_model_settings(self.wrapped.settings, self._own)


def _model_settings(settings: Settings) -> ModelSettings:
    """What the owner set about how to ask the model; anything unset is left to the provider."""
    wanted = OpenAIChatModelSettings()
    if settings.temperature:
        wanted["temperature"] = number("AI_TEMPERATURE", settings.temperature, float)
    if settings.max_output_tokens:
        wanted["max_tokens"] = number("AI_MAX_OUTPUT_TOKENS", settings.max_output_tokens)
    if settings.reasoning_effort:
        effort = cast(Any, settings.reasoning_effort)
        if settings.is_custom_endpoint:
            # Sent as written: `thinking` below is dropped without a word for every model pydantic-ai
            # does not know, which behind a custom endpoint is most of them.
            wanted["openai_reasoning_effort"] = effort
        else:
            wanted["thinking"] = False if effort == "none" else effort
    return wanted


def build_model(settings: Settings) -> Model:
    """Return a configured pydantic-ai model for the resolved settings."""
    settings.require_backend_ready()
    model_settings = _model_settings(settings)
    if settings.output_mode not in (None, "tool", "json_schema"):
        raise ConfigError(f"AI_OUTPUT_MODE is either tool or json_schema, not {settings.output_mode!r}.")
    if settings.output_mode and not settings.is_custom_endpoint:
        raise ConfigError("AI_OUTPUT_MODE only goes with AI_BASE_URL: for a hosted provider the best "
                          "mode is known already.")

    if settings.is_custom_endpoint:
        base_url = settings.base_url.rstrip("/")  # type: ignore[union-attr]
        # `max_tokens` is the name every compatible server knows; only OpenAI itself renamed it. And strict
        # chat templates accept one system message, in front. Without the other two, every second try after
        # a reply that did not fit ends in an error there.
        profile = OpenAIModelProfile(openai_chat_supports_max_completion_tokens=False,
                                     supports_inline_system_prompts=False,
                                     openai_chat_supports_multiple_system_messages=False)
        if settings.output_mode == "json_schema":
            profile["default_structured_output_mode"] = "native"
            profile["supports_json_schema_output"] = True
        return OpenAIChatModel(
            settings.bare_model,
            # Many local servers ignore the key but the OpenAI client requires a non-empty one.
            provider=OpenAIProvider(base_url=base_url, api_key=settings.api_key or "no-key"),
            settings=model_settings,
            profile=profile,
        )

    # Hosted mode: let a single AI_API_KEY stand in for a known provider's standard var. The key goes
    # to the provider object, never into os.environ — every child process would inherit it there.
    prefix = settings.provider_prefix

    def provider(name: str) -> Any:
        provider_class: Any = infer_provider_class(name)  # each one takes its own arguments
        return provider_class(api_key=settings.api_key)

    stand_in = settings.api_key and prefix in PROVIDER_ENV and not os.environ.get(PROVIDER_ENV[prefix])
    try:
        model = infer_model(settings.model, provider) if stand_in else infer_model(settings.model)
    except ImportError as exc:
        # A provider whose optional dependency isn't installed.
        raise ConfigError(
            f"Model {settings.model!r} needs a provider package that isn't installed. "
            f"Install the matching extra, e.g. pip install 'pydantic-ai-slim[{prefix}]'. ({exc})"
        ) from exc
    except Exception as exc:  # pydantic-ai UserError etc. — surface as a clean config error.
        raise ConfigError(f"Could not initialise model {settings.model!r}: {exc}") from exc
    return _WithSettings(model, model_settings) if model_settings else model
