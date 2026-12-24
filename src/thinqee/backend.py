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
from typing import TYPE_CHECKING, Any

from thinqee.config import PROVIDER_ENV, ConfigError, Settings

if TYPE_CHECKING:
    from pydantic_ai.models import Model


def build_model(settings: Settings) -> "Model":
    """Return a configured pydantic-ai model for the resolved settings."""
    settings.require_backend_ready()

    if settings.is_custom_endpoint:
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai import OpenAIProvider

        base_url = settings.base_url.rstrip("/")  # type: ignore[union-attr]
        return OpenAIChatModel(
            settings.bare_model,
            # Many local servers ignore the key but the OpenAI client requires a non-empty one.
            provider=OpenAIProvider(base_url=base_url, api_key=settings.api_key or "no-key"),
        )

    # Hosted mode: let a single AI_API_KEY stand in for a known provider's standard var. The key goes
    # to the provider object, never into os.environ — every child process would inherit it there.
    prefix = settings.provider_prefix

    from pydantic_ai.models import infer_model

    try:
        if settings.api_key and prefix in PROVIDER_ENV and not os.environ.get(PROVIDER_ENV[prefix]):
            from pydantic_ai.providers import infer_provider_class

            def provider(name: str) -> Any:
                provider_class: Any = infer_provider_class(name)  # each one takes its own arguments
                return provider_class(api_key=settings.api_key)

            return infer_model(settings.model, provider)
        return infer_model(settings.model)
    except ImportError as exc:
        # A provider whose optional dependency isn't installed.
        raise ConfigError(
            f"Model {settings.model!r} needs a provider package that isn't installed. "
            f"Install the matching extra, e.g. pip install 'pydantic-ai-slim[{prefix}]'. ({exc})"
        ) from exc
    except Exception as exc:  # pydantic-ai UserError etc. — surface as a clean config error.
        raise ConfigError(f"Could not initialise model {settings.model!r}: {exc}") from exc
