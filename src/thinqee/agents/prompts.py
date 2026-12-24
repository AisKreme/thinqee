# SPDX-License-Identifier: Apache-2.0
"""Prompt loading: packaged engine defaults, overridable per persona repo.

A persona repo may ship its own ``prompts/<name>.md`` (sibling of ``knowledge/``); if present it wins.

The answer cache notices a changed prompt by its content (``api/cache.py::answer_keys``), nothing has
to be bumped. ``PROMPT_VERSION`` (env, default in ``config.py``) and the ``<!-- prompt_version: … -->``
marker in each file are labels for people; ``extract_prompt_version`` reads the marker for tooling.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

from thinqee.config import ConfigError
from thinqee.text import printable

_VERSION_RE = re.compile(r"prompt_version:\s*([^\s>]+)")


def names() -> list[str]:
    """The prompts the engine asks for: a file in ``prompts/`` with another name does nothing."""
    files = resources.files("thinqee.prompts").iterdir()
    return sorted(file.name.removesuffix(".md") for file in files if file.name.endswith(".md"))


def load_prompt_text(name: str, *, override_dir: str | Path | None = None) -> str:
    """Return the text of prompt ``name`` (without the ``.md``), override taking precedence. An override is
    read like a note: without a byte order mark, and without characters its owner cannot see."""
    if override_dir is not None:
        candidate = Path(override_dir) / f"{name}.md"
        if candidate.is_file():
            try:
                return printable(candidate.read_text(encoding="utf-8-sig"))
            except UnicodeDecodeError as exc:
                raise ConfigError(f"{candidate}: is not saved as UTF-8") from exc
    return resources.files("thinqee.prompts").joinpath(f"{name}.md").read_text(encoding="utf-8")


def extract_prompt_version(text: str, default: str = "v1") -> str:
    match = _VERSION_RE.search(text)
    return match.group(1) if match else default
