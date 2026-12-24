# SPDX-License-Identifier: Apache-2.0
"""Runtime configuration — provider-open, persona-agnostic.

thinqee never hardcodes a single LLM vendor. Choose your AI with a **slug** in ``AI_MODEL``
(a Pydantic AI model spec, ``provider:model``) and provide a key in ``AI_API_KEY`` — or point
``AI_BASE_URL`` at any OpenAI-compatible endpoint (Ollama, vLLM, LM Studio, a gateway…).
The engine downloads nothing and installs nothing — it only calls a configured endpoint.

Config is read from the environment (a ``.env`` in the persona repo). ``PERSONA_NAME`` and the
knowledge path are inputs, not constants.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from thinqee.voice import NEUTRAL

# The hosted default when AI_MODEL is unset. An answer takes two model calls while a visitor waits, and
# this model reasons only when asked to. The former default (medium) retires in April 2027, and the large
# model Mistral names as its replacement always reasons. tests/test_scaffold.py knows where else this is named.
DEFAULT_MODEL = "mistral:mistral-small-latest"

# The fixed reply for inputs the model must never see (injection/empty/oversize). The engine's own
# default is deliberately NEUTRAL — service copy, not a voice. A persona speaks it in its own words
# via `voice.yaml` (or THINQEE_DECLINE_LINE); resolve it with `thinqee.voice.line()`, never here.
DEFAULT_DECLINE_LINE = NEUTRAL["decline_line"]

# Standard env var per provider prefix — used for friendly pre-flight checks and to let a single
# AI_API_KEY stand in for any known hosted provider. Unknown prefixes just defer to
# pydantic-ai's own resolution (no per-provider code needed).
PROVIDER_ENV: dict[str, str] = {
    "mistral": "MISTRAL_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "groq": "GROQ_API_KEY",
    "google": "GOOGLE_API_KEY",
    "google-gla": "GEMINI_API_KEY",
    "xai": "XAI_API_KEY",
    "cohere": "CO_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
}


class ConfigError(RuntimeError):
    """Raised when configuration is invalid or a required credential is missing."""


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def number(name: str, value: str, kind: type = int) -> Any:
    """``value`` as a number. A typo stops the start with the name of the setting, not with a traceback."""
    try:
        return kind(value)
    except ValueError:
        raise ConfigError(f"{name}={value!r} is not a number that could be used here.") from None


def env_number(name: str, default: str, kind: type = int) -> Any:
    """A numeric setting from the environment, or ``default`` where it is unset or empty."""
    return number(name, _env(name) or default, kind)


@dataclass(frozen=True)
class Settings:
    """Resolved configuration for one persona instance."""

    persona_name: str
    kb_path: Path
    model: str
    base_url: str | None
    api_key: str | None = field(repr=False)  # a traceback in a public issue may print this object
    prompt_version: str
    data_dir: Path
    # Optional per-role model overrides (ADR-016, roles completed in Q26). Judge and gatekeeper came
    # first, each with a hard reason: the judge must not grade its own style (self-preference bias),
    # and the gatekeeper sits before the answerer in the critical path. Q26 opens the remaining agent
    # roles — interviewer, librarian, digest — to the same one-env-var pattern; unset, every role
    # follows the main ``model``. All roles share ``base_url``/``api_key``.
    judge_model: str | None = None
    fast_model: str | None = None
    interviewer_model: str | None = None
    librarian_model: str | None = None
    digest_model: str | None = None
    # How ``model`` is asked, as written in the environment; ``build_model`` checks and applies them.
    # Unset, the provider's own defaults hold.
    reasoning_effort: str | None = None
    temperature: str | None = None
    max_output_tokens: str | None = None
    # ``tool`` (default) or ``json_schema``: how a custom endpoint is asked for structured output.
    output_mode: str | None = None

    def _with_model(self, model: str | None) -> "Settings":
        """This configuration with a role's own model, or *self* (identity) when the role has none, so a
        caller can skip a second ``build_model`` with an ``is`` check. Roles share ``base_url`` and
        ``api_key``; one on a *different* endpoint than the answerer is out of scope (ADR-016).

        A role's own model starts from its own defaults: what suits the answering model can be a poor
        fit for another one, or not even valid there."""
        if not model:
            return self
        return replace(self, model=model, reasoning_effort=None, temperature=None, max_output_tokens=None)

    def _for_drafts(self, model: str | None) -> "Settings":
        """The same for a role that writes whole notes. The length limit is meant for answers to
        visitors and would cut a draft off in the middle."""
        role = self._with_model(model)
        return replace(role, max_output_tokens=None) if role.max_output_tokens else role

    def for_judge(self) -> "Settings":
        """Settings for the eval judge, or ``self`` when unset."""
        return self._with_model(self.judge_model)

    def for_fast(self) -> "Settings":
        """Settings for the gatekeeper, or ``self`` when unset."""
        return self._with_model(self.fast_model)

    def for_interviewer(self) -> "Settings":
        """Settings for the gap interviewer (questions + draft notes), or ``self`` when unset."""
        return self._for_drafts(self.interviewer_model)

    def for_librarian(self) -> "Settings":
        """Settings for the librarian (ingest distil / site distil / synthesis), or ``self``."""
        return self._for_drafts(self.librarian_model)

    def for_digest(self) -> "Settings":
        """Settings for the weekly digest's gap clustering, or ``self`` when unset."""
        return self._for_drafts(self.digest_model)

    def role_models(self) -> dict[str, str]:
        """The effective model slug per role — for the console's read-only display and ``doctor``.
        Slugs only, never a key or URL: this dict is safe to serve to a signed-in owner."""
        return {
            "default": self.model,
            "fast": self.for_fast().model,
            "judge": self.for_judge().model,
            "interviewer": self.for_interviewer().model,
            "librarian": self.for_librarian().model,
            "digest": self.for_digest().model,
        }

    @property
    def prompts_dir(self) -> str:
        """Where a persona's optional prompt overrides live (sibling of knowledge/)."""
        return str(self.kb_path.parent / "prompts")

    @property
    def is_custom_endpoint(self) -> bool:
        return self.base_url is not None

    @property
    def provider_prefix(self) -> str | None:
        """The ``provider`` part of ``provider:model`` in hosted mode, else ``None``."""
        if self.is_custom_endpoint:
            return None
        return self.model.split(":", 1)[0] if ":" in self.model else None

    @property
    def bare_model(self) -> str:
        """Model name without any ``provider:`` prefix (for custom-endpoint mode)."""
        return self.model.split(":", 1)[1] if ":" in self.model else self.model

    @property
    def model_id(self) -> str:
        """Stable identifier that must enter the answer cache key."""
        if self.is_custom_endpoint:
            return f"custom:{self.base_url}:{self.model}"
        return self.model

    def require_backend_ready(self) -> None:
        """Fail early with a precise message when a hosted provider is missing its key."""
        if self.is_custom_endpoint:
            return  # local/self-hosted endpoints commonly need no key
        prefix = self.provider_prefix
        if prefix and prefix in PROVIDER_ENV:
            env_name = PROVIDER_ENV[prefix]
            if not self.api_key and not os.environ.get(env_name):
                raise ConfigError(
                    f"AI_MODEL={self.model!r} needs an API key. "
                    f"Set AI_API_KEY (or the provider var {env_name}), "
                    f"or use AI_BASE_URL for a local/OpenAI-compatible endpoint."
                )


def get_settings(kb_path: str | os.PathLike[str] | None = None) -> Settings:
    """Build ``Settings`` from the environment, with an optional KB path override (CLI flag)."""
    resolved_kb = Path(kb_path or _env("THINQEE_KB_PATH", "knowledge") or "knowledge")
    return Settings(
        persona_name=_env("PERSONA_NAME", "unnamed") or "unnamed",
        kb_path=resolved_kb.expanduser(),
        model=_env("AI_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL,
        base_url=_env("AI_BASE_URL"),
        api_key=_env("AI_API_KEY"),
        prompt_version=_env("PROMPT_VERSION", "v9") or "v9",
        # Optional per-role overrides (ADR-016 / Q26); None → the role follows `model`.
        judge_model=_env("AI_MODEL_JUDGE"),
        fast_model=_env("AI_MODEL_FAST"),
        interviewer_model=_env("AI_MODEL_INTERVIEWER"),
        librarian_model=_env("AI_MODEL_LIBRARIAN"),
        digest_model=_env("AI_MODEL_DIGEST"),
        reasoning_effort=_env("AI_REASONING_EFFORT"),
        temperature=_env("AI_TEMPERATURE"),
        max_output_tokens=_env("AI_MAX_OUTPUT_TOKENS"),
        output_mode=_env("AI_OUTPUT_MODE"),
        # NOTE: no decline_line here. It is persona voice, so it is resolved against the loaded KB
        # by `thinqee.voice.line()` — one source of truth, not two.
        data_dir=Path(_env("THINQEE_DATA_DIR", "data") or "data"),
    )
